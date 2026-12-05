"""Markets workstream: sell-or-hold arithmetic, OSRM routing (mocked), routed market comparison."""

from __future__ import annotations

import re
from datetime import date

import httpx
import pytest
import respx
from test_markets_ws_helpers import agmarknet_record, markets_env, store_series  # noqa: F401

from agridatakit.geo import estimate_road_distance_km
from agridatakit.intelligence.economics import compare_markets_net_profit
from agridatakit.markets import (
    compare_markets_net_profit_routed,
    describe_assumptions,
    get_road_route,
    resolve_assumptions,
    route_one_to_many,
    sell_now_or_hold,
)
from agridatakit.markets.assumptions import spoilage_loss_pct
from agridatakit.markets.price_store import upsert_many
from agridatakit.markets.settings import OSRM_PUBLIC_DEMO_URL, get_market_settings

pytestmark = pytest.mark.usefixtures("markets_env")

OSRM_TABLE = re.compile(rf"^{re.escape(OSRM_PUBLIC_DEMO_URL)}/table/v1/driving/.*")
NUZVID = (16.788, 80.846)
VIJAYAWADA = (16.5062, 80.648)
HYDERABAD = (17.385, 78.4867)


def osrm_table(distances_m: list[float | None], durations_s: list[float | None]) -> dict:
    """Response shape of OSRM /table with sources=0&annotations=distance,duration."""
    n = len(distances_m)
    return {
        "code": "Ok",
        "distances": [[0.0, *distances_m]],
        "durations": [[0.0, *durations_s]],
        "sources": [{"location": [80.846, 16.788], "distance": 13.8, "name": ""}],
        "destinations": [{"location": [0, 0], "distance": 10.0, "name": ""} for _ in range(n + 1)],
    }


# ---------------------------------------------------------------- assumptions


def test_assumptions_default_to_the_existing_constants_and_are_overridable(monkeypatch):
    a = resolve_assumptions()
    assert (a.transport_rate_inr_per_qtl_per_100km, a.mandi_commission_pct, a.handling_inr_per_qtl) == (115.0, 4.0, 45.0)
    assert (a.truck_speed_kmh, a.loading_wait_hours, a.spoilage_q10, a.calibrated) == (42.0, 3.0, 2.0, False)
    b = resolve_assumptions(mandi_commission_pct=6.0, truck_speed_kmh=None)
    assert b.mandi_commission_pct == 6.0 and b.overridden_in_this_call == ["mandi_commission_pct"]
    with pytest.raises(ValueError):
        resolve_assumptions(truck_speed_kmh=0)
    monkeypatch.setenv("RICE_MARKETS_HANDLING_INR_PER_QTL", "60")
    get_market_settings.cache_clear()
    assert resolve_assumptions().handling_inr_per_qtl == 60.0
    described = describe_assumptions()
    assert "calibrated" in described["note"] and all(x["calibrated"] is False for x in described["assumptions"])


def test_spoilage_formula_q10():
    a = resolve_assumptions()
    assert spoilage_loss_pct(8.0, 30.0, 2.0, a) == pytest.approx(16.0)
    assert spoilage_loss_pct(8.0, 40.0, 1.0, a) == pytest.approx(16.0)  # doubles per +10 °C
    assert spoilage_loss_pct(8.0, 40.0, 30.0, a) == 85.0  # capped


# ---------------------------------------------------------------- sell now or hold


