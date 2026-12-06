"""Sentinel-2 crop-health (NDVI) time series for a point or a small polygon, with no API key.

How it works:

1. Search the Element 84 Earth Search STAC API (collection `sentinel-2-l2a`) for scenes over the
   plot. The assets are public cloud-optimised GeoTIFFs (COGs) in the AWS open-data bucket.
2. For each scene read only the pixels of the plot with HTTP range requests: the scene
   classification layer (SCL, 20 m) first, then red (B04) and near-infrared (B08) at 10 m if the
   plot is not under cloud. The small COG reader below needs only `httpx` and `zlib`.
3. NDVI = (NIR - Red) / (NIR + Red) per pixel, averaged over the clear pixels of the plot.

Cloud handling: a pixel counts only if SCL says vegetation (4), not-vegetated (5), water (6) or
unclassified (7). Cloud, cloud shadow, cirrus, snow, dark and defective pixels are dropped. A
scene with less than half of the plot clear is reported as "cloudy" with no NDVI.

Probed from this sandbox on 2026-12-05: Earth Search and the COG bucket both answer without a key.
"""

from __future__ import annotations

import asyncio
import math
import struct
import zlib
from array import array
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from agridatakit.cache import get_cache
from agridatakit.config import get_settings
from agridatakit.geo import resolve_location
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope

EARTH_SEARCH_URL = "https://earth-search.aws.element84.com/v1/search"
SENTINEL2_COLLECTION = "sentinel-2-l2a"
SCL_CLEAR_CLASSES = frozenset({4, 5, 6, 7})
SCL_NAMES = {
    0: "no data", 1: "saturated or defective", 2: "dark area", 3: "cloud shadow", 4: "vegetation",
    5: "not vegetated", 6: "water", 7: "unclassified", 8: "cloud (medium probability)",
    9: "cloud (high probability)", 10: "thin cirrus", 11: "snow or ice",
}
MAX_PLOT_PIXELS = 2500  # 50 x 50 pixels of 10 m = 25 ha
NDVI_CHANGE_NOTICEABLE = 0.05  # RICE heuristic, see docs/AGRONOMY_METHODS.md
HEADER_BYTES = 65536


# ---------------------------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------------------------


def latlon_to_utm(lat: float, lon: float, epsg: int) -> tuple[float, float]:
    """WGS84 latitude/longitude to UTM easting/northing for EPSG 326xx (north) or 327xx (south)."""
    if not (32601 <= epsg <= 32660 or 32701 <= epsg <= 32760):
        raise ValueError(f"EPSG {epsg} is not a WGS84 UTM zone.")
    zone = epsg % 100
    south = epsg // 100 == 327
    a, f, k0 = 6378137.0, 1 / 298.257223563, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    phi = math.radians(lat)
    dlam = math.radians(lon - ((zone - 1) * 6 - 180 + 3))
    sin_p, cos_p, tan_p = math.sin(phi), math.cos(phi), math.tan(phi)
    n = a / math.sqrt(1 - e2 * sin_p * sin_p)
    t, c, aa = tan_p * tan_p, ep2 * cos_p * cos_p, cos_p * dlam
    m = a * (
        (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * phi
        - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * phi)
        + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * phi)
        - (35 * e2**3 / 3072) * math.sin(6 * phi)
    )
    x = k0 * n * (aa + (1 - t + c) * aa**3 / 6 + (5 - 18 * t + t * t + 72 * c - 58 * ep2) * aa**5 / 120) + 500000.0
    y = k0 * (
        m
        + n * tan_p * (aa * aa / 2 + (5 - t + 9 * c + 4 * c * c) * aa**4 / 24 + (61 - 58 * t + t * t + 600 * c - 330 * ep2) * aa**6 / 720)
    )
    if south:
        y += 10000000.0
    return x, y


def point_in_polygon(x: float, y: float, ring: list[tuple[float, float]]) -> bool:
    """Ray-casting point-in-polygon test (ring need not be closed)."""
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


# ---------------------------------------------------------------------------------------------
# Minimal cloud-optimised GeoTIFF reader (classic TIFF, tiled, deflate or uncompressed)
# ---------------------------------------------------------------------------------------------


