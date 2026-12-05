"""Open-Meteo live agricultural weather, evapotranspiration (ET0), soil moisture & archive connector."""

from __future__ import annotations

from datetime import date, timedelta

import httpx

from agridatakit.cache import get_cache
from agridatakit.config import get_settings
from agridatakit.geo import resolve_location
from agridatakit.schemas import (
    Confidence,
    CurrentWeather,
    DailyForecastDay,
    Provenance,
    RainfallSummary,
    ToolEnvelope,
    WeatherReport,
)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

WMO_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def decode_wmo(code: int | None) -> str:
    if code is None:
        return "Unknown"
    return WMO_CODES.get(int(code), f"Weather code {code}")


def _detect_agro_alerts(current: CurrentWeather, daily: list[DailyForecastDay]) -> list[str]:
    alerts: list[str] = []
    if current.temperature_c >= 39.0 or any(d.temp_max_c >= 40.0 for d in daily[:3]):
        alerts.append(
            "Heat stress risk (>=39-40°C): Avoid midday spraying; schedule irrigation early morning or evening; pre-cool harvested fruits/vegetables."
        )
    heavy_rain_days = [d.date for d in daily[:3] if d.precipitation_mm >= 35.0]
    if heavy_rain_days:
        alerts.append(
            f"Heavy rainfall risk (>=35 mm/day) on {', '.join(heavy_rain_days)}: Clear field drainage channels and postpone fertilizer/pesticide application."
        )
    if current.wind_speed_kmh >= 25.0 or any((d.wind_speed_max_kmh or 0) >= 30.0 for d in daily[:3]):
        alerts.append(
            "High wind risk (>=25-30 km/h): Avoid foliar/drone spraying due to drift; check fruit orchards (mango/banana) for lodging/drop risk."
        )
    if current.relative_humidity_pct >= 85.0 and 20.0 <= current.temperature_c <= 32.0:
        alerts.append(
            "High humidity fungal risk (RH >=85%): Scout crops for blast, blight, anthracnose, or powdery mildew."
        )
    return alerts


