"""REST routes for the agronomy tools (water balance, yield loss, crop calendar, pest risk,
orchard fertilizer, satellite NDVI, cropping-system advice). See docs/AGRONOMY_METHODS.md.

None of these routes reads or writes farmer records; they take a place, a crop and plain numbers.
"""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from agridatakit.connectors.satellite import get_crop_health_ndvi
from agridatakit.intelligence.crop_calendar import get_crop_calendar
from agridatakit.intelligence.orchard import get_orchard_fertilizer
from agridatakit.intelligence.pest_risk import get_pest_disease_risk
from agridatakit.intelligence.rotation import get_cropping_system_advice
from agridatakit.intelligence.water_balance import get_soil_water_balance
from agridatakit.intelligence.yield_estimate import estimate_water_stress_yield_loss
from agridatakit.schemas import ToolEnvelope

router = APIRouter(tags=["agronomy"])


class IrrigationEvent(BaseModel):
    date: str = Field(..., description="Day of the irrigation, YYYY-MM-DD.")
    mm: float = Field(..., ge=0, le=500, description="Depth applied, mm.")


class WaterBalanceRequest(BaseModel):
    crop: str
    location: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    growth_stage: str = "mid"
    soil_texture: str | None = None
    theta_fc: float | None = None
    theta_wp: float | None = None
    root_depth_m: float | None = None
    depletion_fraction_p: float | None = None
    kc: float | None = None
    irrigation_events: list[IrrigationEvent] = Field(default_factory=list)
    irrigation_events_are_net: bool = False
    irrigation_method: str = "drip"
    area_acres: float = 1.0
    history_days: int = 30
    initial_depletion_mm: float | None = None


class YieldLossRequest(BaseModel):
    crop: str
    eta_mm: float | None = None
    etc_mm: float | None = None
    location: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    growth_stage: str = "mid"
    soil_texture: str | None = None
    root_depth_m: float | None = None
    depletion_fraction_p: float | None = None
    irrigation_events: list[IrrigationEvent] = Field(default_factory=list)
    irrigation_events_are_net: bool = False
    irrigation_method: str = "drip"
    history_days: int = 60
    initial_depletion_mm: float | None = None


class NdviRequest(BaseModel):
    location: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    polygon: list[list[float]] | None = Field(
        default=None, description="Plot corners as [longitude, latitude] pairs (up to 25 ha)."
    )
    days: int = 60
    max_scenes: int = 10
    buffer_m: float = 10.0


async def _run(call: Awaitable[ToolEnvelope[Any]]) -> dict[str, Any]:
    """Await a tool; bad input -> 400, upstream data service failure -> 502."""
    try:
        return (await call).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail=f"Upstream data service failed: {type(exc).__name__}"
        ) from exc


@router.post("/api/agronomy/water-balance")
async def api_water_balance(req: WaterBalanceRequest) -> dict[str, Any]:
    """FAO-56 daily soil-water balance and 7-day irrigation schedule."""
    args = req.model_dump()
    return await _run(get_soil_water_balance(**args))


@router.post("/api/agronomy/yield-loss")
async def api_yield_loss(req: YieldLossRequest) -> dict[str, Any]:
    """Expected yield loss from water stress (FAO-33 Ky). Not a yield forecast."""
    args = req.model_dump()
    return await _run(estimate_water_stress_yield_loss(**args))


@router.get("/api/agronomy/crop-calendar")
async def api_crop_calendar(
    crop: str,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    district: str | None = None,
    sowing_date: str | None = None,
    water_source: str | None = None,
    soil: str = "light",
) -> dict[str, Any]:
    """Sourced sowing window, harvest dates from a sowing date, and the sowing-rain check."""
    return await _run(
        get_crop_calendar(
            crop=crop,
            location=location,
            latitude=latitude,
            longitude=longitude,
            district=district,
            sowing_date=sowing_date,
            water_source=water_source,
            soil=soil,
        )
    )


@router.get("/api/agronomy/pest-risk")
async def api_pest_risk(
    crop: str | None = None,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict[str, Any]:
    """Weather favourability (low / medium / high) for a few diseases, with rule and source."""
    return await _run(
        get_pest_disease_risk(crop=crop, location=location, latitude=latitude, longitude=longitude)
    )


@router.get("/api/agronomy/orchard-fertilizer")
async def api_orchard_fertilizer(
    crop: str,
    tree_age_years: int | None = None,
    number_of_trees: int = 1,
    banana_variety_group: str = "cavendish_robusta_nendran",
) -> dict[str, Any]:
    """Per-tree N-P-K by tree age (mango, coconut) or the per-plant banana schedule."""
    try:
        return get_orchard_fertilizer(
            crop=crop,
            tree_age_years=tree_age_years,
            number_of_trees=number_of_trees,
            banana_variety_group=banana_variety_group,
        ).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/agronomy/ndvi")
async def api_ndvi_point(
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    days: int = 60,
    max_scenes: int = 10,
    buffer_m: float = 10.0,
) -> dict[str, Any]:
    """Sentinel-2 NDVI time series around a point."""
    return await _run(
        get_crop_health_ndvi(
            location=location,
            latitude=latitude,
            longitude=longitude,
            days=days,
            max_scenes=max_scenes,
            buffer_m=buffer_m,
        )
    )


@router.post("/api/agronomy/ndvi")
async def api_ndvi_polygon(req: NdviRequest) -> dict[str, Any]:
    """Sentinel-2 NDVI time series for a point or a small polygon."""
    return await _run(get_crop_health_ndvi(**req.model_dump()))


@router.get("/api/agronomy/cropping-advice")
async def api_cropping_advice(crop: str, topic: str | None = None) -> dict[str, Any]:
    """Sourced intercropping, rotation and micronutrient advice for a crop."""
    try:
        return get_cropping_system_advice(crop=crop, topic=topic).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
