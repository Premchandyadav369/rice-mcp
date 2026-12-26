"""India DPI MCP tools: AgriStack UFSI consent & ONDC:AGR10 Beckn v1.2 commerce payloads."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from agridatakit.dpi import (
    BecknAction,
    ConsentPurpose,
    build_ondc_beckn_agr10_payload,
    verify_agristack_ufsi_consent,
)
from rice_mcp.envelopes import error_envelope


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="verify_agristack_ufsi_consent")
    def verify_agristack_ufsi_consent_tool(
        farmer_id: str = "AP-FMR-884210",
        lgd_state_code: str = "28",
        lgd_district_code: str = "503",
        survey_number: str = "142/2A",
        crop: str = "Mango",
        season: str = "Kharif 2026",
        area_acres: float = 2.4,
        purpose: ConsentPurpose = "AGRI_ADVISORY",
        consent_granted: bool = True,
        validity_hours: int = 24,
    ) -> dict[str, Any]:
        """Validate & assemble a DPDP-compliant India AgriStack UFSI/DEPA consent artifact with GRVM parcel hash."""
        try:
            return verify_agristack_ufsi_consent(
                farmer_id=farmer_id,
                lgd_state_code=lgd_state_code,
                lgd_district_code=lgd_district_code,
                survey_number=survey_number,
                crop=crop,
                season=season,
                area_acres=area_acres,
                purpose=purpose,
                consent_granted=consent_granted,
                validity_hours=validity_hours,
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("verify_agristack_ufsi_consent", exc)

    @mcp.tool(name="build_ondc_beckn_agr10_payload")
    def build_ondc_beckn_agr10_payload_tool(
        action: BecknAction = "on_search",
        commodity: str = "Banganapalli Mango",
        origin_location: str = "Nuzvid",
        fpo_name: str = "Chittoor-Nuzvid FPO Collective",
        quantity_qtl: float = 30.0,
        unit_price_inr_per_qtl: float = 4800.0,
        cold_stored: bool = True,
        eudr_compliant: bool = True,
        grade: str = "Grade-A Export",
    ) -> dict[str, Any]:
        """Generate & validate a Beckn v1.2.0 (`ONDC:AGR10`) search/on_search payload for decentralized mandi trade."""
        try:
            return build_ondc_beckn_agr10_payload(
                action=action,
                commodity=commodity,
                origin_location=origin_location,
                fpo_name=fpo_name,
                quantity_qtl=quantity_qtl,
                unit_price_inr_per_qtl=unit_price_inr_per_qtl,
                cold_stored=cold_stored,
                eudr_compliant=eudr_compliant,
                grade=grade,
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("build_ondc_beckn_agr10_payload", exc)
