"""Tests for AgriDataKit Python SDK (`RiceSDK`), SVG/HTML/Vega-Lite plotting, MCP plotting tools, and `/api/charts/*` routes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agridatakit import (
    RiceChart,
    RiceSDK,
    plot_cluster_cashflow_stack,
    plot_mandi_net_waterfall,
    plot_parametric_risk_curve,
    plot_soil_health_radar,
    plot_vra_prescription_chart,
)
from rice_mcp.server import create_mcp_server
from rice_mcp.web import create_web_app


def test_agridatakit_plotting_renders_clean_svg_and_exports(tmp_path: Path):
    charts = [
        plot_soil_health_radar(location="Chittoor"),
        plot_mandi_net_waterfall(commodity="Tomato"),
        plot_vra_prescription_chart(crop="Tomato", acres=2.4),
        plot_cluster_cashflow_stack(scale_acres=30),
        plot_parametric_risk_curve(trigger_id="dry_spell_12d", acres=2.4),
    ]
    for chart in charts:
        assert isinstance(chart, RiceChart)
        svg = chart.to_svg()
        assert svg.startswith("<svg")
        assert "</svg>" in svg
        assert chart._repr_svg_() == svg
        assert "$schema" in chart.to_vega_lite()
        assert "<html" in chart.to_html()

    svg_path = charts[0].save(tmp_path / "soil.svg")
    html_path = charts[2].save(tmp_path / "vra.html")
    assert svg_path.exists() and "<svg" in svg_path.read_text(encoding="utf-8")
    assert html_path.exists() and "<html" in html_path.read_text(encoding="utf-8")


def test_rice_sdk_fluent_dossier_and_plots():
    sdk = RiceSDK(hub="Palamaner", crop="Tomato", acres=2.4)
    dossier = sdk.full_farm_dossier()
    assert dossier["hub"] == "Palamaner"
    assert dossier["iot_vra"]["vpd_kpa"] > 0
    assert dossier["eudr_export"]["deforestation_status"] == "COMPLIANT_ZERO_LOSS"
    assert dossier["carbon_dmrv"]["vvb_preaudit_score_pct"] == 100

    assert "<svg" in sdk.plot_soil_radar().to_svg()
    assert "<svg" in sdk.plot_mandi_waterfall().to_svg()
    assert "<svg" in sdk.plot_vra_prescription().to_svg()
    assert "<svg" in sdk.plot_cluster_cashflows(scale_acres=600).to_svg()
    assert "<svg" in sdk.plot_parametric_curve().to_svg()


@pytest.mark.asyncio
async def test_mcp_plotting_tools_resources_and_prompts():
    server = create_mcp_server()
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    for name in {
        "plot_soil_health_radar",
        "plot_mandi_net_waterfall",
        "plot_vra_prescription_chart",
        "plot_cluster_cashflow_stack",
        "plot_parametric_risk_curve",
    }:
        assert name in tool_names

    raw = await server.call_tool("plot_cluster_cashflow_stack", {"scale_acres": 30})
    content = raw[0] if isinstance(raw, tuple) else raw
    payload = json.loads(content[0].text)
    assert payload["status"] == "ok"
    assert "<svg" in payload["data"]["svg"]
    assert payload["data"]["metrics"]["scale_acres"] == 30

    resources = {str(r.uri) for r in await server.list_resources()}
    assert "rice://sdk-quickstart" in resources
    prompts = {p.name for p in await server.list_prompts()}
    assert "generate_farmer_visual_brief" in prompts


def test_fastapi_charts_endpoints():
    app = create_web_app()
    client = TestClient(app)
    for path in [
        "/api/charts/soil-radar",
        "/api/charts/mandi-waterfall",
        "/api/charts/vra",
        "/api/charts/cashflows?acres=30",
        "/api/charts/parametric",
    ]:
        svg_resp = client.get(path)
        assert svg_resp.status_code == 200
        assert "image/svg+xml" in svg_resp.headers["content-type"]
        assert "<svg" in svg_resp.text

        json_sep = "&" if "?" in path else "?"
        json_resp = client.get(f"{path}{json_sep}fmt=json")
        assert json_resp.status_code == 200
        assert "<svg" in json_resp.json()["svg"]
