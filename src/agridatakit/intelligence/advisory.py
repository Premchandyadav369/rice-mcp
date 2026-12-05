"""Integrated Farm Digital Twin & Autonomous Agricultural Advisory synthesizer."""

from __future__ import annotations

import httpx

from agridatakit.connectors.open_meteo import fetch_weather
from agridatakit.connectors.soilgrids import fetch_soil_profile
from agridatakit.datasets.crops import find_crop
from agridatakit.intelligence.economics import compare_markets_net_profit
from agridatakit.intelligence.fertilizer import calculate_fertilizer
from agridatakit.intelligence.irrigation import get_irrigation_advice
from agridatakit.schemas import (
    AgriAdvisoryReport,
    Confidence,
    Provenance,
    ToolEnvelope,
)


async def get_agri_advisory(
    crop: str,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    growth_stage: str = "mid",
    area_acres: float = 2.0,
    irrigation_method: str = "drip",
    soil_n_kg_ha: float | None = None,
    soil_p_kg_ha: float | None = None,
    soil_k_kg_ha: float | None = None,
    farm_id: str = "AP-FARM-001",
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[AgriAdvisoryReport]:
    """Synthesize live weather, FAO-56 irrigation, soil baseline, fertilizer plan, and market/spoilage intelligence."""
    profile = find_crop(crop)
    if profile is None:
        raise ValueError(f"Unknown crop '{crop}'. Call `search_crops` to list supported crops.")

    owns = client is None
    http = client or httpx.AsyncClient(timeout=15.0)
    limitations: list[str] = []
    warnings: list[str] = []

    try:
        weather_env = await fetch_weather(
            location=location,
            latitude=latitude,
            longitude=longitude,
            forecast_days=5,
            client=http,
        )
        geo = weather_env.data.location
        warnings.extend(weather_env.warnings)

        irr_env = await get_irrigation_advice(
            crop=profile.crop_id,
            location=geo.name,
            latitude=geo.latitude,
            longitude=geo.longitude,
            growth_stage=growth_stage,
            area_acres=area_acres,
            irrigation_method=irrigation_method,
            client=http,
        )

        # Soil summary (live SoilGrids baseline)
        soil_summary = "Soil baseline unavailable; obtain a District Soil Health Card."
        try:
            soil_env = await fetch_soil_profile(
                location=geo.name,
                latitude=geo.latitude,
                longitude=geo.longitude,
                client=http,
            )
            top = soil_env.data.depth_0_5cm
            if top.ph is not None or top.usda_texture is not None:
                soil_summary = (
                    f"SoilGrids baseline: {top.usda_texture or 'Unknown texture'}, "
                    f"pH {top.ph}, OC {top.organic_carbon_pct}%."
                )
            limitations.extend(soil_env.limitations[:1])
        except Exception:
            limitations.append("Live SoilGrids lookup timed out; soil summary omitted.")

        fert_env = calculate_fertilizer(
            crop=profile.crop_id,
            area_acres=area_acres,
            soil_n_kg_ha=soil_n_kg_ha,
            soil_p_kg_ha=soil_p_kg_ha,
            soil_k_kg_ha=soil_k_kg_ha,
        )

        market_summary = "Market comparison not available for this crop."
        try:
            est_qtl = round(
                ((profile.typical_yield_qtl_per_acre[0] + profile.typical_yield_qtl_per_acre[1]) / 2.0)
                * area_acres,
                1,
            )
            mkt_env = await compare_markets_net_profit(
                commodity=profile.crop_id,
                origin_location=geo.name,
                latitude=geo.latitude,
                longitude=geo.longitude,
                quantity_qtl=max(5.0, est_qtl),
                ambient_temp_c=weather_env.data.current.temperature_c,
                client=http,
            )
            best = mkt_env.data.options[0]
            market_summary = (
                f"Top net mandi: {best.market} ({best.state}) at ₹{int(best.modal_price_inr_per_qtl)}/qtl "
                f"(net ₹{int(best.net_inr_per_qtl)}/qtl after {best.distance_km_road} km transport & {best.spoilage_loss_pct}% spoilage; "
                f"spoilage risk: {mkt_env.data.spoilage_risk_level})."
            )
            if mkt_env.provenance.data_mode != "live_api":
                limitations.append("Market ranking uses reference seasonal mandi benchmarks (configure DATA_GOV_IN_API_KEY for live prices).")
        except Exception:
            limitations.append("No geolocated mandi records found for market comparison.")
    finally:
        if owns:
            await http.aclose()

    priority_actions: list[str] = []
    if weather_env.data.agro_alerts:
        priority_actions.append(f"WEATHER ALERT: {weather_env.data.agro_alerts[0]}")
    priority_actions.append(
        f"IRRIGATION ({irr_env.data.action}): {irr_env.data.rationale} "
        f"({int(irr_env.data.water_volume_liters_total):,} L across {area_acres} acres via {irrigation_method})."
    )
    priority_actions.append(
        f"NUTRITION: {fert_env.data.split_schedule[0]} (Season NPK bag cost ~₹{int(fert_env.data.total_estimated_cost_inr):,})."
    )
    priority_actions.append(f"MARKET & POST-HARVEST: {market_summary}")

    te_name = profile.local_names.get("te", profile.name)
    hi_name = profile.local_names.get("hi", profile.name)
    localized = {
        "en": f"{geo.name} | {profile.name} ({growth_stage} stage): {weather_env.data.current.temperature_c}°C, {irr_env.data.action}. {market_summary}",
        "te": f"{geo.name} | {te_name} ({growth_stage} దశ): ఉష్ణోగ్రత {weather_env.data.current.temperature_c}°C, నీటిపారుదల సూచన: {irr_env.data.action} ({irr_env.data.net_irrigation_needed_mm} mm). ఉత్తమ మార్కెట్ సమాచారం పై నివేదికలో ఉంది.",
        "hi": f"{geo.name} | {hi_name} ({growth_stage} चरण): तापमान {weather_env.data.current.temperature_c}°C, सिंचाई सलाह: {irr_env.data.action} ({irr_env.data.net_irrigation_needed_mm} mm)।",
    }

    report = AgriAdvisoryReport(
        farm_id=farm_id,
        location=geo,
        crop_name=profile.name,
        growth_stage=growth_stage,
        area_acres=area_acres,
        weather_snapshot=weather_env.data.current,
        weather_risks=weather_env.data.agro_alerts,
        irrigation_action=irr_env.data.action,
        irrigation_net_mm=irr_env.data.net_irrigation_needed_mm,
        soil_summary=soil_summary,
        fertilizer_cost_estimate_inr=fert_env.data.total_estimated_cost_inr,
        market_summary=market_summary,
        priority_actions=priority_actions,
        localized_summary=localized,
    )

    return ToolEnvelope(
        tool="get_agri_advisory",
        status="ok",
        data=report,
        provenance=Provenance(
            source="RICE Integrated Farm Digital Twin Advisory (Open-Meteo + SoilGrids + FAO-56 + ICAR RDF + Post-Harvest Engine)",
            source_urls=[
                "https://api.open-meteo.com/v1/forecast",
                "https://rest.isric.org/soilgrids/v2.0/properties/query",
                "https://angrau.ac.in/",
            ],
            data_mode="hybrid",
            geographic_coverage=f"{geo.name}, {geo.district or ''} {geo.state or geo.country}".strip(),
            freshness=f"Live weather & ET0 at {weather_env.data.current.time}; curated crop & market baselines",
            attribution="RICE Open Agriculture Stack (MIT). Always verify with local agronomist / Rythu Seva Kendra for pest/chemical sprays.",
        ),
        confidence=Confidence(
            level="high" if soil_n_kg_ha is not None else "medium",
            score=0.82 if soil_n_kg_ha is not None else 0.74,
            rationale="Synthesizes live hyperlocal weather & FAO-56 ET0 with curated ICAR agronomy and post-harvest economics.",
        ),
        limitations=limitations,
        warnings=warnings,
    )
