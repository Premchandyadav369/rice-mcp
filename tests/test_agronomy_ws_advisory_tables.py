"""Crop calendar, pest-risk rules, orchard fertilizer and cropping-system lookup tables."""

from __future__ import annotations

from datetime import date

import httpx
import pytest
import respx

from agridatakit.cache import get_cache
from agridatakit.connectors.open_meteo import FORECAST_URL
from agridatakit.intelligence.crop_calendar import (
    CRIDA_SOWING_WINDOWS,
    assess_sowing_rain,
    get_crop_calendar,
    harvest_window,
)
from agridatakit.intelligence.orchard import (
    coconut_dose_per_palm,
    get_orchard_fertilizer,
    mango_dose_per_tree,
)
from agridatakit.intelligence.pest_risk import (
    PEST_RULES,
    get_pest_disease_risk,
    late_blight_rule,
    mango_anthracnose_rule,
    mango_powdery_mildew_rule,
    rice_blast_rule,
)
from agridatakit.intelligence.rotation import ADVICE, get_cropping_system_advice, lookup_advice


@pytest.fixture(autouse=True)
def clear_cache():
    get_cache().clear()
    yield
    get_cache().clear()


# ----------------------------------------------------------------------------- crop calendar


def test_sowing_windows_match_crida_krishna_table():
    krishna = {(w.source_column, w.season, w.water): w for w in CRIDA_SOWING_WINDOWS["Krishna"]}
    paddy = krishna[("Paddy", "kharif", "irrigated")]
    assert (paddy.start, paddy.end) == ((6, 1), (7, 31))
    assert paddy.contains(date(2026, 6, 20)) and not paddy.contains(date(2026, 8, 1))
    rabi = krishna[("Paddy", "rabi", "irrigated")]  # December 2nd fortnight - January 1st fortnight
    assert rabi.contains(date(2026, 12, 20)) and rabi.contains(date(2027, 1, 10))
    assert not rabi.contains(date(2026, 12, 5))
    assert rabi.next_start(date(2026, 12, 5)) == date(2026, 12, 16)
    gnut = krishna[("Groundnut", "rabi", "rainfed")]
    assert (gnut.start, gnut.end) == ((10, 16), (11, 15))


async def test_crop_calendar_district_table_harvest_and_missing_crop():
    env = await get_crop_calendar("paddy", district="Krishna", sowing_date="2026-06-20", today="2026-07-01")
    d = env.data
    assert env.status == "ok" and d["sowing_window_available"] is True
    texts = {w["window_text"] for w in d["sowing_windows"]}
    assert "June 1st fortnight - July 2nd fortnight" in texts
    kharif = next(w for w in d["sowing_windows"] if w["season"] == "kharif")
    assert kharif["open_today"] is True and kharif["sowing_date_inside_window"] is True
    assert kharif["source_url"].endswith("/CP/AndhraPradesh/Krishna.pdf")
    assert d["harvest"]["earliest_harvest_date"] == "2026-10-13"  # + 115 days
    assert d["harvest"]["latest_harvest_date"] == "2026-11-17"  # + 150 days
    assert d["sowing_rain_check"] is None  # no location given, so no weather call

    missing = await get_crop_calendar("mango", district="Krishna", sowing_date="2020-07-01")
    assert missing.status == "partial"
    assert missing.data["sowing_window_available"] is False
    assert "Sowing window not available for this crop" in missing.data["message"]
    assert missing.data["harvest"]["available"] is False

    tomato = await get_crop_calendar("tomato", district="Guntur")
    assert tomato.data["sowing_windows"] == [] and "not available" in tomato.data["message"]


async def test_crop_calendar_new_district_and_state_level_fallback():
    eluru = await get_crop_calendar("cotton", district="Eluru", water_source="rainfed")
    assert eluru.data["district_table_used"].endswith("Krishna district")
    assert any("formed in 2022" in w for w in eluru.warnings)
    chickpea = await get_crop_calendar("chickpea", district="Krishna")
    assert chickpea.data["sowing_windows"][0]["window_text"].startswith("Dates of Sowings from October 15th")
    assert any("state-level" in w for w in chickpea.warnings)
    with pytest.raises(ValueError):
        await get_crop_calendar("paddy", district="Krishna", water_source="canal")
    with pytest.raises(ValueError):
        await get_crop_calendar("paddy", district="Krishna", sowing_date="20-06-2026")


