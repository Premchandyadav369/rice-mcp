"""Farm Digital Twin REST routes (`/api/farms...`)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from agridatakit.intelligence.farm_twin import (
    get_farm_twin_status,
    log_farm_activity,
    register_farm_twin,
)
from agridatakit.storage import get_farm_store

router = APIRouter(tags=["farms"])


class FarmRegisterRequest(BaseModel):
    farm_id: str | None = None
    farmer_name: str
    village: str
    state: str = "Andhra Pradesh"
    latitude: float | None = None
    longitude: float | None = None
    area_acres: float = Field(..., gt=0)
    crop: str
    variety: str | None = None
    sowing_date: str | None = None
    growth_stage: str | None = None
    irrigation_method: str = "drip"
    soil_ph: float | None = None
    soil_oc_pct: float | None = None
    soil_n_kg_ha: float | None = None
    soil_p_kg_ha: float | None = None
    soil_k_kg_ha: float | None = None
    soil_texture: str | None = None
    preferred_language: str = "te"
    phone: str | None = None


class FarmEventRequest(BaseModel):
    event_type: str = "irrigation"
    quantity: float | None = None
    unit: str | None = "mm"
    notes: str = ""


@router.post("/api/farms")
async def api_register_farm(req: FarmRegisterRequest) -> dict[str, Any]:
    try:
        return (await register_farm_twin(**req.model_dump())).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/farms")
async def api_list_farms(
    state: str | None = None, limit: int = Query(default=50, ge=1, le=500)
) -> dict[str, Any]:
    farms = get_farm_store().list_farms(state=state, limit=limit)
    return {"count": len(farms), "farms": [f.model_dump(mode="json") for f in farms]}


@router.get("/api/farms/{farm_id}/status")
async def api_farm_status(farm_id: str) -> dict[str, Any]:
    try:
        return (await get_farm_twin_status(farm_id=farm_id)).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/farms/{farm_id}/events")
async def api_log_farm_event(farm_id: str, req: FarmEventRequest) -> dict[str, Any]:
    try:
        return log_farm_activity(
            farm_id=farm_id,
            event_type=req.event_type,  # type: ignore[arg-type]
            quantity=req.quantity,
            unit=req.unit,
            notes=req.notes,
        ).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/farms/{farm_id}/export")
async def api_export_farm(farm_id: str) -> dict[str, Any]:
    try:
        return get_farm_store().export_farm_bundle(farm_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/api/farms/{farm_id}")
async def api_delete_farm(farm_id: str) -> dict[str, Any]:
    deleted = get_farm_store().delete_farm(farm_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Farm '{farm_id}' not found.")
    return {"deleted": True, "farm_id": farm_id}
