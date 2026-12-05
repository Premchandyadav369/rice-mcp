"""Closed-loop Farm Digital Twin service connecting persistent SQLite state to live agronomy engines."""

from __future__ import annotations

from typing import Any, Literal

import httpx

from agridatakit.connectors.openweather import fetch_spray_and_air_quality
from agridatakit.geo import resolve_location
from agridatakit.intelligence.advisory import get_agri_advisory
from agridatakit.intelligence.irrigation import LITERS_PER_MM_PER_ACRE, METHOD_EFFICIENCY
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope
from agridatakit.storage import FarmEventRecord, FarmTwinRecord, FarmTwinStore, get_farm_store


async def register_farm_twin(
    farmer_name: str,
    village: str,
    area_acres: float,
    crop: str,
    state: str = "Andhra Pradesh",
    latitude: float | None = None,
    longitude: float | None = None,
    variety: str | None = None,
    sowing_date: str | None = None,
    growth_stage: str | None = None,
    irrigation_method: str = "drip",
    soil_ph: float | None = None,
    soil_oc_pct: float | None = None,
    soil_n_kg_ha: float | None = None,
    soil_p_kg_ha: float | None = None,
    soil_k_kg_ha: float | None = None,
    soil_texture: str | None = None,
    preferred_language: str = "te",
    phone: str | None = None,
    farm_id: str | None = None,
    store: FarmTwinStore | None = None,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[FarmTwinRecord]:
    """Register or update a persistent smallholder Farm Digital Twin."""
    geo = await resolve_location(
        location=f"{village}, {state}" if state and "," not in village else village,
        latitude=latitude,
        longitude=longitude,
        client=client,
    )
    db = store or get_farm_store()
    rec = db.upsert_farm(
        farmer_name=farmer_name,
        village=geo.name,
        district=geo.district,
        state=geo.state or state,
        latitude=geo.latitude,
        longitude=geo.longitude,
        area_acres=area_acres,
        crop=crop,
        variety=variety,
        sowing_date=sowing_date,
        growth_stage=growth_stage,
        irrigation_method=irrigation_method,
        soil_ph=soil_ph,
        soil_oc_pct=soil_oc_pct,
        soil_n_kg_ha=soil_n_kg_ha,
        soil_p_kg_ha=soil_p_kg_ha,
        soil_k_kg_ha=soil_k_kg_ha,
        soil_texture=soil_texture,
        preferred_language=preferred_language,
        phone=phone,
        farm_id=farm_id,
    )
    return ToolEnvelope(
        tool="register_farm",
        status="ok",
        data=rec,
        provenance=Provenance(
            source="RICE Persistent Farm Digital Twin Registry (SQLite WAL)",
            data_mode="computed_from_user_input",
            geographic_coverage=f"{rec.village}, {rec.district or ''} {rec.state}".strip(),
            freshness=f"Saved at {rec.updated_at}",
            attribution="Farmer-controlled consent-based record; phone numbers stored only as one-way SHA-256 hash.",
        ),
        confidence=Confidence(
            level="high",
            score=0.95,
            rationale="Plot coordinates resolved and persisted with ACID durability.",
        ),
        limitations=[
            "Add Soil Health Card N/P/K/pH values to unlock soil-test-adjusted fertilizer prescriptions."
            if rec.soil_n_kg_ha is None
            else "Soil Health Card readings recorded on this digital twin."
        ],
    )


def log_farm_activity(
    farm_id: str,
    event_type: Literal["irrigation", "fertilizer", "spray", "harvest", "scouting", "advisory"],
    quantity: float | None = None,
    unit: str | None = None,
    notes: str = "",
    metadata: dict[str, Any] | None = None,
    store: FarmTwinStore | None = None,
) -> ToolEnvelope[FarmEventRecord]:
    """Record a real-world field event on a Farm Digital Twin (closes the irrigation/input loop)."""
    db = store or get_farm_store()
    ev = db.log_event(
        farm_id=farm_id,
        event_type=event_type,
        quantity=quantity,
        unit=unit,
        notes=notes,
        metadata=metadata,
    )
    return ToolEnvelope(
        tool="log_farm_event",
        status="ok",
        data=ev,
        provenance=Provenance(
            source="RICE Farm Digital Twin Field Event Log",
            data_mode="computed_from_user_input",
            geographic_coverage=f"Farm {farm_id}",
            freshness=f"Logged at {ev.event_time}",
        ),
        confidence=Confidence(level="high", score=0.98, rationale="Direct farmer-reported field action persisted."),
        limitations=[],
    )


async def get_farm_twin_status(
    farm_id: str,
    store: FarmTwinStore | None = None,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[dict[str, Any]]:
    """Run a full CLOSED-LOOP Farm Digital Twin brief: live weather + FAO-56 irrigation
    STRICTLY adjusted for any irrigation logged in the past 48h + Spray Window + Recent History."""
    db = store or get_farm_store()
    farm = db.get_farm(farm_id)
    if farm is None:
        raise ValueError(f"Farm '{farm_id}' not found. Register a farm first via `register_farm`.")

    adv_env = await get_agri_advisory(
        crop=farm.crop_id,
        location=farm.village,
        latitude=farm.latitude,
        longitude=farm.longitude,
        growth_stage=farm.growth_stage,
        area_acres=farm.area_acres,
        irrigation_method=farm.irrigation_method,
        soil_n_kg_ha=farm.soil_n_kg_ha,
        soil_p_kg_ha=farm.soil_p_kg_ha,
        soil_k_kg_ha=farm.soil_k_kg_ha,
        farm_id=farm.farm_id,
        client=client,
    )

    # Closed-loop water accounting: subtract farmer-logged irrigation in last 48h!
    logged_48h_mm = db.recent_irrigation_mm(farm.farm_id, hours=48)
    raw_net_mm = adv_env.data.irrigation_net_mm
    adjusted_net_mm = max(0.0, round(raw_net_mm - logged_48h_mm, 2))
    eff = METHOD_EFFICIENCY[farm.irrigation_method]
    adjusted_gross_mm = round(adjusted_net_mm / eff, 2) if adjusted_net_mm > 0 else 0.0
    adjusted_liters = round(adjusted_gross_mm * LITERS_PER_MM_PER_ACRE * farm.area_acres, 0)

    if logged_48h_mm > 0 and adjusted_net_mm <= 3.0:
        adjusted_action = "Hold Irrigation (Recent Farmer Irrigation Covers Demand)"
    elif logged_48h_mm > 0:
        adjusted_action = f"Reduced Top-Up Needed ({adjusted_net_mm} mm net after subtracting {logged_48h_mm} mm logged in last 48h)"
    else:
        adjusted_action = adv_env.data.irrigation_action

    spray_summary: dict[str, Any] | None = None
    try:
        sp = await fetch_spray_and_air_quality(
            location=farm.village, latitude=farm.latitude, longitude=farm.longitude, client=client
        )
        spray_summary = {
            "suitability": sp.data.spray_suitability,
            "wind_speed_kmh": sp.data.wind_speed_kmh,
            "aqi_label": sp.data.aqi_label,
            "reasons": sp.data.spray_reasons,
        }
    except Exception:
        spray_summary = None

    recent_events = [e.model_dump(mode="json") for e in db.list_events(farm.farm_id, limit=10)]

    payload = {
        "farm": farm.model_dump(mode="json"),
        "advisory": adv_env.data.model_dump(mode="json"),
        "closed_loop_irrigation": {
            "raw_3d_net_deficit_mm": raw_net_mm,
            "farmer_logged_last_48h_mm": logged_48h_mm,
            "adjusted_net_needed_mm": adjusted_net_mm,
            "adjusted_gross_needed_mm": adjusted_gross_mm,
            "adjusted_water_liters": adjusted_liters,
            "adjusted_action": adjusted_action,
        },
        "spray_window": spray_summary,
        "recent_events": recent_events,
    }

    return ToolEnvelope(
        tool="get_farm_twin_status",
        status="ok",
        data=payload,
        provenance=adv_env.provenance,
        confidence=Confidence(
            level="high" if logged_48h_mm > 0 or farm.soil_n_kg_ha is not None else adv_env.confidence.level,
            score=min(0.95, round(adv_env.confidence.score + (0.06 if logged_48h_mm > 0 else 0.0), 2)),
            rationale=(
                f"Closed-loop Farm Digital Twin combining persistent farm history ({len(recent_events)} logged events) with live weather & FAO-56 ET0."
            ),
        ),
        limitations=adv_env.limitations,
        warnings=adv_env.warnings,
    )
