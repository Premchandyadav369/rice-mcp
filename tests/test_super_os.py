"""Unit, MCP protocol, and FastAPI router tests for Super-OS tools."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from agridatakit.intelligence.super_os import (
    audit_block_dmrv,
    export_ondc_catalog_item,
    simulate_iot_vpd_vra,
    trigger_parametric_insurance,
    verify_eudr_export_compliance,
    verify_seed_qr_and_bulk_basket,
)
from rice_mcp.server import create_mcp_server
from rice_mcp.web import create_web_app


def test_super_os_intelligence_functions():
    iot = simulate_iot_vpd_vra(canopy_temp_c=27.5, relative_humidity_pct=82.0, leaf_wetness_hours=8.0)
    assert iot.status == "ok"
    assert 0.5 < iot.data["vpd_kpa"] < 1.0
    assert iot.data["fungal_risk_score"] >= 70
    assert len(iot.data["vra_zones"]) == 3

    eudr = verify_eudr_export_compliance(last_spray_date="2026-12-10", harvest_date="2026-12-24", phi_days=7)
    assert eudr.data["deforestation_status"] == "COMPLIANT_ZERO_LOSS"
    assert eudr.data["mrl_export_gate"] == "EXPORT_CLEARED"
    assert eudr.data["eu_traces_ready"] is True

    claim = trigger_parametric_insurance(trigger_id="dry_spell_12d", observed_value=16, acres=2.4)
    assert claim.data["triggered"] is True
    assert claim.data["total_claim_payout_inr"] > 0

    fake_seed = verify_seed_qr_and_bulk_basket(batch_code="SPURIOUS-FAKE-00")
    assert fake_seed.data["authentic"] is False

    real_seed = verify_seed_qr_and_bulk_basket(batch_code="CIBRC-2026-TM84")
    assert real_seed.data["authentic"] is True
    assert real_seed.data["cash_saved_inr"] > 0

    dmrv = audit_block_dmrv(block_acres=30.0)
    assert dmrv.data["vvb_preaudit_score_pct"] == 100
    assert dmrv.data["total_tco2e_yr"] > 0

    ondc = export_ondc_catalog_item(commodity="Mango", quantity_qtl=25.0)
    assert ondc.data["context"]["domain"] == "ONDC:AGR10"


@pytest.mark.asyncio
async def test_mcp_server_registers_and_executes_super_os_tools():
    server = create_mcp_server()
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    for name in {
        "simulate_iot_vpd_vra",
        "verify_eudr_export_compliance",
        "trigger_parametric_insurance",
        "verify_seed_qr_and_bulk_basket",
        "audit_block_dmrv",
        "export_ondc_catalog_item",
    }:
        assert name in tool_names

    raw = await server.call_tool("simulate_iot_vpd_vra", {"crop": "Tomato", "acres": 3.0})
    content = raw[0] if isinstance(raw, tuple) else raw
    payload = json.loads(content[0].text)
    assert payload["status"] == "ok"
    assert payload["tool"] == "simulate_iot_vpd_vra"


def test_fastapi_super_os_routes():
    app = create_web_app()
    client = TestClient(app)
    for path, body in [
        ("/api/super-os/iot-vpd", {"crop": "Tomato", "acres": 2.4}),
        ("/api/super-os/eudr", {"crop": "Arabica Coffee", "acres": 2.4}),
        ("/api/super-os/parametric", {"trigger_id": "dry_spell_12d", "observed_value": 16}),
        ("/api/super-os/seed-qr", {"batch_code": "SPURIOUS-FAKE-00", "acres": 2.4}),
        ("/api/super-os/dmrv", {"location": "Karnal", "block_acres": 30}),
        ("/api/super-os/ondc", {"commodity": "Mango", "quantity_qtl": 30}),
    ]:
        resp = client.post(path, json=body)
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
