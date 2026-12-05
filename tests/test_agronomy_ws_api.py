"""Agronomy REST routes and MCP tools are wired in, plus live runs for Nuzvid (marker: live)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from rice_mcp.server import create_mcp_server
from rice_mcp.web import create_web_app

AGRONOMY_TOOLS = {
    "get_soil_water_balance",
    "estimate_water_stress_yield_loss",
    "get_crop_calendar",
    "get_pest_disease_risk",
    "get_orchard_fertilizer",
    "get_crop_health_ndvi",
    "get_cropping_system_advice",
}
ENVELOPE_KEYS = {"tool", "status", "data", "provenance", "confidence", "limitations", "warnings"}


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_web_app())


def test_rest_routes_return_envelopes(client: TestClient):
    r = client.get("/api/agronomy/orchard-fertilizer", params={"crop": "mango", "tree_age_years": 4, "number_of_trees": 50})
    assert r.status_code == 200 and ENVELOPE_KEYS <= set(r.json())
    assert r.json()["data"]["total_for_orchard_per_year"]["n_kg"] == 20.0

    r = client.post("/api/agronomy/yield-loss", json={"crop": "maize", "eta_mm": 300, "etc_mm": 400})
    assert r.status_code == 200 and r.json()["data"]["expected_yield_loss_pct"] == 31.2

    r = client.get("/api/agronomy/cropping-advice", params={"crop": "groundnut"})
    assert r.status_code == 200 and r.json()["data"]["advice"]["intercropping"]

    r = client.get("/api/agronomy/crop-calendar", params={"crop": "paddy", "district": "Guntur"})
    assert r.status_code == 200 and r.json()["data"]["sowing_window_available"] is True

    r = client.get("/api/agronomy/pest-risk", params={"crop": "chilli", "location": "Nuzvid"})
    assert r.status_code == 200 and r.json()["status"] == "partial"


def test_rest_routes_reject_bad_input_with_400(client: TestClient):
    assert client.get("/api/agronomy/orchard-fertilizer", params={"crop": "mango"}).status_code == 400
    assert client.get("/api/agronomy/crop-calendar", params={"crop": "notacrop"}).status_code == 400
    assert client.post("/api/agronomy/water-balance", json={"crop": "mango", "location": "Nuzvid", "soil_texture": "loam"}).status_code == 400
    assert client.post("/api/agronomy/yield-loss", json={"crop": "maize", "eta_mm": 5}).status_code == 400
    assert client.post("/api/agronomy/ndvi", json={"polygon": [[80.0, 16.0]]}).status_code == 400
    assert client.post("/api/agronomy/water-balance", json={"crop": "maize", "location": "Nuzvid", "irrigation_events": [{"date": "2026-01-01", "mm": -5}]}).status_code == 422


def test_all_agronomy_routes_are_registered(client: TestClient):
    paths = set(client.get("/openapi.json").json()["paths"])
    for path in (
        "/api/agronomy/water-balance", "/api/agronomy/yield-loss", "/api/agronomy/crop-calendar",
        "/api/agronomy/pest-risk", "/api/agronomy/orchard-fertilizer", "/api/agronomy/ndvi",
        "/api/agronomy/cropping-advice",
    ):
        assert path in paths


async def test_mcp_tools_registered_and_callable():
    server = create_mcp_server()
    tools = {t.name: t for t in await server.list_tools()}
    assert AGRONOMY_TOOLS <= set(tools)
    for name in AGRONOMY_TOOLS:
        assert tools[name].description and len(tools[name].description) > 60
    result = await server.call_tool("get_orchard_fertilizer", {"crop": "coconut", "tree_age_years": 5, "number_of_trees": 2})
    payload = result[1] if isinstance(result, tuple) else result
    assert payload["data"]["total_for_orchard_per_year"] == {"n_kg": 1.0, "p2o5_kg": 0.64, "k2o_kg": 2.4}
    bad = await server.call_tool("get_soil_water_balance", {"crop": "mango", "location": "Nuzvid", "soil_texture": "loam"})
    bad = bad[1] if isinstance(bad, tuple) else bad
    assert bad["status"] == "error" and "Table 22" in bad["data"]["message"]


# ------------------------------------------------------------------------------- live (Nuzvid)


@pytest.mark.live
async def test_live_water_balance_and_yield_loss_nuzvid():
    from agridatakit.intelligence.water_balance import get_soil_water_balance
    from agridatakit.intelligence.yield_estimate import estimate_water_stress_yield_loss

    env = await get_soil_water_balance(crop="groundnut", location="Nuzvid", soil_texture="sandy loam")
    assert env.status == "ok" and len(env.data["schedule_7_days"]) == 7
    assert 0.0 <= env.data["depletion_today_mm"] <= env.data["taw_mm"]
    assert all(1.0 < day["et0_mm"] < 12.0 for day in env.data["schedule_7_days"])
    auto_soil = await get_soil_water_balance(crop="maize", location="Nuzvid")  # soil from SoilGrids
    assert auto_soil.data["parameters"]["taw_mm"] > 0
    loss = await estimate_water_stress_yield_loss("groundnut", location="Nuzvid", soil_texture="sandy loam")
    assert 0.0 <= loss.data["expected_yield_loss_pct"] <= 100.0


@pytest.mark.live
async def test_live_calendar_and_pest_risk_nuzvid():
    from agridatakit.intelligence.crop_calendar import get_crop_calendar
    from agridatakit.intelligence.pest_risk import get_pest_disease_risk

    cal = await get_crop_calendar("paddy", location="Nuzvid", sowing_date="2026-07-01")
    assert cal.data["sowing_window_available"] and cal.data["sowing_rain_check"]["threshold_mm"] == 50.0
    risk = await get_pest_disease_risk(location="Nuzvid")
    assert len(risk.data["risks"]) == 4
    assert all(r["weather_favourable"] in ("low", "medium", "high") for r in risk.data["risks"])


@pytest.mark.live
async def test_live_sentinel2_ndvi_nuzvid():
    from agridatakit.connectors.satellite import get_crop_health_ndvi

    env = await get_crop_health_ndvi(latitude=16.795, longitude=80.87, days=90, max_scenes=8)
    assert env.data["scenes_found"] >= 2
    for obs in env.data["observations"]:
        assert obs["status"] in ("clear", "cloudy", "no_data", "outside_scene", "read_error")
        if obs["ndvi_mean"] is not None:
            assert -1.0 <= obs["ndvi_mean"] <= 1.0
