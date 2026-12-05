"""ISRIC SoilGrids v2.0 live global/India soil baseline connector + USDA texture classifier."""

from __future__ import annotations

import httpx

from agridatakit.cache import get_cache
from agridatakit.config import get_settings
from agridatakit.geo import resolve_location
from agridatakit.schemas import (
    Confidence,
    Provenance,
    SoilLayerSample,
    SoilProfileResult,
    ToolEnvelope,
)

SOILGRIDS_URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"

# Offset candidates (~5 km) when an urban town center pixel is masked null in SoilGrids
RURAL_OFFSETS: list[tuple[float, float]] = [
    (0.0, 0.0),
    (0.045, 0.045),
    (-0.045, 0.045),
    (0.045, -0.045),
    (-0.045, -0.045),
    (0.08, 0.0),
]


def classify_usda_texture(clay_pct: float | None, sand_pct: float | None, silt_pct: float | None) -> str | None:
    """Classify soil texture on the standard USDA soil texture triangle."""
    if clay_pct is None or sand_pct is None or silt_pct is None:
        return None
    c, s, si = clay_pct, sand_pct, silt_pct
    if c >= 40.0:
        if s >= 45.0:
            return "Sandy Clay"
        if si >= 40.0:
            return "Silty Clay"
        return "Clay"
    if c >= 27.0:
        if s >= 45.0:
            return "Sandy Clay Loam"
        if s <= 20.0:
            return "Silty Clay Loam"
        return "Clay Loam"
    if c >= 20.0 and s >= 45.0:
        return "Sandy Clay Loam"
    if si >= 80.0 and c < 12.0:
        return "Silt"
    if si >= 50.0:
        return "Silt Loam"
    if s >= 85.0 and (si + 1.5 * c) < 15.0:
        return "Sand"
    if s >= 70.0 and (si + 2.0 * c) < 30.0:
        return "Loamy Sand"
    if s >= 52.0 or (c < 7.0 and si < 50.0 and s >= 43.0):
        return "Sandy Loam"
    return "Loam"


def _parse_soilgrids_depth(layers: list[dict], depth_label: str) -> SoilLayerSample:
    vals: dict[str, float | None] = {}
    for layer in layers:
        name = layer.get("name")
        d_factor = float((layer.get("unit_measure") or {}).get("d_factor") or 1.0)
        for d in layer.get("depths") or []:
            if d.get("label") == depth_label:
                raw_mean = (d.get("values") or {}).get("mean")
                vals[name] = (float(raw_mean) / d_factor) if raw_mean is not None else None

    clay = round(vals["clay"], 1) if vals.get("clay") is not None else None
    sand = round(vals["sand"], 1) if vals.get("sand") is not None else None
    silt = round(vals["silt"], 1) if vals.get("silt") is not None else None
    ph = round(vals["phh2o"], 2) if vals.get("phh2o") is not None else None
    # SoilGrids soc mapped_units=dg/kg, d_factor=10 -> g/kg; convert g/kg to % by dividing by 10
    oc_pct = round(vals["soc"] / 10.0, 2) if vals.get("soc") is not None else None
    total_n = round(vals["nitrogen"], 2) if vals.get("nitrogen") is not None else None

    return SoilLayerSample(
        ph=ph,
        organic_carbon_pct=oc_pct,
        total_nitrogen_g_per_kg=total_n,
        clay_pct=clay,
        sand_pct=sand,
        silt_pct=silt,
        usda_texture=classify_usda_texture(clay, sand, silt),
    )


