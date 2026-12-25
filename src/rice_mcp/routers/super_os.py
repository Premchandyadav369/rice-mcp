"""FastAPI REST router exposing Super-OS intelligence endpoints for RICE web & partner integrations."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from agridatakit.intelligence.super_os import (
    audit_block_dmrv,
    export_ondc_catalog_item,
    simulate_iot_vpd_vra,
    trigger_parametric_insurance,
    verify_eudr_export_compliance,
    verify_seed_qr_and_bulk_basket,
)

router = APIRouter(prefix="/api/super-os", tags=["super-os"])


class IotVpdRequest(BaseModel):
    crop: str = "Tomato"
    acres: float = Field(default=2.4, gt=0)
    canopy_temp_c: float = 27.5
    relative_humidity_pct: float = 81.0
    leaf_wetness_hours: float = 7.0
    soil_moisture_15cm_pct: float = 26.0


class EudrVerifyRequest(BaseModel):
    hub_name: str = "Palamaner"
    crop: str = "Arabica Coffee"
    acres: float = Field(default=2.4, gt=0)
    farmer_id: str = "FPO-IND-2026-084"
    last_spray_date: str = "2026-12-10"
    harvest_date: str = "2026-12-24"
    phi_days: int = 7
    polygon_coords: list[list[float]] | None = None


class ParametricClaimRequest(BaseModel):
    hub_name: str = "Palamaner"
    crop: str = "Tomato"
    acres: float = Field(default=2.4, gt=0)
    sum_insured_per_acre_inr: float = 50000.0
    trigger_id: str = "dry_spell_12d"
    observed_value: float = 16.0


class SeedQrRequest(BaseModel):
    batch_code: str = "CIBRC-2026-TM84"
    crop: str = "Tomato"
    acres: float = Field(default=2.4, gt=0)
    prefer_bio_first: bool = True


class DmrvAuditRequest(BaseModel):
    location: str = "Karnal"
    block_acres: float = Field(default=30.0, gt=0)
    crop: str = "Paddy"
    awd_enabled: bool = True
    zero_till: bool = True
    no_residue_burn: bool = True
    synthetic_n_reduction_pct: float = 25.0
    solar_kw_per_acre: float = 10.0
    carbon_price_usd: float = 20.0


class OndcExportRequest(BaseModel):
    lot_id: str = "RICE-LOT-NUZ-2026"
    commodity: str = "Mango"
    origin_location: str = "Nuzvid"
    quantity_qtl: float = Field(default=30.0, gt=0)
    unit_price_inr_per_qtl: float = 4800.0
    cold_stored: bool = True


@router.post("/iot-vpd")
def api_iot_vpd(body: IotVpdRequest) -> dict[str, Any]:
    return simulate_iot_vpd_vra(**body.model_dump()).model_dump(mode="json")


@router.post("/eudr")
def api_eudr(body: EudrVerifyRequest) -> dict[str, Any]:
    return verify_eudr_export_compliance(**body.model_dump()).model_dump(mode="json")


@router.post("/parametric")
def api_parametric(body: ParametricClaimRequest) -> dict[str, Any]:
    return trigger_parametric_insurance(**body.model_dump()).model_dump(mode="json")


@router.post("/seed-qr")
def api_seed_qr(body: SeedQrRequest) -> dict[str, Any]:
    return verify_seed_qr_and_bulk_basket(**body.model_dump()).model_dump(mode="json")


@router.post("/dmrv")
def api_dmrv(body: DmrvAuditRequest) -> dict[str, Any]:
    return audit_block_dmrv(**body.model_dump()).model_dump(mode="json")


@router.post("/ondc")
def api_ondc(body: OndcExportRequest) -> dict[str, Any]:
    return export_ondc_catalog_item(**body.model_dump()).model_dump(mode="json")
