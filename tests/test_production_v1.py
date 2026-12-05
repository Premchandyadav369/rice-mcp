"""Production v1.0 end-to-end tests: Farm Digital Twins, Closed-Loop Water, Guardrails, WhatsApp, Offline PWA, Metrics, Auth & Rate Limit."""

from __future__ import annotations

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from agridatakit.connectors.open_meteo import FORECAST_URL
from agridatakit.guardrails import build_verified_facts_from_tools, scan_chemical_safety
from rice_mcp.ops import RATE_LIMITER
from rice_mcp.web import create_web_app


@pytest.fixture()
def isolated_client(tmp_path, monkeypatch):
    monkeypatch.setenv("RICE_FARM_DB_PATH", str(tmp_path / "farms.db"))
    monkeypatch.setenv("RICE_CACHE_DB_PATH", str(tmp_path / "cache.db"))
    monkeypatch.delenv("RICE_API_AUTH_TOKEN", raising=False)
    # Webhooks refuse unsigned requests by default; these legacy tests exercise the bot logic
    # only (signature checks are covered in tests/test_foundation_whatsapp.py).
    monkeypatch.setenv("RICE_WHATSAPP_ALLOW_UNSIGNED", "1")
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "rice-verify-token")
    from agridatakit import cache, storage
    from agridatakit.config import get_settings

    get_settings.cache_clear()
    storage._STORE = None
    cache._GLOBAL_CACHE = None
    RATE_LIMITER.reset()
    app = create_web_app()
    yield TestClient(app)
    storage._STORE = None
    cache._GLOBAL_CACHE = None
    get_settings.cache_clear()
    RATE_LIMITER.reset()


def test_farmer_pwa_manifest_sw_and_metrics(isolated_client):
    r_pwa = isolated_client.get("/farmer")
    assert r_pwa.status_code == 200
    assert "RICE" in r_pwa.text and "serviceWorker" in r_pwa.text

    r_man = isolated_client.get("/manifest.json")
    assert r_man.status_code == 200
    assert r_man.json()["start_url"] == "/farmer"

    r_sw = isolated_client.get("/sw.js")
    assert r_sw.status_code == 200
    assert "CACHE_NAME" in r_sw.text

    r_metrics = isolated_client.get("/metrics")
    assert r_metrics.status_code == 200
    assert "rice_registered_farms" in r_metrics.text


@respx.mock
def test_farm_twin_closed_loop_irrigation_and_export(isolated_client):
    respx.get(FORECAST_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "latitude": 16.788,
                "longitude": 80.846,
                "timezone": "Asia/Kolkata",
                "current": {
                    "time": "2026-04-10T10:00",
                    "temperature_2m": 33.0,
                    "relative_humidity_2m": 52.0,
                    "precipitation": 0.0,
                    "wind_speed_10m": 8.0,
                    "weather_code": 0,
                },
                "daily": {
                    "time": ["2026-04-10", "2026-04-11", "2026-04-12", "2026-04-13", "2026-04-14"],
                    "temperature_2m_max": [35.0] * 5,
                    "temperature_2m_min": [23.0] * 5,
                    "precipitation_sum": [0.0] * 5,
                    "et0_fao_evapotranspiration": [6.0, 6.0, 6.0, 6.0, 6.0],  # 3d ET0 = 18mm -> mango mid ETc = 16.2mm
                    "wind_speed_10m_max": [12.0] * 5,
                    "weather_code": [0] * 5,
                },
                "hourly": {"soil_moisture_0_to_1cm": [0.21]},
            },
        )
    )
    # 1. Register farm
    r_reg = isolated_client.post(
        "/api/farms",
        json={"farmer_name": "Ravi", "village": "Nuzvid", "crop": "mango", "area_acres": 2.0},
    )
    assert r_reg.status_code == 200
    fid = r_reg.json()["data"]["farm_id"]
    # Farm routes now need the per-farm token returned once at creation.
    auth = {"Authorization": f"Bearer {r_reg.json()['access_token']}"}

    # 2. Check initial closed-loop status (16.2 mm net needed)
    r_st1 = isolated_client.get(f"/api/farms/{fid}/status", headers=auth)
    assert r_st1.status_code == 200
    cl1 = r_st1.json()["data"]["closed_loop_irrigation"]
    assert cl1["raw_3d_net_deficit_mm"] == pytest.approx(16.2, abs=0.1)
    assert cl1["adjusted_net_needed_mm"] == pytest.approx(16.2, abs=0.1)

    # 3. Farmer logs 14 mm irrigation -> adjusted demand drops to ~2.2 mm -> Hold Irrigation!
    r_ev = isolated_client.post(
        f"/api/farms/{fid}/events",
        headers=auth,
        json={"event_type": "irrigation", "quantity": 14.0, "unit": "mm", "notes": "Drip run 3h"},
    )
    assert r_ev.status_code == 200

    r_st2 = isolated_client.get(f"/api/farms/{fid}/status", headers=auth)
    assert r_st2.status_code == 200
    cl2 = r_st2.json()["data"]["closed_loop_irrigation"]
    assert cl2["farmer_logged_last_48h_mm"] == pytest.approx(14.0, abs=0.05)
    assert cl2["adjusted_net_needed_mm"] == pytest.approx(2.2, abs=0.1)
    assert "Hold Irrigation" in cl2["adjusted_action"]

    # 4. Portable consent export + delete
    r_exp = isolated_client.get(f"/api/farms/{fid}/export", headers=auth)
    assert r_exp.status_code == 200
    assert len(r_exp.json()["events"]) == 1

    r_del = isolated_client.delete(f"/api/farms/{fid}", headers=auth)
    assert r_del.status_code == 200 and r_del.json()["deleted"] is True