def test_sell_or_hold_arithmetic_and_break_even():
    env = sell_now_or_hold(
        "Mango", quantity_qtl=10, hold_days=4, days_since_harvest=0, storage="cold",
        storage_cost_inr_per_qtl_per_day=5.0, price_today_inr_per_qtl=4000.0,
        price_scenarios_inr_per_qtl={"flat": 4000.0, "up": 5000.0},
        ambient_temp_c=30.0, storage_temp_c=30.0, spoilage_rate_pct_per_day_30c=2.5,
        mandi_commission_pct=5.0, handling_inr_per_qtl=50.0,
    )
    d = env.data
    # today: 10 qtl × 4000 × 0.95 − 10 × 50 = 37,500
    assert d["sell_today"]["net_value_inr"] == 37500
    # after 4 days at 2.5 %/day: 10 % lost -> 9 qtl; storage 10 × 5 × 4 = 200
    assert d["hold"]["loss_by_then_pct"] == 10.0 and d["hold"]["sellable_qtl"] == 9.0
    assert d["hold"]["storage_cost_total_inr"] == 200
    # break-even: (37,500 + 500 + 200) / (9 × 0.95) = 4467.84
    assert d["break_even"]["price_after_hold_inr_per_qtl"] == 4467.84
    assert d["break_even"]["price_rise_needed_pct"] == 11.7
    by_name = {s["scenario"]: s for s in d["scenarios"]}
    assert by_name["flat"]["net_value_after_hold_inr"] == 9 * 4000 * 0.95 - 500 - 200
    assert by_name["flat"]["outcome"] == "selling today pays more"
    assert by_name["up"]["outcome"] == "holding pays more"
    assert env.provenance.data_mode == "computed_from_user_input"
    assert any("not a prediction" in x for x in env.limitations)
    assert d["assumptions"]["calibrated"] is False


def test_sell_or_hold_never_assumes_a_price_or_a_cold_storage_rate():
    with pytest.raises(ValueError, match="No price for today"):
        sell_now_or_hold("Mango", 10, hold_days=3)
    with pytest.raises(ValueError, match="storage_cost_inr_per_qtl_per_day"):
        sell_now_or_hold("Mango", 10, hold_days=3, storage="cold", price_today_inr_per_qtl=4000)
    env = sell_now_or_hold("Mango", 10, hold_days=3, price_today_inr_per_qtl=4000)
    assert env.data["scenarios"] == [] and env.data["break_even"]["price_rise_needed_pct"] > 0


def test_sell_or_hold_uses_stored_range_and_labels_it():
    start = date(2026, 5, 1)
    store_series(start, [4000.0, 4200.0, 3800.0, 4400.0, 4100.0, 4300.0])
    env = sell_now_or_hold("Mango", 10, hold_days=3, market="Nuzvid", today=date(2026, 5, 7))
    d = env.data
    assert d["sell_today"]["price_inr_per_qtl"] == 4300.0 and "2026-05-06" in d["sell_today"]["price_source"]
    assert [s["scenario"] for s in d["scenarios"]] == ["stored_30d_low", "stored_30d_median", "stored_30d_high"]
    assert [s["price_after_hold_inr_per_qtl"] for s in d["scenarios"]] == [3800.0, 4150.0, 4400.0]
    assert "not a forecast" in d["scenario_source"] and env.provenance.data_mode == "hybrid"
    with pytest.raises(ValueError, match="days old"):
        sell_now_or_hold("Mango", 10, hold_days=3, market="Nuzvid", today=date(2026, 6, 30))


def test_sell_or_hold_warns_beyond_shelf_life():
    env = sell_now_or_hold("Mango", 10, hold_days=20, price_today_inr_per_qtl=4000, ambient_temp_c=35)
    assert any("shelf life" in w for w in env.warnings)
    assert any("cap" in w for w in env.warnings)


# ---------------------------------------------------------------- routing


@respx.mock
async def test_route_uses_osrm_then_cache_and_sends_a_user_agent():
    route = respx.get(OSRM_TABLE).mock(return_value=httpx.Response(200, json=osrm_table([44175.3, 298619.7], [2593.6, 14101.7])))
    legs = await route_one_to_many(NUZVID, [VIJAYAWADA, HYDERABAD])
    assert [(leg.distance_km, leg.source) for leg in legs] == [(44.2, "osrm"), (298.6, "osrm")]
    assert legs[1].car_duration_hours == 3.92
    request = route.calls[0].request
    assert "rice" in request.headers["user-agent"]
    assert "80.846000,16.788000;80.648000,16.506200;78.486700,17.385000" in str(request.url)  # lon,lat order
    again = await route_one_to_many(NUZVID, [HYDERABAD, VIJAYAWADA])
    assert [(leg.distance_km, leg.source) for leg in again] == [(298.6, "osrm_cached"), (44.2, "osrm_cached")]
    assert route.call_count == 1


