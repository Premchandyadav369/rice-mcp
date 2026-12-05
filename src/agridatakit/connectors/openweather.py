"""OpenWeatherMap live connector for multi-source weather cross-check, AQI, and spray-window advisory."""

from __future__ import annotations

import httpx

from agridatakit.cache import get_cache
from agridatakit.config import get_settings
from agridatakit.geo import resolve_location
from agridatakit.schemas import (
    Confidence,
    OpenWeatherCrossCheck,
    Provenance,
    SprayWindowReport,
    ToolEnvelope,
)

OWM_WEATHER_URL = "https://api.openweathermap.org/data/2.5/weather"
OWM_AIR_POLLUTION_URL = "https://api.openweathermap.org/data/2.5/air_pollution"

AQI_LABELS = {
    1: "Good",
    2: "Fair",
    3: "Moderate",
    4: "Poor",
    5: "Very Poor",
}


async def fetch_openweather_crosscheck(
    latitude: float,
    longitude: float,
    open_meteo_temp_c: float | None = None,
    client: httpx.AsyncClient | None = None,
) -> OpenWeatherCrossCheck | None:
    """Fetch OpenWeatherMap current conditions to cross-verify Open-Meteo readings."""
    settings = get_settings()
    if not settings.openweather_api_key:
        return None

    cache = get_cache(ttl=settings.cache_ttl_seconds, db_path=settings.resolved_cache_path)
    ck = f"owm_cur:{latitude:.3f}:{longitude:.3f}"
    raw = cache.get(ck)
    if raw is None:
        owns = client is None
        http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
        try:
            resp = await http.get(
                OWM_WEATHER_URL,
                params={
                    "lat": latitude,
                    "lon": longitude,
                    "appid": settings.openweather_api_key,
                    "units": "metric",
                },
            )
            resp.raise_for_status()
            raw = resp.json()
            cache.set(ck, raw)
        except Exception:
            return None
        finally:
            if owns:
                await http.aclose()

    main = raw.get("main") or {}
    wind_ms = float((raw.get("wind") or {}).get("speed") or 0.0)
    temp_c = round(float(main.get("temp", 0.0)), 2)
    delta = round(temp_c - open_meteo_temp_c, 2) if open_meteo_temp_c is not None else None
    desc = ((raw.get("weather") or [{}])[0]).get("description", "unknown")

    return OpenWeatherCrossCheck(
        station_name=str(raw.get("name") or f"{latitude:.3f},{longitude:.3f}"),
        temperature_c=temp_c,
        feels_like_c=round(float(main.get("feels_like", temp_c)), 2),
        humidity_pct=float(main.get("humidity", 0.0)),
        pressure_hpa=float(main.get("pressure", 1013.0)),
        wind_speed_kmh=round(wind_ms * 3.6, 1),
        description=str(desc),
        temp_delta_vs_open_meteo_c=delta,
    )