class CogError(RuntimeError):
    """The file is not a COG layout this reader supports."""


def parse_cog_header(buf: bytes) -> dict[str, Any]:
    """Parse the first IFD (full-resolution image) of a classic little/big-endian tiled TIFF."""
    if buf[:2] == b"II":
        bo = "<"
    elif buf[:2] == b"MM":
        bo = ">"
    else:
        raise CogError("Not a TIFF file.")
    if struct.unpack(bo + "H", buf[2:4])[0] != 42:
        raise CogError("BigTIFF or unknown TIFF variant is not supported.")
    off = struct.unpack(bo + "I", buf[4:8])[0]
    count = struct.unpack(bo + "H", buf[off : off + 2])[0]
    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 12: 8, 16: 8}
    fmts = {1: "B", 2: "c", 3: "H", 4: "I", 12: "d", 16: "Q"}
    tags: dict[int, tuple[Any, ...]] = {}
    for i in range(count):
        entry = buf[off + 2 + i * 12 : off + 14 + i * 12]
        tag, typ, n = struct.unpack(bo + "HHI", entry[:8])
        if typ not in sizes:
            continue
        nbytes = sizes[typ] * n
        if nbytes <= 4:
            raw = entry[8 : 8 + nbytes]
        else:
            pos = struct.unpack(bo + "I", entry[8:12])[0]
            if pos + nbytes > len(buf):
                raise CogError(f"TIFF tag {tag} lies beyond the fetched header.")
            raw = buf[pos : pos + nbytes]
        tags[tag] = struct.unpack(bo + fmts[typ] * n, raw)

    def one(tag: int, default: int | None = None) -> int:
        if tag not in tags:
            if default is None:
                raise CogError(f"TIFF tag {tag} missing.")
            return default
        return int(tags[tag][0])

    if 322 not in tags or 324 not in tags:
        raise CogError("TIFF is not tiled.")
    header = {
        "byte_order": bo,
        "width": one(256),
        "height": one(257),
        "bits": one(258),
        "compression": one(259, 1),
        "samples": one(277, 1),
        "predictor": one(317, 1),
        "tile_width": one(322),
        "tile_height": one(323),
        "tile_offsets": [int(v) for v in tags[324]],
        "tile_byte_counts": [int(v) for v in tags[325]],
    }
    if header["samples"] != 1 or header["bits"] not in (8, 16):
        raise CogError("Only single-band 8 or 16 bit images are supported.")
    if header["compression"] not in (1, 8, 32946):
        raise CogError(f"TIFF compression {header['compression']} is not supported (need deflate).")
    if header["predictor"] not in (1, 2):
        raise CogError(f"TIFF predictor {header['predictor']} is not supported.")
    if 33550 in tags and 33922 in tags:
        sx, sy = tags[33550][0], tags[33550][1]
        i, j, _, x, y, _ = tags[33922][:6]
        header["transform"] = (x - i * sx, y + j * sy, sx, sy)  # origin x, origin y, pixel w, pixel h
    return header


def decode_tile_rows(
    data: bytes, header: dict[str, Any], rows: range, col_start: int, col_stop: int
) -> list[list[int]]:
    """Decode a tile and return pixel values for `rows` and columns [col_start, col_stop)."""
    raw = zlib.decompress(data) if header["compression"] != 1 else data
    bps = header["bits"] // 8
    stride = header["tile_width"] * bps
    code = "H" if bps == 2 else "B"
    mask = 0xFFFF if bps == 2 else 0xFF
    out: list[list[int]] = []
    for r in rows:
        seg = array(code)
        seg.frombytes(raw[r * stride : r * stride + col_stop * bps])
        if bps == 2 and header["byte_order"] == ">":
            seg.byteswap()
        vals = list(seg)
        if header["predictor"] == 2:  # horizontal differencing
            acc = 0
            for k, v in enumerate(vals):
                acc = (acc + v) & mask
                vals[k] = acc
        out.append(vals[col_start:col_stop])
    return out


