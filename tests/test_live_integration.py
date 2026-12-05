"""Live network integration tests against Open-Meteo, NASA POWER, and ISRIC SoilGrids.

Run explicitly with: `uv run pytest -m live`
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from agridatakit import (
    ask_rice_agent,
    diagnose_crop_symptoms,
    fetch_nasa_power_daily,
    fetch_rainfall,
    fetch_soil_profile,
    fetch_spray_and_air_quality,
    fetch_weather,
    get_agri_advisory,
    get_irrigation_advice,
)
from agridatakit.config import get_settings


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_open_meteo_weather_and_rainfall_nuzvid():
    w = await fetch_weather(location="Nuzvid", forecast_days=5)
    assert w.status == "ok"
    assert w.provenance.data_mode == "live_api"
    assert -10.0 <= w.data.current.temperature_c <= 55.0
    assert len(w.data.daily_forecast) == 5

    r = await fetch_rainfall(location="Nuzvid", history_days=10, forecast_days=5)
    assert r.status == "ok"
    assert r.data.historical_total_mm >= 0.0
    assert len(r.data.daily_history) >= 5


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_nasa_power_ag():
    end_d = date.today() - timedelta(days=5)
    start_d = end_d - timedelta(days=4)
    rows = await fetch_nasa_power_daily(16.788, 80.846, start_d, end_d)
    assert len(rows) >= 3
    assert "precipitation_mm" in rows[0]


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_soilgrids_rural_and_urban_offset():
    # Rural Nuzvid farm coordinate
    rural = await fetch_soil_profile(latitude=16.82, longitude=80.88)
    assert rural.status == "ok"
    assert rural.data.depth_0_5cm.ph is not None
    assert rural.data.depth_0_5cm.usda_texture is not None

    # Urban Vijayawada should automatically recover via rural offset
    urban = await fetch_soil_profile(location="Vijayawada")
    assert urban.status == "ok"
    assert urban.data.depth_0_5cm.ph is not None


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_full_farm_advisory_and_irrigation():
    irr = await get_irrigation_advice(crop="mango", location="Nuzvid", growth_stage="mid", area_acres=2.0)
    assert irr.status == "ok"
    assert irr.data.et0_next_3d_mm > 0

    adv = await get_agri_advisory(crop="mango", location="Nuzvid", growth_stage="mid", area_acres=2.0)
    assert adv.status == "ok"
    assert adv.data.localized_summary["te"]
    assert len(adv.data.priority_actions) >= 3


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_openweather_crosscheck_and_spray():
    settings = get_settings()
    if not settings.openweather_api_key:
        pytest.skip("OPENWEATHER_API_KEY not set")
    w = await fetch_weather(location="Nuzvid", forecast_days=3)
    assert w.data.openweather_crosscheck is not None
    assert w.data.openweather_crosscheck.pressure_hpa > 900

    spray = await fetch_spray_and_air_quality(location="Nuzvid")
    assert spray.status == "ok"
    assert spray.data.spray_suitability in ("Good", "Caution", "Avoid Spraying")
    assert spray.data.aqi_index_1_to_5 in (1, 2, 3, 4, 5)


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_groq_copilot_and_crop_doctor():
    settings = get_settings()
    if not settings.groq_api_key:
        pytest.skip("GROQ_API_KEY not set")
    ans = await ask_rice_agent(
        "I have 2 acres of Banganapalli mango in Nuzvid. What is the weather right now and how many fertilizer bags do I need?",
        language="English",
    )
    assert ans.status == "ok"
    assert len(ans.data.tools_invoked) >= 1
    assert len(ans.data.answer) > 40

    doc = await diagnose_crop_symptoms(
        crop="mango",
        location="Nuzvid",
        symptoms="Black sunken spots on ripening fruits and dark lesions on young leaves after humid mornings.",
    )
    assert doc.status == "ok"
    assert len(doc.data.differentials) >= 1
    assert doc.data.weather_context is not None