def test_harvest_window_and_sowing_rain_rule():
    assert harvest_window(date(2026, 7, 1), 100, 120) == (date(2026, 10, 9), date(2026, 10, 29))
    got = assess_sowing_rain([0, 0, 10, 20, 25, 0, 0], [0, 0, 0, 0, 0, 0, 0], soil="light")
    assert got["status"] == "received" and got["threshold_mm"] == 50.0
    assert assess_sowing_rain([0, 0, 10, 20, 25, 0, 0], [0] * 7, soil="heavy")["status"] == "not_received"
    soon = assess_sowing_rain([0] * 7 + [5], [30, 20, 0, 0, 0, 40, 0])
    assert soon["status"] == "expected_soon" and soon["rain_forecast_next_5_days_mm"] == 50.0
    assert assess_sowing_rain([60] + [0] * 7, [0] * 7)["status"] == "not_received"  # older than 7 days
    with pytest.raises(ValueError):
        assess_sowing_rain([1], [1], soil="sandy")


@respx.mock
async def test_crop_calendar_rain_check_with_mocked_weather():
    times = [f"2026-06-{d:02d}" for d in range(1, 22)]
    rain = [0.0] * 9 + [30.0, 25.0, 5.0, 0.0, 0.0] + [0.0] * 7
    respx.get(FORECAST_URL).mock(
        return_value=httpx.Response(
            200,
            json={"daily": {"time": times, "et0_fao_evapotranspiration": [5.0] * 21, "precipitation_sum": rain}},
        )
    )
    env = await get_crop_calendar("maize", location="Nuzvid", water_source="rainfed", today="2026-06-15")
    check = env.data["sowing_rain_check"]
    assert check["status"] == "received" and check["rain_last_7_days_mm"] == 60.0
    assert "more than 50 mm" in check["rules"]["andhra_pradesh_maize"]


# ----------------------------------------------------------------------------- pest risk


def _hours(days: int, temp, rh, rain=lambda d, h: 0.0) -> list[dict]:
    return [
        {"time": f"2026-08-{d + 1:02d}T{h:02d}:00", "temp_c": float(temp(d, h)), "rh_pct": float(rh(d, h)), "rain_mm": float(rain(d, h))}
        for d in range(days)
        for h in range(24)
    ]


def test_rice_blast_rule_levels():
    humid_warm = _hours(7, lambda d, h: 24 if (h >= 18 or h < 6) else 30, lambda d, h: 95 if (h >= 18 or h < 6) else 70)
    assert rice_blast_rule(humid_warm)["level"] == "high"
    dry = _hours(7, lambda d, h: 24, lambda d, h: 60)
    assert rice_blast_rule(dry)["level"] == "low"
    cold_nights = _hours(7, lambda d, h: 15 if (h >= 18 or h < 6) else 28, lambda d, h: 95)
    assert rice_blast_rule(cold_nights)["level"] == "low"  # night minimum below 20 C
    one_night = _hours(7, lambda d, h: 24, lambda d, h: 95 if (d == 2 and h >= 18) or (d == 3 and h < 6) else 60)
    got = rice_blast_rule(one_night)
    assert got["level"] == "medium" and got["observed"]["favourable_nights"] == 1


def test_mango_anthracnose_and_powdery_mildew_rules():
    rainy = _hours(7, lambda d, h: 28, lambda d, h: 80, lambda d, h: 3.0 if (d < 4 and h == 15) else 0.0)
    got = mango_anthracnose_rule(rainy)
    assert got["level"] == "high" and got["observed"]["wet_days"] == 4
    assert mango_anthracnose_rule(_hours(7, lambda d, h: 28, lambda d, h: 60))["level"] == "low"
    dewy = _hours(7, lambda d, h: 26, lambda d, h: 97 if h < 7 else 60)
    assert mango_anthracnose_rule(dewy)["level"] == "high"  # 7 h of RH >= 95 % every day

    cool_swing = _hours(7, lambda d, h: 18 if h < 8 else 28, lambda d, h: 92 if h < 8 else 55)
    pm = mango_powdery_mildew_rule(cool_swing)
    assert pm["level"] == "high" and pm["observed"]["days_near_infection_optimum"] == 7
    hot = _hours(7, lambda d, h: 36, lambda d, h: 70)
    assert mango_powdery_mildew_rule(hot)["level"] == "low"  # above the 10-31 C range
    mild_steady = _hours(7, lambda d, h: 29, lambda d, h: 70)
    assert mango_powdery_mildew_rule(mild_steady)["level"] == "medium"  # in range, no optimum days


