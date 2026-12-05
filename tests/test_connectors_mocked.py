"""Mocked HTTP connector tests (failure fallbacks, urban SoilGrids offset, AGMARKNET live & fallback, IMD 401)."""

from __future__ import annotations

import httpx
import pytest
import respx

from agridatakit.cache import get_cache
from agridatakit.connectors.agmarknet import DATA_GOV_AGMARKNET_URL, fetch_mandi_prices
from agridatakit.connectors.imd import fetch_imd_city_weather
from agridatakit.connectors.nasa_power import NASA_POWER_URL
from agridatakit.connectors.open_meteo import ARCHIVE_URL, FORECAST_URL, fetch_rainfall
from agridatakit.connectors.soilgrids import SOILGRIDS_URL, fetch_soil_profile


@pytest.fixture(autouse=True)
def clear_cache():
    get_cache().clear()
    yield
    get_cache().clear()


@pytest.mark.asyncio
@respx.mock
async def test_rainfall_falls_back_to_nasa_power_when_archive_fails():
    respx.get(FORECAST_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "latitude": 16.79,
                "longitude": 80.85,
                "timezone": "Asia/Kolkata",
                "current": {
                    "time": "2026-04-10T10:00",
                    "temperature_2m": 32.0,
                    "relative_humidity_2m": 60.0,
                    "precipitation": 0.0,
                    "wind_speed_10m": 8.0,
                    "weather_code": 1,
                },
                "daily": {
                    "time": ["2026-04-10", "2026-04-11", "2026-04-12"],
                    "temperature_2m_max": [34.0, 35.0, 34.0],
                    "temperature_2m_min": [23.0, 23.0, 22.0],
                    "precipitation_sum": [0.0, 12.0, 8.0],
                    "et0_fao_evapotranspiration": [5.0, 5.2, 4.9],
                    "wind_speed_10m_max": [12.0, 14.0, 11.0],
                    "weather_code": [1, 61, 61],
                },
                "hourly": {},
            },
        )
    )
    respx.get(ARCHIVE_URL).mock(return_value=httpx.Response(503))
    respx.get(NASA_POWER_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "properties": {
                    "parameter": {
                        "PRECTOTCORR": {"20260401": 0.0, "20260402": 10.5, "20260403": 4.2},
                        "T2M": {"20260401": 30.0, "20260402": 29.0, "20260403": 31.0},
                        "RH2M": {"20260401": 55.0, "20260402": 65.0, "20260403": 60.0},
                        "ALLSKY_SFC_SW_DWN": {"20260401": 21.0, "20260402": 18.0, "20260403": 20.0},
                    }
                }
            },
        )
    )
    env = await fetch_rainfall(location="Nuzvid", history_days=3, forecast_days=3)
    assert "NASA POWER" in env.provenance.source
    assert env.data.historical_total_mm == pytest.approx(14.7, abs=0.1)
    assert env.data.historical_rainy_days == 2
    assert env.data.forecast_total_mm == pytest.approx(20.0, abs=0.1)


@pytest.mark.asyncio
@respx.mock
async def test_soilgrids_rural_offset_fallback_on_urban_null():
    null_payload = {
        "properties": {
            "layers": [
                {"name": "phh2o", "unit_measure": {"d_factor": 10}, "depths": [{"label": "0-5cm", "values": {"mean": None}}]},
                {"name": "clay", "unit_measure": {"d_factor": 10}, "depths": [{"label": "0-5cm", "values": {"mean": None}}]},
            ]
        }
    }
    rural_payload = {
        "properties": {
            "layers": [
                {"name": "phh2o", "unit_measure": {"d_factor": 10}, "depths": [{"label": "0-5cm", "values": {"mean": 67}}]},
                {"name": "soc", "unit_measure": {"d_factor": 10}, "depths": [{"label": "0-5cm", "values": {"mean": 120}}]},
                {"name": "nitrogen", "unit_measure": {"d_factor": 100}, "depths": [{"label": "0-5cm", "values": {"mean": 110}}]},
                {"name": "clay", "unit_measure": {"d_factor": 10}, "depths": [{"label": "0-5cm", "values": {"mean": 280}}]},
                {"name": "sand", "unit_measure": {"d_factor": 10}, "depths": [{"label": "0-5cm", "values": {"mean": 420}}]},
                {"name": "silt", "unit_measure": {"d_factor": 10}, "depths": [{"label": "0-5cm", "values": {"mean": 300}}]},
            ]
        }
    }
    route = respx.get(SOILGRIDS_URL)
    route.side_effect = [httpx.Response(200, json=null_payload), httpx.Response(200, json=rural_payload)]

    env = await fetch_soil_profile(location="Vijayawada")
    assert env.status == "ok"
    assert env.data.used_rural_offset is True
    assert env.data.depth_0_5cm.ph == 6.7
    assert env.data.depth_0_5cm.organic_carbon_pct == 1.2
    assert env.data.depth_0_5cm.usda_texture == "Clay Loam"


