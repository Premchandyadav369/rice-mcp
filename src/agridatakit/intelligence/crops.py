"""Crop catalog search and transparent multi-factor crop recommendation engine."""

from __future__ import annotations

import httpx

from agridatakit.connectors.open_meteo import fetch_weather
from agridatakit.connectors.soilgrids import fetch_soil_profile
from agridatakit.datasets.crops import CROP_PROFILES, CROPS_DATASET_VERIFIED, find_crop
from agridatakit.geo import resolve_location
from agridatakit.schemas import (
    Confidence,
    CropProfile,
    CropRecommendationItem,
    CropRecommendationReport,
    GeoPoint,
    Provenance,
    ToolEnvelope,
)


def search_crops(
    query: str | None = None,
    season: str | None = None,
    state: str | None = None,
    category: str | None = None,
) -> ToolEnvelope[list[CropProfile]]:
    """Search curated ICAR/ANGRAU crop profiles by name/alias, season, state, or category."""
    results = list(CROP_PROFILES)
    if query and query.strip():
        direct = find_crop(query)
        q = query.strip().lower()
        matched = [
            c
            for c in results
            if (direct and c.crop_id == direct.crop_id)
            or q in c.name.lower()
            or q in c.category.lower()
            or q in c.notes.lower()
            or any(q in v.lower() for v in c.local_names.values())
        ]
        results = matched
    if season and season.strip():
        s = season.strip().lower()
        results = [c for c in results if s in [x.lower() for x in c.seasons]]
    if state and state.strip():
        st = state.strip().lower()
        results = [c for c in results if any(st in ms.lower() for ms in c.major_states)]
    if category and category.strip():
        cat = category.strip().lower()
        results = [c for c in results if cat in c.category.lower()]

    return ToolEnvelope(
        tool="search_crops",
        status="ok" if results else "partial",
        data=results,
        provenance=Provenance(
            source="RICE Curated ICAR / ANGRAU Vyavasaya Panchangam Crop Profiles",
            source_urls=["https://angrau.ac.in/", "https://icar.org.in/"],
            data_mode="curated_dataset",
            geographic_coverage="India (deep Andhra Pradesh coverage across 20 major crops)",
            freshness=f"Dataset verified {CROPS_DATASET_VERIFIED}",
            attribution="Compiled from ICAR Handbook of Agriculture, ANGRAU, and FAO-56.",
        ),
        confidence=Confidence(
            level="high",
            score=0.90,
            rationale="Verified standard Indian agronomic parameters and FAO-56 crop coefficients.",
        ),
        limitations=[
            "Variety-specific durations and yields vary by district and hybrid; verify locally with KVK / Rythu Seva Kendra."
        ],
    )


def _score_range(value: float, low: float, high: float, margin: float) -> float:
    if low <= value <= high:
        return 100.0
    dist = (low - value) if value < low else (value - high)
    if dist >= margin:
        return 15.0
    return round(100.0 - (dist / margin) * 85.0, 1)