class CogReader:
    """Reads pixel windows from remote COGs with HTTP range requests."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client
        self.bytes_fetched = 0
        self._headers: dict[str, dict[str, Any]] = {}

    async def _range(self, url: str, start: int, end: int) -> bytes:
        resp = await self.client.get(url, headers={"Range": f"bytes={start}-{end}"})
        resp.raise_for_status()
        self.bytes_fetched += len(resp.content)
        return resp.content

    async def header(self, url: str) -> dict[str, Any]:
        if url not in self._headers:
            self._headers[url] = parse_cog_header(await self._range(url, 0, HEADER_BYTES - 1))
        return self._headers[url]

    async def read_window(self, url: str, col0: int, row0: int, ncols: int, nrows: int) -> list[list[int]]:
        """Pixel values (row-major) for a window; raises ValueError if it leaves the image."""
        h = await self.header(url)
        if col0 < 0 or row0 < 0 or col0 + ncols > h["width"] or row0 + nrows > h["height"]:
            raise ValueError("Window is outside the image.")
        tw, th = h["tile_width"], h["tile_height"]
        tiles_across = math.ceil(h["width"] / tw)
        out = [[0] * ncols for _ in range(nrows)]
        tiles: list[tuple[int, int, int, int, int, int, int, int]] = []
        for ty in range(row0 // th, (row0 + nrows - 1) // th + 1):
            for tx in range(col0 // tw, (col0 + ncols - 1) // tw + 1):
                idx = ty * tiles_across + tx
                offset, nbytes = h["tile_offsets"][idx], h["tile_byte_counts"][idx]
                r_lo, r_hi = max(row0, ty * th), min(row0 + nrows, (ty + 1) * th)
                c_lo, c_hi = max(col0, tx * tw), min(col0 + ncols, (tx + 1) * tw)
                if nbytes == 0:  # sparse tile = no data
                    continue
                tiles.append((ty, tx, offset, nbytes, r_lo, r_hi, c_lo, c_hi))
        payloads = await asyncio.gather(*(self._range(url, off, off + nb - 1) for _, _, off, nb, *_ in tiles))
        for (ty, tx, _, _, r_lo, r_hi, c_lo, c_hi), data in zip(tiles, payloads, strict=True):
            part = decode_tile_rows(data, h, range(r_lo - ty * th, r_hi - ty * th), c_lo - tx * tw, c_hi - tx * tw)
            for i, vals in enumerate(part):
                out[r_lo - row0 + i][c_lo - col0 : c_hi - col0] = vals
        return out


# ---------------------------------------------------------------------------------------------
# NDVI
# ---------------------------------------------------------------------------------------------


def ndvi(red: float, nir: float) -> float | None:
    """NDVI = (NIR - Red) / (NIR + Red); None when the sum is not positive."""
    total = nir + red
    if total <= 0:
        return None
    return max(-1.0, min(1.0, (nir - red) / total))


def reflectance(dn: int, scale: float, offset: float) -> float | None:
    """Surface reflectance from a Sentinel-2 L2A digital number (0 = no data)."""
    if dn == 0:
        return None
    return dn * scale + offset


def summarise_change(observations: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare the latest clear NDVI with the previous clear ones (observations newest first)."""
    clear = [o for o in observations if o.get("ndvi_mean") is not None]
    if not clear:
        return {"status": "no_clear_observation", "summary": "No cloud-free observation in the period; no NDVI can be given."}
    latest = clear[0]
    if len(clear) == 1:
        return {
            "status": "single_observation",
            "latest_date": latest["date"],
            "latest_ndvi": latest["ndvi_mean"],
            "summary": f"Only one clear observation ({latest['date']}, NDVI {latest['ndvi_mean']:.2f}); no change can be computed.",
        }
    prev = clear[1]
    earlier = [o["ndvi_mean"] for o in clear[1:]]
    delta_prev = round(latest["ndvi_mean"] - prev["ndvi_mean"], 3)
    delta_mean = round(latest["ndvi_mean"] - sum(earlier) / len(earlier), 3)
    if delta_prev <= -NDVI_CHANGE_NOTICEABLE:
        trend = "falling"
        text = "NDVI fell: less green cover than at the previous clear pass. This can be harvest, leaf fall, ripening, drought, pest or disease - go and look."
    elif delta_prev >= NDVI_CHANGE_NOTICEABLE:
        trend = "rising"
        text = "NDVI rose: more green cover than at the previous clear pass."
    else:
        trend = "steady"
        text = "No clear change in NDVI since the previous clear pass."
    return {
        "status": "ok",
        "trend": trend,
        "latest_date": latest["date"],
        "latest_ndvi": latest["ndvi_mean"],
        "previous_date": prev["date"],
        "previous_ndvi": prev["ndvi_mean"],
        "change_vs_previous": delta_prev,
        "change_vs_mean_of_earlier_clear_observations": delta_mean,
        "earlier_clear_observations": len(earlier),
        "days_between": (date.fromisoformat(latest["date"]) - date.fromisoformat(prev["date"])).days,
        "summary": text,
        "threshold_note": f"A change smaller than {NDVI_CHANGE_NOTICEABLE} is called steady (RICE heuristic).",
    }


