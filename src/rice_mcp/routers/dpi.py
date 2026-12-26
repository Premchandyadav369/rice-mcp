"""FastAPI REST router for India DPI open adapters (AgriStack UFSI & ONDC:AGR10 Beckn)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from agridatakit.dpi import (
    BecknAction,
    ConsentPurpose,
    build_ondc_beckn_agr10_payload,
    verify_agristack_ufsi_consent,
)

router = APIRouter(prefix="/api/dpi", tags=["india-dpi"])

_BENCHMARKS_DIR = Path(__file__).resolve().parents[3] / "benchmarks"


class AgristackUfsiRequest(BaseModel):
    farmer_id: str = "AP-FMR-884210"
    lgd_state_code: str = "28"
    lgd_district_code: str = "503"
    survey_number: str = "142/2A"
    crop: str = "Mango"
    season: str = "Kharif 2026"
    area_acres: float = Field(default=2.4, gt=0)
    purpose: ConsentPurpose = "AGRI_ADVISORY"
    consent_granted: bool = True
    validity_hours: int = Field(default=24, ge=1, le=8760)


class OndcBecknRequest(BaseModel):
    action: BecknAction = "on_search"
    commodity: str = "Banganapalli Mango"
    origin_location: str = "Nuzvid"
    fpo_name: str = "Chittoor-Nuzvid FPO Collective"
    quantity_qtl: float = Field(default=30.0, gt=0)
    unit_price_inr_per_qtl: float = Field(default=4800.0, gt=0)
    cold_stored: bool = True
    eudr_compliant: bool = True
    grade: str = "Grade-A Export"


@router.post("/agristack/ufsi-consent")
def api_agristack_ufsi_consent(body: AgristackUfsiRequest) -> dict[str, Any]:
    try:
        return verify_agristack_ufsi_consent(**body.model_dump()).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/ondc/beckn-payload")
def api_ondc_beckn_payload(body: OndcBecknRequest) -> dict[str, Any]:
    try:
        return build_ondc_beckn_agr10_payload(**body.model_dump()).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/crop-sheet-schema")
def api_crop_sheet_schema() -> dict[str, Any]:
    schema_path = _BENCHMARKS_DIR / "crop_sheet_schema.json"
    if not schema_path.exists():
        raise HTTPException(status_code=404, detail="crop_sheet_schema.json not found")
    return json.loads(schema_path.read_text(encoding="utf-8"))
