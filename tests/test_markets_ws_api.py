"""Markets workstream: REST routes, MCP tools, the sync script, and one live routing check."""

from __future__ import annotations

import importlib.util
import json
import re
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from test_markets_ws_helpers import markets_env, store_series  # noqa: F401

from agridatakit.config import get_settings
from agridatakit.markets import get_road_route
from agridatakit.markets.settings import OSRM_PUBLIC_DEMO_URL
from rice_mcp.server import create_mcp_server
from rice_mcp.web import create_web_app

OSRM_TABLE = re.compile(rf"^{re.escape(OSRM_PUBLIC_DEMO_URL)}/table/v1/driving/.*")
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sync_mandi_prices.py"


@pytest.fixture()
def client(markets_env):  # noqa: F811
    return TestClient(create_web_app())


def test_router_is_discovered_and_assumptions_are_listed(client):
    assert "rice_mcp.routers.markets" in client.app.state.router_plugins
    body = client.get("/api/markets/assumptions").json()
    names = {a["name"] for a in body["assumptions"]}
    assert {"transport_rate_inr_per_qtl_per_100km", "mandi_commission_pct", "handling_inr_per_qtl",
            "truck_speed_kmh", "spoilage_q10"} <= names
    assert "calibrated" in body["note"]


def test_trends_route_without_and_with_history(client):
    empty = client.get("/api/markets/prices/trends", params={"commodity": "Mango"}).json()
    assert empty["status"] == "partial" and empty["data"]["has_history"] is False
    assert client.get("/api/markets/prices/status").json()["rows"] == 0

    store_series(date.today() - timedelta(days=9), [4000.0 + 10 * i for i in range(10)])
    body = client.get("/api/markets/prices/trends", params={"commodity": "Mango", "market": "Nuzvid"}).json()
    assert body["status"] == "ok"
    market = body["data"]["markets"][0]
    assert market["latest"]["modal_price_inr_per_qtl"] == 4090.0 and market["latest"]["days_old"] == 0
    assert market["change_7d"]["change_inr_per_qtl"] == 70.0
    assert {"provenance", "confidence", "limitations", "warnings"} <= set(body)
    assert client.get("/api/markets/prices/trends", params={"commodity": "Mango", "horizon_days": 0}).status_code == 422


def test_sell_or_hold_route(client):
    ok = client.post(
        "/api/markets/sell-or-hold",
        json={"commodity": "Mango", "quantity_qtl": 10, "hold_days": 3, "price_today_inr_per_qtl": 4000,
              "price_scenarios_inr_per_qtl": {"up": 5000}},
    )
    assert ok.status_code == 200 and ok.json()["data"]["break_even"]["price_rise_needed_pct"] > 0
    no_price = client.post("/api/markets/sell-or-hold", json={"commodity": "Mango", "quantity_qtl": 10, "hold_days": 3})
    assert no_price.status_code == 400 and "No price for today" in no_price.json()["detail"]


@respx.mock
def test_route_and_routed_compare_routes(client):
    def table(request: httpx.Request) -> httpx.Response:
        n = str(request.url.path).count(";")
        return httpx.Response(200, json={
            "code": "Ok", "distances": [[0.0] + [50000.0] * n], "durations": [[0.0] + [3600.0] * n],
            "sources": [{"distance": 5.0}], "destinations": [{"distance": 5.0}] * (n + 1),
        })

    respx.get(OSRM_TABLE).mock(side_effect=table)
    route = client.get("/api/markets/route", params={"origin": "Nuzvid", "destination": "Vijayawada"}).json()
    assert route["data"]["distance_km_road"] == 50.0 and route["data"]["distance_source"] == "osrm"

    body = client.post(
        "/api/markets/compare-routed",
        json={"commodity": "Mango", "origin_location": "Nuzvid", "quantity_qtl": 30, "ambient_temp_c": 34,
              "mandi_commission_pct": 6.0},
    ).json()
    assert body["tool"] == "compare_markets_net_profit_routed"
    assert all(o["distance_source"] in ("osrm", "osrm_cached") for o in body["data"]["options"])
    assert all(o["price_source"] == "reference_placeholder" for o in body["data"]["options"])
    assert body["status"] == "partial" and any("placeholder" in w for w in body["warnings"])
    assert body["data"]["assumptions"]["mandi_commission_pct"] == 6.0
    bad = client.post("/api/markets/compare-routed", json={"commodity": "Mango", "origin_location": "Nuzvid", "truck_speed_kmh": -1})
    assert bad.status_code == 400