async def fetch_spray_and_air_quality(
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[SprayWindowReport]:
    """Evaluate foliar/drone spraying window & local air quality using live OpenWeatherMap APIs."""
    settings = get_settings()
    if not settings.openweather_api_key:
        raise ValueError(
            "OPENWEATHER_API_KEY is not configured. Add it to .env to use live OpenWeatherMap AQI and spray-window checks."
        )

    geo = await resolve_location(location, latitude, longitude, client=client)
    owns = client is None
    http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    try:
        w_resp = await http.get(
            OWM_WEATHER_URL,
            params={
                "lat": geo.latitude,
                "lon": geo.longitude,
                "appid": settings.openweather_api_key,
                "units": "metric",
            },
        )
        w_resp.raise_for_status()
        w_json = w_resp.json()

        aqi_val: int | None = None
        pm25: float | None = None
        o3: float | None = None
        try:
            a_resp = await http.get(
                OWM_AIR_POLLUTION_URL,
                params={
                    "lat": geo.latitude,
                    "lon": geo.longitude,
                    "appid": settings.openweather_api_key,
                },
            )
            a_resp.raise_for_status()
            a_item = (a_resp.json().get("list") or [{}])[0]
            aqi_val = int((a_item.get("main") or {}).get("aqi", 0)) or None
            comps = a_item.get("components") or {}
            pm25 = round(float(comps["pm2_5"]), 1) if "pm2_5" in comps else None
            o3 = round(float(comps["o3"]), 1) if "o3" in comps else None
        except Exception:
            pass
    finally:
        if owns:
            await http.aclose()

    main = w_json["main"]
    temp_c = round(float(main["temp"]), 1)
    feels_c = round(float(main.get("feels_like", temp_c)), 1)
    rh = float(main["humidity"])
    pressure = float(main.get("pressure", 1013.0))
    wind_kmh = round(float((w_json.get("wind") or {}).get("speed", 0.0)) * 3.6, 1)
    rain_1h = float((w_json.get("rain") or {}).get("1h", 0.0))

    reasons: list[str] = []
    avoid = False
    caution = False

    if rain_1h > 0.2:
        avoid = True
        reasons.append(f"Active rainfall ({rain_1h} mm/h) will wash off foliar spray.")
    if wind_kmh > 15.0:
        avoid = True
        reasons.append(f"Wind speed {wind_kmh} km/h exceeds 15 km/h safe drift threshold (especially for drone/boom spraying).")
    elif wind_kmh > 10.0:
        caution = True
        reasons.append(f"Moderate wind ({wind_kmh} km/h): use coarse/anti-drift nozzles and keep boom/drone low.")
    if temp_c >= 34.0:
        avoid = True
        reasons.append(f"High temperature ({temp_c}°C): rapid droplet evaporation and phytotoxicity/leaf-burn risk.")
    elif temp_c >= 30.0:
        caution = True
        reasons.append(f"Warm temperature ({temp_c}°C): wait for early morning or late afternoon.")
    if rh < 35.0:
        caution = True
        reasons.append(f"Low humidity ({rh}%): droplets evaporate rapidly before leaf absorption.")
    if o3 is not None and o3 > 120.0:
        caution = True
        reasons.append(f"Elevated ground-level ozone ({o3} ug/m3) can add crop foliar stress.")

    if not reasons:
        reasons.append(
            f"Favorable microclimate: {temp_c}°C, {rh}% RH, low wind ({wind_kmh} km/h), no active rain."
        )

    suitability = "Avoid Spraying" if avoid else ("Caution" if caution else "Good")
    report = SprayWindowReport(
        location=geo,
        temperature_c=temp_c,
        feels_like_c=feels_c,
        humidity_pct=rh,
        wind_speed_kmh=wind_kmh,
        pressure_hpa=pressure,
        aqi_index_1_to_5=aqi_val,
        aqi_label=AQI_LABELS.get(aqi_val) if aqi_val else None,
        pm2_5_ug_m3=pm25,
        ozone_ug_m3=o3,
        spray_suitability=suitability,
        spray_reasons=reasons,
        best_spray_hours_note="Ideal spraying windows in Andhra Pradesh / India are typically 6:00–9:00 AM or 4:30–6:30 PM when wind is <10 km/h and bees are less active.",
    )

    return ToolEnvelope(
        tool="get_spray_and_air_quality",
        status="ok",
        data=report,
        provenance=Provenance(
            source="OpenWeatherMap Live Current Weather & Air Pollution API",
            source_urls=[OWM_WEATHER_URL, OWM_AIR_POLLUTION_URL],
            data_mode="live_api",
            geographic_coverage=f"Nearest station/grid to {geo.name} ({geo.latitude:.4f}, {geo.longitude:.4f})",
            freshness="Real-time OpenWeatherMap telemetry",
            attribution="Weather & Air Quality data provided by OpenWeatherMap.",
        ),
        confidence=Confidence(
            level="high",
            score=0.88,
            rationale="Live station/model wind, temperature, humidity, rainfall, and air quality telemetry.",
        ),
        limitations=[
            "Always check physical wind gusts in your plot with a ribbon/anemometer before drone or pesticide spraying.",
            "Respect pollinator safety (avoid spraying insecticides during peak flowering/bee foraging).",
        ],
        warnings=[r for r in reasons if avoid],
    )