def test_late_blight_rule_hutton_and_jhulsacast():
    # two consecutive days with min temp >= 10 C and >= 6 h RH >= 90 %: Hutton period -> medium
    hutton = _hours(7, lambda d, h: 16, lambda d, h: 93 if (d in (2, 3) and h < 7) else 70)
    got = late_blight_rule(hutton)
    assert got["level"] == "medium" and got["observed"]["hutton_periods"] == 1
    # single humid day is not a Hutton period
    assert late_blight_rule(_hours(7, lambda d, h: 16, lambda d, h: 93 if (d == 2 and h < 7) else 70))["level"] == "low"
    # hot humid weather (above 26.6 C) is not flagged
    assert late_blight_rule(_hours(7, lambda d, h: 30, lambda d, h: 95))["level"] == "low"
    # too cold for the Hutton minimum of 10 C
    assert late_blight_rule(_hours(7, lambda d, h: 8, lambda d, h: 95 if h < 8 else 70))["level"] == "low"
    # >= 105 humid hours and >= 150 congenial hours in 7 days -> JHULSACAST -> high
    wet_week = _hours(7, lambda d, h: 18, lambda d, h: 95 if h < 16 else 80)
    assert late_blight_rule(wet_week)["level"] == "high"


def test_every_pest_rule_has_a_source_and_no_pesticide_advice():
    banned_words = ("spray", "fungicide", "insecticide", "mancozeb", "carbendazim", "ml/l", "g/l", "dose of")
    for rule in PEST_RULES.values():
        assert rule.sources and all(url.startswith("http") for _, url in rule.sources)
        assert rule.source_thresholds and "RICE" in rule.operational_cutoffs
        text = " ".join([rule.rule_text, rule.operational_cutoffs, rule.stage_note, rule.caveat]).lower()
        assert not any(word in text for word in banned_words), rule.rule_id


@respx.mock
async def test_pest_risk_tool_with_mocked_weather():
    times, temps, rhs, rains = [], [], [], []
    for d in range(1, 15):
        for h in range(24):
            times.append(f"2026-08-{d:02d}T{h:02d}:00")
            temps.append(25.0)
            rhs.append(96.0 if (h >= 18 or h < 6) else 75.0)
            rains.append(0.0)
    respx.get(FORECAST_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "current": {"time": "2026-08-08T10:00", "temperature_2m": 25.0},
                "hourly": {"time": times, "temperature_2m": temps, "relative_humidity_2m": rhs, "precipitation": rains},
            },
        )
    )
    env = await get_pest_disease_risk(crop="paddy", location="Nuzvid")
    assert env.status == "ok" and len(env.data["risks"]) == 1
    risk = env.data["risks"][0]
    assert risk["headline"] == "Weather favourable for Rice blast (Magnaporthe oryzae): high"
    assert risk["last_7_days"]["level"] == "high" and risk["next_7_days"]["level"] == "high"
    assert "Confirm in the field" in risk["confirm_in_field"]
    assert risk["sources"][0]["url"] == "https://ipm.ucanr.edu/agriculture/rice/rice-blast"
    assert env.data["period"]["last_7_days"] == ["2026-08-01T00:00", "2026-08-07T23:00"]
    assert any("No pesticide" in text for text in env.limitations)


async def test_pest_risk_tool_says_when_a_crop_has_no_rule():
    env = await get_pest_disease_risk(crop="chilli", location="Nuzvid")
    assert env.status == "partial" and env.data["risks"] == []
    assert "No sourced weather rule" in env.data["message"]
    assert "chilli thrips" in env.data["not_covered"]


# ----------------------------------------------------------------------------- orchard