async def fetch_weather(
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    forecast_days: int = 7,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[WeatherReport]:
    """Fetch live hyperlocal weather, FAO ET0, and topsoil moisture from Open-Meteo."""
    forecast_days = max(1, min(14, int(forecast_days)))
    geo = await resolve_location(location, latitude, longitude, client=client)
    settings = get_settings()
    cache = get_cache(ttl=settings.cache_ttl_seconds, db_path=settings.resolved_cache_path)
    cache_key = f"om_weather:{geo.latitude:.3f}:{geo.longitude:.3f}:{forecast_days}"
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
                    "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,et0_fao_evapotranspiration,wind_speed_10m_max,weather_code",
                    "hourly": "soil_moisture_0_to_1cm,soil_moisture_3_to_9cm,soil_temperature_6cm",
                    "timezone": "auto",
                    "forecast_days": forecast_days,
                },
            )
            resp.raise_for_status()
            raw = resp.json()
            cache.set(cache_key, raw)
        finally:
            if owns:
                await http.aclose()

    cur = raw["current"]
    current = CurrentWeather(
        time=str(cur["time"]),
        temperature_c=float(cur["temperature_2m"]),
        relative_humidity_pct=float(cur["relative_humidity_2m"]),
        precipitation_mm=float(cur.get("precipitation") or 0.0),
        wind_speed_kmh=float(cur.get("wind_speed_10m") or 0.0),
        weather_code=int(cur.get("weather_code") or 0),
        weather_summary=decode_wmo(cur.get("weather_code")),
    )

    daily_raw = raw["daily"]
    daily_list: list[DailyForecastDay] = []
    for i, day_str in enumerate(daily_raw["time"]):
        wcode = (daily_raw.get("weather_code") or [None] * len(daily_raw["time"]))[i]
        et0 = (daily_raw.get("et0_fao_evapotranspiration") or [None] * len(daily_raw["time"]))[i]
        wind_max = (daily_raw.get("wind_speed_10m_max") or [None] * len(daily_raw["time"]))[i]
        daily_list.append(
            DailyForecastDay(
                date=day_str,
                temp_max_c=float(daily_raw["temperature_2m_max"][i]),
                temp_min_c=float(daily_raw["temperature_2m_min"][i]),
                precipitation_mm=float(daily_raw["precipitation_sum"][i] or 0.0),
                et0_mm=float(et0) if et0 is not None else None,
                wind_speed_max_kmh=float(wind_max) if wind_max is not None else None,
                weather_code=int(wcode) if wcode is not None else None,
                weather_summary=decode_wmo(wcode),
            )
        )

    hourly = raw.get("hourly") or {}
    sm_top = next((v for v in (hourly.get("soil_moisture_0_to_1cm") or []) if v is not None), None)
    sm_root = next((v for v in (hourly.get("soil_moisture_3_to_9cm") or []) if v is not None), None)
    st_6cm = next((v for v in (hourly.get("soil_temperature_6cm") or []) if v is not None), None)

    alerts = _detect_agro_alerts(current, daily_list)

    # Optional multi-source OpenWeatherMap cross-check when OPENWEATHER_API_KEY is configured
    owm_check = None
    source_urls = [FORECAST_URL]
    source_label = "Open-Meteo Weather & Agrometeorology API (ECMWF/GFS/ICON blend)"
    conf_score = 0.88
    conf_rationale = "Live gridded NWP forecast with FAO-56 ET0 and modeled topsoil moisture."
    if settings.openweather_api_key:
        from agridatakit.connectors.openweather import (
            OWM_WEATHER_URL,
            fetch_openweather_crosscheck,
        )

        owm_check = await fetch_openweather_crosscheck(
            geo.latitude, geo.longitude, open_meteo_temp_c=current.temperature_c, client=client
        )
        if owm_check is not None:
            source_urls.append(OWM_WEATHER_URL)
            source_label = "Open-Meteo (Forecast/ET0/Soil) + OpenWeatherMap Live Station Cross-Check"
            if owm_check.temp_delta_vs_open_meteo_c is not None and abs(owm_check.temp_delta_vs_open_meteo_c) <= 4.0:
                conf_score = 0.93
                conf_rationale = (
                    f"Dual-provider live weather verified: Open-Meteo ({current.temperature_c}°C) and "
                    f"OpenWeatherMap ({owm_check.temperature_c}°C, station {owm_check.station_name}) agree within {abs(owm_check.temp_delta_vs_open_meteo_c):.1f}°C."
                )
            elif owm_check.temp_delta_vs_open_meteo_c is not None:
                alerts.append(
                    f"Weather provider divergence ({owm_check.temp_delta_vs_open_meteo_c:+.1f}°C between OpenWeatherMap and Open-Meteo): local microclimate/cloud cover may vary."
                )

    report = WeatherReport(
        location=geo,
        current=current,
        daily_forecast=daily_list,
        soil_moisture_top_m3m3=round(float(sm_top), 3) if sm_top is not None else None,
        soil_moisture_root_m3m3=round(float(sm_root), 3) if sm_root is not None else None,
        soil_temperature_6cm_c=round(float(st_6cm), 1) if st_6cm is not None else None,
        openweather_crosscheck=owm_check,
        agro_alerts=alerts,
    )

    return ToolEnvelope(
        tool="get_weather",
        status="ok",
        data=report,
        provenance=Provenance(
            source=source_label,
            source_urls=source_urls,
            data_mode="live_api",
            geographic_coverage=f"Grid cell centered near ({raw.get('latitude', geo.latitude):.3f}, {raw.get('longitude', geo.longitude):.3f}), ~9-11 km resolution",
            freshness=f"Current observation time {current.time} ({raw.get('timezone', 'Asia/Kolkata')})",
            attribution="Weather data by Open-Meteo.com (CC BY 4.0)"
            + (" & OpenWeatherMap." if owm_check else "."),
        ),
        confidence=Confidence(
            level="high",
            score=conf_score,
            rationale=conf_rationale,
        ),
        limitations=[
            "Convective monsoon showers can vary sharply within 5-10 km of the grid cell.",
            "Soil moisture values are NWP land-surface model estimates, not in-situ soil probes.",
        ],
        warnings=alerts,
    )


