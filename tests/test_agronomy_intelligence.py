"""Core agronomy, soil, fertilizer, economics, and provenance unit tests."""

from __future__ import annotations

import httpx
import pytest
import respx

from agridatakit.cache import get_cache
from agridatakit.connectors.open_meteo import FORECAST_URL
from agridatakit.intelligence.crops import recommend_crop, search_crops
from agridatakit.intelligence.economics import calculate_farm_profit, compare_markets_net_profit
from agridatakit.intelligence.fertilizer import calculate_fertilizer
from agridatakit.intelligence.irrigation import LITERS_PER_MM_PER_ACRE, get_irrigation_advice
from agridatakit.intelligence.schemes import find_schemes
from agridatakit.intelligence.soil import analyze_soil


@pytest.mark.asyncio
async def test_analyze_soil_complete_shc():
    env = await analyze_soil(
        ph=6.8,
        organic_carbon_pct=0.62,
        nitrogen_kg_ha=250.0,
        phosphorus_kg_ha=14.0,
        potassium_kg_ha=220.0,
        ec_ds_m=0.45,
        soil_texture="Loam",
    )
    assert env.status == "ok"
    assert env.confidence.level == "high"
    assert env.data.overall_rating in ("Good", "Moderate")
    n_item = next(a for a in env.data.assessments if "Nitrogen" in a.parameter)
    assert n_item.rating == "Low"


def test_fertilizer_dap_credit_and_bags():
    env = calculate_fertilizer(crop="paddy", area_acres=2.0, soil_n_kg_ha=350, soil_p_kg_ha=15, soil_k_kg_ha=180)
    assert env.status == "ok"
    prods = {p.product: p for p in env.data.commercial_products}
    dap = prods["DAP (18% N, 46% P2O5)"]
    urea = prods["Urea (46% N)"]
    mop = prods["MOP (60% K2O)"]
    assert dap.total_kg == pytest.approx(dap.kg_per_acre * 2.0, abs=0.2)
    assert urea.kg_per_acre * 0.46 + dap.kg_per_acre * 0.18 == pytest.approx(
        env.data.target_npk_kg_per_acre["N"], abs=0.4
    )
    assert mop.bags_50kg > 0
    assert env.data.total_estimated_cost_inr > 0


@pytest.mark.asyncio
@respx.mock
async def test_irrigation_fao56_math_and_efficiency():
    get_cache().clear()
    respx.get(FORECAST_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "latitude": 16.78,
                "longitude": 80.85,
                "timezone": "Asia/Kolkata",
                "current": {
                    "time": "2026-04-10T10:00",
                    "temperature_2m": 34.0,
                    "relative_humidity_2m": 48.0,
                    "precipitation": 0.0,
                    "wind_speed_10m": 12.0,
                    "weather_code": 0,
                },
                "daily": {
                    "time": ["2026-04-10", "2026-04-11", "2026-04-12", "2026-04-13", "2026-04-14"],
                    "temperature_2m_max": [36.0, 37.0, 36.5, 35.0, 35.0],
                    "temperature_2m_min": [24.0, 24.5, 24.0, 23.5, 23.0],
                    "precipitation_sum": [0.0, 1.0, 5.0, 0.0, 0.0],  # 1.0mm ignored (<3mm); 5.0mm -> 4.0mm effective
                    "et0_fao_evapotranspiration": [6.0, 6.0, 6.0, 5.5, 5.5],  # 3d ET0 = 18.0 mm
                    "wind_speed_10m_max": [16.0, 18.0, 14.0, 15.0, 15.0],
                    "weather_code": [0, 1, 61, 1, 0],
                },
                "hourly": {
                    "soil_moisture_0_to_1cm": [0.16],
                    "soil_moisture_3_to_9cm": [0.20],
                    "soil_temperature_6cm": [30.0],
                },
            },
        )
    )
    drip = await get_irrigation_advice(
        crop="mango", location="Nuzvid", growth_stage="mid", area_acres=2.0, irrigation_method="drip"
    )
    flood = await get_irrigation_advice(
        crop="mango", location="Nuzvid", growth_stage="mid", area_acres=2.0, irrigation_method="flood"
    )
    # Mango mid Kc = 0.90 -> ETc = 18.0 * 0.90 = 16.2 mm; eff rain = 5.0 * 0.8 = 4.0 mm -> net = 12.2 mm
    assert drip.data.et0_next_3d_mm == pytest.approx(18.0, abs=0.01)
    assert drip.data.etc_next_3d_mm == pytest.approx(16.2, abs=0.01)
    assert drip.data.expected_effective_rain_3d_mm == pytest.approx(4.0, abs=0.01)
    assert drip.data.net_irrigation_needed_mm == pytest.approx(12.2, abs=0.01)
    assert drip.data.gross_irrigation_needed_mm == pytest.approx(12.2 / 0.90, abs=0.05)
    assert flood.data.gross_irrigation_needed_mm == pytest.approx(12.2 / 0.55, abs=0.05)
    assert flood.data.water_volume_liters_total > drip.data.water_volume_liters_total * 1.5
    assert drip.data.water_volume_liters_total == pytest.approx(
        drip.data.gross_irrigation_needed_mm * LITERS_PER_MM_PER_ACRE * 2.0, rel=0.01
    )
    assert drip.data.action == "Irrigate Now"


def test_search_crops_and_schemes():
    crops = search_crops(state="Andhra Pradesh", season="kharif")
    assert len(crops.data) >= 8
    schemes = find_schemes(state="Andhra Pradesh", query="drip", farmer_land_acres=2.0)
    ids = {s.scheme_id for s in schemes.data.schemes}
    assert "apmip" in ids and "pmksy-pdmc" in ids


@pytest.mark.asyncio
async def test_postharvest_and_profit():
    ph = await compare_markets_net_profit(
        commodity="Mango", origin_location="Nuzvid", quantity_qtl=30.0, ambient_temp_c=35.0
    )
    assert len(ph.data.options) >= 4
    assert ph.data.best_market == ph.data.options[0].market
    assert ph.provenance.source
    profit = calculate_farm_profit(crop="mango", area_acres=2.0)
    assert profit.data.total_cost_inr == 84000.0
    assert profit.data.breakeven_yield_qtl_per_acre > 0


@pytest.mark.asyncio
async def test_recommend_crop_offline_inputs():
    rec = await recommend_crop(
        season="kharif", soil_ph=6.7, soil_texture="Loam", avg_temp_c=29.0, irrigation_available=True
    )
    assert len(rec.data.recommendations) == 5
    assert rec.data.recommendations[0].suitability_score >= rec.data.recommendations[-1].suitability_score