@pytest.mark.asyncio
@respx.mock
async def test_agmarknet_live_mode_when_key_set(monkeypatch):
    monkeypatch.setenv("DATA_GOV_IN_API_KEY", "test-key-123")
    from agridatakit.config import get_settings

    get_settings.cache_clear()
    try:
        respx.get(DATA_GOV_AGMARKNET_URL).mock(
            return_value=httpx.Response(
                200,
                json={
                    "records": [
                        {
                            "commodity": "Mango",
                            "variety": "Banganapalli",
                            "market": "Vijayawada",
                            "district": "NTR",
                            "state": "Andhra Pradesh",
                            "arrival_date": "10/04/2026",
                            "min_price": "4200",
                            "modal_price": "5100",
                            "max_price": "6000",
                        }
                    ]
                },
            )
        )
        env = await fetch_mandi_prices(commodity="Mango", state="Andhra Pradesh")
        assert env.provenance.data_mode == "live_api"
        assert env.confidence.level == "high"
        assert env.data.records[0].modal_price_inr_per_qtl == 5100.0
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
@respx.mock
async def test_imd_401_handled_gracefully():
    respx.get("https://city.imd.gov.in/api/cityweather.php").mock(return_value=httpx.Response(401))
    res = await fetch_imd_city_weather("43181")
    assert res["available"] is False
    assert res["status_code"] == 401


@pytest.mark.asyncio
@respx.mock
async def test_openweather_spray_and_aqi_mocked(monkeypatch):
    monkeypatch.setenv("OPENWEATHER_API_KEY", "test-owm-key")
    from agridatakit.config import get_settings
    from agridatakit.connectors.openweather import (
        OWM_AIR_POLLUTION_URL,
        OWM_WEATHER_URL,
        fetch_spray_and_air_quality,
    )

    get_settings.cache_clear()
    try:
        respx.get(OWM_WEATHER_URL).mock(
            return_value=httpx.Response(
                200,
                json={
                    "name": "Nuzvid",
                    "main": {"temp": 26.5, "feels_like": 27.0, "humidity": 62, "pressure": 1012},
                    "wind": {"speed": 2.0},  # 7.2 km/h -> Good spray window
                    "weather": [{"description": "clear sky"}],
                },
            )
        )
        respx.get(OWM_AIR_POLLUTION_URL).mock(
            return_value=httpx.Response(
                200,
                json={"list": [{"main": {"aqi": 2}, "components": {"pm2_5": 14.2, "o3": 68.0}}]},
            )
        )
        env = await fetch_spray_and_air_quality(location="Nuzvid")
        assert env.status == "ok"
        assert env.data.spray_suitability == "Good"
        assert env.data.aqi_label == "Fair"
        assert env.data.pm2_5_ug_m3 == 14.2
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
@respx.mock
async def test_groq_copilot_and_crop_doctor_mocked(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    from agridatakit.config import get_settings
    from agridatakit.connectors.groq_ai import (
        GROQ_CHAT_URL,
        ask_rice_agent,
        diagnose_crop_symptoms,
    )

    get_settings.cache_clear()
    try:
        route = respx.post(GROQ_CHAT_URL)
        route.side_effect = [
            httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "calculate_fertilizer",
                                            "arguments": '{"crop": "mango", "area_acres": 2.0}',
                                        },
                                    }
                                ],
                            }
                        }
                    ]
                },
            ),
            httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "For 2 acres of mango, apply DAP, Urea, and MOP per ICAR split schedule.",
                            }
                        }
                    ]
                },
            ),
            httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": '{"differentials":[{"condition":"Mango Anthracnose","category":"Fungal","likelihood":"High","matching_clues":["black sunken spots"],"cultural_and_ipm_actions":["prune infected twigs","improve canopy airflow"]}],"immediate_field_checks":["inspect panicles"],"escalation_guidance":"Contact KVK Eluru"}',
                            }
                        }
                    ]
                },
            ),
        ]

        ans = await ask_rice_agent("How much fertilizer for 2 acres of mango?")
        assert ans.status == "ok"
        assert "calculate_fertilizer" in ans.data.tools_invoked
        assert "DAP" in ans.data.answer

        doc = await diagnose_crop_symptoms(
            crop="mango", symptoms="black sunken spots on fruits after humid mornings"
        )
        assert doc.status == "ok"
        assert doc.data.differentials[0].condition == "Mango Anthracnose"
    finally:
        get_settings.cache_clear()