def _item_epsg(item: dict[str, Any]) -> int:
    props = item["properties"]
    if props.get("proj:epsg"):
        return int(props["proj:epsg"])
    code = str(props.get("proj:code") or "")
    if code.upper().startswith("EPSG:"):
        return int(code.split(":")[1])
    raise CogError("Scene has no projection code.")


def _band_scale_offset(item: dict[str, Any], asset_key: str) -> tuple[float, float]:
    """DN -> reflectance scale and offset, honouring Earth Search's `boa_offset_applied` flag.

    When the flag is true the COG pixel values already include ESA's -1000 DN offset, so
    reflectance = DN * scale (checked on 2026-12-05 against a scene over Nuzvid).
    """
    band = (item["assets"][asset_key].get("raster:bands") or [{}])[0]
    scale = float(band.get("scale", 0.0001))
    offset = float(band.get("offset", 0.0))
    if item["properties"].get("earthsearch:boa_offset_applied"):
        offset = 0.0  # the -0.1 offset is already subtracted in the COG pixel values
    return scale, offset


async def search_scenes(
    client: httpx.AsyncClient, lat: float, lon: float, start: date, end: date, limit: int
) -> list[dict[str, Any]]:
    """Sentinel-2 L2A scenes over a point from Earth Search, newest first."""
    resp = await client.post(
        EARTH_SEARCH_URL,
        json={
            "collections": [SENTINEL2_COLLECTION],
            "intersects": {"type": "Point", "coordinates": [lon, lat]},
            "datetime": f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z",
            "limit": limit,
            "sortby": [{"field": "properties.datetime", "direction": "desc"}],
        },
    )
    resp.raise_for_status()
    return list(resp.json().get("features", []))


