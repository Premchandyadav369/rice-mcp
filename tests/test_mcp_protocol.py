"""End-to-end MCP server tool, resource, prompt, and error-envelope verification."""

from __future__ import annotations

import json

import pytest

from rice_mcp.server import create_mcp_server


@pytest.mark.asyncio
async def test_mcp_server_registers_all_tools_resources_prompts():
    server = create_mcp_server()
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    expected_tools = {
        "get_weather",
        "get_rainfall",
        "get_soil_profile",
        "analyze_soil",
        "search_crops",
        "recommend_crop",
        "calculate_fertilizer",
        "get_irrigation_advice",
        "get_mandi_prices",
        "compare_commodities",
        "compare_markets_net_profit",
        "calculate_farm_profit",
        "find_schemes",
        "get_agri_advisory",
        "get_spray_and_air_quality",
        "diagnose_crop_symptoms",
        "ask_rice_agent",
        "register_farm",
        "log_farm_event",
        "get_farm_twin_status",
        "export_ogc_geojson_eudr",
        "generate_isobus_vra_prescription",
        "get_fao_global_crop_benchmark",
        "get_ap_mandal_aware_microclimate",
        "get_ap_groundwater_and_rws_quality",
        "get_ap_pgrs_secretariat_signals",
        "run_ap_clean_room_job",
    }
    assert expected_tools.issubset(tool_names)
    assert len(tool_names) >= 20

    resources = await server.list_resources()
    uris = {str(r.uri) for r in resources}
    assert "rice://crops" in uris
    assert "rice://schemes/andhra-pradesh" in uris
    assert "rice://locations/andhra-pradesh" in uris
    assert "rice://provenance-policy" in uris

    prompts = await server.list_prompts()
    prompt_names = {p.name for p in prompts}
    assert {"plan_season", "optimize_harvest_sale", "diagnose_irrigation_and_weather"}.issubset(prompt_names)


@pytest.mark.asyncio
async def test_mcp_tool_call_and_error_guard():
    server = create_mcp_server()
    raw = await server.call_tool("calculate_fertilizer", {"crop": "mango", "area_acres": 2.0})
    # FastMCP returns (content_blocks, structured_payload) or list[TextContent]
    content = raw[0] if isinstance(raw, tuple) else raw
    payload = json.loads(content[0].text)
    assert payload["status"] == "ok"
    assert payload["data"]["crop_name"].startswith("Mango")
    assert payload["provenance"]["source"]

    # Invalid crop should return structured error envelope rather than crashing
    err_raw = await server.call_tool("calculate_fertilizer", {"crop": "mars_potato", "area_acres": 2.0})
    err_content = err_raw[0] if isinstance(err_raw, tuple) else err_raw
    err_payload = json.loads(err_content[0].text)
    assert err_payload["status"] == "error"
    assert err_payload["confidence"]["score"] == 0.0

    # Resource read check
    res_blocks = await server.read_resource("rice://provenance-policy")
    assert "Provenance Policy" in str(res_blocks)

    # Prompt render check
    prompt_res = await server.get_prompt("optimize_harvest_sale", {"commodity": "Mango", "origin_location": "Nuzvid"})
    assert "Nuzvid" in str(prompt_res)
