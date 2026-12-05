"""FAO-56 chapter 8 soil-water balance: maths checked against the worked examples in FAO-56
(Examples 36, 37, 38 at https://www.fao.org/3/x0490e/x0490e0e.htm), plus the tool with mocked weather."""

from __future__ import annotations

from datetime import date, timedelta

import httpx
import pytest
import respx

from agridatakit.cache import get_cache
from agridatakit.connectors.open_meteo import FORECAST_URL
from agridatakit.intelligence.water_balance import (
    FAO56_TABLE19,
    FAO56_TABLE22,
    FIELD_APPLICATION_EFFICIENCY,
    DayWater,
    adjust_depletion_fraction,
    get_soil_water_balance,
    plan_irrigations,
    readily_available_water,
    resolve_soil_class,
    root_depth_for_stage,
    simulate_root_zone,
    stress_coefficient,
    total_available_water,
)
from agridatakit.intelligence.yield_estimate import (
    FAO56_TABLE24_KY,
    estimate_water_stress_yield_loss,
    relative_yield_loss,
)


@pytest.fixture(autouse=True)
def clear_cache():
    get_cache().clear()
    yield
    get_cache().clear()


def test_fao56_example_36_taw_and_raw():
    # Example 36: onion (Zr 0.4, p 0.30), tomato (0.8, 0.40), maize (1.2, 0.55) on
    # loamy sand (90 mm/m), silt (170 mm/m), silty clay (120 mm/m).
    expected = {
        ("onion", 90): (36, 11), ("onion", 170): (68, 20), ("onion", 120): (48, 14),
        ("tomato", 90): (72, 29), ("tomato", 170): (136, 54), ("tomato", 120): (96, 38),
        ("maize", 90): (108, 59), ("maize", 170): (204, 112), ("maize", 120): (144, 79),
    }
    crops = {"onion": (0.4, 0.30), "tomato": (0.8, 0.40), "maize": (1.2, 0.55)}
    for (crop, aw), (taw_exp, raw_exp) in expected.items():
        zr, p = crops[crop]
        taw = total_available_water(aw, zr)
        assert round(taw) == taw_exp
        assert abs(readily_available_water(taw, p) - raw_exp) <= 0.5
    # the p values in the example are the Table 22 values this module stores
    assert FAO56_TABLE22["onion"].p == 0.30
    assert FAO56_TABLE22["tomato"].p == 0.40
    assert FAO56_TABLE22["maize"].p == 0.55
    # loamy sand: the example's 0.15 - 0.06 = 90 mm/m is the midpoint this module uses
    assert FAO56_TABLE19["loamy sand"].available_mid_mm_per_m == 90.0


def test_fao56_example_37_water_stress_table():
    # Tomato, Zr 0.8 m, p 0.40, silty soil FC 0.32 / WP 0.12, initial depletion 55 mm,
    # ET0 5 mm/day, Kc 1.2, no rain or irrigation for 10 days.
    taw = total_available_water(1000 * (0.32 - 0.12), 0.8)
    assert taw == pytest.approx(160.0)
    assert readily_available_water(taw, 0.40) == pytest.approx(64.0)
    days = [DayWater(f"day{i}", 5.0, 1.2) for i in range(1, 11)]
    rows = simulate_root_zone(days, taw, 0.40, 55.0, adjust_p=False)
    ks_expected = [1.00, 1.00, 0.97, 0.91, 0.85, 0.80, 0.75, 0.70, 0.66, 0.62]
    etc_adj_expected = [6.0, 6.0, 5.8, 5.4, 5.1, 4.8, 4.5, 4.2, 3.9, 3.7]
    dr_end_expected = [61.0, 67.0, 72.8, 78.3, 83.4, 88.2, 92.6, 96.9, 100.8, 104.5]
    for row, ks, etc_adj, dr_end in zip(rows, ks_expected, etc_adj_expected, dr_end_expected, strict=True):
        assert row["etc_mm"] == pytest.approx(6.0)
        assert row["ks"] == pytest.approx(ks, abs=0.006)
        assert row["etc_adj_mm"] == pytest.approx(etc_adj, abs=0.06)
        assert row["depletion_end_mm"] == pytest.approx(dr_end, abs=0.11)