async def fetch_rainfall(
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    history_days: int = 30,
    forecast_days: int = 7,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[RainfallSummary]:
    """Fetch historical rainfall (Open-Meteo Archive, with NASA POWER fallback) + forecast."""
    history_days = max(3, min(180, int(history_days)))
    forecast_days = max(1, min(14, int(forecast_days)))
    geo = await resolve_location(location, latitude, longitude, client=client)

    # Archive API typically has a ~2-day reanalysis lag
    end_dt = date.today() - timedelta(days=2)
    start_dt = end_dt - timedelta(days=history_days - 1)
    settings = get_settings()

    owns = client is None
    http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    source_used = "Open-Meteo ERA5 Historical Archive + Live Forecast"
    source_urls = [ARCHIVE_URL, FORECAST_URL]
    limitations = [
        "ERA5 historical reanalysis lags real-time by ~2 days and smooths localized cloudbursts."
    ]

    try:
        weather_env = await fetch_weather(
            location=geo.name,
            latitude=geo.latitude,
            longitude=geo.longitude,
            forecast_days=forecast_days,
            client=http,
        )
        daily_hist: list[dict[str, float | str]] = []
        try:
            resp = await http.get(
                ARCHIVE_URL,
                params={
                    "latitude": geo.latitude,
                    "longitude": geo.longitude,
                    "start_date": start_dt.isoformat(),
                    "end_date": end_dt.isoformat(),
                    "daily": "precipitation_sum",
                    "timezone": "auto",
                },
            )
            resp.raise_for_status()
            hist_json = resp.json()["daily"]
            for dt_s, mm in zip(hist_json["time"], hist_json["precipitation_sum"], strict=False):
                daily_hist.append({"date": dt_s, "precipitation_mm": round(float(mm or 0.0), 2)})
        except Exception:
            # Fallback to NASA POWER AG if Open-Meteo Archive is unreachable
            from agridatakit.connectors.nasa_power import fetch_nasa_power_daily

            nasa = await fetch_nasa_power_daily(
                geo.latitude, geo.longitude, start_dt, end_dt, client=http
            )
            daily_hist = [
                {"date": row["date"], "precipitation_mm": row["precipitation_mm"]} for row in nasa
            ]
            source_used = "NASA POWER Agroclimatology (History) + Open-Meteo (Forecast)"
            source_urls = ["https://power.larc.nasa.gov/api/temporal/daily/point", FORECAST_URL]
            limitations.append(
                "Used NASA POWER (~0.5° grid) fallback because Open-Meteo Archive was unavailable."
            )
    finally:
        if owns:
            await http.aclose()

    hist_vals = [float(r["precipitation_mm"]) for r in daily_hist]
    hist_total = round(sum(hist_vals), 1)
    rainy_days = sum(1 for v in hist_vals if v >= 2.5)  # IMD rainy day definition: >= 2.5 mm
    max_daily = round(max(hist_vals), 1) if hist_vals else 0.0

    fc_list = [
        {"date": d.date, "precipitation_mm": round(d.precipitation_mm, 2)}
        for d in weather_env.data.daily_forecast
    ]
    fc_total = round(sum(float(r["precipitation_mm"]) for r in fc_list), 1)

    if fc_total >= 50.0:
        outlook = "Wet spell ahead (>=50 mm forecast): ensure field drainage and delay irrigation/spraying."
    elif fc_total >= 15.0:
        outlook = "Moderate rainfall expected (15-50 mm): factor effective rainfall into irrigation schedule."
    elif fc_total >= 2.5:
        outlook = "Light scattered rainfall expected (<15 mm): insufficient alone for high-water crops."
    else:
        outlook = "Dry spell ahead (<2.5 mm forecast): plan supplemental irrigation based on crop stage ETc."

    summary = RainfallSummary(
        location=geo,
        historical_start=start_dt.isoformat(),
        historical_end=end_dt.isoformat(),
        historical_total_mm=hist_total,
        historical_rainy_days=rainy_days,
        historical_max_daily_mm=max_daily,
        forecast_days=forecast_days,
        forecast_total_mm=fc_total,
        daily_history=daily_hist,
        daily_forecast=fc_list,
        rainfall_outlook=outlook,
    )

    return ToolEnvelope(
        tool="get_rainfall",
        status="ok",
        data=summary,
        provenance=Provenance(
            source=source_used,
            source_urls=source_urls,
            data_mode="live_api",
            geographic_coverage=f"Point ({geo.latitude:.4f}, {geo.longitude:.4f}) — {geo.name}, {geo.state or geo.country}",
            freshness=f"History {start_dt.isoformat()}..{end_dt.isoformat()} + {forecast_days}-day live forecast",
            attribution="Open-Meteo (CC BY 4.0) / NASA POWER Agroclimatology (Public Domain).",
        ),
        confidence=Confidence(
            level="high",
            score=0.85,
            rationale="Combines daily reanalysis rainfall history (using IMD >=2.5 mm rainy-day standard) with live NWP forecast.",
        ),
        limitations=limitations,
    )