def test_whatsapp_twilio_and_meta_webhooks(isolated_client):
    # Twilio TwiML registration
    r_tw = isolated_client.post(
        "/webhook/whatsapp/twilio",
        data={"From": "whatsapp:+919111122222", "Body": "REGISTER Lakshmi, Nuzvid, mango, 2.5"},
    )
    assert r_tw.status_code == 200
    assert "application/xml" in r_tw.headers["content-type"]
    assert "Farm Registered" in r_tw.text

    # Meta verification challenge
    r_mv = isolated_client.get(
        "/webhook/whatsapp/meta",
        params={"hub.mode": "subscribe", "hub.verify_token": "rice-verify-token", "hub.challenge": "CHALLENGE_OK"},
    )
    assert r_mv.status_code == 200 and r_mv.text == "CHALLENGE_OK"

    # Meta inbound WATER event
    r_mi = isolated_client.post(
        "/webhook/whatsapp/meta",
        json={
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [{"from": "919111122222", "text": {"body": "WATER 10mm"}}]
                            }
                        }
                    ]
                }
            ]
        },
    )
    # The Meta webhook now answers 200 at once and handles the message in a background task
    # (the reply itself goes out through the Graph API; see tests/test_foundation_whatsapp.py).
    assert r_mi.status_code == 200
    assert r_mi.json()["accepted"] == 1
    from agridatakit.storage import get_farm_store

    farm = get_farm_store().get_farm_by_phone("919111122222")
    assert farm is not None
    assert get_farm_store().recent_irrigation_mm(farm.farm_id) == pytest.approx(10.0)


def test_admin_token_does_not_block_farmer_self_registration(tmp_path, monkeypatch):
    """Setting RICE_API_AUTH_TOKEN used to make POST /api/farms need the admin token, which
    broke the farmer page. Now registration stays open (unless RICE_OPEN_FARM_REGISTRATION=0)
    and the farm's own token guards its routes. Full coverage: tests/test_foundation_farm_auth.py."""
    monkeypatch.setenv("RICE_FARM_DB_PATH", str(tmp_path / "auth.db"))
    monkeypatch.setenv("RICE_API_AUTH_TOKEN", "super-secret-prod-token")
    from agridatakit import storage
    from agridatakit.config import get_settings

    get_settings.cache_clear()
    storage._STORE = None
    RATE_LIMITER.reset()
    c = TestClient(create_web_app())
    try:
        r_new = c.post(
            "/api/farms",
            json={"farmer_name": "X", "village": "Nuzvid", "crop": "mango", "area_acres": 1.0},
        )
        assert r_new.status_code == 200
        fid = r_new.json()["data"]["farm_id"]
        assert c.get(f"/api/farms/{fid}/export").status_code == 401
        r_admin = c.get(
            f"/api/farms/{fid}/export", headers={"Authorization": "Bearer super-secret-prod-token"}
        )
        assert r_admin.status_code == 200
    finally:
        storage._STORE = None
        get_settings.cache_clear()


def test_guardrails_unit():
    assert len(scan_chemical_safety("Apply Phorate and Monocrotophos")) == 2
    assert len(scan_chemical_safety("Apply neem oil and vermicompost")) == 0
    facts = build_verified_facts_from_tools([])
    assert facts == []
