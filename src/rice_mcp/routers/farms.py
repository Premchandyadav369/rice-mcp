"""Farm Digital Twin REST routes (`/api/farms...`).

Access (docs/SECURITY.md):
- Creating a farm returns a per-farm `access_token` once; only its SHA-256 is stored.
- Every `/api/farms/{farm_id}/...` route, and updating an existing farm, needs
  `Authorization: Bearer <that farm's token>` or the admin token.
- Listing farms and re-issuing a token are admin-only.
"""

from __future__ import annotations

from typing import Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from agridatakit.config import get_settings
from agridatakit.intelligence.farm_twin import (
    get_farm_twin_status,
    log_farm_activity,
    register_farm_twin,
)
from agridatakit.storage import get_farm_store
from rice_mcp.security import has_farm_access, is_admin, require_admin, require_farm_access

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
    event_type: Literal["irrigation", "fertilizer", "spray", "harvest", "scouting", "advisory"] = "irrigation"
    quantity: float | None = Field(default=None, ge=0)
    unit: str | None = "mm"
    notes: str = Field(default="", max_length=500)


TOKEN_NOTE = (
    "Keep this token. It is shown once and is needed to read or change this farm "
    "(send it as 'Authorization: Bearer <token>'). If it is lost, an operator can issue a new one."
)


@router.post("/api/farms")
async def api_register_farm(req: FarmRegisterRequest, request: Request) -> dict[str, Any]:
    """Create a farm (returns its access token once) or update one (needs its token)."""
    settings = get_settings()
    admin = is_admin(request)
    store = get_farm_store()
    is_update = bool(req.farm_id) and store.get_farm(req.farm_id) is not None

    if req.farm_id and not admin and not has_farm_access(req.farm_id, request):
        # Covers both "exists but wrong token" and "unknown ID" (callers cannot choose IDs).
        raise HTTPException(
            status_code=401,
            detail="This farm's access token (or the admin token) is required to update it.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not is_update and not admin and not settings.open_farm_registration:
        raise HTTPException(
            status_code=401,
            detail="Farm registration is closed on this server; the admin token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if req.phone and not admin:
        raise HTTPException(
            status_code=403,
            detail=(
                "A phone number can only be linked by an operator (admin token) or by registering "
                "from that phone over WhatsApp: this API cannot check who owns a number."
            ),
        )
    try:
        envelope = await register_farm_twin(**req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    out = envelope.model_dump(mode="json")
    if not is_update:
        out["access_token"] = store.issue_access_token(envelope.data.farm_id)
        out["access_token_note"] = TOKEN_NOTE
    return out


@router.get("/api/farms", dependencies=[Depends(require_admin)])
async def api_list_farms(
    state: str | None = None, limit: int = Query(default=50, ge=1, le=500)
) -> dict[str, Any]:
    """Admin only. Refused when no admin token is configured."""
    farms = get_farm_store().list_farms(state=state, limit=limit)
    return {"count": len(farms), "farms": [f.model_dump(mode="json") for f in farms]}


@router.post("/api/farms/{farm_id}/token", dependencies=[Depends(require_admin)])
async def api_issue_farm_token(farm_id: str) -> dict[str, Any]:
    """Admin only: issue a new access token for a farm (lost token, or a farm made before tokens)."""
    try:
        token = get_farm_store().issue_access_token(farm_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    base = (get_settings().public_base_url or "").rstrip("/")
    return {
        "farm_id": farm_id,
        "access_token": token,
        "access_token_note": TOKEN_NOTE,
        # Opening this link on the farmer's phone stores the token there (see farmer_pwa.py).
        "relink_url": f"{base}/farmer#farm={quote(farm_id)}&token={quote(token)}",
    }


@router.get("/api/farms/{farm_id}/status", dependencies=[Depends(require_farm_access)])
async def api_farm_status(farm_id: str, request: Request) -> dict[str, Any]:
    try:
        # Shared process-wide HTTP client when the app runs under a server (see web.py lifespan).
        client = getattr(request.app.state, "http_client", None)
        return (await get_farm_twin_status(farm_id=farm_id, client=client)).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/farms/{farm_id}/events", dependencies=[Depends(require_farm_access)])
async def api_log_farm_event(farm_id: str, req: FarmEventRequest) -> dict[str, Any]:
    try:
        return log_farm_activity(
            farm_id=farm_id,
            event_type=req.event_type,
            quantity=req.quantity,
            unit=req.unit,
            notes=req.notes,
        ).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/farms/{farm_id}/export", dependencies=[Depends(require_farm_access)])
async def api_export_farm(farm_id: str) -> dict[str, Any]:
    try:
        return get_farm_store().export_farm_bundle(farm_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/api/farms/{farm_id}", dependencies=[Depends(require_farm_access)])
async def api_delete_farm(farm_id: str) -> dict[str, Any]:
    deleted = get_farm_store().delete_farm(farm_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Farm '{farm_id}' not found.")
    return {"deleted": True, "farm_id": farm_id}