def test_load_sharing_routes(markets_env, monkeypatch):  # noqa: F811
    # Posting and cancelling need a farm or admin token (tests/test_final_fixes.py covers refusals).
    monkeypatch.setenv("RICE_API_AUTH_TOKEN", "admin-secret-for-tests")
    get_settings.cache_clear()
    client = TestClient(create_web_app(), headers={"Authorization": "Bearer admin-secret-for-tests"})
    day = (date.today() + timedelta(days=2)).isoformat()
    a = client.post("/api/markets/loads", json={
        "origin": "Nuzvid", "destination_market": "Vijayawada", "ship_date": day, "quantity_qtl": 20, "commodity": "Mango"})
    assert a.status_code == 200 and a.json()["owner_token"]
    b = client.post("/api/markets/loads", json={
        "origin_latitude": 16.75, "origin_longitude": 80.80, "destination_market": "vijayawada", "ship_date": day,
        "quantity_qtl": 60, "commodity": "Mango", "contact": "ask at the co-op", "share_contact": True}).json()
    matches = client.get(f"/api/markets/loads/{a.json()['load_id']}/matches", params={"truck_cost_inr": 8000}).json()
    assert [m["load_id"] for m in matches["matches"]] == [b["load_id"]]
    assert matches["matches"][0]["contact"] == "ask at the co-op"
    shares = {s["load"]: s["cost_share_inr"] for s in matches["cost_split_if_all_share"]["shares"]}
    assert shares == {a.json()["load_id"]: 2000, b["load_id"]: 6000}

    assert client.get("/api/markets/loads/unknown/matches").status_code == 404
    assert client.post(f"/api/markets/loads/{b['load_id']}/cancel", json={"owner_token": "nope"}).status_code == 403
    assert client.post(f"/api/markets/loads/{b['load_id']}/cancel", json={"owner_token": b["owner_token"]}).status_code == 200
    assert client.get(f"/api/markets/loads/{a.json()['load_id']}/matches").json()["matches"] == []
    past = client.post("/api/markets/loads", json={
        "origin": "Nuzvid", "destination_market": "Vijayawada", "ship_date": "2020-01-01", "quantity_qtl": 20, "commodity": "Mango"})
    assert past.status_code == 400
    split = client.post("/api/markets/loads/split-cost", json={"quantities_qtl": {"x": 1, "y": 3}, "truck_cost_inr": 400}).json()
    assert [s["cost_share_inr"] for s in split["shares"]] == [100, 300]


def test_directory_route(client):
    body = client.get("/api/markets/directory", params={"kind": "pack_house", "state": "Andhra Pradesh"}).json()
    assert body["data"]["matches"] == 6
    assert body["provenance"]["source_urls"] == ["https://agriexchange.apeda.gov.in/AgriDirectory/SProvider"]
    assert client.get("/api/markets/directory", params={"kind": "warehouse"}).status_code == 422


async def test_mcp_tools_registered_and_gated(markets_env, monkeypatch):  # noqa: F811
    stdio = {t.name for t in await create_mcp_server().list_tools()}
    public = {"get_mandi_price_trends", "sell_now_or_hold", "get_road_route", "compare_markets_net_profit_routed",
              "search_market_directory", "get_market_assumptions"}
    assert public | {"post_shared_load", "find_shared_loads"} <= stdio
    assert "compare_markets_net_profit" in stdio  # the original tool is untouched

    http = {t.name for t in await create_mcp_server(transport="streamable-http").list_tools()}
    assert public <= http and not ({"post_shared_load", "find_shared_loads"} & http)

    server = create_mcp_server()
    result = await server.call_tool("get_mandi_price_trends", {"commodity": "Mango"})
    payload = json.loads(result[0][0].text) if isinstance(result, tuple) else json.loads(result[0].text)
    assert payload["data"]["has_history"] is False
    result = await server.call_tool("sell_now_or_hold", {"commodity": "Mango", "quantity_qtl": 10, "hold_days": 3})
    payload = json.loads(result[0][0].text) if isinstance(result, tuple) else json.loads(result[0].text)
    assert payload["status"] == "error" and "No price for today" in payload["data"]["message"]


def _load_script():
    spec = importlib.util.spec_from_file_location("sync_mandi_prices", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sync_script_exit_codes(markets_env, capsys, tmp_path):  # noqa: F811
    script = _load_script()
    assert script.main(["sync", "--states", "Andhra Pradesh"]) == 2  # no API key configured
    assert "DATA_GOV_IN_API_KEY" in capsys.readouterr().err
    assert script.main(["status"]) == 0
    assert json.loads(capsys.readouterr().out)["rows"] == 0
    csv_path = tmp_path / "h.csv"
    csv_path.write_text(
        "state,district,market,commodity,variety,grade,arrival_date,min_price,max_price,modal_price\n"
        "Andhra Pradesh,Eluru,Nuzvid,Mango,Banganapalli,FAQ,01/05/2026,3000,4500,4000\n"
    )
    assert script.main(["import-prices", str(csv_path), "--source", "unit test"]) == 0
    assert json.loads(capsys.readouterr().out)["inserted"] == 1
    assert script.main(["import-directory", str(csv_path), "--kind", "buyer"]) == 2  # no source cited


@pytest.mark.live
async def test_live_osrm_nuzvid_to_vijayawada_and_hyderabad(markets_env):  # noqa: F811
    """Real call to the public OSRM demo server (2 requests, 1 s apart)."""
    vij = await get_road_route("Nuzvid", "Vijayawada")
    hyd = await get_road_route("Nuzvid", "Hyderabad")
    assert vij.data["distance_source"] == "osrm" and 35 <= vij.data["distance_km_road"] <= 60
    assert hyd.data["distance_source"] == "osrm" and 250 <= hyd.data["distance_km_road"] <= 350
    assert hyd.data["car_duration_hours_osrm"] > 2
    again = await get_road_route("Nuzvid", "Hyderabad")
    assert again.data["distance_source"] == "osrm_cached"
