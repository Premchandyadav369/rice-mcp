"""AgriDataKit — Open-source Python SDK for Indian & global agricultural intelligence (v1.0)."""

from agridatakit.client import RiceSDK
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
from agridatakit.dpi import build_ondc_beckn_agr10_payload, verify_agristack_ufsi_consent
from agridatakit.geo import estimate_road_distance_km, haversine_km, resolve_location
from agridatakit.guardrails import build_verified_facts_from_tools, scan_chemical_safety
from agridatakit.intelligence.advisory import get_agri_advisory
from agridatakit.intelligence.crops import recommend_crop, search_crops
from agridatakit.intelligence.economics import (
    calculate_farm_profit,
    compare_commodities,
    compare_markets_net_profit,
)
from agridatakit.intelligence.farm_twin import (
    get_farm_twin_status,
    log_farm_activity,
    register_farm_twin,
)
from agridatakit.intelligence.fertilizer import calculate_fertilizer
from agridatakit.intelligence.irrigation import get_irrigation_advice
from agridatakit.intelligence.schemes import find_schemes
from agridatakit.intelligence.soil import analyze_soil
from agridatakit.intelligence.super_os import (
    audit_block_dmrv,
    export_ondc_catalog_item,
    simulate_iot_vpd_vra,
    trigger_parametric_insurance,
    verify_eudr_export_compliance,
    verify_seed_qr_and_bulk_basket,
)
from agridatakit.plotting import (
    RiceChart,
    plot_cluster_cashflow_stack,
    plot_mandi_net_waterfall,
    plot_parametric_risk_curve,
    plot_soil_health_radar,
    plot_vra_prescription_chart,
)
from agridatakit.storage import FarmTwinStore, get_farm_store

__version__ = "1.1.0"

__all__ = [
    "FarmTwinStore",
    "RiceChart",
    "RiceSDK",
    "__version__",
    "analyze_soil",
    "ask_rice_agent",
    "audit_block_dmrv",
    "build_ondc_beckn_agr10_payload",
    "build_verified_facts_from_tools",
    "calculate_farm_profit",
    "calculate_fertilizer",
    "classify_usda_texture",
    "compare_commodities",
    "compare_markets_net_profit",
    "diagnose_crop_symptoms",
    "estimate_road_distance_km",
    "export_ondc_catalog_item",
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
    "get_farm_store",
    "get_farm_twin_status",
    "get_irrigation_advice",
    "haversine_km",
    "log_farm_activity",
    "plot_cluster_cashflow_stack",
    "plot_mandi_net_waterfall",
    "plot_parametric_risk_curve",
    "plot_soil_health_radar",
    "plot_vra_prescription_chart",
    "recommend_crop",
    "register_farm_twin",
    "resolve_location",
    "scan_chemical_safety",
    "search_crops",
    "simulate_iot_vpd_vra",
    "transcribe_farmer_voice",
    "trigger_parametric_insurance",
    "verify_agristack_ufsi_consent",
    "verify_eudr_export_compliance",
    "verify_seed_qr_and_bulk_basket",
]
