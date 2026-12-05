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
