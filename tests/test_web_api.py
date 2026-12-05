"""End-to-end FastAPI Web Studio & REST API tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from rice_mcp.web import create_web_app

client = TestClient(create_web_app())


def test_studio_homepage_and_health():
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "RICE Open Agriculture Platform v1.0" in r_home.text

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"


def test_rest_agronomy_and_schemes_endpoints():
    r_crops = client.get("/api/crops", params={"query": "mango"})
    assert r_crops.status_code == 200
    assert r_crops.json()["data"][0]["crop_id"] == "mango"

    r_fert = client.post("/api/fertilizer", json={"crop": "paddy", "area_acres": 2.0, "soil_n_kg_ha": 240})
    assert r_fert.status_code == 200
    assert r_fert.json()["data"]["soil_adjustment_factors"]["N"] == 1.25

    r_soil = client.post("/api/soil/analyze", json={"ph": 6.8, "organic_carbon_pct": 0.6})
    assert r_soil.status_code == 200
    assert r_soil.json()["data"]["overall_rating"] == "Good"

    r_profit = client.post("/api/profit", json={"crop": "chilli", "area_acres": 1.5})
    assert r_profit.status_code == 200
    assert r_profit.json()["data"]["total_cost_inr"] > 0

    r_ph = client.post(
        "/api/postharvest/compare",
        json={"commodity": "Mango", "origin_location": "Nuzvid", "quantity_qtl": 30.0, "ambient_temp_c": 34.0},
    )
    assert r_ph.status_code == 200
    assert len(r_ph.json()["data"]["options"]) >= 4

    r_schemes = client.get("/api/schemes", params={"state": "Andhra Pradesh", "query": "drip"})
    assert r_schemes.status_code == 200
    assert len(r_schemes.json()["data"]["schemes"]) >= 2


def test_rest_agribench_and_bad_input():
    r_bench = client.get("/api/agribench/run")
    assert r_bench.status_code == 200
    body = r_bench.json()
    assert body["total_cases"] == 35
    assert body["passed_cases"] == 35

    r_bad = client.post("/api/fertilizer", json={"crop": "unknown_crop", "area_acres": 1.0})
    assert r_bad.status_code == 400