def test_fao56_example_38_irrigation_scheduling_table():
    # Example 38 (ET0, ETc, rain and irrigation per day are given in its table; Ks stays 1).
    et0 = [4.5, 5.0, 3.9, 4.2, 4.8, 2.7, 5.8, 5.1, 4.7, 5.2]
    etc = [5.5, 6.1, 4.0, 2.9, 2.5, 2.7, 4.7, 2.8, 2.2, 6.3]
    rain = [0, 0, 0, 0, 0, 6, 0, 0, 0, 0]
    irrigation = [40, 0, 0, 0, 0, 0, 0, 0, 0, 27]
    dr_end_expected = [5, 12, 16, 18, 21, 18, 22, 25, 27, 6]
    days = [
        DayWater(f"day{i + 1}", et0[i], etc[i] / et0[i], rain[i], irrigation[i]) for i in range(10)
    ]
    # The example grows the root zone from 0.30 m (RAW 23 mm, the starting depletion) to 0.35 m
    # (RAW 27 mm) and never lets depletion pass RAW, so Ks = 1 throughout. A fixed 0.35 m root
    # zone (TAW = 130 x 0.35 = 45.5 mm) reproduces its depletion column.
    rows = simulate_root_zone(days, 45.5, 0.6, 23.0, adjust_p=False)
    assert rows[0]["deep_percolation_mm"] == pytest.approx(17.0)  # 40 mm on a 23 mm deficit
    assert rows[5]["depletion_start_mm"] == pytest.approx(15.0, abs=0.6)  # 21 - 6 mm rain
    for row, expected in zip(rows, dr_end_expected, strict=True):
        assert row["ks"] == 1.0
        assert row["depletion_end_mm"] == pytest.approx(expected, abs=1.0)  # table rounds to mm


def test_p_adjustment_and_stress_coefficient_limits():
    assert adjust_depletion_fraction(0.5, 5.0) == pytest.approx(0.5)
    assert adjust_depletion_fraction(0.5, 8.0) == pytest.approx(0.38)
    assert adjust_depletion_fraction(0.5, 2.0) == pytest.approx(0.62)
    assert adjust_depletion_fraction(0.2, 10.0) == 0.1  # lower limit
    assert adjust_depletion_fraction(0.7, 0.0) == 0.8  # upper limit
    assert stress_coefficient(10, 100, 0.5) == 1.0
    assert stress_coefficient(75, 100, 0.5) == pytest.approx(0.5)
    assert stress_coefficient(100, 100, 0.5) == 0.0


def test_depletion_stays_within_zero_and_taw_and_small_rain_is_ignored():
    days = [DayWater("d1", 6.0, 1.0, rain_mm=1.0), DayWater("d2", 6.0, 1.0, rain_mm=80.0)] + [
        DayWater(f"d{i}", 6.0, 1.0) for i in range(3, 60)
    ]
    rows = simulate_root_zone(days, 50.0, 0.5, 20.0)
    assert rows[0]["rain_counted_mm"] == 0.0  # 1 mm < 0.2 x ET0
    assert rows[1]["depletion_start_mm"] == 0.0 and rows[1]["deep_percolation_mm"] > 0
    assert all(0.0 <= r["depletion_end_mm"] <= 50.0 for r in rows)
    assert rows[-1]["depletion_end_mm"] == pytest.approx(50.0, abs=0.5)  # dries out to TAW, Ks -> 0


def test_schedule_irrigates_when_raw_is_used_up_and_refills():
    days = [DayWater(f"d{i}", 5.0, 1.0) for i in range(1, 15)]
    plan = plan_irrigations(days, 100.0, 0.5, 30.0)
    first = next(i for i, r in enumerate(plan) if r["irrigate"])
    assert plan[first]["recommended_net_irrigation_mm"] == pytest.approx(50.0, abs=5.0)
    assert plan[first]["depletion_start_mm"] == 0.0
    assert all(r["ks"] == 1.0 for r in plan)  # the plan never lets the crop go into stress
    assert not plan[0]["irrigate"]