async def observe_scene(
    reader: CogReader,
    item: dict[str, Any],
    points_lonlat: list[tuple[float, float]],
    polygon: bool,
    buffer_pixels: int,
) -> dict[str, Any]:
    """NDVI statistics of the plot in one scene (reads SCL first, bands only if clear enough)."""
    props = item["properties"]
    obs: dict[str, Any] = {
        "date": str(props["datetime"])[:10],
        "datetime": props["datetime"],
        "scene_id": item["id"],
        "platform": props.get("platform"),
        "scene_cloud_cover_pct": round(float(props.get("eo:cloud_cover", -1)), 1),
        "ndvi_mean": None,
    }
    epsg = _item_epsg(item)
    xy = [latlon_to_utm(lat, lon, epsg) for lon, lat in points_lonlat]
    red_url, nir_url, scl_url = (item["assets"][k]["href"] for k in ("red", "nir", "scl"))
    h_red, h_scl = await asyncio.gather(reader.header(red_url), reader.header(scl_url))
    if "transform" not in h_red:
        raise CogError("COG has no georeferencing tags.")
    x0, y0, px, py = h_red["transform"]

    def to_pixel(x: float, y: float) -> tuple[float, float]:
        return (x - x0) / px, (y0 - y) / py

    pix = [to_pixel(x, y) for x, y in xy]
    if polygon:
        col0, col1 = int(math.floor(min(p[0] for p in pix))), int(math.floor(max(p[0] for p in pix)))
        row0, row1 = int(math.floor(min(p[1] for p in pix))), int(math.floor(max(p[1] for p in pix)))
    else:
        c, r = int(math.floor(pix[0][0])), int(math.floor(pix[0][1]))
        col0, col1, row0, row1 = c - buffer_pixels, c + buffer_pixels, r - buffer_pixels, r + buffer_pixels
    ncols, nrows = col1 - col0 + 1, row1 - row0 + 1
    if ncols * nrows > MAX_PLOT_PIXELS:
        raise ValueError(
            f"Plot is too large ({ncols} x {nrows} pixels of 10 m). The limit is {MAX_PLOT_PIXELS} pixels (25 ha)."
        )
    if col0 < 0 or row0 < 0 or col1 >= h_red["width"] or row1 >= h_red["height"]:
        obs.update(status="outside_scene", note="The plot is at the edge of this scene tile.")
        return obs
    inside = [
        [
            (not polygon) or point_in_polygon(col0 + j + 0.5, row0 + i + 0.5, pix)
            for j in range(ncols)
        ]
        for i in range(nrows)
    ]
    if polygon and not any(any(row) for row in inside):
        # polygon smaller than a pixel: use the pixel under its centroid
        cx = sum(p[0] for p in pix) / len(pix)
        cy = sum(p[1] for p in pix) / len(pix)
        inside[int(cy) - row0][int(cx) - col0] = True
    n_plot = sum(sum(1 for v in row if v) for row in inside)

    # scene classification (20 m): one SCL pixel covers 2 x 2 pixels of 10 m
    ratio = round(h_red["width"] / h_scl["width"])
    s_col0, s_row0 = col0 // ratio, row0 // ratio
    s_cols, s_rows = col1 // ratio - s_col0 + 1, row1 // ratio - s_row0 + 1
    scl = await reader.read_window(scl_url, s_col0, s_row0, s_cols, s_rows)
    classes: dict[int, int] = {}
    clear = [[False] * ncols for _ in range(nrows)]
    for i in range(nrows):
        for j in range(ncols):
            if not inside[i][j]:
                continue
            cls = scl[(row0 + i) // ratio - s_row0][(col0 + j) // ratio - s_col0]
            classes[cls] = classes.get(cls, 0) + 1
            clear[i][j] = cls in SCL_CLEAR_CLASSES
    n_clear = sum(sum(1 for v in row if v) for row in clear)
    obs["plot_pixels"] = n_plot
    obs["clear_fraction"] = round(n_clear / n_plot, 2) if n_plot else 0.0
    obs["scene_classification"] = {SCL_NAMES.get(k, str(k)): v for k, v in sorted(classes.items())}
    if n_plot == 0 or n_clear / n_plot < 0.5:
        obs.update(status="cloudy", note="Less than half of the plot is clear in this scene (cloud, shadow, cirrus or no data); NDVI not computed.")
        return obs

    red, nir = await asyncio.gather(
        reader.read_window(red_url, col0, row0, ncols, nrows),
        reader.read_window(nir_url, col0, row0, ncols, nrows),
    )
    r_scale, r_off = _band_scale_offset(item, "red")
    n_scale, n_off = _band_scale_offset(item, "nir")

    def plot_ndvi(red_offset: float, nir_offset: float) -> tuple[list[float], int]:
        vals: list[float] = []
        non_positive = 0
        for i in range(nrows):
            for j in range(ncols):
                if not clear[i][j]:
                    continue
                rr = reflectance(red[i][j], r_scale, red_offset)
                nn = reflectance(nir[i][j], n_scale, nir_offset)
                if rr is None or nn is None:
                    continue
                if rr <= 0 or nn <= 0:
                    non_positive += 1
                v = ndvi(rr, nn)
                if v is not None:
                    vals.append(v)
        return vals, non_positive

    values, non_positive = plot_ndvi(r_off, n_off)
    if r_off != 0.0 or n_off != 0.0:
        # The scene metadata says the -0.1 offset is NOT yet applied. Earth Search is known to
        # flag this wrongly for some scenes (github.com/Element84/earth-search/issues/71).
        obs["reflectance_offset_uncertain"] = True
        if non_positive:
            values, _ = plot_ndvi(0.0, 0.0)
            obs["offset_note"] = (
                "Scene metadata declared a reflectance offset, but applying it gave zero or "
                "negative reflectance, so no offset was used (known Earth Search metadata issue)."
            )
        else:
            obs["offset_note"] = (
                "Reflectance offset applied as declared by the scene metadata; Earth Search "
                "metadata for this flag is known to be wrong for some scenes, so this NDVI may "
                "be too high."
            )
    if not values:
        obs.update(status="no_data", note="No valid reflectance in the plot for this scene.")
        return obs
    values.sort()
    obs.update(
        status="clear",
        ndvi_mean=round(sum(values) / len(values), 3),
        ndvi_median=round(values[len(values) // 2], 3),
        ndvi_min=round(values[0], 3),
        ndvi_max=round(values[-1], 3),
        pixels_used=len(values),
    )
    return obs


def _parse_polygon(polygon: list[list[float]] | None) -> list[tuple[float, float]] | None:
    if polygon is None:
        return None
    try:
        ring = [(float(p[0]), float(p[1])) for p in polygon]
    except (TypeError, ValueError, IndexError) as exc:
        raise ValueError("polygon must be a list of [longitude, latitude] pairs.") from exc
    if len(ring) >= 2 and ring[0] == ring[-1]:
        ring = ring[:-1]
    if len(ring) < 3:
        raise ValueError("polygon needs at least 3 [longitude, latitude] corners.")
    for lon, lat in ring:
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError("polygon corners must be [longitude, latitude] in degrees.")
    return ring


async def get_crop_health_ndvi(
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    polygon: list[list[float]] | None = None,
    days: int = 60,
    max_scenes: int = 10,
    buffer_m: float = 10.0,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[dict[str, Any]]:
    """Sentinel-2 (10 m) NDVI time series for a point or small polygon, with change vs earlier passes.

    `polygon` is a list of [longitude, latitude] corners (up to 25 ha). Without it, a square of
    `buffer_m` around the point is used (10 m gives 3 x 3 pixels, about 0.2 acre). Cloudy passes
    are listed as cloudy with no NDVI.
    """
    days = max(10, min(365, int(days)))
    max_scenes = max(2, min(30, int(max_scenes)))
    buffer_pixels = max(0, min(10, int(round(buffer_m / 10.0))))
    ring = _parse_polygon(polygon)
    if ring is not None:
        lat_c = sum(p[1] for p in ring) / len(ring)
        lon_c = sum(p[0] for p in ring) / len(ring)
        geo = await resolve_location(location, lat_c, lon_c, client=client)
        points = ring
    else:
        geo = await resolve_location(location, latitude, longitude, client=client)
        points = [(geo.longitude, geo.latitude)]
    end = datetime.now(UTC).date()
    start = end - timedelta(days=days)

    settings = get_settings()
    cache = get_cache(ttl=settings.cache_ttl_seconds, db_path=settings.resolved_cache_path)
    plot_key = ";".join(f"{lon:.5f},{lat:.5f}" for lon, lat in points) + f"|b{buffer_pixels}"
    owns = client is None
    http = client or httpx.AsyncClient(timeout=max(30.0, settings.http_timeout_seconds))
    warnings: list[str] = []
    observations: list[dict[str, Any]] = []
    try:
        items = await search_scenes(http, geo.latitude, geo.longitude, start, end, limit=min(100, max_scenes * 3))
        reader = CogReader(http)
        seen_dates: set[str] = set()
        sem = asyncio.Semaphore(8)

        async def one(item: dict[str, Any]) -> dict[str, Any]:
            key = f"s2_ndvi:{item['id']}:{plot_key}"
            cached = cache.get(key)
            if cached is not None:
                return cached
            async with sem:
                try:
                    obs = await observe_scene(reader, item, points, ring is not None, buffer_pixels)
                except (httpx.HTTPError, CogError, zlib.error) as exc:
                    return {
                        "date": str(item["properties"]["datetime"])[:10],
                        "scene_id": item["id"],
                        "status": "read_error",
                        "ndvi_mean": None,
                        "note": f"{type(exc).__name__}: {exc}",
                    }
            cache.set(key, obs, ttl=30 * 86400)  # a processed scene does not change
            return obs

        chosen: list[dict[str, Any]] = []
        for item in items:  # one scene per date (overlapping tiles repeat the same pass)
            day = str(item["properties"]["datetime"])[:10]
            if day in seen_dates:
                continue
            seen_dates.add(day)
            chosen.append(item)
            if len(chosen) >= max_scenes:
                break
        observations = list(await asyncio.gather(*(one(it) for it in chosen)))
        bytes_fetched = reader.bytes_fetched
    finally:
        if owns:
            await http.aclose()

    observations.sort(key=lambda o: o["date"], reverse=True)
    errors = [o for o in observations if o["status"] == "read_error"]
    if errors:
        warnings.append(f"{len(errors)} scene(s) could not be read and were skipped.")
    clear = [o for o in observations if o["ndvi_mean"] is not None]
    cloudy = [o for o in observations if o["status"] == "cloudy"]
    change = summarise_change(observations)
    if not observations:
        warnings.append("No Sentinel-2 scene found for this place and period.")
    elif not clear:
        warnings.append("Every Sentinel-2 pass in the period was cloudy over the plot. No NDVI is given; try a longer period.")
    elif clear[0]["date"] != observations[0]["date"]:
        warnings.append(
            f"The newest pass ({observations[0]['date']}) was {observations[0]['status']}; the latest clear NDVI is from {clear[0]['date']}."
        )
    if ring is None:
        side = (2 * buffer_pixels + 1) * 10
        footprint = f"{side} m x {side} m square ({(2 * buffer_pixels + 1) ** 2} pixels of 10 m) around the point"
    else:
        footprint = f"polygon with {len(ring)} corners; pixels whose centre is inside it"

    data: dict[str, Any] = {
        "location": geo.model_dump(mode="json"),
        "plot": footprint,
        "sensor": "Sentinel-2 MSI Level-2A, bands B04 (red) and B08 (near infrared), 10 m pixels",
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "scenes_found": len(observations),
        "clear_observations": len(clear),
        "cloudy_observations": len(cloudy),
        "change": change,
        "observations": observations,
        "ndvi_guide": "NDVI runs from about 0.1-0.2 (bare soil) to 0.8-0.9 (dense green canopy). Compare a plot with itself over time, not with a fixed 'healthy' number.",
        "bytes_downloaded": bytes_fetched,
    }
    limitations = [
        "NDVI shows how much green leaf cover there is. It does not say why it changed: harvest, "
        "ripening, leaf fall, drought, waterlogging, pests and disease all lower it.",
        "A 10 m pixel is 0.025 acre; pixels on the plot edge mix in bunds, roads, trees and "
        "neighbouring fields. In orchards the grass or soil between trees is part of the signal.",
        "Clouds: Sentinel-2 passes about every 5 days and cloudy passes are dropped, so in the "
        "monsoon there can be no usable image for weeks.",
        "The cloud mask (Sentinel-2 scene classification) misses some thin cloud, haze and shadow "
        "edges; one odd value in a series can be a masking error.",
    ]
    if clear and len(clear) >= 2:
        conf = Confidence(level="medium", score=0.7, rationale="Measured surface reflectance at 10 m from cloud-screened Sentinel-2 passes.")
    elif clear:
        conf = Confidence(level="low", score=0.45, rationale="Only one clear pass; no change can be assessed.")
    else:
        conf = Confidence(level="low", score=0.1, rationale="No clear pass in the period.")
    return ToolEnvelope(
        tool="get_crop_health_ndvi",
        status="ok" if clear else "partial",
        data=data,
        provenance=Provenance(
            source="Copernicus Sentinel-2 L2A cloud-optimised GeoTIFFs via Element 84 Earth Search STAC",
            source_urls=[EARTH_SEARCH_URL, "https://registry.opendata.aws/sentinel-2-l2a-cogs/"],
            data_mode="computed_from_live",
            geographic_coverage=f"{footprint}, near {geo.name}",
            freshness=f"Latest pass {observations[0]['date']}" if observations else "No pass found",
            attribution="Contains modified Copernicus Sentinel data, processed by ESA; COGs hosted by Element 84 / AWS Open Data.",
        ),
        confidence=conf,
        limitations=limitations,
        warnings=warnings,
    )
