"""Sentinel-2 NDVI connector, offline: UTM maths, the small COG reader on synthetic deflate +
predictor TIFFs served over mocked HTTP range requests, cloud masking, and the change summary."""

from __future__ import annotations

import struct
import zlib

import httpx
import pytest
import respx

from agridatakit.cache import get_cache
from agridatakit.connectors.satellite import (
    EARTH_SEARCH_URL,
    CogError,
    CogReader,
    get_crop_health_ndvi,
    latlon_to_utm,
    ndvi,
    parse_cog_header,
    point_in_polygon,
    reflectance,
    summarise_change,
)

ORIGIN_X, ORIGIN_Y = 399960.0, 1900020.0  # the real 44QMD tile origin (EPSG:32644)
BASE = "https://sentinel-cogs.example/S2_TEST"


@pytest.fixture(autouse=True)
def clear_cache():
    get_cache().clear()
    yield
    get_cache().clear()


def make_cog(pixels: list[list[int]], bits: int, tile: int, pixel_m: float, compress: bool = True, predictor: bool = True) -> bytes:
    """A tiled classic TIFF (deflate, horizontal predictor) with GeoTIFF scale and tie-point tags."""
    height, width = len(pixels), len(pixels[0])
    across, down = -(-width // tile), -(-height // tile)
    mask = (1 << bits) - 1
    fmt = "<" + ("H" if bits == 16 else "B") * tile
    tiles: list[bytes] = []
    for ty in range(down):
        for tx in range(across):
            raw = b""
            for r in range(tile):
                row = [
                    pixels[ty * tile + r][tx * tile + c]
                    if ty * tile + r < height and tx * tile + c < width
                    else 0
                    for c in range(tile)
                ]
                if predictor:
                    row = [row[0]] + [(row[c] - row[c - 1]) & mask for c in range(1, tile)]
                raw += struct.pack(fmt, *row)
            tiles.append(zlib.compress(raw) if compress else raw)
    n = len(tiles)
    entries = 12
    ifd_at = 8
    data_at = ifd_at + 2 + entries * 12 + 4
    offsets_at = data_at
    counts_at = offsets_at + 4 * n
    scale_at = counts_at + 4 * n
    tie_at = scale_at + 24
    tiles_at = tie_at + 48
    tile_offsets, pos = [], tiles_at
    for t in tiles:
        tile_offsets.append(pos)
        pos += len(t)

    def entry(tag: int, typ: int, count: int, value: int) -> bytes:
        if typ == 3 and count == 1:
            return struct.pack("<HHIHH", tag, typ, count, value, 0)
        return struct.pack("<HHII", tag, typ, count, value)

    def longs(tag: int, at: int, values: list[int]) -> bytes:
        return entry(tag, 4, n, values[0] if n == 1 else at)

    ifd = struct.pack("<H", entries)
    ifd += entry(256, 3, 1, width) + entry(257, 3, 1, height) + entry(258, 3, 1, bits)
    ifd += entry(259, 3, 1, 8 if compress else 1) + entry(277, 3, 1, 1)
    ifd += entry(317, 3, 1, 2 if predictor else 1) + entry(322, 3, 1, tile) + entry(323, 3, 1, tile)
    ifd += longs(324, offsets_at, tile_offsets) + longs(325, counts_at, [len(t) for t in tiles])
    ifd += entry(33550, 12, 3, scale_at) + entry(33922, 12, 6, tie_at)
    ifd += struct.pack("<I", 0)
    body = struct.pack(f"<{n}I", *tile_offsets) + struct.pack(f"<{n}I", *[len(t) for t in tiles])
    body += struct.pack("<3d", pixel_m, pixel_m, 0.0)
    body += struct.pack("<6d", 0.0, 0.0, 0.0, ORIGIN_X, ORIGIN_Y, 0.0)
    return b"II" + struct.pack("<HI", 42, ifd_at) + ifd + body + b"".join(tiles)


def serve(files: dict[str, bytes]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        data = files[str(request.url)]
        start, end = request.headers["range"].removeprefix("bytes=").split("-")
        return httpx.Response(206, content=data[int(start) : int(end) + 1])

    for url in files:
        respx.get(url).mock(side_effect=handler)


def test_latlon_to_utm_matches_pyproj_reference_values():
    # reference values from pyproj 3.x (EPSG:4326 -> UTM), computed on 2026-12-05
    x, y = latlon_to_utm(16.7950, 80.8700, 32644)
    assert x == pytest.approx(486147.414, abs=0.01)
    assert y == pytest.approx(1856881.681, abs=0.01)
    with pytest.raises(ValueError):
        latlon_to_utm(16.8, 80.9, 4326)
    south = latlon_to_utm(-33.9, 18.4, 32734)
    assert south[1] > 6_000_000  # southern hemisphere false northing


def test_ndvi_reflectance_and_polygon_helpers():
    assert ndvi(0.05, 0.45) == pytest.approx(0.8)
    assert ndvi(0.2, 0.2) == 0.0
    assert ndvi(0.0, 0.0) is None
    assert reflectance(0, 0.0001, 0.0) is None  # 0 is the no-data value
    assert reflectance(1500, 0.0001, 0.0) == pytest.approx(0.15)
    assert reflectance(1500, 0.0001, -0.1) == pytest.approx(0.05)
    square = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)]
    assert point_in_polygon(2.0, 2.0, square) and not point_in_polygon(5.0, 2.0, square)