def test_soil_table_lookup_and_heuristic_mapping():
    soil, warning = resolve_soil_class("Sandy Loam")
    assert soil.name == "Sandy loam" and warning is None
    assert soil.available_range_mm_per_m == (110.0, 150.0)
    mapped, warning = resolve_soil_class("Clay Loam")
    assert mapped.name == "Silt clay loam" and "heuristic" in warning
    with pytest.raises(ValueError):
        resolve_soil_class("moon dust")
    zr, basis = root_depth_for_stage(FAO56_TABLE22["groundnut"], "mid")
    assert zr == 0.5 and "smaller" in basis
    assert root_depth_for_stage(FAO56_TABLE22["groundnut"], "initial")[0] == 0.20
    assert root_depth_for_stage(FAO56_TABLE22["banana"], "initial")[0] == 0.5  # perennial
    assert FIELD_APPLICATION_EFFICIENCY == {
        "drip": 0.90, "sprinkler": 0.75, "furrow": 0.60, "flood": 0.60, "basin": 0.60, "border": 0.60,
    }


def _mock_daily(past_days: int = 30, et0: float = 5.0, rain: dict[int, float] | None = None) -> dict:
    start = date(2026, 3, 1)
    n = past_days + 7
    times = [(start + timedelta(days=i)).isoformat() for i in range(n)]
    rains = [0.0] * n
    for idx, mm in (rain or {}).items():
        rains[idx] = mm
    return {
        "latitude": 16.79,
        "longitude": 80.85,
        "timezone": "Asia/Kolkata",
        "daily": {"time": times, "et0_fao_evapotranspiration": [et0] * n, "precipitation_sum": rains},
    }


@respx.mock
async def test_water_balance_tool_with_mocked_weather():
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=_mock_daily()))
    env = await get_soil_water_balance(
        crop="groundnut",
        location="Nuzvid",
        growth_stage="mid",
        soil_texture="sandy loam",
        irrigation_events=[{"date": "2026-03-30", "mm": 100}],  # last past day, sprinkler
        irrigation_method="sprinkler",
        area_acres=2.0,
        history_days=30,
    )
    d = env.data
    assert env.tool == "get_soil_water_balance" and env.status == "ok"
    assert d["as_of_date"] == "2026-03-31"
    assert d["taw_mm"] == 65.0  # 130 mm/m (Table 19 sandy loam midpoint) x 0.5 m (Table 22)
    assert d["parameters"]["taw_range_mm"] == [55.0, 75.0]
    # 100 mm x 0.75 refilled the root zone on the last day, then one day of ETc = 1.15 x 5
    assert d["depletion_today_mm"] == pytest.approx(5.75, abs=0.06)
    assert d["initial_state_sensitivity"]["spread_mm"] == 0.0
    assert d["days_until_raw_exhausted"] is not None and 3 <= d["days_until_raw_exhausted"] <= 6
    assert len(d["schedule_7_days"]) == 7
    irrigated = [s for s in d["schedule_7_days"] if s["irrigate"]]
    assert irrigated and irrigated[0]["irrigation_gross_mm"] == pytest.approx(irrigated[0]["irrigation_net_mm"] / 0.75, abs=0.1)
    assert irrigated[0]["irrigation_litres_for_area"] == pytest.approx(irrigated[0]["irrigation_gross_mm"] * 4046.86 * 2, rel=0.01)
    assert "https://www.fao.org/3/x0490e/x0490e0e.htm" in env.provenance.source_urls
    assert any("not logged" in text for text in env.limitations)