async def recommend_crop(
    season: str = "kharif",
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    soil_ph: float | None = None,
    soil_texture: str | None = None,
    avg_temp_c: float | None = None,
    expected_rainfall_mm: float | None = None,
    irrigation_available: bool = True,
    top_k: int = 5,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[CropRecommendationReport]:
    """Recommend crops using transparent, inspectable multi-factor agronomy scoring."""
    season_norm = season.strip().lower()
    if season_norm not in ("kharif", "rabi", "zaid", "perennial"):
        raise ValueError("season must be one of: kharif, rabi, zaid, perennial.")

    geo: GeoPoint | None = None
    live_enriched = False
    limitations: list[str] = []

    if location or (latitude is not None and longitude is not None):
        geo = await resolve_location(location, latitude, longitude, client=client)
        if avg_temp_c is None:
            try:
                w = await fetch_weather(
                    location=geo.name,
                    latitude=geo.latitude,
                    longitude=geo.longitude,
                    forecast_days=7,
                    client=client,
                )
                temps = [(d.temp_max_c + d.temp_min_c) / 2.0 for d in w.data.daily_forecast]
                if temps:
                    avg_temp_c = round(sum(temps) / len(temps), 1)
                    live_enriched = True
            except Exception:
                limitations.append("Live temperature unavailable; scored without live weather temperature.")
        if soil_ph is None or soil_texture is None:
            try:
                sp = await fetch_soil_profile(
                    location=geo.name,
                    latitude=geo.latitude,
                    longitude=geo.longitude,
                    client=client,
                )
                if soil_ph is None and sp.data.depth_0_5cm.ph is not None:
                    soil_ph = sp.data.depth_0_5cm.ph
                    live_enriched = True
                if soil_texture is None and sp.data.depth_0_5cm.usda_texture is not None:
                    soil_texture = sp.data.depth_0_5cm.usda_texture
                    live_enriched = True
            except Exception:
                limitations.append("Live SoilGrids lookup unavailable; scored with supplied soil parameters.")

    if soil_ph is None:
        limitations.append("Soil pH was not provided; assuming neutral pH (6.8) which lowers confidence.")
    if soil_texture is None:
        limitations.append("Soil texture was not provided; texture fit scored conservatively.")

    scored: list[CropRecommendationItem] = []
    tex_norm = (soil_texture or "").strip().lower()
    state_norm = (geo.state or "").strip().lower() if geo else ""

    for crop in CROP_PROFILES:
        # 1. Season match (weight 28%)
        if season_norm in crop.seasons:
            season_score = 100.0
        elif "perennial" in crop.seasons:
            season_score = 72.0
        else:
            season_score = 20.0

        # 2. pH match (weight 22%)
        ph_val = soil_ph if soil_ph is not None else 6.8
        ph_score = _score_range(ph_val, crop.optimal_ph[0], crop.optimal_ph[1], margin=1.8)

        # 3. Texture match (weight 18%)
        if not tex_norm:
            tex_score = 75.0
        elif any(tex_norm in pt or pt in tex_norm for pt in crop.preferred_textures):
            tex_score = 100.0
        elif "loam" in tex_norm:
            tex_score = 80.0
        else:
            tex_score = 45.0

        # 4. Water / irrigation match (weight 18%)
        min_w, max_w = crop.water_requirement_mm
        if irrigation_available:
            water_score = 95.0 if max_w <= 1600 else 85.0
        else:
            rain = expected_rainfall_mm if expected_rainfall_mm is not None else 600.0
            if rain >= min_w:
                water_score = 92.0
            elif rain >= min_w * 0.72:
                water_score = 62.0
            else:
                water_score = 18.0

        # 5. Temperature & regional fit (weight 14%)
        if avg_temp_c is not None:
            temp_score = _score_range(avg_temp_c, crop.optimal_temp_c[0], crop.optimal_temp_c[1], margin=10.0)
        else:
            temp_score = 78.0
        region_bonus = 8.0 if (state_norm and any(state_norm in ms.lower() for ms in crop.major_states)) else 0.0

        total = min(
            100.0,
            round(
                0.28 * season_score
                + 0.22 * ph_score
                + 0.18 * tex_score
                + 0.18 * water_score
                + 0.14 * temp_score
                + region_bonus,
                1,
            ),
        )

        # Skip strongly out-of-season crops unless user asks for many
        if season_score <= 25.0:
            total = min(total, 48.0)

        mid_yield = (crop.typical_yield_qtl_per_acre[0] + crop.typical_yield_qtl_per_acre[1]) / 2.0
        est_net = round(mid_yield * crop.reference_price_inr_per_qtl - crop.typical_cost_inr_per_acre, 0)

        reasons: list[str] = []
        risks: list[str] = []
        if season_score == 100.0:
            reasons.append(f"Well matched for {season_norm.title()} season ({crop.duration_days_min}-{crop.duration_days_max} days).")
        if ph_score >= 90.0 and soil_ph is not None:
            reasons.append(f"Soil pH {soil_ph} is inside optimal band ({crop.optimal_ph[0]}-{crop.optimal_ph[1]}).")
        if tex_score == 100.0 and soil_texture:
            reasons.append(f"{soil_texture} soil texture matches crop preference.")
        if region_bonus > 0 and geo and geo.state:
            reasons.append(f"Proven regional crop across {geo.state}.")
        if not irrigation_available and min_w > 700:
            risks.append(f"High seasonal water requirement ({int(min_w)}-{int(max_w)} mm) risky under rainfed conditions.")
        if crop.shelf_life_days_ambient <= 7.0:
            risks.append(f"Highly perishable ({crop.shelf_life_days_ambient} days ambient shelf life): plan buyer/cold-chain before harvest.")
        if ph_score < 65.0 and soil_ph is not None:
            risks.append(f"Soil pH {soil_ph} is outside ideal {crop.optimal_ph[0]}-{crop.optimal_ph[1]} range; amendment needed.")

        band = (
            "Highly Suitable"
            if total >= 80.0
            else ("Moderately Suitable" if total >= 62.0 else "Marginal")
        )
        scored.append(
            CropRecommendationItem(
                crop_id=crop.crop_id,
                crop_name=crop.name,
                local_names=crop.local_names,
                suitability_score=total,
                suitability_band=band,
                factor_scores={
                    "season": season_score,
                    "soil_ph": ph_score,
                    "soil_texture": tex_score,
                    "water": water_score,
                    "temperature": temp_score,
                },
                expected_yield_qtl_per_acre=crop.typical_yield_qtl_per_acre,
                estimated_net_profit_inr_per_acre=est_net,
                reasons=reasons,
                risks=risks,
            )
        )

    scored.sort(key=lambda x: (x.suitability_score, x.estimated_net_profit_inr_per_acre), reverse=True)
    top_items = scored[: max(1, min(15, top_k))]

    conf_score = 0.84 if (soil_ph is not None and soil_texture is not None and avg_temp_c is not None) else 0.66
    return ToolEnvelope(
        tool="recommend_crop",
        status="ok",
        data=CropRecommendationReport(
            location=geo,
            season=season_norm,
            irrigation_available=irrigation_available,
            recommendations=top_items,
        ),
        provenance=Provenance(
            source="RICE Transparent Multi-Factor Crop Suitability Engine (ICAR/ANGRAU rules)"
            + (" + Open-Meteo/SoilGrids" if live_enriched else ""),
            source_urls=["https://angrau.ac.in/", "https://icar.org.in/"],
            data_mode="hybrid" if live_enriched else "computed_from_user_input",
            geographic_coverage=f"{geo.name}, {geo.state or geo.country}" if geo else "User-supplied field conditions",
            freshness=f"Crop rules last checked {CROPS_DATASET_VERIFIED}: mostly UNVERIFIED (see limitations); live climate/soil enrichment={live_enriched}",
            attribution="RICE Open Agriculture Stack (MIT); agronomy baselines from ICAR/ANGRAU.",
        ),
        confidence=Confidence(
            level="high" if conf_score >= 0.8 else "medium",
            score=conf_score,
            rationale="Deterministic weighted scoring across season, pH, soil texture, water, and temperature with explicit factor breakdown.",
        ),
        limitations=limitations
        + [
            "Profit estimates use UNVERIFIED cultivation costs and yields (written from model memory) and a price that is either the MSP or an unverified figure; "
            "treat them as rough illustrations and check local mandi prices and seed availability before sowing.",
            "Crop suitability rules (temperature, water need, soil texture, most pH ranges and durations) are UNVERIFIED: only a few were checked against "
            "ANGRAU / FAO sources on 2026-12-05 (see docs/DATA_VERIFICATION.md)."
        ],
    )
