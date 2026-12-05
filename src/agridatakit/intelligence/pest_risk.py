"""Weather-driven pest and disease risk for a few well-documented cases.

Output is "weather favourable for X: low / medium / high", the rule, its published source, and
"confirm in field". It never recommends a pesticide product or dose.

Each rule has two parts, kept apart in the output:

- `source_thresholds`: temperature / humidity / wetness values quoted from a published source
  that was fetched on 2026-12-05 (URL given).
- `operational_cutoffs`: how RICE turns those into low / medium / high from hourly weather
  (hours per day, number of days). These cut-offs are RICE heuristics. They are NOT validated
  against disease records for Andhra Pradesh.

Leaf wetness is not measured; hours with relative humidity >= 90 % stand in for it.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from agridatakit.cache import get_cache
from agridatakit.config import get_settings
from agridatakit.connectors.open_meteo import FORECAST_URL
from agridatakit.datasets.crops import find_crop
from agridatakit.geo import resolve_location
from agridatakit.schemas import Confidence, GeoPoint, Provenance, ToolEnvelope

SOURCES_FETCHED_ON = "2026-12-05"
LEVELS = ("low", "medium", "high")
CONFIRM_IN_FIELD = (
    "Weather only. Confirm in the field: look for the symptoms before doing anything, and ask the "
    "local agriculture / horticulture officer or KVK for the recommended treatment."
)

Hour = dict[str, Any]  # {"time": "YYYY-MM-DDTHH:MM", "temp_c": float, "rh_pct": float, "rain_mm": float}


def _by_day(hours: list[Hour]) -> dict[str, list[Hour]]:
    days: dict[str, list[Hour]] = defaultdict(list)
    for h in hours:
        days[h["time"][:10]].append(h)
    return dict(sorted(days.items()))


def _by_night(hours: list[Hour]) -> dict[str, list[Hour]]:
    """Group 18:00-05:59 hours into nights, keyed by the date the night starts."""
    nights: dict[str, list[Hour]] = defaultdict(list)
    ordered_days = sorted({h["time"][:10] for h in hours})
    prev = {d: ordered_days[i - 1] for i, d in enumerate(ordered_days) if i > 0}
    for h in hours:
        day, hour = h["time"][:10], int(h["time"][11:13])
        if hour >= 18:
            nights[day].append(h)
        elif hour < 6 and day in prev:
            nights[prev[day]].append(h)
    return {k: v for k, v in sorted(nights.items()) if len(v) >= 10}


def _level_from_count(count: int, medium_at: int, high_at: int) -> str:
    if count >= high_at:
        return "high"
    if count >= medium_at:
        return "medium"
    return "low"


# ---------------------------------------------------------------------------------------------
# Rules (pure functions of hourly weather)
# ---------------------------------------------------------------------------------------------


def rice_blast_rule(hours: list[Hour]) -> dict[str, Any]:
    """Nights with min temperature >= 20 C and >= 8 h of RH >= 90 %."""
    favourable: list[str] = []
    for night, hs in _by_night(hours).items():
        humid = sum(1 for h in hs if h["rh_pct"] >= 90.0)
        if min(h["temp_c"] for h in hs) >= 20.0 and humid >= 8:
            favourable.append(night)
    return {
        "level": _level_from_count(len(favourable), 1, 3),
        "observed": {"favourable_nights": len(favourable), "nights": favourable},
    }


def mango_anthracnose_rule(hours: list[Hour]) -> dict[str, Any]:
    """Days with rain >= 1 mm or >= 6 h of RH >= 95 % (free water on the tissue)."""
    wet_days: list[str] = []
    wet_temps: list[float] = []
    for day, hs in _by_day(hours).items():
        rain = sum(h["rain_mm"] for h in hs)
        very_humid = sum(1 for h in hs if h["rh_pct"] >= 95.0)
        if rain >= 1.0 or very_humid >= 6:
            wet_days.append(day)
            wet_temps.append(sum(h["temp_c"] for h in hs) / len(hs))
    mean_t = round(sum(wet_temps) / len(wet_temps), 1) if wet_temps else None
    return {
        "level": _level_from_count(len(wet_days), 1, 3),
        "observed": {
            "wet_days": len(wet_days),
            "days": wet_days,
            "mean_temp_on_wet_days_c": mean_t,
            "temperature_note": "Source: conidia germinate and sporulate best near 28 C (28-32 C).",
        },
    }


def mango_powdery_mildew_rule(hours: list[Hour]) -> dict[str, Any]:
    """Days inside 10-31 C and 60-90 % mean RH; 'near optimum' adds ~23 C and a sharp RH fall."""
    permitting: list[str] = []
    optimum: list[str] = []
    for day, hs in _by_day(hours).items():
        if len(hs) < 18:
            continue
        temps = [h["temp_c"] for h in hs]
        rhs = [h["rh_pct"] for h in hs]
        mean_t, mean_rh = sum(temps) / len(temps), sum(rhs) / len(rhs)
        if min(temps) >= 10.0 and max(temps) <= 31.0 and 60.0 <= mean_rh <= 90.0:
            permitting.append(day)
            if 20.0 <= mean_t <= 26.0 and max(rhs) >= 85.0 and max(rhs) - min(rhs) >= 30.0:
                optimum.append(day)
    if len(optimum) >= 3:
        level = "high"
    elif optimum or len(permitting) >= 3:
        level = "medium"
    else:
        level = "low"
    return {
        "level": level,
        "observed": {
            "days_within_spread_range": len(permitting),
            "days_near_infection_optimum": len(optimum),
            "days": permitting,
        },
    }


def late_blight_rule(hours: list[Hour]) -> dict[str, Any]:
    """Hutton Criteria inside the JHULSACAST congenial temperature band; JHULSACAST 7-day test."""
    def congenial(h: Hour) -> bool:
        return 7.2 <= h["temp_c"] <= 26.6

    humid_hours = sum(1 for h in hours if h["rh_pct"] >= 90.0)
    congenial_hours = sum(1 for h in hours if congenial(h))
    days = _by_day(hours)
    qualifying = [
        day
        for day, hs in days.items()
        if min(h["temp_c"] for h in hs) >= 10.0
        and sum(1 for h in hs if h["rh_pct"] >= 90.0 and congenial(h)) >= 6
    ]
    ordered = list(days)
    hutton_periods = sum(
        1
        for i in range(1, len(ordered))
        if ordered[i] in qualifying and ordered[i - 1] in qualifying
    )
    jhulsacast = len(hours) >= 160 and humid_hours >= 105 and congenial_hours >= 150
    level = "high" if jhulsacast else ("medium" if hutton_periods >= 1 else "low")
    return {
        "level": level,
        "observed": {
            "hours_rh_ge_90": humid_hours,
            "hours_temp_7_2_to_26_6": congenial_hours,
            "hutton_days": qualifying,
            "hutton_periods": hutton_periods,
            "jhulsacast_7_day_criterion_met": jhulsacast,
        },
    }


@dataclass(frozen=True)
class PestRule:
    rule_id: str
    name: str
    crops: tuple[str, ...]
    evaluate: Callable[[list[Hour]], dict[str, Any]]
    rule_text: str
    source_thresholds: str
    operational_cutoffs: str
    sources: tuple[tuple[str, str], ...]  # (citation, url)
    stage_note: str = ""
    caveat: str = ""


PEST_RULES: dict[str, PestRule] = {
    r.rule_id: r
    for r in [
        PestRule(
            "rice_blast",
            "Rice blast (Magnaporthe oryzae)",
            ("paddy",),
            rice_blast_rule,
            "Weather is favourable on nights with a minimum temperature of 20 C or more and at "
            "least 8 hours of relative humidity >= 90 % (stand-in for leaf wetness).",
            "\"The disease is favored by long periods of free moisture, high humidity (greater "
            "than 90%), little or no wind at night, and night temperatures above 68 F [20 C]. Leaf "
            "wetness from dew or other sources is required for infection. The optimum temperature "
            "for spore germination, infection, lesion formation, and sporulation is 77 to 82 F "
            "[25-28 C]. Sporulation is greatest when relative humidity is above 93%.\"",
            "RICE heuristic: '8 hours' for 'long periods'; in 7 days, 0 such nights = low, "
            "1-2 = medium, 3 or more = high. Wind is not used.",
            (
                ("UC IPM Pest Management Guidelines: Rice - Rice Blast (University of California)",
                 "https://ipm.ucanr.edu/agriculture/rice/rice-blast"),
                ("IRRI Rice Knowledge Bank: Blast (leaf and collar) - qualitative conditions",
                 "http://www.knowledgebank.irri.org/training/fact-sheets/pest-management/diseases/item/blast-leaf-collar"),
            ),
            caveat="Thresholds are from a California guideline; they are not calibrated for Andhra Pradesh varieties.",
        ),
        PestRule(
            "mango_anthracnose",
            "Mango anthracnose (Colletotrichum gloeosporioides)",
            ("mango",),
            mango_anthracnose_rule,
            "Weather is favourable on days with rain (>= 1 mm) or at least 6 hours of relative "
            "humidity >= 95 %, which leave free water on leaves, flowers and fruit.",
            "\"C. gloeosporioides requires free water or relative humidity above 95% for conidial "
            "germination and appressorium formation\" (Fitzell et al. 1984; Dodd et al. 1991, as "
            "cited); \"maximum conidial germination and sporulation was observed at 28 C\"; field "
            "data (Lucknow, cv. Dashehari): minimum temperature 27 C with morning relative "
            "humidity >= 90 % and rainfall gave the fastest disease progress.",
            "RICE heuristic: 1 mm rain or 6 very humid hours makes a 'wet day'; in 7 days, "
            "0 wet days = low, 1-2 = medium, 3 or more = high.",
            (
                ("Modeling for anthracnose development in mango in relation to weather parameters. "
                 "Australasian Plant Pathology 49:285-294 (2020), open access",
                 "https://link.springer.com/article/10.1007/s13313-020-00704-w"),
            ),
            stage_note="Matters most when the tree has flowers, young fruit or new leaf flush.",
        ),
        PestRule(
            "mango_powdery_mildew",
            "Mango powdery mildew (Oidium mangiferae)",
            ("mango",),
            mango_powdery_mildew_rule,
            "Weather permits spread on days that stay within 10-31 C with mean relative humidity "
            "60-90 %. It is near the infection optimum when the day is also around 23 C with a "
            "humid night followed by a sharp fall in humidity.",
            "\"The environmental conditions for spread of powdery mildew occur across a broad "
            "daily range of temperature (50-88 F, 10-31 C) and relative humidity (60-90%). ... For "
            "infection ... the optimum condition is approximately 73.4 F (23 C) plus high relative "
            "humidity followed by an abrupt reduction of relative humidity. This can occur ... "
            "where cool nights are followed by warm days.\"",
            "RICE heuristic: 'near optimum' = daily mean 20-26 C, maximum RH >= 85 % and a fall of "
            "30 points or more within the day. High = 3+ near-optimum days in 7; medium = 1-2 "
            "near-optimum days or 3+ days within the spread range; otherwise low.",
            (
                ("Nelson, S.C. (2008) Mango Powdery Mildew. University of Hawaii CTAHR, Plant Disease PD-46",
                 "https://www.ctahr.hawaii.edu/oc/freepubs/pdf/pd-46.pdf"),
            ),
            stage_note="A disease of flower panicles, young fruit and young leaves: it matters at flowering and fruit set, not on a tree with only mature leaves.",
            caveat="Thresholds are from a Hawaii extension bulletin; not calibrated for Andhra Pradesh.",
        ),
        PestRule(
            "late_blight",
            "Late blight of potato and tomato (Phytophthora infestans)",
            ("potato", "tomato"),
            late_blight_rule,
            "Medium: a Hutton period - two consecutive days, each with a minimum temperature of "
            "10 C or more and at least 6 hours of relative humidity >= 90 % (counted only while "
            "the temperature is 7.2-26.6 C). High: in 7 days, at least 105 hours of RH >= 90 % and "
            "at least 150 hours at 7.2-26.6 C.",
            "Hutton Criteria: \"two consecutive days with a minimum temperature of 10 C and at "
            "least 6 hours each day with a relative humidity >= 90%\" (AHDB, Great Britain). "
            "JHULSACAST, West Bengal plains: late blight within 14 days \"if 7-day moving relative "
            "humidity (>= 90%) period for >= 105 hours coupled with 7-day moving congenial "
            "temperature (7.2 to 26.6 C) for >= 150 hours prevail for 7 consecutive days\".",
            "RICE combination: the JHULSACAST temperature band is applied to the humid hours of "
            "the Hutton Criteria so that hot humid weather is not flagged; the JHULSACAST test is "
            "applied to one 7-day block, not as a moving series.",
            (
                ("AHDB: Development and implementation of a new national warning system for potato late blight in Great Britain (Hutton Criteria)",
                 "https://horticulture.ahdb.org.uk/development-and-implementation-of-a-new-national-warning-system-for-potato-late-blight-in-great-britain-hutton-criteria"),
                ("Forecasting late blight of potato in plains of West Bengal using JHULSACAST model. Potato Journal (ICAR e-publications), abstract",
                 "https://epubs.icar.org.in/index.php/PotatoJ/article/view/50164"),
            ),
            caveat="Both rules were built for potato in Great Britain and north India; neither is calibrated for Andhra Pradesh or for tomato.",
        ),
    ]
}

NOT_COVERED = {
    "chilli thrips": "No rule: the studies found (for example Plant Science Today, "
    "https://horizonepublishing.com/journals/index.php/PST/article/view/7322) report correlations "
    "of thrips counts with temperature, rain and humidity, not thresholds that can be turned into "
    "a sourced rule.",
}


def evaluate_rule(rule: PestRule, past: list[Hour], future: list[Hour]) -> dict[str, Any]:
    """Run one rule on the last 7 days and on the forecast, and package it with its sources."""
    periods: dict[str, Any] = {}
    for label, hours in (("last_7_days", past), ("next_7_days", future)):
        periods[label] = rule.evaluate(hours) if hours else {"level": None, "observed": {}}
    known = [p["level"] for p in periods.values() if p["level"]]
    overall = max(known, key=LEVELS.index) if known else None
    return {
        "rule_id": rule.rule_id,
        "name": rule.name,
        "crops": list(rule.crops),
        "weather_favourable": overall,
        "headline": f"Weather favourable for {rule.name}: {overall or 'unknown'}",
        "last_7_days": periods["last_7_days"],
        "next_7_days": periods["next_7_days"],
        "rule": rule.rule_text,
        "source_thresholds": rule.source_thresholds,
        "operational_cutoffs": rule.operational_cutoffs,
        "sources": [{"citation": c, "url": u, "fetched": SOURCES_FETCHED_ON} for c, u in rule.sources],
        "stage_note": rule.stage_note,
        "caveat": rule.caveat,
        "confirm_in_field": CONFIRM_IN_FIELD,
    }


async def fetch_hourly_weather(
    geo: GeoPoint, past_days: int = 7, forecast_days: int = 7, client: httpx.AsyncClient | None = None
) -> tuple[list[Hour], list[Hour]]:
    """Hourly temperature, relative humidity and rain from Open-Meteo: (past hours, forecast hours)."""
    settings = get_settings()
    cache = get_cache(ttl=settings.cache_ttl_seconds, db_path=settings.resolved_cache_path)
    key = f"om_hourly_trh:{geo.latitude:.3f}:{geo.longitude:.3f}:{past_days}:{forecast_days}"
    raw = cache.get(key)
    if raw is None:
        owns = client is None
        http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
        try:
            resp = await http.get(
                FORECAST_URL,
                params={
                    "latitude": geo.latitude,
                    "longitude": geo.longitude,
                    "hourly": "temperature_2m,relative_humidity_2m,precipitation",
                    "current": "temperature_2m",
                    "timezone": "auto",
                    "past_days": past_days,
                    "forecast_days": forecast_days,
                },
            )
            resp.raise_for_status()
            raw = resp.json()
            cache.set(key, raw)
        finally:
            if owns:
                await http.aclose()
    hourly = raw["hourly"]
    now = str((raw.get("current") or {}).get("time") or "")
    today = now[:10] if now else hourly["time"][min(len(hourly["time"]) - 1, past_days * 24)][:10]
    past: list[Hour] = []
    future: list[Hour] = []
    for i, t in enumerate(hourly["time"]):
        temp, rh = hourly["temperature_2m"][i], hourly["relative_humidity_2m"][i]
        if temp is None or rh is None:
            continue
        rec = {"time": t, "temp_c": float(temp), "rh_pct": float(rh), "rain_mm": float(hourly["precipitation"][i] or 0.0)}
        (past if t[:10] < today else future).append(rec)
    return past, future


async def get_pest_disease_risk(
    crop: str | None = None,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[dict[str, Any]]:
    """Weather-favourability (low / medium / high) for rice blast, mango anthracnose, mango powdery
    mildew and late blight, with each rule and its published source. No pesticide advice."""
    rules = list(PEST_RULES.values())
    crop_name = None
    if crop:
        profile = find_crop(crop)
        if profile is None:
            raise ValueError(f"Unknown crop '{crop}'. Call `search_crops` to list supported crops.")
        crop_name = profile.name
        rules = [r for r in rules if profile.crop_id in r.crops]
    geo = await resolve_location(location, latitude, longitude, client=client)
    covered = sorted({c for r in PEST_RULES.values() for c in r.crops})
    limitations = [
        "Weather favourability is not disease presence. The disease also needs inoculum and a "
        "susceptible variety and crop stage, which this tool does not know.",
        "The low / medium / high cut-offs are RICE heuristics on top of the published thresholds "
        "and have not been validated against disease records for Andhra Pradesh.",
        "Hourly weather is Open-Meteo model data for a ~9-11 km grid cell; leaf wetness is not "
        "measured (RH >= 90 % stands in for it).",
        "The forecast week is weaker evidence than the past week: forecast night humidity can run "
        "well above what is later recorded (seen for Nuzvid on 2026-12-05).",
        "No pesticide product or dose is recommended by this tool.",
    ]
    if not rules:
        return ToolEnvelope(
            tool="get_pest_disease_risk",
            status="partial",
            data={
                "crop": crop_name,
                "location": geo.model_dump(mode="json"),
                "risks": [],
                "message": f"No sourced weather rule for {crop_name}. Rules exist only for: {', '.join(covered)}.",
                "not_covered": NOT_COVERED,
            },
            provenance=Provenance(
                source="RICE weather-risk rule set (published thresholds)",
                data_mode="curated_dataset",
                geographic_coverage="N/A",
                freshness=f"Sources fetched {SOURCES_FETCHED_ON}",
            ),
            confidence=Confidence(level="low", score=0.0, rationale="No rule for this crop."),
            limitations=limitations,
        )

    past, future = await fetch_hourly_weather(geo, client=client)
    risks = [evaluate_rule(r, past, future) for r in rules]
    urls = [FORECAST_URL] + [u for r in rules for _, u in r.sources]
    data = {
        "crop": crop_name,
        "location": geo.model_dump(mode="json"),
        "period": {
            "last_7_days": [past[0]["time"], past[-1]["time"]] if past else None,
            "next_7_days": [future[0]["time"], future[-1]["time"]] if future else None,
        },
        "risks": risks,
        "not_covered": NOT_COVERED,
        "confirm_in_field": CONFIRM_IN_FIELD,
    }
    return ToolEnvelope(
        tool="get_pest_disease_risk",
        status="ok",
        data=data,
        provenance=Provenance(
            source="Published temperature / humidity thresholds applied to Open-Meteo hourly weather",
            source_urls=list(dict.fromkeys(urls)),
            data_mode="computed_from_live",
            geographic_coverage=f"{geo.name}, {geo.state or geo.country} (weather grid ~9-11 km)",
            freshness=f"Hourly weather, last 7 days and 7-day forecast; sources fetched {SOURCES_FETCHED_ON}",
            attribution="Weather by Open-Meteo.com (CC BY 4.0); rule sources listed per risk.",
        ),
        confidence=Confidence(
            level="low",
            score=0.4,
            rationale="Published thresholds, but the low/medium/high cut-offs are not validated locally "
            "and wetness is inferred from humidity.",
        ),
        limitations=limitations,
        warnings=[r["headline"] for r in risks if r["weather_favourable"] == "high"],
    )
