"""Farmer data needs the farm's token or the admin token; tokens are stored only as SHA-256."""

from __future__ import annotations

import hashlib
import sqlite3

import httpx
import pytest
import respx

from agridatakit.connectors.open_meteo import FORECAST_URL
from agridatakit.storage import FarmTwinStore

ADMIN = "admin-token-for-tests-0123456789"
FARM = {"farmer_name": "Ravi", "village": "Nuzvid", "crop": "mango", "area_acres": 2.0}


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register(client, **extra):
    r = client.post("/api/farms", json={**FARM, **extra})
    assert r.status_code == 200, r.text
    body = r.json()
    return body["data"]["farm_id"], body["access_token"]


def test_creation_returns_token_once_and_only_the_hash_is_stored(make_client, tmp_path):
    client = make_client()
    fid, token = register(client)
    assert len(token) >= 43  # secrets.token_urlsafe(32)

    row = sqlite3.connect(tmp_path / "farms.db").execute(
        "SELECT access_token_hash FROM farms WHERE farm_id = ?", (fid,)
    ).fetchone()
    assert row[0] == hashlib.sha256(token.encode()).hexdigest()
    raw_db = (tmp_path / "farms.db").read_bytes()
    assert token.encode() not in raw_db

    # the token (or its hash) never comes back: not on update, not in export
    r_upd = client.post("/api/farms", json={**FARM, "farm_id": fid, "area_acres": 3.0}, headers=bearer(token))
    assert r_upd.status_code == 200 and "access_token" not in r_upd.json()
    assert r_upd.json()["data"]["area_acres"] == 3.0
    export = client.get(f"/api/farms/{fid}/export", headers=bearer(token))
    assert export.status_code == 200
    assert "access_token" not in export.text and row[0] not in export.text


@respx.mock
def test_every_farm_route_needs_that_farms_token(make_client, forecast_payload):
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=forecast_payload))
    client = make_client()
    fid, token = register(client)
    other_fid, other_token = register(client, farmer_name="Sita")

    routes = [
        ("GET", f"/api/farms/{fid}/status", None),
        ("POST", f"/api/farms/{fid}/events", {"event_type": "irrigation", "quantity": 5}),
        ("GET", f"/api/farms/{fid}/export", None),
        ("POST", "/api/farms", {**FARM, "farm_id": fid}),
        ("DELETE", f"/api/farms/{fid}", None),
    ]
    for method, url, body in routes:
        for headers in ({}, bearer("wrong-token"), bearer(other_token), {"Authorization": token}):
            r = client.request(method, url, json=body, headers=headers)
            assert r.status_code == 401, (method, url, headers, r.status_code)
            assert r.headers["www-authenticate"] == "Bearer"

    # with the right token everything works (delete last)
    for method, url, body in routes:
        r = client.request(method, url, json=body, headers=bearer(token))
        assert r.status_code == 200, (method, url, r.text)
    # the other farm is untouched
    assert client.get(f"/api/farms/{other_fid}/export", headers=bearer(other_token)).status_code == 200


def test_unknown_farm_looks_like_a_wrong_token(make_client):
    client = make_client()
    _fid, token = register(client)
    r = client.get("/api/farms/AP-DOESNOTEXIST/status", headers=bearer(token))
    assert r.status_code == 401
    # callers cannot choose the ID of a new farm
    r_new = client.post("/api/farms", json={**FARM, "farm_id": "AP-CHOSEN-BY-CALLER"})
    assert r_new.status_code == 401


def test_listing_needs_admin_and_is_refused_when_no_admin_token_is_configured(make_client):
    client = make_client()
    _fid, token = register(client)
    assert client.get("/api/farms").status_code == 403
    assert client.get("/api/farms", headers=bearer(token)).status_code == 403
    assert client.get("/api/farms", headers=bearer("anything")).status_code == 403


@respx.mock
def test_admin_token_lists_and_reaches_any_farm_and_farmers_still_work(make_client, forecast_payload):
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=forecast_payload))
    client = make_client(RICE_API_AUTH_TOKEN=ADMIN)
    # farmer page flow with an admin token configured: no admin token sent anywhere
    fid, token = register(client)
    assert client.get(f"/api/farms/{fid}/status", headers=bearer(token)).status_code == 200
    assert client.post(f"/api/farms/{fid}/events", json={"quantity": 12}, headers=bearer(token)).status_code == 200

    assert client.get("/api/farms").status_code == 401
    assert client.get("/api/farms", headers=bearer(token)).status_code == 401
    listed = client.get("/api/farms", headers=bearer(ADMIN))
    assert listed.status_code == 200 and listed.json()["count"] == 1
    assert "access_token" not in listed.text

    assert client.get(f"/api/farms/{fid}/export", headers=bearer(ADMIN)).status_code == 200
    assert client.get("/api/farms/AP-NOPE/export", headers=bearer(ADMIN)).status_code == 404

    # lost token: admin issues a new one; the old one stops working
    assert client.post(f"/api/farms/{fid}/token", headers=bearer(token)).status_code == 401
    new_token = client.post(f"/api/farms/{fid}/token", headers=bearer(ADMIN)).json()["access_token"]
    assert client.get(f"/api/farms/{fid}/export", headers=bearer(token)).status_code == 401
    assert client.get(f"/api/farms/{fid}/export", headers=bearer(new_token)).status_code == 200


