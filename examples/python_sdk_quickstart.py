"""Quickstart for using AgriDataKit as a standalone Python library."""

from __future__ import annotations

import asyncio

import agridatakit as agri


async def main() -> None:
    weather = await agri.fetch_weather(location="Guntur", forecast_days=3)
    print(f"Guntur live temp: {weather.data.current.temperature_c}°C ({weather.data.current.weather_summary})")

    soil = await agri.analyze_soil(
        ph=7.8, organic_carbon_pct=0.42, nitrogen_kg_ha=220, phosphorus_kg_ha=12, potassium_kg_ha=310
    )
    print(f"Soil health: {soil.data.overall_health_score}/100 ({soil.data.overall_rating})")

    fert = agri.calculate_fertilizer(crop="chilli", area_acres=2.0, soil_n_kg_ha=220, soil_p_kg_ha=12, soil_k_kg_ha=310)
    print(f"Chilli NPK total cost (2 acres): ₹{int(fert.data.total_estimated_cost_inr):,}")


if __name__ == "__main__":
    asyncio.run(main())
