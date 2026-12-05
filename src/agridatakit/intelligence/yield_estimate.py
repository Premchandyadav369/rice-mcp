"""Expected yield loss from water stress (FAO Irrigation and Drainage Paper 33 yield response).

    1 - Ya/Ym = Ky (1 - ETa/ETc)          (FAO-56 Eq. 90, from FAO I&D Paper 33)

Ya/Ym is actual over maximum yield, ETa/ETc actual over unstressed crop evapotranspiration and
Ky the seasonal yield response factor. Ky values are FAO-56 Table 24 ("Seasonal yield response
functions from FAO Irrigation and Drainage Paper No. 33"), fetched from
https://www.fao.org/3/x0490e/x0490e0e.htm on 2026-12-05.

This is NOT a yield forecast. It only answers: "by what share does water shortage alone cut the
yield this crop could otherwise reach?"
"""

from __future__ import annotations

from typing import Any

import httpx

from agridatakit.datasets.crops import find_crop
from agridatakit.intelligence.water_balance import (
    FAO56_CH8_URL,
    SOURCES_FETCHED_ON,
    get_soil_water_balance,
)
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope

# FAO-56 Table 24, keyed by RICE crop_id: (Ky low, Ky high, table row).
FAO56_TABLE24_KY: dict[str, tuple[float, float, str]] = {
    "banana": (1.2, 1.35, "Banana"),
    "cotton": (0.85, 0.85, "Cotton"),
    "groundnut": (0.70, 0.70, "Groundnut"),
    "maize": (1.25, 1.25, "Maize"),
    "onion": (1.1, 1.1, "Onion"),
    "chilli": (1.1, 1.1, "Pepper"),
    "potato": (1.1, 1.1, "Potato"),
    "soybean": (0.85, 0.85, "Soybean"),
    "sugarcane": (1.2, 1.2, "Sugarcane"),
    "tomato": (1.05, 1.05, "Tomato"),
    "wheat": (1.05, 1.15, "Winter wheat 1.05 / Spring wheat 1.15"),
}
# Table 24 rows with no RICE crop profile (kept for completeness of the source table).
FAO56_TABLE24_OTHER: dict[str, tuple[float, float]] = {
    "alfalfa": (1.1, 1.1),
    "beans": (1.15, 1.15),
    "cabbage": (0.95, 0.95),
    "citrus": (1.1, 1.3),
    "grape": (0.85, 0.85),
    "peas": (1.15, 1.15),
    "safflower": (0.8, 0.8),
    "sorghum": (0.9, 0.9),
    "sugarbeet": (1.0, 1.0),
    "sunflower": (0.95, 0.95),
    "watermelon": (1.1, 1.1),
}


def relative_yield_loss(ky: float, eta_mm: float, etc_mm: float) -> float:
    """FAO-33 / FAO-56 Eq. 90: fraction of yield lost = Ky (1 - ETa/ETc), limited to 0..1."""
    if etc_mm <= 0:
        raise ValueError("etc_mm must be > 0.")
    if eta_mm < 0:
        raise ValueError("eta_mm must be >= 0.")
    ratio = min(1.0, eta_mm / etc_mm)
    return max(0.0, min(1.0, ky * (1.0 - ratio)))


def ky_for_crop(crop: str) -> tuple[str, str, tuple[float, float, str] | None]:
    """Return (crop_id, crop name, Ky row or None when FAO-56 Table 24 has no value)."""
    profile = find_crop(crop)
    if profile is None:
        key = crop.strip().lower()
        if key in FAO56_TABLE24_OTHER:
            lo, hi = FAO56_TABLE24_OTHER[key]
            return key, crop.strip().title(), (lo, hi, crop.strip().title())
        raise ValueError(f"Unknown crop '{crop}'.")
    return profile.crop_id, profile.name, FAO56_TABLE24_KY.get(profile.crop_id)