@respx.mock
async def test_route_falls_back_to_flagged_estimate_when_osrm_fails():
    respx.get(OSRM_TABLE).mock(return_value=httpx.Response(503))
    env = await get_road_route("Nuzvid", "Hyderabad")
    assert env.status == "partial" and env.provenance.data_mode == "reference_fallback"
    assert env.data["distance_source"] == "estimate_straight_line_x1.28"
    assert env.data["distance_km_road"] == estimate_road_distance_km(*NUZVID, *HYDERABAD)
    assert "routing server unavailable" in env.data["fallback_reason"]
    assert any("estimate" in w for w in env.warnings)


@respx.mock
async def test_route_with_no_road_found_and_unsnapped_point():
    payload = osrm_table([None, 50000.0], [None, 3600.0])
    payload["destinations"][2]["distance"] = 5000.0  # 5 km from any mapped road
    respx.get(OSRM_TABLE).mock(return_value=httpx.Response(200, json=payload))
    legs = await route_one_to_many(NUZVID, [VIJAYAWADA, HYDERABAD])
    assert legs[0].source == "estimate_straight_line_x1.28" and "no road route" in legs[0].fallback_reason
    assert legs[1].source == "osrm" and legs[1].snapped_far_from_road_m == 5000.0


@respx.mock
async def test_get_road_route_reports_truck_time_from_assumed_speed():
    respx.get(OSRM_TABLE).mock(return_value=httpx.Response(200, json=osrm_table([84000.0], [5400.0])))
    env = await get_road_route("Nuzvid", "Vijayawada", truck_speed_kmh=42.0)
    assert env.status == "ok" and env.data["distance_km_road"] == 84.0
    assert env.data["truck_hours_estimated"] == 2.0 and env.data["car_duration_hours_osrm"] == 1.5
    assert "OpenStreetMap" in env.provenance.attribution


async def test_routing_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("RICE_MARKETS_OSRM_ENABLED", "0")
    get_market_settings.cache_clear()
    legs = await route_one_to_many(NUZVID, [VIJAYAWADA])  # would raise in respx/offline if it called out
    assert legs[0].source == "estimate_straight_line_x1.28" and legs[0].fallback_reason == "routing disabled"


# ---------------------------------------------------------------- routed comparison


async def test_routed_compare_matches_the_existing_function_when_distances_are_the_same():
    """Compatibility: with routing off (same straight-line estimate) and the same reference prices,
    every shared number equals compare_markets_net_profit's."""
    old = await compare_markets_net_profit("Mango", "Nuzvid", quantity_qtl=30, ambient_temp_c=34.0)
    new = await compare_markets_net_profit_routed(
        "Mango", "Nuzvid", quantity_qtl=30, ambient_temp_c=34.0, use_routing=False, use_stored_prices=False
    )
    assert new.data.best_market == old.data.best_market
    assert new.data.spoilage_risk_level == old.data.spoilage_risk_level
    assert new.data.net_gain_vs_nearest_inr == old.data.net_gain_vs_nearest_inr
    assert len(new.data.options) == len(old.data.options) > 3
    shared = set(type(old.data.options[0]).model_fields) - {"recommendation_note"}
    for mine, theirs in zip(new.data.options, old.data.options, strict=True):
        assert mine.model_dump(include=shared) == theirs.model_dump(include=shared)
        assert mine.distance_source == "estimate_straight_line_x1.28"
        assert mine.price_source == "reference_placeholder"
    assert new.status == "partial" and new.confidence.level == "low"
    assert any("placeholder" in w for w in new.warnings)
    assert any("straight-line estimates" in w for w in new.warnings)


