"""Daily root-zone soil-water balance after FAO Irrigation and Drainage Paper 56, chapter 8.

Method (equation numbers are FAO-56's):

- TAW = 1000 (theta_FC - theta_WP) Zr                      (Eq. 82)
- RAW = p TAW                                               (Eq. 83)
- Ks  = (TAW - Dr) / ((1 - p) TAW) for Dr > RAW, else 1     (Eq. 84)
- Dr,i = Dr,i-1 - (P - RO)i - Ii - CRi + ETc,i + DPi        (Eq. 85), 0 <= Dr <= TAW (Eq. 86)
- p adjusted for the day's ETc: p = p_table + 0.04 (5 - ETc), 0.1 <= p <= 0.8 (Table 22 note 2)

Soil water-holding values are FAO-56 Table 19, rooting depths and p are FAO-56 Table 22, both
fetched from https://www.fao.org/3/x0490e/ on 2026-12-05. See docs/AGRONOMY_METHODS.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx

from agridatakit.cache import get_cache
from agridatakit.config import get_settings
from agridatakit.connectors.open_meteo import FORECAST_URL
from agridatakit.datasets.crops import find_crop
from agridatakit.geo import resolve_location
from agridatakit.schemas import Confidence, GeoPoint, Provenance, ToolEnvelope

FAO56_CH7_URL = "https://www.fao.org/3/x0490e/x0490e0c.htm"  # Table 19
FAO56_CH8_URL = "https://www.fao.org/3/x0490e/x0490e0e.htm"  # Table 22, Eq. 82-88, Examples 36-38
FAO56_ANNEX8_URL = "https://www.fao.org/3/x0490e/x0490e0p.htm"  # Zr min for annual crops
FAO_IWM4_ANNEX1_URL = "https://www.fao.org/3/t7202e/t7202e08.htm"  # field application efficiency
SOURCES_FETCHED_ON = "2026-12-05"

LITERS_PER_MM_PER_ACRE = 4046.8564224


@dataclass(frozen=True)
class SoilWaterClass:
    """One row of FAO-56 Table 19 (ranges, m3 of water per m3 of soil)."""

    name: str
    theta_fc: tuple[float, float]
    theta_wp: tuple[float, float]
    available: tuple[float, float]  # the table's (theta_FC - theta_WP) column

    @property
    def available_mid_mm_per_m(self) -> float:
        return round(1000.0 * (self.available[0] + self.available[1]) / 2.0, 1)

    @property
    def available_range_mm_per_m(self) -> tuple[float, float]:
        return (round(1000.0 * self.available[0], 1), round(1000.0 * self.available[1], 1))


# FAO-56 Table 19 "Typical soil water characteristics for different soil types".
FAO56_TABLE19: dict[str, SoilWaterClass] = {
    "sand": SoilWaterClass("Sand", (0.07, 0.17), (0.02, 0.07), (0.05, 0.11)),
    "loamy sand": SoilWaterClass("Loamy sand", (0.11, 0.19), (0.03, 0.10), (0.06, 0.12)),
    "sandy loam": SoilWaterClass("Sandy loam", (0.18, 0.28), (0.06, 0.16), (0.11, 0.15)),
    "loam": SoilWaterClass("Loam", (0.20, 0.30), (0.07, 0.17), (0.13, 0.18)),
    "silt loam": SoilWaterClass("Silt loam", (0.22, 0.36), (0.09, 0.21), (0.13, 0.19)),
    "silt": SoilWaterClass("Silt", (0.28, 0.36), (0.12, 0.22), (0.16, 0.20)),
    "silty clay loam": SoilWaterClass("Silt clay loam", (0.30, 0.37), (0.17, 0.24), (0.13, 0.18)),
    "silty clay": SoilWaterClass("Silty clay", (0.30, 0.42), (0.17, 0.29), (0.13, 0.19)),
    "clay": SoilWaterClass("Clay", (0.32, 0.40), (0.20, 0.24), (0.12, 0.20)),
}

# Texture names that Table 19 does not list. The mapping to a listed class is a RICE heuristic,
# not an FAO value, and every use of it is reported as a warning.
TEXTURE_HEURISTIC_MAP: dict[str, str] = {
    "clay loam": "silty clay loam",
    "sandy clay loam": "sandy loam",
    "sandy clay": "clay",
    "silt clay loam": "silty clay loam",
    "red loam": "loam",
    "alluvial loam": "loam",
    "black cotton clay": "clay",
    "black cotton": "clay",
}


@dataclass(frozen=True)
class RootZoneCrop:
    """One row of FAO-56 Table 22: maximum effective rooting depth (m) and depletion fraction p."""

    table_row: str
    zr_m: tuple[float, float]
    p: float
    perennial: bool = False
    note: str = ""


# FAO-56 Table 22, keyed by RICE crop_id. `note` says when the row is a stand-in.
FAO56_TABLE22: dict[str, RootZoneCrop] = {
    "paddy": RootZoneCrop(
        "Rice", (0.5, 1.0), 0.20,
        note="FAO-56: p for rice is 0.20 of saturation, not of TAW. This balance does not model "
        "ponded (puddled, flooded) paddy; use it only for aerobic / dry-seeded rice.",
    ),
    "groundnut": RootZoneCrop("Groundnut (Peanut)", (0.5, 1.0), 0.50),
    "chilli": RootZoneCrop(
        "Sweet Peppers (bell)", (0.5, 1.0), 0.30,
        note="Table 22 has no chilli row; the sweet pepper row (same species) is used.",
    ),
    "cotton": RootZoneCrop("Cotton", (1.0, 1.7), 0.65),
    "tomato": RootZoneCrop("Tomato", (0.7, 1.5), 0.40),
    "maize": RootZoneCrop("Maize, Field (grain)", (1.0, 1.7), 0.55),
    "banana": RootZoneCrop("Banana", (0.5, 0.9), 0.35, perennial=True),
    "red_gram": RootZoneCrop(
        "Beans, dry and Pulses", (0.6, 0.9), 0.45,
        note="Table 22 has no pigeon pea row; the group row 'Beans, dry and Pulses' is used. "
        "Pigeon pea usually roots deeper.",
    ),
    "black_gram": RootZoneCrop(
        "Beans, dry and Pulses", (0.6, 0.9), 0.45,
        note="Table 22 has no black gram row; the group row 'Beans, dry and Pulses' is used.",
    ),
    "green_gram": RootZoneCrop("Green Gram and Cowpeas", (0.6, 1.0), 0.45),
    "onion": RootZoneCrop("Onions - dry", (0.3, 0.6), 0.30),
    "sugarcane": RootZoneCrop("Sugar Cane", (1.2, 2.0), 0.65, perennial=True),
    "coconut": RootZoneCrop(
        "Palm Trees", (0.7, 1.1), 0.65, perennial=True,
        note="Table 22 has no coconut row; the 'Palm Trees' row is used.",
    ),
    "chickpea": RootZoneCrop("Chick pea", (0.6, 1.0), 0.50),
    "wheat": RootZoneCrop("Spring Wheat", (1.0, 1.5), 0.55),
    "soybean": RootZoneCrop("Soybeans", (0.6, 1.3), 0.50),
    "potato": RootZoneCrop("Potato", (0.4, 0.6), 0.35),
    "mustard": RootZoneCrop("Rapeseed, Canola", (1.0, 1.5), 0.60),
}
# Not in Table 22 (so the caller must give root_depth_m and depletion_fraction_p): mango, turmeric.

# Crops whose mid- and late-season Kc in the RICE crop profile were compared with FAO-56
# Table 12 (https://www.fao.org/3/x0490e/x0490e0b.htm) on 2026-12-05 and agree.
KC_CHECKED_AGAINST_FAO56 = frozenset(
    {"paddy", "maize", "groundnut", "cotton", "tomato", "chickpea", "soybean", "onion", "potato"}
)

# FAO-56 Annex 8: "For many annual crops, Zr min can be estimated as 0.15 to 0.20 m."
ZR_MIN_ANNUAL_M = 0.20

# FAO Irrigation Water Management Training Manual 4, Annex I, Table 8 (indicative values).
FIELD_APPLICATION_EFFICIENCY: dict[str, float] = {
    "drip": 0.90,
    "sprinkler": 0.75,
    "furrow": 0.60,
    "flood": 0.60,
    "basin": 0.60,
    "border": 0.60,
}


# ---------------------------------------------------------------------------------------------
# Pure FAO-56 maths (unit-tested against FAO-56 Examples 36, 37 and 38)
# ---------------------------------------------------------------------------------------------


def total_available_water(available_mm_per_m: float, root_depth_m: float) -> float:
    """FAO-56 Eq. 82: TAW (mm) = 1000 (theta_FC - theta_WP) Zr."""
    if available_mm_per_m <= 0 or root_depth_m <= 0:
        raise ValueError("available water and root depth must be > 0.")
    return available_mm_per_m * root_depth_m


def readily_available_water(taw_mm: float, p: float) -> float:
    """FAO-56 Eq. 83: RAW = p TAW."""
    return p * taw_mm


def adjust_depletion_fraction(p_table: float, etc_mm_day: float) -> float:
    """FAO-56 Table 22 note 2: p = p_table + 0.04 (5 - ETc), limited to 0.1 <= p <= 0.8."""
    return min(0.8, max(0.1, p_table + 0.04 * (5.0 - etc_mm_day)))


def stress_coefficient(depletion_mm: float, taw_mm: float, p: float) -> float:
    """FAO-56 Eq. 84: Ks = (TAW - Dr) / ((1 - p) TAW) when Dr > RAW, else 1."""
    raw = p * taw_mm
    if depletion_mm <= raw:
        return 1.0
    return max(0.0, min(1.0, (taw_mm - depletion_mm) / ((1.0 - p) * taw_mm)))


@dataclass(frozen=True)
class DayWater:
    """Inputs for one day of the balance (all depths in mm)."""

    date: str
    et0_mm: float
    kc: float
    rain_mm: float = 0.0
    irrigation_net_mm: float = 0.0


def simulate_root_zone(
    days: list[DayWater],
    taw_mm: float,
    p_table: float,
    depletion_start_mm: float,
    adjust_p: bool = True,
    ignore_small_rain: bool = True,
) -> list[dict[str, Any]]:
    """Run the FAO-56 daily root-zone balance (Eq. 85) and return one row per day.

    Conventions, as in FAO-56 Example 38: rain and irrigation arrive early in the day, so
    Dr,start = max(Dr,i-1 - P - I, 0); water above field capacity drains the same day (deep
    percolation, Eq. 88); Ks is taken from Dr,start; Dr,end = Dr,start + Ks Kc ET0, capped at TAW.
    Runoff and capillary rise are taken as zero. With `ignore_small_rain`, daily rain below
    0.2 ET0 is dropped (FAO-56 ch. 8: it "is normally entirely evaporated").
    """
    if taw_mm <= 0:
        raise ValueError("taw_mm must be > 0.")
    if not 0.0 < p_table < 1.0:
        raise ValueError("p must be between 0 and 1.")
    dr = min(taw_mm, max(0.0, depletion_start_mm))
    rows: list[dict[str, Any]] = []
    for day in days:
        etc = day.kc * day.et0_mm
        p = adjust_depletion_fraction(p_table, etc) if adjust_p else p_table
        rain_eff = day.rain_mm
        if ignore_small_rain and day.rain_mm < 0.2 * day.et0_mm:
            rain_eff = 0.0
        wetting = rain_eff + day.irrigation_net_mm
        deep_percolation = max(0.0, wetting - dr)
        dr_start = max(0.0, dr - wetting)
        ks = stress_coefficient(dr_start, taw_mm, p)
        etc_adj = ks * etc
        dr_end = min(taw_mm, dr_start + etc_adj)
        rows.append(
            {
                "date": day.date,
                "et0_mm": round(day.et0_mm, 2),
                "kc": round(day.kc, 3),
                "etc_mm": round(etc, 2),
                "rain_mm": round(day.rain_mm, 2),
                "rain_counted_mm": round(rain_eff, 2),
                "irrigation_net_mm": round(day.irrigation_net_mm, 2),
                "p": round(p, 3),
                "raw_mm": round(p * taw_mm, 1),
                "depletion_start_mm": round(dr_start, 2),
                "ks": round(ks, 3),
                "etc_adj_mm": round(etc_adj, 2),
                "deep_percolation_mm": round(deep_percolation, 2),
                "depletion_end_mm": round(dr_end, 2),
            }
        )
        dr = dr_end
    return rows


def plan_irrigations(
    days: list[DayWater],
    taw_mm: float,
    p_table: float,
    depletion_start_mm: float,
) -> list[dict[str, Any]]:
    """Forward schedule: irrigate (refill to field capacity) on the first day Dr,start >= RAW.

    FAO-56 ch. 8, "Forecasting or allocating irrigations": irrigate before or when RAW is
    depleted, with a net depth no larger than the root-zone depletion.
    """
    dr = min(taw_mm, max(0.0, depletion_start_mm))
    out: list[dict[str, Any]] = []
    for day in days:
        row = simulate_root_zone([day], taw_mm, p_table, dr)[0]
        irrigate_mm = 0.0
        if row["depletion_start_mm"] >= row["raw_mm"]:
            irrigate_mm = row["depletion_start_mm"]
            refilled = DayWater(day.date, day.et0_mm, day.kc, day.rain_mm, irrigate_mm)
            row = simulate_root_zone([refilled], taw_mm, p_table, dr)[0]
            row["irrigation_net_mm"] = round(irrigate_mm, 1)
        row["irrigate"] = irrigate_mm > 0
        row["recommended_net_irrigation_mm"] = round(irrigate_mm, 1)
        out.append(row)
        dr = row["depletion_end_mm"]
    return out


# ---------------------------------------------------------------------------------------------
# Inputs: soil, crop, weather
# ---------------------------------------------------------------------------------------------


def resolve_soil_class(texture: str) -> tuple[SoilWaterClass, str | None]:
    """Return the FAO-56 Table 19 row for a texture name, and a warning if a heuristic was used."""
    key = " ".join(texture.strip().lower().replace("_", " ").replace("-", " ").split())
    if key in FAO56_TABLE19:
        return FAO56_TABLE19[key], None
    if key in TEXTURE_HEURISTIC_MAP:
        mapped = FAO56_TABLE19[TEXTURE_HEURISTIC_MAP[key]]
        return mapped, (
            f"FAO-56 Table 19 has no row for '{texture}'. Used the row '{mapped.name}' instead "
            "(RICE heuristic, not an FAO value). Give theta_fc and theta_wp from a soil test for "
            "a better result."
        )
    raise ValueError(
        f"Unknown soil texture '{texture}'. Use one of: {', '.join(sorted(FAO56_TABLE19))}, "
        f"or {', '.join(sorted(TEXTURE_HEURISTIC_MAP))} (mapped heuristically)."
    )


def root_depth_for_stage(crop: RootZoneCrop, growth_stage: str) -> tuple[float, str]:
    """Rooting depth used for scheduling, and how it was chosen."""
    zr_sched = crop.zr_m[0]  # Table 22 note 1: smaller value for irrigation scheduling
    if crop.perennial or growth_stage in ("mid", "late"):
        return zr_sched, (
            f"Table 22 lower value for '{crop.table_row}' "
            "(note 1: use the smaller Zr for irrigation scheduling)"
        )
    if growth_stage == "initial":
        return min(ZR_MIN_ANNUAL_M, zr_sched), (
            "FAO-56 Annex 8: Zr min of 0.15-0.20 m for annual crops at planting (0.20 m used)"
        )
    mid = round((min(ZR_MIN_ANNUAL_M, zr_sched) + zr_sched) / 2.0, 2)
    return mid, (
        "development stage: midway between Zr min (0.20 m) and the Table 22 value "
        "(RICE simplification of FAO-56 Annex 8 Eq. 8-1, which grows roots with Kcb)"
    )


async def fetch_daily_et0_rain(
    geo: GeoPoint,
    past_days: int,
    forecast_days: int,
    client: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    """Daily FAO-56 reference ET0 and rain from Open-Meteo for `past_days` back and the forecast.

    One call to the forecast API with `past_days` (max 92). Rows carry `is_forecast` (today and
    later). Past days are Open-Meteo model analyses, not rain-gauge readings.
    """
    past_days = max(0, min(92, int(past_days)))
    forecast_days = max(1, min(16, int(forecast_days)))
    settings = get_settings()
    cache = get_cache(ttl=settings.cache_ttl_seconds, db_path=settings.resolved_cache_path)
    cache_key = f"om_et0_rain:{geo.latitude:.3f}:{geo.longitude:.3f}:{past_days}:{forecast_days}"
    raw = cache.get(cache_key)
    if raw is None:
        owns = client is None
        http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
        try:
            resp = await http.get(
                FORECAST_URL,
                params={
                    "latitude": geo.latitude,
                    "longitude": geo.longitude,
                    "daily": "et0_fao_evapotranspiration,precipitation_sum",
                    "timezone": "auto",
                    "past_days": past_days,
                    "forecast_days": forecast_days,
                },
            )
            resp.raise_for_status()
            raw = resp.json()
            cache.set(cache_key, raw)
        finally:
            if owns:
                await http.aclose()
    daily = raw["daily"]
    rows: list[dict[str, Any]] = []
    for i, day_str in enumerate(daily["time"]):
        et0 = daily["et0_fao_evapotranspiration"][i]
        rain = daily["precipitation_sum"][i]
        rows.append(
            {
                "date": day_str,
                "et0_mm": float(et0) if et0 is not None else None,
                "rain_mm": float(rain) if rain is not None else 0.0,
                "is_forecast": i >= past_days,
            }
        )
    return rows


def parse_irrigation_events(events: list[dict[str, Any]] | None) -> dict[str, float]:
    """Validate caller irrigation events [{"date": "YYYY-MM-DD", "mm": 25}] -> {date: mm}."""
    out: dict[str, float] = {}
    for ev in events or []:
        try:
            day = date.fromisoformat(str(ev["date"])).isoformat()
            mm = float(ev["mm"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                'Each irrigation event needs "date" (YYYY-MM-DD) and "mm" (depth applied).'
            ) from exc
        if mm < 0 or mm > 500:
            raise ValueError("Irrigation depth must be between 0 and 500 mm.")
        out[day] = out.get(day, 0.0) + mm
    return out


# ---------------------------------------------------------------------------------------------
# Tool
# ---------------------------------------------------------------------------------------------


async def get_soil_water_balance(
    crop: str,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    growth_stage: str = "mid",
    soil_texture: str | None = None,
    theta_fc: float | None = None,
    theta_wp: float | None = None,
    root_depth_m: float | None = None,
    depletion_fraction_p: float | None = None,
    kc: float | None = None,
    irrigation_events: list[dict[str, Any]] | None = None,
    irrigation_events_are_net: bool = False,
    irrigation_method: str = "drip",
    area_acres: float = 1.0,
    history_days: int = 60,
    initial_depletion_mm: float | None = None,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[dict[str, Any]]:
    """FAO-56 chapter 8 daily soil-water balance with a 7-day irrigation schedule.

    Uses daily ET0 and rain from Open-Meteo (history + forecast) and the irrigations the caller
    logged. Returns today's root-zone depletion, days until the readily available water (RAW) is
    used up, the net and gross depth to refill, and a day-by-day schedule for the next 7 days.
    """
    if area_acres <= 0 or area_acres > 10000:
        raise ValueError("area_acres must be > 0 and <= 10,000.")
    profile = find_crop(crop)
    if profile is None:
        raise ValueError(f"Unknown crop '{crop}'. Call `search_crops` to list supported crops.")
    stage = growth_stage.strip().lower()
    if stage not in profile.kc_stages:
        raise ValueError(f"growth_stage must be one of: {', '.join(profile.kc_stages)}.")
    method = irrigation_method.strip().lower()
    if method not in FIELD_APPLICATION_EFFICIENCY:
        raise ValueError(
            f"irrigation_method must be one of: {', '.join(FIELD_APPLICATION_EFFICIENCY)}."
        )
    efficiency = FIELD_APPLICATION_EFFICIENCY[method]
    history_days = max(7, min(92, int(history_days)))
    events = parse_irrigation_events(irrigation_events)

    warnings: list[str] = []
    limitations: list[str] = [
        "Runoff and capillary rise from groundwater are taken as zero; heavy-rain days therefore "
        "count as fully infiltrated up to field capacity.",
        "Past days use Open-Meteo model rain and ET0 for a ~9-11 km grid cell, not a rain gauge "
        "on the farm. Local showers can differ a lot.",
        "Irrigations that are not logged are not known to the model: it will then show the soil "
        "as drier than it is.",
        "Check soil moisture by hand at root depth before acting on the schedule.",
    ]

    # --- crop parameters (FAO-56 Table 22) ---
    table22 = FAO56_TABLE22.get(profile.crop_id)
    if table22 is None and (root_depth_m is None or depletion_fraction_p is None):
        raise ValueError(
            f"FAO-56 Table 22 has no rooting depth or depletion fraction for {profile.name}. "
            "Pass root_depth_m (m) and depletion_fraction_p (0-1) from a local recommendation; "
            "RICE does not guess them."
        )
    if table22 is not None and table22.note:
        warnings.append(table22.note)
    if root_depth_m is not None:
        if not 0.05 <= root_depth_m <= 3.0:
            raise ValueError("root_depth_m must be between 0.05 and 3.0 m.")
        zr, zr_basis = float(root_depth_m), "given by caller"
    else:
        assert table22 is not None
        zr, zr_basis = root_depth_for_stage(table22, stage)
    if depletion_fraction_p is not None:
        if not 0.05 <= depletion_fraction_p <= 0.95:
            raise ValueError("depletion_fraction_p must be between 0.05 and 0.95.")
        p_table, p_basis = float(depletion_fraction_p), "given by caller"
    else:
        assert table22 is not None
        p_table, p_basis = table22.p, f"FAO-56 Table 22, row '{table22.table_row}'"

    if kc is not None:
        if not 0.1 <= kc <= 1.5:
            raise ValueError("kc must be between 0.1 and 1.5.")
        kc_used, kc_basis = float(kc), "given by caller"
    else:
        kc_used = float(profile.kc_stages[stage])
        kc_basis = f"RICE crop profile '{profile.crop_id}', stage '{stage}' (curated dataset)"
        if profile.crop_id not in KC_CHECKED_AGAINST_FAO56 or stage not in ("mid", "late"):
            warnings.append(
                f"The Kc for {profile.name} ({stage} stage) comes from the RICE curated crop "
                "profile and was not checked against FAO-56 Table 12 in this work."
            )

    geo = await resolve_location(location, latitude, longitude, client=client)

    # --- soil (FAO-56 Table 19) ---
    soil_source = "caller"
    status = "ok"
    available_range: tuple[float, float] | None = None
    if theta_fc is not None and theta_wp is not None:
        if not 0.0 < theta_wp < theta_fc < 0.7:
            raise ValueError("Need 0 < theta_wp < theta_fc < 0.7 (m3/m3).")
        available_mm_per_m = round(1000.0 * (theta_fc - theta_wp), 1)
        soil_name = "measured theta_FC / theta_WP"
    else:
        texture = soil_texture
        if texture is None:
            try:
                from agridatakit.connectors.soilgrids import fetch_soil_profile

                soil_env = await fetch_soil_profile(
                    latitude=geo.latitude, longitude=geo.longitude, client=client
                )
                layer = soil_env.data.depth_5_15cm or soil_env.data.depth_0_5cm
                texture = layer.usda_texture or soil_env.data.depth_0_5cm.usda_texture
                soil_source = "ISRIC SoilGrids 250 m topsoil texture (model estimate)"
                limitations.append(
                    "Soil texture came from SoilGrids (a 250 m global model, top 15 cm). A soil "
                    "test or the farmer's own knowledge of the soil is better: pass soil_texture."
                )
            except Exception as exc:  # network / service failure
                warnings.append(f"SoilGrids lookup failed ({type(exc).__name__}).")
            if texture is None:
                texture = "loam"
                soil_source = "assumed (no soil data)"
                status = "partial"
                warnings.append(
                    "No soil texture was given and SoilGrids returned none. 'Loam' was ASSUMED; "
                    "the depletion and schedule can be far off. Pass soil_texture."
                )
        soil_class, soil_warning = resolve_soil_class(texture)
        if soil_warning:
            warnings.append(soil_warning)
        available_mm_per_m = soil_class.available_mid_mm_per_m
        available_range = soil_class.available_range_mm_per_m
        soil_name = f"{texture} -> FAO-56 Table 19 row '{soil_class.name}'"

    taw = total_available_water(available_mm_per_m, zr)

    # --- weather ---
    series = await fetch_daily_et0_rain(geo, history_days, 7, client=client)
    missing_et0 = [r["date"] for r in series if r["et0_mm"] is None]
    if missing_et0:
        usable = [r for r in series if r["et0_mm"] is not None]
        if not usable:
            raise ValueError("Open-Meteo returned no ET0 values for this point.")
        mean_et0 = sum(r["et0_mm"] for r in usable) / len(usable)
        for r in series:
            if r["et0_mm"] is None:
                r["et0_mm"] = mean_et0
        warnings.append(
            f"ET0 was missing for {len(missing_et0)} day(s); the period mean was used for them."
        )
    dates = {r["date"] for r in series}
    ignored = sorted(d for d in events if d not in dates)
    if ignored:
        warnings.append(
            f"Irrigation event(s) on {', '.join(ignored)} are outside the simulated window "
            f"({series[0]['date']} to {series[-1]['date']}) and were ignored."
        )

    def to_day(r: dict[str, Any]) -> DayWater:
        applied = events.get(r["date"], 0.0)
        net = applied if irrigation_events_are_net else applied * efficiency
        return DayWater(r["date"], r["et0_mm"], kc_used, r["rain_mm"], net)

    past = [to_day(r) for r in series if not r["is_forecast"]]
    future = [to_day(r) for r in series if r["is_forecast"]]
    today = future[0].date if future else series[-1]["date"]

    raw_nominal = readily_available_water(taw, p_table)
    if initial_depletion_mm is not None:
        if initial_depletion_mm < 0:
            raise ValueError("initial_depletion_mm must be >= 0.")
        start = min(taw, float(initial_depletion_mm))
        start_basis = "given by caller"
    else:
        start = raw_nominal
        start_basis = (
            "assumed equal to RAW at the start of the window (as FAO-56 Example 38 does); "
            "see initial_state_sensitivity"
        )

    history = simulate_root_zone(past, taw, p_table, start)
    dr_today = history[-1]["depletion_end_mm"] if history else start
    wet = simulate_root_zone(past, taw, p_table, 0.0)
    dry = simulate_root_zone(past, taw, p_table, taw)
    dr_wet = wet[-1]["depletion_end_mm"] if wet else 0.0
    dr_dry = dry[-1]["depletion_end_mm"] if dry else taw
    spread = round(dr_dry - dr_wet, 1)
    if initial_depletion_mm is None and spread > 5.0:
        warnings.append(
            f"Soil moisture at the start of the window is unknown and still matters: today's "
            f"depletion could be anywhere from {dr_wet:.0f} mm (soil was full {history_days} "
            f"days ago) to {dr_dry:.0f} mm (soil was dry). Log irrigations, give "
            "initial_depletion_mm, or use a longer history_days that includes a soaking rain."
        )

    stress_days = sum(1 for r in history if r["ks"] < 1.0)
    if history and stress_days >= len(history) / 2:
        warnings.append(
            f"The model shows water stress on {stress_days} of the last {len(history)} days. If "
            "the crop looks healthy, irrigations (or canal / tank water) were probably not "
            "logged, or the soil holds more water than assumed."
        )

    # --- projection without irrigation, and the schedule ---
    no_irrig_days = [DayWater(d.date, d.et0_mm, d.kc, d.rain_mm, 0.0) for d in future]
    projection = simulate_root_zone(no_irrig_days, taw, p_table, dr_today)
    days_until_raw: int | None = None
    for i, row in enumerate(projection):
        if row["depletion_end_mm"] > row["raw_mm"]:
            days_until_raw = i
            break
    schedule_rows = plan_irrigations(no_irrig_days, taw, p_table, dr_today)

    def volumes(net_mm: float) -> dict[str, float]:
        gross = net_mm / efficiency if net_mm > 0 else 0.0
        return {
            "net_mm": round(net_mm, 1),
            "gross_mm": round(gross, 1),
            "litres_for_area": round(gross * LITERS_PER_MM_PER_ACRE * area_acres, 0),
        }

    schedule = []
    for row in schedule_rows:
        vol = volumes(row["recommended_net_irrigation_mm"])
        schedule.append(
            {
                "date": row["date"],
                "et0_mm": row["et0_mm"],
                "etc_mm": row["etc_mm"],
                "rain_forecast_mm": row["rain_mm"],
                "depletion_start_mm": row["depletion_start_mm"],
                "depletion_end_mm": row["depletion_end_mm"],
                "raw_mm": row["raw_mm"],
                "ks": row["ks"],
                "irrigate": row["irrigate"],
                "irrigation_net_mm": vol["net_mm"],
                "irrigation_gross_mm": vol["gross_mm"],
                "irrigation_litres_for_area": vol["litres_for_area"],
            }
        )

    raw_today = projection[0]["raw_mm"] if projection else round(raw_nominal, 1)
    ks_today = stress_coefficient(dr_today, taw, raw_today / taw)
    if dr_today >= raw_today:
        action = "Irrigate now: the readily available water is used up and the crop is under water stress."
    elif days_until_raw is not None and days_until_raw <= 2:
        action = f"Irrigate within {days_until_raw + 1} day(s): readily available water runs out soon."
    elif days_until_raw is not None:
        action = f"No irrigation needed today; plan one in about {days_until_raw + 1} days."
    else:
        action = "No irrigation needed in the next 7 days on the current forecast."

    eta_hist = sum(r["etc_adj_mm"] for r in history)
    etc_hist = sum(r["etc_mm"] for r in history)
    data: dict[str, Any] = {
        "location": geo.model_dump(mode="json"),
        "crop": profile.name,
        "crop_id": profile.crop_id,
        "growth_stage": stage,
        "as_of_date": today,
        "parameters": {
            "kc": kc_used,
            "kc_basis": kc_basis,
            "root_depth_m": zr,
            "root_depth_basis": zr_basis,
            "depletion_fraction_p_table": p_table,
            "depletion_fraction_basis": p_basis,
            "soil": soil_name,
            "soil_source": soil_source,
            "available_water_mm_per_m": available_mm_per_m,
            "available_water_range_mm_per_m": list(available_range) if available_range else None,
            "taw_mm": round(taw, 1),
            "taw_range_mm": [round(a * zr, 1) for a in available_range] if available_range else None,
            "raw_mm_at_table_p": round(raw_nominal, 1),
            "irrigation_method": method,
            "field_application_efficiency": efficiency,
            "area_acres": area_acres,
        },
        "depletion_today_mm": round(dr_today, 1),
        "raw_today_mm": raw_today,
        "taw_mm": round(taw, 1),
        "water_left_before_stress_mm": round(max(0.0, raw_today - dr_today), 1),
        "ks_today": round(ks_today, 3),
        "days_until_raw_exhausted": days_until_raw,
        "days_until_raw_exhausted_note": (
            "0 means today. null means not within the 7-day forecast."
        ),
        "irrigation_to_refill_today": volumes(dr_today),
        "action": action,
        "schedule_7_days": schedule,
        "history_summary": {
            "start_date": history[0]["date"] if history else None,
            "end_date": history[-1]["date"] if history else None,
            "days": len(history),
            "rain_mm": round(sum(r["rain_mm"] for r in history), 1),
            "irrigation_net_mm": round(sum(r["irrigation_net_mm"] for r in history), 1),
            "etc_mm": round(etc_hist, 1),
            "eta_mm": round(eta_hist, 1),
            "deep_percolation_mm": round(sum(r["deep_percolation_mm"] for r in history), 1),
            "stress_days": stress_days,
            "initial_depletion_mm": round(start, 1),
            "initial_depletion_basis": start_basis,
        },
        "initial_state_sensitivity": {
            "depletion_today_if_soil_was_full_mm": round(dr_wet, 1),
            "depletion_today_if_soil_was_dry_mm": round(dr_dry, 1),
            "spread_mm": spread,
        },
        "irrigation_events_used": [
            {"date": d, "applied_mm": mm} for d, mm in sorted(events.items()) if d in dates
        ],
        "daily_history": history,
    }

    known_start = initial_depletion_mm is not None or spread <= 5.0
    if status == "partial":
        conf = Confidence(level="low", score=0.35, rationale="Soil texture was assumed.")
    elif known_start and soil_source == "caller":
        conf = Confidence(
            level="medium",
            score=0.7,
            rationale="FAO-56 balance with caller soil data and a known starting state; weather "
            "is gridded model data and runoff is not modelled.",
        )
    else:
        conf = Confidence(
            level="low",
            score=0.5,
            rationale="FAO-56 balance, but the soil comes from a global model and/or the starting "
            "soil moisture is unknown. Treat the numbers as a guide and check the field.",
        )

    return ToolEnvelope(
        tool="get_soil_water_balance",
        status=status,  # type: ignore[arg-type]
        data=data,
        provenance=Provenance(
            source="FAO Irrigation and Drainage Paper 56, chapter 8 daily root-zone water balance "
            "(Tables 19 and 22, Eq. 82-88) with Open-Meteo daily ET0 and rain",
            source_urls=[FAO56_CH8_URL, FAO56_CH7_URL, FAO56_ANNEX8_URL, FAO_IWM4_ANNEX1_URL, FORECAST_URL],
            data_mode="computed_from_live",
            geographic_coverage=f"{geo.name}, {geo.state or geo.country} (weather grid ~9-11 km)",
            freshness=f"Weather {series[0]['date']} to {series[-1]['date']}; FAO tables fetched {SOURCES_FETCHED_ON}",
            attribution="FAO-56 (Allen et al., 1998); weather by Open-Meteo.com (CC BY 4.0).",
        ),
        confidence=conf,
        limitations=limitations,
        warnings=warnings,
    )
