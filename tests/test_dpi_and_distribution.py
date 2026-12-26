"""Tests for Distribution Pack (`server.json`, Open-Core doc), India DPI adapters, and AgriBench Leaderboard."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agridatakit.dpi import build_ondc_beckn_agr10_payload, verify_agristack_ufsi_consent
from rice_mcp.server import create_mcp_server
from rice_mcp.web import create_web_app

ROOT = Path(__file__).resolve().parents[1]


def test_distribution_manifest_and_leaderboard_files():
    server_json = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    assert server_json["name"] == "io.github.premchandyadav369/rice-mcp"
    assert server_json["packages"][0]["identifier"] == "rice-mcp"
    assert server_json["capabilities"]["tools"] >= 48

    leaderboard = json.loads((ROOT / "benchmarks/leaderboard.json").read_text(encoding="utf-8"))
    assert leaderboard["total_cases"] == 35
    measured = next(e for e in leaderboard["entries"] if e["id"] == "rice-deterministic-mcp-v1.1")
    assert measured["passed_cases"] == 35
    assert measured["pass_rate_pct"] == 100.0

    crop_schema = json.loads((ROOT / "benchmarks/crop_sheet_schema.json").read_text(encoding="utf-8"))
    assert "recommended_npk_kg_ha" in crop_schema["required"]
    assert (ROOT / "docs/OPEN_CORE_STRATEGY.md").exists()
    assert (ROOT / ".github/workflows/release.yml").exists()


def test_india_dpi_adapters():
    ufsi = verify_agristack_ufsi_consent(
        farmer_id="AP-FMR-884210",
        lgd_state_code="28",
        lgd_district_code="503",
        survey_number="142/2A",
        crop="Mango",
        purpose="CREDIT_UNDERWRITING",
        consent_granted=True,
    )
    assert ufsi.status == "ok"
    assert ufsi.data.consent_artifact_id.startswith("UFSI-")
    assert ufsi.data.uli_kcc_ready is True
    assert len(ufsi.data.grvm_parcel_hash_sha256) == 64

    denied = verify_agristack_ufsi_consent(consent_granted=False)
    assert denied.data.consent_status == "CONSENT_NOT_GRANTED"
    assert denied.data.uli_kcc_ready is False
    assert denied.warnings

    ondc = build_ondc_beckn_agr10_payload(action="on_search", quantity_qtl=25.0, unit_price_inr_per_qtl=4800.0)
    assert ondc.status == "ok"
    assert ondc.data.schema_valid is True
    assert ondc.data.total_lot_value_inr == 120000.0
    assert ondc.data.beckn_payload["context"]["domain"] == "ONDC:AGR10"
    assert ondc.data.beckn_payload["context"]["core_version"] == "1.2.0"


@pytest.mark.asyncio
async def test_mcp_and_web_dpi_discovery_endpoints():
    server = create_mcp_server()
    tool_names = {t.name for t in await server.list_tools()}
    assert {"verify_agristack_ufsi_consent", "build_ondc_beckn_agr10_payload"}.issubset(tool_names)

    app = create_web_app()
    client = TestClient(app)

    wk = client.get("/.well-known/mcp.json")
    assert wk.status_code == 200
    assert wk.json()["name"] == "io.github.premchandyadav369/rice-mcp"

    lb = client.get("/api/agribench/leaderboard")
    assert lb.status_code == 200
    assert lb.json()["total_cases"] == 35

    r_ufsi = client.post("/api/dpi/agristack/ufsi-consent", json={"farmer_id": "AP-FMR-884210", "area_acres": 2.4})
    assert r_ufsi.status_code == 200
    assert r_ufsi.json()["status"] == "ok"

    r_ondc = client.post("/api/dpi/ondc/beckn-payload", json={"commodity": "Mango", "quantity_qtl": 30})
    assert r_ondc.status_code == 200
    assert r_ondc.json()["status"] == "ok"

    r_schema = client.get("/api/dpi/crop-sheet-schema")
    assert r_schema.status_code == 200
    assert r_schema.json()["title"] == "RICE Open Agriculture Regional Crop Sheet"
