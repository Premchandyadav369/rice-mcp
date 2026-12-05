"""Sowing-window, harvest-date and onset-of-rains helper for Andhra Pradesh.

Sowing windows are copied from two published sources that were fetched on 2026-12-05:

- ICAR-CRIDA District Agriculture Contingency Plans, section 1.12 "Sowing window for 5 major
  field crops (start and end of normal sowing period)" for Krishna, Guntur, Prakasam, Chittoor.
- ICAR Kharif Agro-Advisories for Farmers 2025, Andhra Pradesh chapter (state-level fallback).

Where neither source gives a window for a crop, the tool says "sowing window not available for
this crop" and does not guess. Harvest dates are sowing date + the crop duration in the RICE crop
profile (a curated value that this module did not verify).
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import httpx

from agridatakit.datasets.crops import find_crop
from agridatakit.geo import resolve_location
from agridatakit.intelligence.water_balance import fetch_daily_et0_rain
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope

CRIDA_CP_URL = "https://www.icar-crida.res.in/CP/AndhraPradesh/{district}.pdf"
ICAR_KHARIF_2025_URL = (
    "https://www.icar.org.in/sites/default/files/Circulars/"
    "ICAR-En-Kharif-Agro-Advisories-for-Farmers-2025.pdf"
)
SOURCES_FETCHED_ON = "2026-12-05"


@dataclass(frozen=True)
class SowingWindow:
    crop_ids: tuple[str, ...]
    season: str  # kharif | rabi
    water: str  # rainfed | irrigated | any
    start: tuple[int, int]  # (month, day)
    end: tuple[int, int]
    source_text: str  # wording in the source
    source_column: str  # crop heading in the source table

    def contains(self, d: date) -> bool:
        md, s, e = (d.month, d.day), self.start, self.end
        return s <= md <= e if s <= e else (md >= s or md <= e)

    def next_start(self, d: date) -> date:
        year = d.year if (d.month, d.day) <= self.start else d.year + 1
        return date(year, *self.start)


def _fn(month: int, fortnight: int, end: bool = False) -> tuple[int, int]:
    """Day for a fortnight: 1st = 1-15, 2nd = 16-month end (non-leap February)."""
    last = calendar.monthrange(2025, month)[1]
    if fortnight == 1:
        return (month, 15 if end else 1)
    return (month, last if end else 16)


def _wk(month: int, week: str, end: bool = False) -> tuple[int, int]:
    """Day for a week of the month: 1st = 1-7, 2nd = 8-14, 3rd = 15-21, last = 22-month end."""
    last = calendar.monthrange(2025, month)[1]
    spans = {"1": (1, 7), "2": (8, 14), "3": (15, 21), "last": (22, last)}
    return (month, spans[week][1 if end else 0])


PULSES = ("red_gram", "black_gram", "green_gram")

# ICAR-CRIDA district contingency plans, section 1.12. "-" cells in the source are left out.
CRIDA_SOWING_WINDOWS: dict[str, list[SowingWindow]] = {
    "Krishna": [
        SowingWindow(("paddy",), "kharif", "irrigated", _fn(6, 1), _fn(7, 2, True), "June 1st fortnight - July 2nd fortnight", "Paddy"),
        SowingWindow(("paddy",), "rabi", "irrigated", _fn(12, 2), _fn(1, 1, True), "December 2nd fortnight - January 1st fortnight", "Paddy"),
        SowingWindow(("maize",), "kharif", "rainfed", _fn(7, 1), _fn(7, 2, True), "July 1st fortnight - July 2nd fortnight", "Maize"),
        SowingWindow(("maize",), "kharif", "irrigated", _fn(7, 1), _fn(7, 2, True), "July 1st fortnight - July 2nd fortnight", "Maize"),
        SowingWindow(PULSES, "kharif", "rainfed", _fn(6, 1), _fn(7, 2, True), "June 1st fortnight - July 2nd fortnight", "Pulses"),
        SowingWindow(PULSES, "rabi", "rainfed", _fn(9, 1), _fn(10, 1, True), "September 1st fortnight - October 1st fortnight", "Pulses"),
        SowingWindow(PULSES, "rabi", "irrigated", _fn(10, 2), _fn(10, 2, True), "October 2nd fortnight", "Pulses"),
        SowingWindow(("groundnut",), "rabi", "rainfed", _fn(10, 2), _fn(11, 1, True), "October 2nd fortnight - November 1st fortnight", "Groundnut"),
        SowingWindow(("groundnut",), "rabi", "irrigated", _fn(11, 2), _fn(12, 1, True), "November 2nd fortnight - December 1st fortnight", "Groundnut"),
        SowingWindow(("cotton",), "kharif", "rainfed", _fn(6, 1), _fn(7, 2, True), "June 1st fortnight - July 2nd fortnight", "Cotton"),
    ],
    "Guntur": [
        SowingWindow(("paddy",), "kharif", "irrigated", _fn(6, 1), _fn(7, 2, True), "June 1st fortnight - July 2nd fortnight", "Paddy"),
        SowingWindow(("paddy",), "rabi", "irrigated", _fn(12, 2), _fn(1, 1, True), "December 2nd fortnight - January 1st fortnight", "Paddy"),
        SowingWindow(("cotton",), "kharif", "rainfed", (6, 1), _fn(8, 1, True), "June to August 1st fortnight", "Cotton"),
        SowingWindow(("red_gram",), "kharif", "rainfed", (6, 1), _fn(8, 1, True), "June to August 1st fortnight", "Redgram"),
        SowingWindow(("red_gram",), "rabi", "rainfed", _fn(9, 1), _fn(10, 1, True), "September 1st fortnight - October 1st fortnight", "Redgram"),
        SowingWindow(("red_gram",), "rabi", "irrigated", _fn(10, 2), _fn(10, 2, True), "October 2nd fortnight", "Redgram"),
        SowingWindow(("black_gram", "green_gram"), "kharif", "rainfed", (6, 15), (7, 15), "June 15th to July 15th", "Blackgram/Greengram"),
        SowingWindow(("black_gram", "green_gram"), "rabi", "rainfed", _fn(10, 2), _fn(11, 1, True), "October 2nd fortnight - November 1st fortnight", "Blackgram/Greengram"),
        SowingWindow(("black_gram", "green_gram"), "rabi", "irrigated", _fn(11, 2), _fn(12, 1, True), "November 2nd fortnight - December 1st fortnight", "Blackgram/Greengram"),
        SowingWindow(("maize",), "rabi", "irrigated", _fn(11, 2), _fn(12, 1, True), "November 2nd fortnight - December 1st fortnight", "Maize"),
    ],
    "Prakasam": [
        SowingWindow(("paddy",), "kharif", "irrigated", _wk(8, "2"), _wk(9, "3", True), "August 2nd week to September 3rd week", "Paddy"),
        SowingWindow(("paddy",), "rabi", "irrigated", _wk(10, "1"), _wk(12, "1", True), "October 1st week to December 1st week", "Paddy"),
        SowingWindow(("red_gram",), "kharif", "rainfed", _wk(6, "last"), _wk(8, "2", True), "June last week to August 2nd week", "Redgram"),
        SowingWindow(("red_gram",), "rabi", "rainfed", _wk(10, "2"), _wk(10, "2", True), "October 2nd week", "Redgram"),
        SowingWindow(("cotton",), "kharif", "rainfed", _wk(6, "last"), _wk(8, "2", True), "June last week to August 2nd week", "Cotton"),
        SowingWindow(("chickpea",), "rabi", "rainfed", _wk(10, "last"), _wk(11, "last", True), "October last week to November last week", "Bengal gram"),
        SowingWindow(("black_gram",), "kharif", "rainfed", _wk(6, "2"), _wk(7, "last", True), "June 2nd week to July last week", "Blackgram"),
        SowingWindow(("black_gram",), "rabi", "rainfed", _wk(9, "2"), _wk(10, "2", True), "September 2nd week to October 2nd week", "Blackgram"),
    ],
    "Chittoor": [
        SowingWindow(("groundnut",), "kharif", "rainfed", _fn(6, 2), _fn(7, 2, True), "June 2nd FN to July 2nd FN", "Groundnut"),
        SowingWindow(("groundnut",), "kharif", "irrigated", _fn(5, 1), _fn(6, 1, True), "May 1st FN to June 1st FN", "Groundnut"),
        SowingWindow(("groundnut",), "rabi", "irrigated", (11, 15), (12, 30), "Nov 15th - Dec 30th", "Groundnut"),
        SowingWindow(("paddy",), "kharif", "irrigated", _fn(5, 2), _fn(7, 2, True), "May 2nd FN to July 2nd FN", "Paddy"),
        SowingWindow(("paddy",), "rabi", "irrigated", _fn(11, 1), (12, 30), "Nov 1st FN - Dec 30th", "Paddy"),
        SowingWindow(("sugarcane",), "rabi", "irrigated", _fn(12, 1), (3, 31), "December 1st FN to March", "Sugarcane"),
        SowingWindow(("red_gram",), "kharif", "rainfed", _fn(6, 1), _fn(8, 1, True), "June 1st FN to August 1st FN", "Redgram"),
        SowingWindow(("red_gram",), "rabi", "rainfed", _fn(9, 2), _fn(10, 1, True), "September 2nd FN to October 1st FN", "Redgram"),
    ],
}

# ICAR Kharif Agro-Advisories for Farmers 2025, Andhra Pradesh chapter (printed pages 8-11).
ICAR_AP_STATE_WINDOWS: list[SowingWindow] = [
    SowingWindow(("maize",), "kharif", "rainfed", (6, 15), (7, 15), "In normal conditions, rainfed crop should be sown between June 15 and July 15.", "Maize"),
    SowingWindow(("groundnut",), "kharif", "rainfed", (7, 1), (8, 7), "The suitable time for sowing of rainfed groundnut is July to first week of August.", "Groundnut"),
    SowingWindow(("red_gram",), "kharif", "any", (6, 1), (6, 30), "Sow early maturing varieties in first fortnight of June while medium & late maturing varieties should be sown in second fortnight of June.", "Pigeonpea"),
    SowingWindow(("chickpea",), "rabi", "any", (10, 15), (11, 15), "Dates of Sowings from October 15th to 15th November during rabi season.", "Bengalgram"),
    SowingWindow(("black_gram", "green_gram"), "kharif", "any", _fn(6, 2), _fn(7, 2, True), "Optimum sowing time second fortnight of June to second fortnight of July subject to availability of moisture/rainfall.", "Blackgram and Greengram"),
    SowingWindow(("cotton",), "kharif", "any", (6, 1), (8, 15), "Sowing during June to mid-July in red soils and July to mid-August in black soils.", "Cotton"),
]

# Districts created in 2022 are matched to the older district whose CRIDA plan covers most of
# them. This mapping is a RICE assumption (it is not in the CRIDA plans) and is reported.
DISTRICT_TO_PLAN: dict[str, tuple[str, bool]] = {
    "krishna": ("Krishna", False),
    "guntur": ("Guntur", False),
    "prakasam": ("Prakasam", False),
    "chittoor": ("Chittoor", False),
    "ntr": ("Krishna", True),
    "eluru": ("Krishna", True),
    "palnadu": ("Guntur", True),
    "bapatla": ("Guntur", True),
    "tirupati": ("Chittoor", True),
}

# ICAR Kharif Agro-Advisories 2025: sowing-rain rules (mm of cumulative rain).
SOWING_RAIN_RULES = {
    "andhra_pradesh_maize": "Under rainfed conditions, maize should be sown only after a substantial rainfall (more than 50 mm). [Andhra Pradesh chapter]",
    "telangana_rainfed": "Take up sowing of rainfed crops only after receipt of cumulative rainfall of 50-60 mm in light soils and 60-75 mm in heavy soils, or the soil should be wet up to top 15-20 cm depth. [Telangana chapter]",
}
SOWING_RAIN_MM = {"light": 50.0, "heavy": 60.0}
SOWING_RAIN_LOOKBACK_DAYS = 7  # RICE choice: the source gives no number of days


def harvest_window(sowing: date, duration_min: int, duration_max: int) -> tuple[date, date]:
    """Earliest and latest harvest date from a sowing date and a crop duration range."""
    if duration_min <= 0 or duration_max < duration_min:
        raise ValueError("Invalid crop duration.")
    return sowing + timedelta(days=duration_min), sowing + timedelta(days=duration_max)


def assess_sowing_rain(
    past_rain_mm: list[float], forecast_rain_mm: list[float], soil: str = "light"
) -> dict[str, Any]:
    """Onset-of-rains check against the ICAR sowing-rain rule (50 mm light / 60 mm heavy soils)."""
    if soil not in SOWING_RAIN_MM:
        raise ValueError("soil must be 'light' or 'heavy'.")
    need = SOWING_RAIN_MM[soil]
    recent = round(sum(past_rain_mm[-SOWING_RAIN_LOOKBACK_DAYS:]), 1)
    ahead5 = round(sum(forecast_rain_mm[:5]), 1)
    if recent >= need:
        status = "received"
        advice = f"Sowing rain received: {recent} mm in the last {SOWING_RAIN_LOOKBACK_DAYS} days (rule: at least {need:.0f} mm)."
    elif recent + ahead5 >= need:
        status = "expected_soon"
        advice = (
            f"Not yet: {recent} mm in the last {SOWING_RAIN_LOOKBACK_DAYS} days, but {ahead5} mm more is forecast in 5 days. "
            f"Wait until at least {need:.0f} mm has actually fallen."
        )
    else:
        status = "not_received"
        advice = (
            f"Sowing rain not received: {recent} mm in the last {SOWING_RAIN_LOOKBACK_DAYS} days and {ahead5} mm forecast "
            f"in 5 days (rule: at least {need:.0f} mm). Do not dry-sow rainfed crops."
        )
    return {
        "status": status,
        "advice": advice,
        "rain_last_7_days_mm": recent,
        "rain_forecast_next_5_days_mm": ahead5,
        "rain_forecast_next_7_days_mm": round(sum(forecast_rain_mm[:7]), 1),
        "threshold_mm": need,
        "soil": soil,
        "rules": SOWING_RAIN_RULES,
        "note": f"The {SOWING_RAIN_LOOKBACK_DAYS}-day window is a RICE choice; the ICAR text gives the rain amount only. "
        "The other test in the rule is the field itself: soil wet to 15-20 cm depth.",
    }


def _window_dict(w: SowingWindow, today: date, sowing: date | None, source: str, url: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "season": w.season,
        "water": w.water,
        "window_text": w.source_text,
        "source_crop_heading": w.source_column,
        "start_month_day": f"{w.start[0]:02d}-{w.start[1]:02d}",
        "end_month_day": f"{w.end[0]:02d}-{w.end[1]:02d}",
        "open_today": w.contains(today),
        "days_until_window_opens": 0 if w.contains(today) else (w.next_start(today) - today).days,
        "source": source,
        "source_url": url,
    }
    if sowing is not None:
        out["sowing_date_inside_window"] = w.contains(sowing)
    return out


async def get_crop_calendar(
    crop: str,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    district: str | None = None,
    sowing_date: str | None = None,
    water_source: str | None = None,
    soil: str = "light",
    today: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[dict[str, Any]]:
    """Sowing window (sourced, Andhra Pradesh), harvest dates from a sowing date, and a rain check.

    Give `district`, or a location from which the district is taken. `water_source` is
    "rainfed" or "irrigated" (omit for both). With a location, recent and forecast rain are
    checked against the ICAR sowing-rain rule.
    """
    profile = find_crop(crop)
    if profile is None:
        raise ValueError(f"Unknown crop '{crop}'. Call `search_crops` to list supported crops.")
    if water_source is not None:
        water_source = water_source.strip().lower()
        if water_source not in ("rainfed", "irrigated"):
            raise ValueError("water_source must be 'rainfed' or 'irrigated'.")
    try:
        today_d = date.fromisoformat(today) if today else date.today()
        sowing_d = date.fromisoformat(sowing_date) if sowing_date else None
    except ValueError as exc:
        raise ValueError("Dates must be YYYY-MM-DD.") from exc

    warnings: list[str] = []
    limitations: list[str] = [
        "Sowing windows are the normal windows printed in the cited ICAR documents. Varieties, "
        "canal release dates and the season's rain shift them; the local Rythu Seva Kendra / "
        "agriculture officer has the current advice.",
    ]
    geo = None
    if location is not None or (latitude is not None and longitude is not None):
        geo = await resolve_location(location, latitude, longitude, client=client)
    district_name = (district or (geo.district if geo else None) or "").strip()
    plan_key = district_name.lower().replace(" district", "").strip()
    plan = DISTRICT_TO_PLAN.get(plan_key)

    windows: list[dict[str, Any]] = []
    source_urls: list[str] = []
    district_basis = None
    if plan is not None:
        plan_name, assumed = plan
        url = CRIDA_CP_URL.format(district=plan_name)
        district_basis = f"ICAR-CRIDA contingency plan for {plan_name} district"
        if assumed:
            warnings.append(
                f"{district_name} district was formed in 2022, after the CRIDA plans were written. "
                f"The {plan_name} plan is used for it (RICE assumption); parts of {district_name} "
                "that came from another old district may differ."
            )
        for w in CRIDA_SOWING_WINDOWS[plan_name]:
            if profile.crop_id in w.crop_ids and water_source in (None, w.water):
                windows.append(_window_dict(w, today_d, sowing_d, district_basis + ", section 1.12", url))
        if windows:
            source_urls.append(url)
    elif district_name:
        warnings.append(
            f"No district sowing table is loaded for '{district_name}' (loaded: Krishna, Guntur, "
            "Prakasam, Chittoor and the 2022 districts carved from them)."
        )

    in_ap = geo is None or (geo.state or "") == "Andhra Pradesh" or plan is not None
    if not windows and in_ap:
        for w in ICAR_AP_STATE_WINDOWS:
            if profile.crop_id in w.crop_ids and (water_source is None or w.water in (water_source, "any")):
                windows.append(
                    _window_dict(
                        w, today_d, sowing_d,
                        "ICAR Kharif Agro-Advisories for Farmers 2025, Andhra Pradesh chapter (state level)",
                        ICAR_KHARIF_2025_URL,
                    )
                )
        if windows:
            source_urls.append(ICAR_KHARIF_2025_URL)
            warnings.append("Only a state-level window was found for this crop; it is not district specific.")

    available = bool(windows)
    message = None
    if not available:
        message = (
            f"Sowing window not available for this crop ({profile.name}) "
            + (f"in {district_name}" if district_name else "without a district")
            + ". RICE does not guess one; ask the local agriculture officer."
        )

    harvest: dict[str, Any] | None = None
    if sowing_d is not None:
        if profile.crop_id in ("mango", "coconut"):
            harvest = {
                "available": False,
                "message": f"{profile.name} is a perennial tree crop; a harvest date is not computed from a planting date.",
            }
        else:
            h0, h1 = harvest_window(sowing_d, profile.duration_days_min, profile.duration_days_max)
            harvest = {
                "available": True,
                "sowing_date": sowing_d.isoformat(),
                "duration_days": [profile.duration_days_min, profile.duration_days_max],
                "earliest_harvest_date": h0.isoformat(),
                "latest_harvest_date": h1.isoformat(),
                "days_until_earliest_harvest": (h0 - today_d).days,
                "days_after_sowing_today": (today_d - sowing_d).days,
                "basis": "sowing date + crop duration from the RICE curated crop profile (not verified against a variety-specific source)",
            }
            limitations.append(
                "Harvest dates use one duration range per crop from the RICE crop profile. Real "
                "duration depends on the variety and season; treat the dates as a rough guide."
            )

    rain_check: dict[str, Any] | None = None
    data_mode = "curated_dataset"
    if geo is not None:
        try:
            series = await fetch_daily_et0_rain(geo, 14, 7, client=client)
            past = [r["rain_mm"] for r in series if not r["is_forecast"]]
            fut = [r["rain_mm"] for r in series if r["is_forecast"]]
            rain_check = assess_sowing_rain(past, fut, soil=soil)
            source_urls += [ICAR_KHARIF_2025_URL, "https://api.open-meteo.com/v1/forecast"]
            data_mode = "hybrid"
            limitations.append(
                "Rain is Open-Meteo model rain for a ~9-11 km grid cell, not a gauge on the farm."
            )
        except httpx.HTTPError as exc:
            warnings.append(f"Rain check skipped: weather service error ({type(exc).__name__}).")

    data: dict[str, Any] = {
        "crop": profile.name,
        "crop_id": profile.crop_id,
        "district_asked": district_name or None,
        "district_table_used": district_basis,
        "today": today_d.isoformat(),
        "sowing_window_available": available,
        "message": message,
        "sowing_windows": windows,
        "any_window_open_today": any(w["open_today"] for w in windows),
        "harvest": harvest,
        "sowing_rain_check": rain_check,
        "location": geo.model_dump(mode="json") if geo else None,
    }
    return ToolEnvelope(
        tool="get_crop_calendar",
        status="ok" if available else "partial",
        data=data,
        provenance=Provenance(
            source="ICAR-CRIDA District Agriculture Contingency Plans (section 1.12) and ICAR Kharif "
            "Agro-Advisories for Farmers 2025 (Andhra Pradesh chapter)",
            source_urls=list(dict.fromkeys(source_urls)) or [ICAR_KHARIF_2025_URL],
            data_mode=data_mode,  # type: ignore[arg-type]
            geographic_coverage="Andhra Pradesh: Krishna, Guntur, Prakasam, Chittoor district tables; state-level fallback",
            freshness=f"Sources fetched {SOURCES_FETCHED_ON}; CRIDA plans are undated and several years old (crop statistics in them end 2008-2018)",
            attribution="ICAR-CRIDA; Indian Council of Agricultural Research.",
        ),
        confidence=Confidence(
            level="medium" if available else "low",
            score=0.65 if available else 0.2,
            rationale="Windows copied from ICAR documents; district plans are several years old and not variety specific."
            if available
            else "No sourced sowing window for this crop and district.",
        ),
        limitations=limitations,
        warnings=warnings,
    )