def test_closed_registration_and_phone_linking_need_admin(make_client):
    client = make_client(RICE_API_AUTH_TOKEN=ADMIN, RICE_OPEN_FARM_REGISTRATION="0")
    assert client.post("/api/farms", json=FARM).status_code == 401
    assert client.post("/api/farms", json=FARM, headers=bearer(ADMIN)).status_code == 200

    open_client = make_client(RICE_API_AUTH_TOKEN=ADMIN, RICE_OPEN_FARM_REGISTRATION="1")
    # an unverified caller must not be able to attach a farm to someone's phone number
    assert open_client.post("/api/farms", json={**FARM, "phone": "+919876543210"}).status_code == 403
    ok = open_client.post("/api/farms", json={**FARM, "phone": "+919876543210"}, headers=bearer(ADMIN))
    assert ok.status_code == 200


def test_bad_event_input_is_422_not_404(make_client):
    client = make_client()
    fid, token = register(client)
    r = client.post(f"/api/farms/{fid}/events", json={"event_type": "dance"}, headers=bearer(token))
    assert r.status_code == 422
    r = client.post(f"/api/farms/{fid}/events", json={"quantity": -5}, headers=bearer(token))
    assert r.status_code == 422


def test_existing_database_is_migrated_and_old_farms_need_admin(make_client, tmp_path):
    """A DB created before tokens existed gets the new column; its farms have no token."""
    db = tmp_path / "farms.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE farms (
            farm_id TEXT PRIMARY KEY, farmer_name TEXT NOT NULL, phone_hash TEXT, village TEXT NOT NULL,
            district TEXT, state TEXT NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL,
            area_acres REAL NOT NULL, crop_id TEXT NOT NULL, variety TEXT, sowing_date TEXT,
            growth_stage TEXT NOT NULL, irrigation_method TEXT NOT NULL, soil_ph REAL, soil_oc_pct REAL,
            soil_n_kg_ha REAL, soil_p_kg_ha REAL, soil_k_kg_ha REAL, soil_texture TEXT,
            preferred_language TEXT NOT NULL DEFAULT 'te', consent_granted INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        INSERT INTO farms (farm_id, farmer_name, village, state, latitude, longitude, area_acres, crop_id,
                           growth_stage, irrigation_method, created_at, updated_at)
        VALUES ('AP-OLD00001', 'Old Farmer', 'Nuzvid', 'Andhra Pradesh', 16.78, 80.84, 2.0, 'mango',
                'mid', 'drip', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');
        """
    )
    conn.commit()
    conn.close()

    client = make_client(RICE_API_AUTH_TOKEN=ADMIN)
    assert client.get("/api/farms/AP-OLD00001/export").status_code == 401  # opens (and migrates) the DB
    cols = [r[1] for r in sqlite3.connect(db).execute("PRAGMA table_info(farms)")]
    assert "access_token_hash" in cols
    assert client.get("/api/farms/AP-OLD00001/export", headers=bearer("")).status_code == 401
    assert client.get("/api/farms/AP-OLD00001/export", headers=bearer(ADMIN)).status_code == 200
    token = client.post("/api/farms/AP-OLD00001/token", headers=bearer(ADMIN)).json()["access_token"]
    assert client.get("/api/farms/AP-OLD00001/export", headers=bearer(token)).status_code == 200
    # opening the store again is harmless (migration is idempotent)
    FarmTwinStore(db_path=db)


def test_updating_a_farm_keeps_its_events_and_token(tmp_path):
    """Regression: INSERT OR REPLACE deleted the farm row, and ON DELETE CASCADE wiped its events."""
    store = FarmTwinStore(db_path=tmp_path / "f.db")
    farm = store.upsert_farm("A", "Nuzvid", 16.7, 80.8, 2.0, "mango")
    token = store.issue_access_token(farm.farm_id)
    store.log_event(farm.farm_id, "irrigation", quantity=10, unit="mm")
    updated = store.upsert_farm("A", "Nuzvid", 16.7, 80.8, 3.0, "mango", farm_id=farm.farm_id)
    assert updated.area_acres == 3.0 and updated.created_at == farm.created_at
    assert len(store.list_events(farm.farm_id)) == 1
    assert store.recent_irrigation_mm(farm.farm_id) == pytest.approx(10.0)
    assert store.verify_access_token(farm.farm_id, token)
    assert not store.verify_access_token(farm.farm_id, token + "x")
    assert not store.verify_access_token(farm.farm_id, None)
    assert not store.verify_access_token("AP-NOPE", token)


@respx.mock
def test_status_uses_one_shared_http_client_when_the_app_runs_under_a_server(make_client, forecast_payload):
    """Under uvicorn the lifespan creates one httpx client for the process (a client per request
    cost ~27 ms CPU and capped the server near 40 status requests/second)."""
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=forecast_payload))
    client = make_client()
    assert getattr(client.app.state, "http_client", None) is None  # no lifespan yet: per-call clients
    with client:  # runs the lifespan, as a real server does
        shared = client.app.state.http_client
        assert isinstance(shared, httpx.AsyncClient) and not shared.is_closed
        fid, token = register(client)
        for _ in range(2):
            assert client.get(f"/api/farms/{fid}/status", headers=bearer(token)).status_code == 200
        assert client.app.state.http_client is shared
    assert shared.is_closed
