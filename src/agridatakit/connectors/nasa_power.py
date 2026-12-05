"""NASA POWER Agroclimatology (AG community) daily connector."""

from __future__ import annotations

from datetime import date

import httpx

from agridatakit.config import get_settings

NASA_POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"


async def fetch_nasa_power_daily(
    latitude: float,
    longitude: float,
    start_date: date,
    end_date: date,
    client: httpx.AsyncClient | None = None,
) -> list[dict[str, float | str]]:
    """Fetch daily precipitation, temperature, RH, and solar radiation from NASA POWER AG."""
    settings = get_settings()
    owns = client is None
    http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    try:
        resp = await http.get(
            NASA_POWER_URL,
            params={
                "parameters": "PRECTOTCORR,T2M,RH2M,ALLSKY_SFC_SW_DWN",
                "community": "AG",
                "longitude": round(longitude, 4),
                "latitude": round(latitude, 4),
                "start": start_date.strftime("%Y%m%d"),
                "end": end_date.strftime("%Y%m%d"),
                "format": "JSON",
            },
        )
        resp.raise_for_status()
        params = resp.json()["properties"]["parameter"]
    finally:
        if owns:
            await http.aclose()

    prec = params.get("PRECTOTCORR") or {}
    t2m = params.get("T2M") or {}
    rh2m = params.get("RH2M") or {}
    rad = params.get("ALLSKY_SFC_SW_DWN") or {}

    rows: list[dict[str, float | str]] = []
    for ymd in sorted(prec.keys()):
        p_val = float(prec[ymd])
        if p_val < 0:  # NASA POWER uses -999 for missing
            p_val = 0.0
        iso_date = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"
        rows.append(
            {
                "date": iso_date,
                "precipitation_mm": round(p_val, 2),
                "temp_c": round(float(t2m.get(ymd, 0.0)), 2),
                "rh_pct": round(float(rh2m.get(ymd, 0.0)), 1),
                "solar_mj_m2_day": round(float(rad.get(ymd, 0.0)), 2),
            }
        )
    return rows
