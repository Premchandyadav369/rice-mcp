"""AgriDataKit — Open-source Python SDK for Indian & global agricultural intelligence."""

from agridatakit.connectors.agmarknet import fetch_mandi_prices
from agridatakit.connectors.groq_ai import (
    ask_rice_agent,
    diagnose_crop_symptoms,
    transcribe_farmer_voice,
)
from agridatakit.connectors.imd import fetch_imd_city_weather
from agridatakit.connectors.nasa_power import fetch_nasa_power_daily
from agridatakit.connectors.open_meteo import fetch_rainfall, fetch_weather
from agridatakit.connectors.openweather import (
    fetch_openweather_crosscheck,
    fetch_spray_and_air_quality,
)
from agridatakit.connectors.soilgrids import classify_usda_texture, fetch_soil_profile
from agridatakit.geo import estimate_road_distance_km, haversine_km, resolve_location
from agridatakit.intelligence.advisory import get_agri_advisory
from agridatakit.intelligence.crops import recommend_crop, search_crops
from agridatakit.intelligence.economics import (
    calculate_farm_profit,
    compare_commodities,
    compare_markets_net_profit,
)
from agridatakit.intelligence.fertilizer import calculate_fertilizer
from agridatakit.intelligence.irrigation import get_irrigation_advice
from agridatakit.intelligence.schemes import find_schemes
from agridatakit.intelligence.soil import analyze_soil

__version__ = "0.2.0"

__all__ = [
    "__version__",
    "analyze_soil",
    "ask_rice_agent",
    "calculate_farm_profit",
    "calculate_fertilizer",
    "classify_usda_texture",
    "compare_commodities",
    "compare_markets_net_profit",
    "diagnose_crop_symptoms",
    "estimate_road_distance_km",
    "fetch_imd_city_weather",
    "fetch_mandi_prices",
    "fetch_nasa_power_daily",
    "fetch_openweather_crosscheck",
    "fetch_rainfall",
    "fetch_soil_profile",
    "fetch_spray_and_air_quality",
    "fetch_weather",
    "find_schemes",
    "get_agri_advisory",
    "get_irrigation_advice",
    "haversine_km",
    "recommend_crop",
    "resolve_location",
    "search_crops",
    "transcribe_farmer_voice",
]