async def fetch_soil_profile(
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[SoilProfileResult]:
    """Query ISRIC SoilGrids v2.0 (250m) for baseline soil pH, OC, total N, and texture."""
    geo = await resolve_location(location, latitude, longitude, client=client)
    settings = get_settings()
    cache = get_cache(ttl=86400, db_path=settings.resolved_cache_path)
    cache_key = f"soilgrids:{geo.latitude:.3f}:{geo.longitude:.3f}"
    cached = cache.get(cache_key)

    if cached is not None:
        res = SoilProfileResult.model_validate(cached)
    else:
        owns = client is None
        http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
        chosen_layers: list[dict] = []
        sampled_lat, sampled_lon = geo.latitude, geo.longitude
        used_offset = False
        try:
            for dlat, dlon in RURAL_OFFSETS:
                lat_q = round(geo.latitude + dlat, 5)
                lon_q = round(geo.longitude + dlon, 5)
                resp = await http.get(
                    SOILGRIDS_URL,
                    params=[
                        ("lon", str(lon_q)),
                        ("lat", str(lat_q)),
                        ("property", "phh2o"),
                        ("property", "soc"),
                        ("property", "nitrogen"),
                        ("property", "clay"),
                        ("property", "sand"),
                        ("property", "silt"),
                        ("depth", "0-5cm"),
                        ("depth", "5-15cm"),
                        ("value", "mean"),
                    ],
                )
                resp.raise_for_status()
                layers = (resp.json().get("properties") or {}).get("layers") or []
                top = _parse_soilgrids_depth(layers, "0-5cm")
                if top.ph is not None or top.clay_pct is not None:
                    chosen_layers = layers
                    sampled_lat, sampled_lon = lat_q, lon_q
                    used_offset = (dlat != 0.0 or dlon != 0.0)
                    break
        finally:
            if owns:
                await http.aclose()

        top_layer = _parse_soilgrids_depth(chosen_layers, "0-5cm")
        sub_layer = _parse_soilgrids_depth(chosen_layers, "5-15cm")
        notes: list[str] = []
        if top_layer.usda_texture:
            notes.append(
                f"Estimated topsoil texture: {top_layer.usda_texture} "
                f"(Clay {top_layer.clay_pct}%, Sand {top_layer.sand_pct}%, Silt {top_layer.silt_pct}%)."
            )
        if top_layer.ph is not None:
            notes.append(f"Baseline SoilGrids pH (0-5 cm): {top_layer.ph}.")
        if used_offset:
            notes.append(
                f"Exact center coordinate was masked as urban/water in SoilGrids; sampled nearest rural agricultural pixel at ({sampled_lat:.4f}, {sampled_lon:.4f})."
            )
        if top_layer.ph is None and top_layer.clay_pct is None:
            notes.append("SoilGrids returned null across nearby pixels (water body or unmapped area).")

        res = SoilProfileResult(
            location=geo,
            sampled_latitude=sampled_lat,
            sampled_longitude=sampled_lon,
            used_rural_offset=used_offset,
            depth_0_5cm=top_layer,
            depth_5_15cm=sub_layer,
            interpretation_notes=notes,
        )
        cache.set(cache_key, res.model_dump())

    has_data = res.depth_0_5cm.ph is not None or res.depth_0_5cm.clay_pct is not None
    limitations = [
        "SoilGrids is a 250m global machine-learning soil map — NOT a replacement for a physical ICAR Soil Health Card lab test.",
        "SoilGrids reports Total Nitrogen (g/kg), which is NOT equivalent to plant-available Nitrogen (kg/ha) used in fertilizer dosing.",
        "Available Phosphorus (P) and Potassium (K) are not provided by SoilGrids; pass your Soil Health Card lab values into `analyze_soil` or `calculate_fertilizer`.",
    ]
    if res.used_rural_offset:
        limitations.append(
            "Sampled ~5 km rural offset pixel because the requested urban town center is masked in SoilGrids."
        )

    return ToolEnvelope(
        tool="get_soil_profile",
        status="ok" if has_data else "partial",
        data=res,
        provenance=Provenance(
            source="ISRIC SoilGrids v2.0 REST API (250m spatial resolution)",
            source_urls=[SOILGRIDS_URL],
            data_mode="live_api",
            geographic_coverage=f"250m pixel at ({res.sampled_latitude:.4f}, {res.sampled_longitude:.4f})",
            freshness="SoilGrids v2.0 static baseline model (retrieved live)",
            attribution="ISRIC — World Soil Information (CC BY 4.0).",
        ),
        confidence=Confidence(
            level="medium" if has_data and not res.used_rural_offset else "low",
            score=0.68 if has_data and not res.used_rural_offset else (0.52 if has_data else 0.15),
            rationale=(
                "250m satellite/survey modeled soil baseline; use for initial planning and verify with a District Soil Testing Lab Soil Health Card."
            ),
        ),
        limitations=limitations,
    )