def test_mango_per_tree_table_matches_nhb():
    assert mango_dose_per_tree(1) == {"table_row": "year 1", "fym_kg": 5, "n_g": 100, "p_g": 50, "k_g": 100, "note": None}
    five = mango_dose_per_tree(5)
    assert (five["fym_kg"], five["n_g"], five["p_g"], five["k_g"]) == (25, 500, 400, 500)
    seven = mango_dose_per_tree(7)
    assert (seven["n_g"], seven["p_g"], seven["k_g"]) == (700, 500, 700)
    adult = mango_dose_per_tree(25)
    assert adult["table_row"] == "10th year onwards"
    assert (adult["fym_kg"], adult["n_g"], adult["p_g"], adult["k_g"]) == (50, 1000, 500, 1000)
    gap = mango_dose_per_tree(8)  # the NHB table prints no row for years 8 and 9
    assert gap["n_g"] == 700 and gap["upper_bound_year_10_row"]["n_g"] == 1000 and "no row" in gap["note"]
    with pytest.raises(ValueError):
        mango_dose_per_tree(0)


def test_orchard_tool_scales_by_trees_and_handles_other_crops():
    env = get_orchard_fertilizer("mango", tree_age_years=6, number_of_trees=40)
    assert env.data["total_for_orchard_per_year"] == {"fym_kg": 1200, "n_kg": 24.0, "p_kg": 20.0, "k_kg": 24.0}
    assert env.provenance.source_urls == ["https://nhb.gov.in/bulletin_files/fruits/mango/man007.pdf"]
    assert "1 kg each" in env.data["andhra_pradesh_cross_reference"]["text"]

    palm = coconut_dose_per_palm(6)  # CPCRI: 500 g N, 320 g P2O5, 1200 g K2O for adult palms
    assert (palm["n_g"], palm["p2o5_g"], palm["k2o_g"]) == (500, 320, 1200)
    young = coconut_dose_per_palm(1)
    assert young["splits"]["may_june"] is None and young["n_g"] == 50
    coco = get_orchard_fertilizer("coconut", tree_age_years=3, number_of_trees=10)
    assert coco.data["total_for_orchard_per_year"] == {"n_kg": 3.3, "p2o5_kg": 2.4, "k2o_kg": 8.1}

    banana = get_orchard_fertilizer("banana", number_of_trees=100, banana_variety_group="other")
    assert banana.data["per_plant_schedule_fertilizer_g"][0] == {"month_after_planting": 3, "urea_g": 110, "ssp_g": 110, "mop_g": 130}
    assert banana.data["total_for_plantation_kg"] == {"urea_kg": 35.5, "ssp_kg": 22.0, "mop_kg": 59.0}
    printed = get_orchard_fertilizer("banana", number_of_trees=1)
    assert any("misprint" in w for w in printed.warnings)

    other = get_orchard_fertilizer("tomato", tree_age_years=2)
    assert other.status == "partial" and other.data["available"] is False
    with pytest.raises(ValueError):
        get_orchard_fertilizer("mango")  # age is required


# ----------------------------------------------------------------------------- rotation lookup


def test_cropping_advice_is_a_sourced_lookup():
    for entry in ADVICE:
        assert entry.url.startswith("https://") and entry.source and entry.text
    gnut = lookup_advice("groundnut", "intercropping")
    assert any("7:1 / 11:1 / 15:1" in e["advice"] for e in gnut)
    assert all(e["source_url"] and e["fetched"] == "2026-12-05" for e in gnut)
    paddy = get_cropping_system_advice("paddy")
    assert "green manure" in paddy.data["advice"]["rotation"][0]["advice"]
    assert "intercropping" in paddy.data["topics_without_sourced_advice"]
    cotton = get_cropping_system_advice("cotton", topic="micronutrient")
    assert "ZnSO4" in cotton.data["advice"]["micronutrient"][0]["advice"]
    none = get_cropping_system_advice("tomato")
    assert none.status == "partial" and "No sourced" in none.data["message"]
    assert get_cropping_system_advice("sunflower").data["available"] is True  # no RICE crop profile needed
    with pytest.raises(ValueError):
        get_cropping_system_advice("cotton", topic="astrology")
