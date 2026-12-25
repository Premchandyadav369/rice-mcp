"""Super-OS Competitor-Absorption MCP tools: IoT VPD/VRA, EUDR Export Gate, Parametric Insurance,
Seed QR Anti-Counterfeit, Verra VM0042 Carbon dMRV & ONDC AGR10 Beckn Exporter.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from agridatakit.intelligence.super_os import (
    audit_block_dmrv,
    export_ondc_catalog_item,
    simulate_iot_vpd_vra,
    trigger_parametric_insurance,
    verify_eudr_export_compliance,
    verify_seed_qr_and_bulk_basket,
)
from rice_mcp.envelopes import error_envelope


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="simulate_iot_vpd_vra")
    def simulate_iot_vpd_vra_tool(
        crop: str = "Tomato",
        acres: float = 2.4,
        canopy_temp_c: float = 27.5,
        relative_humidity_pct: float = 81.0,
        leaf_wetness_hours: float = 7.0,
        soil_moisture_15cm_pct: float = 26.0,
    ) -> dict[str, Any]:
        """Compute Tetens Vapor Pressure Deficit (kPa), fungal risk score & 3-zone Variable-Rate NPK/drip schedule."""
        try:
            return simulate_iot_vpd_vra(
                crop=crop,
                acres=acres,
                canopy_temp_c=canopy_temp_c,
                relative_humidity_pct=relative_humidity_pct,
                leaf_wetness_hours=leaf_wetness_hours,
                soil_moisture_15cm_pct=soil_moisture_15cm_pct,
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("simulate_iot_vpd_vra", exc)

    @mcp.tool(name="verify_eudr_export_compliance")
    def verify_eudr_export_compliance_tool(
        hub_name: str = "Palamaner",
        crop: str = "Arabica Coffee",
        acres: float = 2.4,
        farmer_id: str = "FPO-IND-2026-084",
        last_spray_date: str = "2026-12-10",
        harvest_date: str = "2026-12-24",
        phi_days: int = 7,
        polygon_coords: list[list[float]] | None = None,
    ) -> dict[str, Any]:
        """Verify EU Deforestation Regulation (EU 2023/1115) GeoJSON polygon geometry & Pre-Harvest Interval MRL gate."""
        try:
            return verify_eudr_export_compliance(
                hub_name=hub_name,
                crop=crop,
                acres=acres,
                farmer_id=farmer_id,
                last_spray_date=last_spray_date,
                harvest_date=harvest_date,
                phi_days=phi_days,
                polygon_coords=polygon_coords,
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("verify_eudr_export_compliance", exc)

    @mcp.tool(name="trigger_parametric_insurance")
    def trigger_parametric_insurance_tool(
        hub_name: str = "Palamaner",
        crop: str = "Tomato",
        acres: float = 2.4,
        sum_insured_per_acre_inr: float = 50000.0,
        trigger_id: str = "dry_spell_12d",
        observed_value: float = 16.0,
    ) -> dict[str, Any]:
        """Evaluate automated weather or Sentinel-2 NDVI parametric payout triggers (<48h claim math)."""
        try:
            return trigger_parametric_insurance(
                hub_name=hub_name,
                crop=crop,
                acres=acres,
                sum_insured_per_acre_inr=sum_insured_per_acre_inr,
                trigger_id=trigger_id,
                observed_value=observed_value,
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("trigger_parametric_insurance", exc)

    @mcp.tool(name="verify_seed_qr_and_bulk_basket")
    def verify_seed_qr_and_bulk_basket_tool(
        batch_code: str = "CIBRC-2026-TM84",
        crop: str = "Tomato",
        acres: float = 2.4,
        prefer_bio_first: bool = True,
    ) -> dict[str, Any]:
        """Check SeedTrace/CIBRC batch authenticity against counterfeits & price Bio-First FPO bulk input savings."""
        try:
            return verify_seed_qr_and_bulk_basket(
                batch_code=batch_code,
                crop=crop,
                acres=acres,
                prefer_bio_first=prefer_bio_first,
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("verify_seed_qr_and_bulk_basket", exc)

    @mcp.tool(name="audit_block_dmrv")
    def audit_block_dmrv_tool(
        location: str = "Karnal",
        block_acres: float = 30.0,
        crop: str = "Paddy",
        awd_enabled: bool = True,
        zero_till: bool = True,
        no_residue_burn: bool = True,
        synthetic_n_reduction_pct: float = 25.0,
        solar_kw_per_acre: float = 10.0,
        carbon_price_usd: float = 20.0,
    ) -> dict[str, Any]:
        """Pre-audit Verra VM0042 / India CCTS carbon abatement across pooled FPO farm blocks."""
        try:
            return audit_block_dmrv(
                location=location,
                block_acres=block_acres,
                crop=crop,
                awd_enabled=awd_enabled,
                zero_till=zero_till,
                no_residue_burn=no_residue_burn,
                synthetic_n_reduction_pct=synthetic_n_reduction_pct,
                solar_kw_per_acre=solar_kw_per_acre,
                carbon_price_usd=carbon_price_usd,
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("audit_block_dmrv", exc)

    @mcp.tool(name="export_ondc_catalog_item")
    def export_ondc_catalog_item_tool(
        lot_id: str = "RICE-LOT-NUZ-2026",
        commodity: str = "Mango",
        origin_location: str = "Nuzvid",
        quantity_qtl: float = 30.0,
        unit_price_inr_per_qtl: float = 4800.0,
        cold_stored: bool = True,
    ) -> dict[str, Any]:
        """Generate an ONDC:AGR10 Beckn v1.2 JSON catalog item for traced collective cold-stored harvest lots."""
        try:
            return export_ondc_catalog_item(
                lot_id=lot_id,
                commodity=commodity,
                origin_location=origin_location,
                quantity_qtl=quantity_qtl,
                unit_price_inr_per_qtl=unit_price_inr_per_qtl,
                cold_stored=cold_stored,
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("export_ondc_catalog_item", exc)