@respx.mock
async def test_cog_reader_reads_windows_across_tile_boundaries():
    pixels16 = [[(r * 131 + c * 17) % 65536 for c in range(40)] for r in range(24)]
    pixels8 = [[(r * 7 + c) % 256 for c in range(20)] for r in range(12)]
    files = {
        f"{BASE}/u16.tif": make_cog(pixels16, 16, 16, 10.0),
        f"{BASE}/u8.tif": make_cog(pixels8, 8, 8, 20.0),
        f"{BASE}/raw.tif": make_cog(pixels16, 16, 16, 10.0, compress=False, predictor=False),
    }
    serve(files)
    async with httpx.AsyncClient() as client:
        reader = CogReader(client)
        header = await reader.header(f"{BASE}/u16.tif")
        assert (header["width"], header["height"], header["tile_width"], header["predictor"]) == (40, 24, 16, 2)
        assert header["transform"] == (ORIGIN_X, ORIGIN_Y, 10.0, 10.0)
        window = await reader.read_window(f"{BASE}/u16.tif", 13, 14, 7, 5)  # spans 4 tiles
        assert window == [row[13:20] for row in pixels16[14:19]]
        assert await reader.read_window(f"{BASE}/u8.tif", 5, 6, 6, 4) == [row[5:11] for row in pixels8[6:10]]
        assert await reader.read_window(f"{BASE}/raw.tif", 30, 20, 10, 4) == [row[30:40] for row in pixels16[20:24]]
        with pytest.raises(ValueError):
            await reader.read_window(f"{BASE}/u16.tif", 38, 0, 5, 1)
    with pytest.raises(CogError):
        parse_cog_header(b"NOTATIFF" * 10)


def _item(day: str, key: str, cloud: float, flag: bool = True) -> dict:
    return {
        "id": f"S2_TEST_{key}",
        "properties": {
            "datetime": f"{day}T05:14:17Z",
            "proj:epsg": 32644,
            "eo:cloud_cover": cloud,
            "platform": "sentinel-2b",
            "earthsearch:boa_offset_applied": flag,
        },
        "assets": {
            band: {"href": f"{BASE}/{key}_{band}.tif", "raster:bands": [{"scale": 0.0001, "offset": -0.1}]}
            for band in ("red", "nir", "scl")
        },
    }