async def estimate_water_stress_yield_loss(
    crop: str,
    eta_mm: float | None = None,
    etc_mm: float | None = None,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    growth_stage: str = "mid",
    soil_texture: str | None = None,
    root_depth_m: float | None = None,
    depletion_fraction_p: float | None = None,
    irrigation_events: list[dict[str, Any]] | None = None,
    irrigation_events_are_net: bool = False,
    irrigation_method: str = "drip",
    history_days: int = 60,
    initial_depletion_mm: float | None = None,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[dict[str, Any]]:
    """Expected yield loss from water stress: Ky (1 - ETa/ETc), FAO-33 via FAO-56 Table 24.

    Either pass `eta_mm` and `etc_mm` yourself, or pass a location and the FAO-56 soil-water
    balance is run over the last `history_days` to get them. Not a yield forecast.
    """
    crop_id, crop_name, ky_row = ky_for_crop(crop)
    provenance_urls = [FAO56_CH8_URL]
    warnings: list[str] = []
    limitations = [
        "This is the share of attainable yield lost to water shortage only. It is not a yield "
        "forecast: pests, nutrients, heat, variety and management are not in it.",
        "FAO-56 Table 24 gives seasonal Ky values. Applying them to part of a season is an "
        "approximation: stress at flowering and yield formation costs more than the same stress "
        "early or late (FAO-33 gives per-stage Ky, not included here).",
    ]
    if ky_row is None:
        return ToolEnvelope(
            tool="estimate_water_stress_yield_loss",
            status="partial",
            data={
                "crop": crop_name,
                "crop_id": crop_id,
                "available": False,
                "message": f"Yield response factor (Ky) not available for {crop_name}: FAO-56 "
                "Table 24 (from FAO I&D Paper 33) does not list it. No estimate is given.",
                "crops_with_ky": sorted(FAO56_TABLE24_KY),
            },
            provenance=Provenance(
                source="FAO-56 Table 24 (seasonal Ky from FAO Irrigation and Drainage Paper 33)",
                source_urls=provenance_urls,
                data_mode="curated_dataset",
                geographic_coverage="Global (crop-level factors)",
                freshness=f"Table fetched {SOURCES_FETCHED_ON}",
            ),
            confidence=Confidence(level="low", score=0.0, rationale="No Ky value for this crop."),
            limitations=limitations,
        )

    balance: dict[str, Any] | None = None
    data_mode = "computed_from_user_input"
    if eta_mm is None or etc_mm is None:
        if eta_mm is not None or etc_mm is not None:
            raise ValueError("Give both eta_mm and etc_mm, or neither (then give a location).")
        env = await get_soil_water_balance(
            crop=crop,
            location=location,
            latitude=latitude,
            longitude=longitude,
            growth_stage=growth_stage,
            soil_texture=soil_texture,
            root_depth_m=root_depth_m,
            depletion_fraction_p=depletion_fraction_p,
            irrigation_events=irrigation_events,
            irrigation_events_are_net=irrigation_events_are_net,
            irrigation_method=irrigation_method,
            history_days=history_days,
            initial_depletion_mm=initial_depletion_mm,
            client=client,
        )
        hist = env.data["history_summary"]
        eta_mm, etc_mm = float(hist["eta_mm"]), float(hist["etc_mm"])
        balance = {
            "period": f"{hist['start_date']} to {hist['end_date']}",
            "days": hist["days"],
            "stress_days": hist["stress_days"],
            "rain_mm": hist["rain_mm"],
            "irrigation_net_mm": hist["irrigation_net_mm"],
            "initial_state_sensitivity": env.data["initial_state_sensitivity"],
            "parameters": env.data["parameters"],
        }
        warnings.extend(env.warnings)
        limitations.extend(env.limitations)
        limitations.append(
            "ETa/ETc comes from the modelled water balance with one Kc for the whole period; "
            "unlogged irrigations make the loss look larger than it is."
        )
        provenance_urls += env.provenance.source_urls
        data_mode = "computed_from_live"

    ky_lo, ky_hi, row = ky_row
    loss_lo = relative_yield_loss(ky_lo, eta_mm, etc_mm)
    loss_hi = relative_yield_loss(ky_hi, eta_mm, etc_mm)
    deficit = max(0.0, 1.0 - min(1.0, eta_mm / etc_mm))
    data: dict[str, Any] = {
        "crop": crop_name,
        "crop_id": crop_id,
        "available": True,
        "what_this_is": "Expected yield loss from water stress (share of attainable yield). Not a yield forecast.",
        "ky": ky_lo if ky_lo == ky_hi else [ky_lo, ky_hi],
        "ky_source_row": f"FAO-56 Table 24: {row}",
        "eta_mm": round(eta_mm, 1),
        "etc_mm": round(etc_mm, 1),
        "relative_et_deficit_pct": round(100.0 * deficit, 1),
        "expected_yield_loss_pct": round(100.0 * loss_lo, 1),
        "expected_yield_loss_pct_range": [round(100.0 * loss_lo, 1), round(100.0 * loss_hi, 1)],
        "equation": "1 - Ya/Ym = Ky (1 - ETa/ETc)",
        "water_balance": balance,
    }
    return ToolEnvelope(
        tool="estimate_water_stress_yield_loss",
        status="ok",
        data=data,
        provenance=Provenance(
            source="FAO yield response to water (I&D Paper 33) with seasonal Ky from FAO-56 Table 24",
            source_urls=list(dict.fromkeys(provenance_urls)),
            data_mode=data_mode,  # type: ignore[arg-type]
            geographic_coverage="Crop-level factors (global); water balance for the given point",
            freshness=f"Ky table fetched {SOURCES_FETCHED_ON}",
            attribution="FAO I&D Paper 33 (Doorenbos & Kassam, 1979) via FAO-56 Table 24.",
        ),
        confidence=Confidence(
            level="low" if balance is not None else "medium",
            score=0.45 if balance is not None else 0.65,
            rationale="Linear FAO-33 response with a seasonal Ky"
            + ("; ETa/ETc is modelled, not measured." if balance is not None else "; ETa and ETc given by the caller."),
        ),
        limitations=limitations,
        warnings=warnings,
    )
