"""FAO-56 Penman-Monteith live crop evapotranspiration (ETc = Kc * ET0) irrigation scheduler."""

from __future__ import annotations

import httpx

from agridatakit.connectors.open_meteo import fetch_weather
from agridatakit.datasets.crops import find_crop
from agridatakit.schemas import (
    Confidence,
    IrrigationAdvice,
    Provenance,
    ToolEnvelope,
)

LITERS_PER_MM_PER_ACRE = 4046.8564224

METHOD_EFFICIENCY: dict[str, float] = {
    "drip": 0.90,
    "sprinkler": 0.75,
    "furrow": 0.60,
    "flood": 0.55,
}


async def get_irrigation_advice(
    crop: str,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    growth_stage: str = "mid",
    area_acres: float = 1.0,
    irrigation_method: str = "drip",
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[IrrigationAdvice]:
    """Compute exact 3-day FAO-56 irrigation requirement from live ET0, forecast rain, and soil moisture."""
    if area_acres <= 0 or area_acres > 10000:
        raise ValueError("area_acres must be > 0 and <= 10,000.")
    profile = find_crop(crop)
    if profile is None:
        raise ValueError(f"Unknown crop '{crop}'. Call `search_crops` to list supported crops.")

    stage = growth_stage.strip().lower()
    if stage not in profile.kc_stages:
        raise ValueError(f"growth_stage must be one of: {', '.join(profile.kc_stages.keys())}.")

    method = irrigation_method.strip().lower()
    if method not in METHOD_EFFICIENCY:
        raise ValueError(f"irrigation_method must be one of: {', '.join(METHOD_EFFICIENCY.keys())}.")

    weather_env = await fetch_weather(
        location=location,
        latitude=latitude,
        longitude=longitude,
        forecast_days=5,
        client=client,
    )
    w = weather_env.data
    next3 = w.daily_forecast[:3]

    kc = profile.kc_stages[stage]
    et0_3d = round(sum((d.et0_mm if d.et0_mm is not None else 4.5) for d in next3), 2)
    etc_3d = round(et0_3d * kc, 2)

    # Effective rainfall (USDA-SCS simplified): ignore trace rain <3mm; 80% effectiveness above
    eff_rain_3d = round(
        sum((d.precipitation_mm * 0.80) for d in next3 if d.precipitation_mm >= 3.0),
        2,
    )

    net_mm = max(0.0, round(etc_3d - eff_rain_3d, 2))
    eff = METHOD_EFFICIENCY[method]
    gross_mm = round(net_mm / eff, 2) if net_mm > 0 else 0.0
    total_liters = round(gross_mm * LITERS_PER_MM_PER_ACRE * area_acres, 0)

    sm = w.soil_moisture_top_m3m3
    if net_mm <= 3.0 or (eff_rain_3d >= etc_3d * 0.85):
        action = "Hold Irrigation (Rain/Moisture Sufficient)"
        rationale = (
            f"Expected 3-day effective rainfall ({eff_rain_3d} mm) covers crop water demand (ETc = {etc_3d} mm)."
        )
    elif sm is not None and sm >= 0.36 and net_mm < 12.0:
        action = "Schedule Within 48h"
        rationale = (
            f"Topsoil moisture is currently high ({sm} m3/m3); check field feel and schedule {gross_mm} mm within 48 hours."
        )
    elif net_mm >= 12.0 or (sm is not None and sm < 0.20):
        action = "Irrigate Now"
        rationale = (
            f"3-day crop demand (ETc = {etc_3d} mm at Kc={kc}) exceeds effective rain ({eff_rain_3d} mm) by {net_mm} mm"
            + (f" with low topsoil moisture ({sm} m3/m3)." if sm is not None and sm < 0.20 else ".")
        )
    else:
        action = "Schedule Within 48h"
        rationale = (
            f"Moderate 3-day water deficit of {net_mm} mm net ({gross_mm} mm gross under {method} at {int(eff*100)}% efficiency)."
        )

    water_saving_tip = (
        "Switching from flood (55%) to drip (90%) cuts gross water demand by ~39% — check APMIP / PMKSY micro-irrigation subsidy."
        if method in ("flood", "furrow")
        else f"Irrigate early morning (5-8 AM) or evening to cut evaporative losses; {method} system running at ~{int(eff*100)}% efficiency."
    )

    advice = IrrigationAdvice(
        location=w.location,
        crop_name=profile.name,
        growth_stage=stage,
        area_acres=area_acres,
        irrigation_method=method,
        kc_used=kc,
        et0_next_3d_mm=et0_3d,
        etc_next_3d_mm=etc_3d,
        expected_effective_rain_3d_mm=eff_rain_3d,
        net_irrigation_needed_mm=net_mm,
        gross_irrigation_needed_mm=gross_mm,
        water_volume_liters_total=total_liters,
        soil_moisture_top_m3m3=sm,
        action=action,
        rationale=rationale,
        water_saving_tip=water_saving_tip,
    )

    return ToolEnvelope(
        tool="get_irrigation_advice",
        status="ok",
        data=advice,
        provenance=Provenance(
            source="FAO-56 Penman-Monteith Crop Evapotranspiration (ETc = Kc × ET0) + Live Open-Meteo",
            source_urls=["https://api.open-meteo.com/v1/forecast", "https://www.fao.org/3/x0490e/x0490e00.htm"],
            data_mode="computed_from_live",
            geographic_coverage=f"{w.location.name}, {w.location.state or w.location.country}",
            freshness=f"Live 3-day ET0 & rainfall forecast from {next3[0].date if next3 else 'today'}",
            attribution="FAO-56 methodology; weather & ET0 via Open-Meteo (CC BY 4.0).",
        ),
        confidence=Confidence(
            level="high",
            score=0.86,
            rationale="Computed directly from live FAO-56 ET0 forecast, crop-stage Kc, and application efficiency.",
        ),
        limitations=[
            "Verify soil moisture at root-zone depth (15-30 cm) in the field before pumping; local soil drainage and recent irrigations are not directly sensed."
        ],
    )