def _scene(red_dn: int, nir_dn: int, scl_class: int, size: int = 64) -> dict[str, bytes]:
    return {
        "red": make_cog([[red_dn] * size for _ in range(size)], 16, 32, 10.0),
        "nir": make_cog([[nir_dn] * size for _ in range(size)], 16, 32, 10.0),
        "scl": make_cog([[scl_class] * (size // 2) for _ in range(size // 2)], 8, 16, 20.0),
    }


@respx.mock
async def test_ndvi_tool_masks_clouds_and_reports_change(monkeypatch):
    # plot 300 m east and 300 m south of the tile origin
    monkeypatch.setattr(
        "agridatakit.connectors.satellite.latlon_to_utm", lambda lat, lon, epsg: (ORIGIN_X + 305.0, ORIGIN_Y - 305.0)
    )
    scenes = {
        "new": ("2026-12-05", 30.0, _scene(600, 3400, 4)),  # NDVI 0.70, vegetation
        "cloud": ("2026-12-02", 90.0, _scene(4000, 4200, 9)),  # cloud: must be dropped
        "old": ("2026-11-20", 5.0, _scene(600, 5400, 4)),  # NDVI 0.80
        "shadow": ("2026-11-15", 40.0, _scene(300, 900, 3)),  # cloud shadow: dropped
    }
    files = {f"{BASE}/{key}_{band}.tif": data for key, (_, _, bands) in scenes.items() for band, data in bands.items()}
    serve(files)
    respx.post(EARTH_SEARCH_URL).mock(
        return_value=httpx.Response(
            200, json={"features": [_item(day, key, cloud) for key, (day, cloud, _) in scenes.items()]}
        )
    )
    env = await get_crop_health_ndvi(latitude=16.795, longitude=80.87, days=30, max_scenes=10)
    d = env.data
    assert env.status == "ok" and d["scenes_found"] == 4
    by_date = {o["date"]: o for o in d["observations"]}
    assert by_date["2026-12-05"]["status"] == "clear"
    assert by_date["2026-12-05"]["ndvi_mean"] == pytest.approx(0.7, abs=0.001)
    assert by_date["2026-12-05"]["pixels_used"] == 9  # 3 x 3 pixels around the point
    assert by_date["2026-11-20"]["ndvi_mean"] == pytest.approx(0.8, abs=0.001)
    assert by_date["2026-12-02"]["status"] == "cloudy" and by_date["2026-12-02"]["ndvi_mean"] is None
    assert by_date["2026-12-02"]["scene_classification"] == {"cloud (high probability)": 9}
    assert by_date["2026-11-15"]["status"] == "cloudy"
    assert d["clear_observations"] == 2 and d["cloudy_observations"] == 2
    change = d["change"]
    assert change["trend"] == "falling" and change["change_vs_previous"] == pytest.approx(-0.1, abs=0.001)
    assert change["previous_date"] == "2026-11-20" and change["days_between"] == 15
    assert any("10 m pixel" in text for text in env.limitations)
    assert any("Clouds" in text for text in env.limitations)


@respx.mock
async def test_ndvi_tool_all_cloudy_gives_no_number(monkeypatch):
    monkeypatch.setattr(
        "agridatakit.connectors.satellite.latlon_to_utm", lambda lat, lon, epsg: (ORIGIN_X + 305.0, ORIGIN_Y - 305.0)
    )
    bands = _scene(4000, 4200, 8)
    serve({f"{BASE}/c_{band}.tif": data for band, data in bands.items()})
    respx.post(EARTH_SEARCH_URL).mock(return_value=httpx.Response(200, json={"features": [_item("2026-07-20", "c", 99.0)]}))
    env = await get_crop_health_ndvi(latitude=16.795, longitude=80.87, days=30)
    assert env.status == "partial"
    assert env.data["change"]["status"] == "no_clear_observation"
    assert env.data["clear_observations"] == 0
    assert any("cloudy" in w for w in env.warnings)
    assert env.confidence.level == "low"


@respx.mock
async def test_ndvi_offset_flag_and_polygon(monkeypatch):
    # polygon 40 m x 40 m -> 16 pixel centres; metadata says the -0.1 offset is NOT yet applied
    corners = {(80.0, 16.0): (300.0, 300.0), (80.1, 16.0): (340.0, 300.0), (80.1, 16.1): (340.0, 340.0), (80.0, 16.1): (300.0, 340.0)}
    monkeypatch.setattr(
        "agridatakit.connectors.satellite.latlon_to_utm",
        lambda lat, lon, epsg: (ORIGIN_X + corners[(lon, lat)][0], ORIGIN_Y - corners[(lon, lat)][1]),
    )
    bands = _scene(1600, 5000, 4)  # with offset: red 0.06, nir 0.40 -> NDVI 0.739
    serve({f"{BASE}/p_{band}.tif": data for band, data in bands.items()})
    respx.post(EARTH_SEARCH_URL).mock(
        return_value=httpx.Response(200, json={"features": [_item("2026-12-05", "p", 1.0, flag=False)]})
    )
    env = await get_crop_health_ndvi(polygon=[[80.0, 16.0], [80.1, 16.0], [80.1, 16.1], [80.0, 16.1]], days=30)
    obs = env.data["observations"][0]
    assert obs["plot_pixels"] == 16 and obs["pixels_used"] == 16
    assert obs["ndvi_mean"] == pytest.approx((0.40 - 0.06) / 0.46, abs=0.001)
    assert obs["reflectance_offset_uncertain"] is True
    assert env.data["change"]["status"] == "single_observation"
    with pytest.raises(ValueError):
        await get_crop_health_ndvi(polygon=[[80.0, 16.0], [80.1, 16.0]])


def test_change_summary_thresholds():
    obs = [
        {"date": "2026-12-05", "ndvi_mean": 0.52},
        {"date": "2026-12-01", "ndvi_mean": None, "status": "cloudy"},
        {"date": "2026-11-25", "ndvi_mean": 0.50},
        {"date": "2026-11-20", "ndvi_mean": 0.40},
    ]
    got = summarise_change(obs)
    assert got["trend"] == "steady" and got["change_vs_previous"] == pytest.approx(0.02)
    assert got["change_vs_mean_of_earlier_clear_observations"] == pytest.approx(0.07)
    obs[0]["ndvi_mean"] = 0.62
    assert summarise_change(obs)["trend"] == "rising"
    assert summarise_change([{"date": "2026-12-05", "ndvi_mean": None}])["status"] == "no_clear_observation"