@respx.mock
async def test_routed_compare_uses_stored_prices_and_routed_distances():
    today = date(2026, 5, 10)
    upsert_many(
        [
            agmarknet_record(today, 4000, market="Nuzvid", district="Eluru"),
            agmarknet_record(today, 5000, market="Vijayawada", district="NTR"),
            agmarknet_record(today, 5200, market="Hyderabad", district="Hyderabad", state="Telangana"),
            agmarknet_record(today, 9999, market="Zzunknownyard", district="Qqnowhere"),
        ],
        source="test",
    )
    def table(request: httpx.Request) -> httpx.Response:
        coords = str(request.url.path).rsplit("/", 1)[-1].split(";")[1:]
        km = {"80.846000,16.788000": 0.0, "80.648000,16.506200": 44.0, "78.486700,17.385000": 300.0}
        return httpx.Response(200, json=osrm_table([km[c] * 1000 for c in coords], [km[c] * 60 for c in coords]))

    respx.get(OSRM_TABLE).mock(side_effect=table)
    env = await compare_markets_net_profit_routed(
        "Mango", "Nuzvid", quantity_qtl=10, days_since_harvest=0.0, ambient_temp_c=30.0,
        geocode_markets=False, today=today, spoilage_rate_pct_per_day_30c=2.4,
        transport_rate_inr_per_qtl_per_100km=100.0, mandi_commission_pct=5.0, handling_inr_per_qtl=50.0,
        truck_speed_kmh=50.0, loading_wait_hours=0.0,
    )
    assert env.status == "ok"
    by_market = {o.market: o for o in env.data.options}
    assert set(by_market) == {"Nuzvid", "Vijayawada", "Hyderabad"}
    assert env.data.skipped_markets == [
        {"market": "Zzunknownyard", "district": "Qqnowhere", "state": "Andhra Pradesh", "reason": "could not locate the market"}
    ]
    hyd = by_market["Hyderabad"]
    assert (hyd.distance_km_road, hyd.distance_source, hyd.price_source, hyd.price_date) == (
        300.0, "osrm", "stored_agmarknet", "2026-05-10",
    )
    # 300 km at 50 km/h = 6 h = 0.25 day × 2.4 %/day = 0.6 % loss -> 9.94 qtl × 5200 = 51,688
    assert hyd.estimated_transit_hours == 6.0 and hyd.spoilage_loss_pct == 0.6
    assert hyd.sellable_quantity_qtl == 9.94 and hyd.gross_revenue_inr == 51688
    assert hyd.transport_cost_inr == 3000  # 10 qtl × 300 km × ₹100 per 100 km
    assert hyd.mandi_commission_and_handling_inr == round(51688 * 0.05 + 500)
    assert hyd.net_realization_inr == 51688 - 3000 - round(51688 * 0.05 + 500)
    # Vijayawada: 44 km, 10 qtl × 5000 nearly intact, ₹440 freight -> higher net than Hyderabad
    assert env.data.best_market == "Vijayawada"
    assert by_market["Vijayawada"].net_realization_inr > hyd.net_realization_inr
    assert env.data.assumptions["overridden_in_this_call"] == [
        "handling_inr_per_qtl", "loading_wait_hours", "mandi_commission_pct",
        "transport_rate_inr_per_qtl_per_100km", "truck_speed_kmh",
    ]
    assert env.data.routing_summary == {"routed": 3, "estimated": 0}
    assert any("calibrated" in x for x in env.limitations)


async def test_routed_compare_ignores_stale_stored_prices():
    upsert_many([agmarknet_record(date(2026, 1, 1), 4000, market="Nuzvid")], source="test")
    env = await compare_markets_net_profit_routed(
        "Mango", "Nuzvid", ambient_temp_c=30.0, use_routing=False, today=date(2026, 5, 10)
    )
    assert env.data.price_summary == {"reference_placeholder": len(env.data.options)}