@respx.mock
async def test_water_balance_unknown_start_is_reported_not_hidden():
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=_mock_daily(et0=1.0)))
    env = await get_soil_water_balance(crop="cotton", location="Nuzvid", soil_texture="clay", history_days=30)
    d = env.data
    assert d["initial_state_sensitivity"]["spread_mm"] > 5.0
    assert any("unknown" in w for w in env.warnings)
    assert env.confidence.level == "low"


async def test_water_balance_refuses_to_guess_for_mango_and_bad_inputs():
    with pytest.raises(ValueError, match="FAO-56 Table 22 has no rooting depth"):
        await get_soil_water_balance(crop="mango", location="Nuzvid", soil_texture="loam")
    with pytest.raises(ValueError, match="Unknown crop"):
        await get_soil_water_balance(crop="unobtainium", location="Nuzvid")
    with pytest.raises(ValueError, match="irrigation event"):
        await get_soil_water_balance(
            crop="maize", location="Nuzvid", soil_texture="loam", irrigation_events=[{"day": "x"}]
        )


@respx.mock
async def test_mango_runs_when_caller_gives_root_depth_and_p_and_paddy_warns():
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=_mock_daily()))
    env = await get_soil_water_balance(
        crop="mango", location="Nuzvid", soil_texture="red loam", root_depth_m=1.0, depletion_fraction_p=0.5,
        history_days=30,
    )
    assert env.data["parameters"]["root_depth_basis"] == "given by caller"
    assert any("heuristic" in w for w in env.warnings)  # 'red loam' is not a Table 19 class
    assert any("Kc for Mango" in w for w in env.warnings)
    paddy = await get_soil_water_balance(crop="paddy", location="Nuzvid", soil_texture="clay", history_days=30)
    assert any("ponded" in w for w in paddy.warnings)


def test_yield_response_equation_and_ky_table():
    # 1 - Ya/Ym = Ky (1 - ETa/ETc)
    assert relative_yield_loss(1.25, 300, 400) == pytest.approx(0.3125)
    assert relative_yield_loss(0.7, 400, 400) == 0.0
    assert relative_yield_loss(1.2, 0, 400) == 1.0  # capped
    assert relative_yield_loss(1.0, 500, 400) == 0.0  # ETa cannot exceed ETc
    # FAO-56 Table 24 values
    assert FAO56_TABLE24_KY["maize"][:2] == (1.25, 1.25)
    assert FAO56_TABLE24_KY["groundnut"][:2] == (0.70, 0.70)
    assert FAO56_TABLE24_KY["banana"][:2] == (1.2, 1.35)
    assert FAO56_TABLE24_KY["cotton"][0] == 0.85 and FAO56_TABLE24_KY["tomato"][0] == 1.05
    assert "paddy" not in FAO56_TABLE24_KY and "mango" not in FAO56_TABLE24_KY


async def test_yield_loss_tool_user_inputs_and_missing_ky():
    env = await estimate_water_stress_yield_loss("banana", eta_mm=900, etc_mm=1000)
    assert env.data["expected_yield_loss_pct_range"] == [12.0, 13.5]
    assert "Not a yield forecast" in env.data["what_this_is"]
    assert any("not a yield forecast" in text for text in env.limitations)
    paddy = await estimate_water_stress_yield_loss("paddy", eta_mm=900, etc_mm=1000)
    assert paddy.status == "partial" and paddy.data["available"] is False
    assert "not available" in paddy.data["message"]
    with pytest.raises(ValueError):
        await estimate_water_stress_yield_loss("maize", eta_mm=100)


@respx.mock
async def test_yield_loss_tool_from_water_balance():
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=_mock_daily(past_days=60)))
    env = await estimate_water_stress_yield_loss(
        "maize", location="Nuzvid", soil_texture="loam", history_days=60, initial_depletion_mm=0
    )
    d = env.data
    assert d["eta_mm"] < d["etc_mm"]  # 60 dry days: the crop runs into stress
    assert d["expected_yield_loss_pct"] == pytest.approx(125.0 * (1 - d["eta_mm"] / d["etc_mm"]), abs=0.2)
    assert d["water_balance"]["stress_days"] > 0
    assert env.confidence.level == "low"
