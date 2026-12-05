"""RICE MCP Server — Official Python MCP SDK (FastMCP) server for agricultural intelligence.

Exposes 14 evidence-backed agricultural tools, 4 MCP resources, and 3 workflow prompts.
Supports both `stdio` (Claude Desktop, Cursor, MCP Inspector) and `streamable-http`.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from mcp.server.fastmcp import FastMCP

from agridatakit.config import get_settings
from agridatakit.connectors.agmarknet import fetch_mandi_prices
from agridatakit.connectors.groq_ai import ask_rice_agent, diagnose_crop_symptoms
from agridatakit.connectors.open_meteo import fetch_rainfall, fetch_weather
from agridatakit.connectors.openweather import fetch_spray_and_air_quality
from agridatakit.connectors.soilgrids import fetch_soil_profile
from agridatakit.datasets.ap_locations import INDIA_AGRI_LOCATIONS
from agridatakit.datasets.crops import CROP_PROFILES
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
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope


def _error_envelope(tool_name: str, exc: Exception) -> dict[str, Any]:
    env: ToolEnvelope[dict[str, str]] = ToolEnvelope(
        tool=tool_name,
        status="error",
        data={"error_type": type(exc).__name__, "message": str(exc)},
        provenance=Provenance(
            source="RICE MCP Input Validator / Runtime Guard",
            data_mode="computed_from_user_input",
            geographic_coverage="N/A",
            freshness="N/A",
        ),
        confidence=Confidence(level="low", score=0.0, rationale="Tool call did not succeed."),
        limitations=["Check input parameters or network connectivity and retry."],
        warnings=[str(exc)],
    )
    return env.model_dump(mode="json")


def create_mcp_server(host: str = "0.0.0.0", port: int = 8000) -> FastMCP:
    """Create and configure the RICE FastMCP server instance."""
    mcp = FastMCP(
        name="RICE MCP — Agricultural Intelligence",
        instructions=(
            "You are connected to RICE MCP, an evidence-first open-source agricultural intelligence "
            "server (India-first with Andhra Pradesh flagship coverage, globally usable via coordinates). "
            "Every tool returns a structured envelope containing `data`, `provenance`, `confidence`, "
            "`limitations`, and `warnings`. Always communicate data freshness, source, and uncertainty "
            "honestly—especially when mandi prices come from `reference_fallback` or soil values come "
            "from 250m SoilGrids rather than a lab Soil Health Card."
        ),
        host=host,
        port=port,
    )

    # ------------------------------------------------------------------
    # 14 AGRICULTURAL INTELLIGENCE MCP TOOLS
    # ------------------------------------------------------------------

    @mcp.tool()
    async def get_weather(
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        forecast_days: int = 7,
    ) -> dict[str, Any]:
        """Get live local weather, 1-14 day forecast, FAO-56 ET0, topsoil moisture, and agro alerts.

        Provide either a village/town/district `location` (e.g. 'Nuzvid', 'Guntur', 'Anantapur')
        or `latitude` and `longitude`.
        """
        try:
            res = await fetch_weather(location, latitude, longitude, forecast_days)
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("get_weather", exc)

    @mcp.tool()
    async def get_rainfall(
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        history_days: int = 30,
        forecast_days: int = 7,
    ) -> dict[str, Any]:
        """Get historical daily rainfall totals, IMD rainy-day counts (>=2.5 mm), and rainfall forecast."""
        try:
            res = await fetch_rainfall(location, latitude, longitude, history_days, forecast_days)
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("get_rainfall", exc)

    @mcp.tool()
    async def get_soil_profile(
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> dict[str, Any]:
        """Fetch live 250m ISRIC SoilGrids v2.0 soil baseline (pH, organic carbon, total N, clay/sand/silt & USDA texture)."""
        try:
            res = await fetch_soil_profile(location, latitude, longitude)
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("get_soil_profile", exc)

    @mcp.tool()
    async def analyze_soil_tool(
        ph: float | None = None,
        organic_carbon_pct: float | None = None,
        nitrogen_kg_ha: float | None = None,
        phosphorus_kg_ha: float | None = None,
        potassium_kg_ha: float | None = None,
        ec_ds_m: float | None = None,
        soil_texture: str | None = None,
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> dict[str, Any]:
        """Interpret Soil Health Card parameters (pH, OC, N, P, K, EC) under ICAR standards with lime/gypsum/FYM amendments.

        Optionally pass `location` or coordinates to fill missing pH/OC/texture from live SoilGrids.
        """
        try:
            res = await analyze_soil(
                ph=ph,
                organic_carbon_pct=organic_carbon_pct,
                nitrogen_kg_ha=nitrogen_kg_ha,
                phosphorus_kg_ha=phosphorus_kg_ha,
                potassium_kg_ha=potassium_kg_ha,
                ec_ds_m=ec_ds_m,
                soil_texture=soil_texture,
                location=location,
                latitude=latitude,
                longitude=longitude,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("analyze_soil", exc)

    # Register alias tool name matching the exact spec table (`analyze_soil`)
    mcp._tool_manager._tools["analyze_soil"] = mcp._tool_manager._tools.pop("analyze_soil_tool")
    mcp._tool_manager._tools["analyze_soil"].name = "analyze_soil"

    @mcp.tool()
    def search_crops_tool(
        query: str | None = None,
        season: str | None = None,
        state: str | None = None,
        category: str | None = None,
    ) -> dict[str, Any]:
        """Search curated ICAR/ANGRAU crop profiles (20+ India & AP crops, including Telugu/Hindi names)."""
        try:
            res = search_crops(query=query, season=season, state=state, category=category)
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("search_crops", exc)

    mcp._tool_manager._tools["search_crops"] = mcp._tool_manager._tools.pop("search_crops_tool")
    mcp._tool_manager._tools["search_crops"].name = "search_crops"

    @mcp.tool()
    async def recommend_crop_tool(
        season: str = "kharif",
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        soil_ph: float | None = None,
        soil_texture: str | None = None,
        avg_temp_c: float | None = None,
        expected_rainfall_mm: float | None = None,
        irrigation_available: bool = True,
        top_k: int = 5,
    ) -> dict[str, Any]:
        """Recommend suitable crops using transparent weighted scoring across season, pH, soil texture, water, and climate."""
        try:
            res = await recommend_crop(
                season=season,
                location=location,
                latitude=latitude,
                longitude=longitude,
                soil_ph=soil_ph,
                soil_texture=soil_texture,
                avg_temp_c=avg_temp_c,
                expected_rainfall_mm=expected_rainfall_mm,
                irrigation_available=irrigation_available,
                top_k=top_k,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("recommend_crop", exc)

    mcp._tool_manager._tools["recommend_crop"] = mcp._tool_manager._tools.pop("recommend_crop_tool")
    mcp._tool_manager._tools["recommend_crop"].name = "recommend_crop"

    @mcp.tool()
    def calculate_fertilizer_tool(
        crop: str,
        area_acres: float = 1.0,
        soil_n_kg_ha: float | None = None,
        soil_p_kg_ha: float | None = None,
        soil_k_kg_ha: float | None = None,
        prefer_ssp_over_dap: bool = False,
    ) -> dict[str, Any]:
        """Calculate ICAR soil-test-adjusted NPK doses, exact Urea/DAP(or SSP)/MOP kg & 50kg bags, split schedule, and INR cost."""
        try:
            res = calculate_fertilizer(
                crop=crop,
                area_acres=area_acres,
                soil_n_kg_ha=soil_n_kg_ha,
                soil_p_kg_ha=soil_p_kg_ha,
                soil_k_kg_ha=soil_k_kg_ha,
                prefer_ssp_over_dap=prefer_ssp_over_dap,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("calculate_fertilizer", exc)

    mcp._tool_manager._tools["calculate_fertilizer"] = mcp._tool_manager._tools.pop(
        "calculate_fertilizer_tool"
    )
    mcp._tool_manager._tools["calculate_fertilizer"].name = "calculate_fertilizer"

    @mcp.tool()
    async def get_irrigation_advice_tool(
        crop: str,
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        growth_stage: str = "mid",
        area_acres: float = 1.0,
        irrigation_method: str = "drip",
    ) -> dict[str, Any]:
        """Calculate live FAO-56 Penman-Monteith irrigation depth (mm) and water volume (liters) using live ET0 & forecast rain."""
        try:
            res = await get_irrigation_advice(
                crop=crop,
                location=location,
                latitude=latitude,
                longitude=longitude,
                growth_stage=growth_stage,
                area_acres=area_acres,
                irrigation_method=irrigation_method,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("get_irrigation_advice", exc)

    mcp._tool_manager._tools["get_irrigation_advice"] = mcp._tool_manager._tools.pop(
        "get_irrigation_advice_tool"
    )
    mcp._tool_manager._tools["get_irrigation_advice"].name = "get_irrigation_advice"

    @mcp.tool()
    async def get_mandi_prices(
        commodity: str,
        state: str | None = None,
        district: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """Get agricultural commodity mandi prices (live AGMARKNET via data.gov.in if configured, else clearly tagged reference benchmarks)."""
        try:
            res = await fetch_mandi_prices(commodity=commodity, state=state, district=district, limit=limit)
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("get_mandi_prices", exc)

    @mcp.tool()
    async def compare_commodities_tool(
        commodities: list[str],
        state: str | None = None,
    ) -> dict[str, Any]:
        """Compare mandi price ranges, spreads, and shelf-life across multiple agricultural commodities."""
        try:
            res = await compare_commodities(commodities=commodities, state=state)
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("compare_commodities", exc)

    mcp._tool_manager._tools["compare_commodities"] = mcp._tool_manager._tools.pop(
        "compare_commodities_tool"
    )
    mcp._tool_manager._tools["compare_commodities"].name = "compare_commodities"

    @mcp.tool()
    async def compare_markets_net_profit_tool(
        commodity: str,
        origin_location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        quantity_qtl: float = 20.0,
        days_since_harvest: float = 0.5,
        ambient_temp_c: float | None = None,
        cold_chain: bool = False,
    ) -> dict[str, Any]:
        """Post-Harvest Intelligence: rank nearby & regional mandis by TRUE net profit after transport, commission, and Q10 thermal spoilage loss.

        Especially designed for perishable crops like Andhra Pradesh Mango, Tomato, and Banana.
        """
        try:
            res = await compare_markets_net_profit(
                commodity=commodity,
                origin_location=origin_location,
                latitude=latitude,
                longitude=longitude,
                quantity_qtl=quantity_qtl,
                days_since_harvest=days_since_harvest,
                ambient_temp_c=ambient_temp_c,
                cold_chain=cold_chain,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("compare_markets_net_profit", exc)

    mcp._tool_manager._tools["compare_markets_net_profit"] = mcp._tool_manager._tools.pop(
        "compare_markets_net_profit_tool"
    )
    mcp._tool_manager._tools["compare_markets_net_profit"].name = "compare_markets_net_profit"

    @mcp.tool()
    def calculate_farm_profit_tool(
        crop: str,
        area_acres: float = 1.0,
        expected_price_inr_per_qtl: float | None = None,
        custom_cost_inr_per_acre: float | None = None,
        land_lease_inr_per_acre: float = 0.0,
    ) -> dict[str, Any]:
        """Estimate full farm cultivation costs, conservative/expected/optimistic profit, ROI, and break-even price/yield."""
        try:
            res = calculate_farm_profit(
                crop=crop,
                area_acres=area_acres,
                expected_price_inr_per_qtl=expected_price_inr_per_qtl,
                custom_cost_inr_per_acre=custom_cost_inr_per_acre,
                land_lease_inr_per_acre=land_lease_inr_per_acre,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("calculate_farm_profit", exc)

    mcp._tool_manager._tools["calculate_farm_profit"] = mcp._tool_manager._tools.pop(
        "calculate_farm_profit_tool"
    )
    mcp._tool_manager._tools["calculate_farm_profit"].name = "calculate_farm_profit"

    @mcp.tool()
    def find_schemes_tool(
        state: str = "Andhra Pradesh",
        category: str | None = None,
        query: str | None = None,
        farmer_land_acres: float | None = None,
    ) -> dict[str, Any]:
        """Discover Central and State government agricultural schemes (income support, insurance, drip subsidy, cold chain, credit)."""
        try:
            res = find_schemes(
                state=state,
                category=category,
                query=query,
                farmer_land_acres=farmer_land_acres,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("find_schemes", exc)

    mcp._tool_manager._tools["find_schemes"] = mcp._tool_manager._tools.pop("find_schemes_tool")
    mcp._tool_manager._tools["find_schemes"].name = "find_schemes"

    @mcp.tool()
    async def get_agri_advisory_tool(
        crop: str,
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        growth_stage: str = "mid",
        area_acres: float = 2.0,
        irrigation_method: str = "drip",
        soil_n_kg_ha: float | None = None,
        soil_p_kg_ha: float | None = None,
        soil_k_kg_ha: float | None = None,
        farm_id: str = "AP-FARM-001",
    ) -> dict[str, Any]:
        """Integrated Farm Digital Twin Advisory: combines live weather alerts, FAO-56 irrigation, SoilGrids baseline, NPK plan, and mandi routing (with EN/TE/HI summaries)."""
        try:
            res = await get_agri_advisory(
                crop=crop,
                location=location,
                latitude=latitude,
                longitude=longitude,
                growth_stage=growth_stage,
                area_acres=area_acres,
                irrigation_method=irrigation_method,
                soil_n_kg_ha=soil_n_kg_ha,
                soil_p_kg_ha=soil_p_kg_ha,
                soil_k_kg_ha=soil_k_kg_ha,
                farm_id=farm_id,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("get_agri_advisory", exc)

    mcp._tool_manager._tools["get_agri_advisory"] = mcp._tool_manager._tools.pop(
        "get_agri_advisory_tool"
    )
    mcp._tool_manager._tools["get_agri_advisory"].name = "get_agri_advisory"

    @mcp.tool()
    async def get_spray_and_air_quality(
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> dict[str, Any]:
        """Evaluate live foliar/drone spraying suitability & air quality (AQI, PM2.5, Ozone, wind drift) via OpenWeatherMap."""
        try:
            res = await fetch_spray_and_air_quality(location=location, latitude=latitude, longitude=longitude)
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("get_spray_and_air_quality", exc)

    @mcp.tool()
    async def diagnose_crop_symptoms_tool(
        crop: str,
        symptoms: str,
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        growth_stage: str = "mid",
        language: str = "English",
    ) -> dict[str, Any]:
        """RICE Crop Doctor: differential plant disease/pest/deficiency triage using Groq AI + live weather microclimate & safe IPM guidance."""
        try:
            res = await diagnose_crop_symptoms(
                crop=crop,
                symptoms=symptoms,
                location=location,
                latitude=latitude,
                longitude=longitude,
                growth_stage=growth_stage,
                language=language,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("diagnose_crop_symptoms", exc)

    mcp._tool_manager._tools["diagnose_crop_symptoms"] = mcp._tool_manager._tools.pop(
        "diagnose_crop_symptoms_tool"
    )
    mcp._tool_manager._tools["diagnose_crop_symptoms"].name = "diagnose_crop_symptoms"

    @mcp.tool()
    async def ask_rice_agent_tool(
        question: str,
        language: str = "auto",
    ) -> dict[str, Any]:
        """Ask the Groq-powered multilingual RICE Farmer Copilot (English, Telugu, Hindi) which automatically invokes live RICE tools."""
        try:
            res = await ask_rice_agent(question=question, language=language)
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("ask_rice_agent", exc)

    mcp._tool_manager._tools["ask_rice_agent"] = mcp._tool_manager._tools.pop("ask_rice_agent_tool")
    mcp._tool_manager._tools["ask_rice_agent"].name = "ask_rice_agent"

    @mcp.tool()
    async def register_farm(
        farmer_name: str,
        village: str,
        area_acres: float,
        crop: str,
        state: str = "Andhra Pradesh",
        variety: str | None = None,
        sowing_date: str | None = None,
        irrigation_method: str = "drip",
        soil_ph: float | None = None,
        soil_n_kg_ha: float | None = None,
        soil_p_kg_ha: float | None = None,
        soil_k_kg_ha: float | None = None,
        preferred_language: str = "te",
    ) -> dict[str, Any]:
        """Register or update a persistent smallholder Farm Digital Twin stored in SQLite WAL."""
        try:
            res = await register_farm_twin(
                farmer_name=farmer_name,
                village=village,
                area_acres=area_acres,
                crop=crop,
                state=state,
                variety=variety,
                sowing_date=sowing_date,
                irrigation_method=irrigation_method,
                soil_ph=soil_ph,
                soil_n_kg_ha=soil_n_kg_ha,
                soil_p_kg_ha=soil_p_kg_ha,
                soil_k_kg_ha=soil_k_kg_ha,
                preferred_language=preferred_language,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("register_farm", exc)

    @mcp.tool()
    def log_farm_event(
        farm_id: str,
        event_type: str,
        quantity: float | None = None,
        unit: str | None = None,
        notes: str = "",
    ) -> dict[str, Any]:
        """Log a real-world farm activity (irrigation, fertilizer, spray, harvest, scouting) for closed-loop advisory."""
        try:
            res = log_farm_activity(
                farm_id=farm_id,
                event_type=event_type,  # type: ignore[arg-type]
                quantity=quantity,
                unit=unit,
                notes=notes,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("log_farm_event", exc)

    @mcp.tool()
    async def get_farm_twin_status_tool(farm_id: str) -> dict[str, Any]:
        """Get a closed-loop Farm Digital Twin brief (automatically subtracts farmer-logged irrigations in last 48h)."""
        try:
            res = await get_farm_twin_status(farm_id=farm_id)
            return res.model_dump(mode="json")
        except Exception as exc:
            return _error_envelope("get_farm_twin_status", exc)

    mcp._tool_manager._tools["get_farm_twin_status"] = mcp._tool_manager._tools.pop(
        "get_farm_twin_status_tool"
    )
    mcp._tool_manager._tools["get_farm_twin_status"].name = "get_farm_twin_status"

    # ------------------------------------------------------------------
    # 4 MCP RESOURCES
    # ------------------------------------------------------------------

    @mcp.resource("rice://crops")
    def resource_crops() -> str:
        """Complete curated ICAR/ANGRAU crop catalog in JSON format."""
        return json.dumps([c.model_dump() for c in CROP_PROFILES], indent=2, ensure_ascii=False)

    @mcp.resource("rice://schemes/andhra-pradesh")
    def resource_ap_schemes() -> str:
        """Central + Andhra Pradesh agricultural schemes registry."""
        return json.dumps(find_schemes(state="Andhra Pradesh").model_dump(mode="json"), indent=2)

    @mcp.resource("rice://locations/andhra-pradesh")
    def resource_ap_locations() -> str:
        """Built-in Andhra Pradesh & Indian agricultural hub gazetteer."""
        return json.dumps([loc.model_dump() for loc in INDIA_AGRI_LOCATIONS], indent=2)

    @mcp.resource("rice://provenance-policy")
    def resource_provenance_policy() -> str:
        """RICE evidence-first provenance & agricultural uncertainty policy."""
        return (
            "# RICE Evidence-First Provenance Policy\n\n"
            "1. Every tool response carries `provenance` (source, source_urls, data_mode, retrieved_at, geographic_coverage, freshness, attribution).\n"
            "2. Every tool response carries `confidence` (level, score, rationale) and explicit `limitations`.\n"
            "3. When `DATA_GOV_IN_API_KEY` is unset or AGMARKNET is unreachable, mandi tools return `data_mode='reference_fallback'` with a clear warning—never pretending reference benchmarks are live auction prices.\n"
            "4. SoilGrids (250m) is explicitly labeled as a modeled baseline and never confused with a physical ICAR Soil Health Card lab test.\n"
        )

    # ------------------------------------------------------------------
    # 3 MCP PROMPTS
    # ------------------------------------------------------------------

    @mcp.prompt()
    def plan_season(location: str = "Nuzvid, Andhra Pradesh", season: str = "kharif", area_acres: float = 2.0) -> str:
        """Multi-tool prompt to plan crop selection, fertilizer budget, profit, and schemes for a farm."""
        return (
            f"Create an evidence-backed seasonal farm plan for {area_acres} acres near {location} for the {season} season.\n"
            "Follow these steps using RICE MCP tools:\n"
            "1. Call `get_weather` and `get_soil_profile` for the location.\n"
            "2. Call `recommend_crop` for the season and top soil/weather conditions.\n"
            "3. For the top 2 recommended crops, call `calculate_fertilizer` and `calculate_farm_profit`.\n"
            "4. Call `find_schemes` for the state and landholding.\n"
            "Present a clear table comparing net profit, fertilizer bags, water risk, and explicitly state data sources and limitations."
        )

    @mcp.prompt()
    def optimize_harvest_sale(
        commodity: str = "Mango",
        origin_location: str = "Nuzvid",
        quantity_qtl: float = 30.0,
    ) -> str:
        """Post-harvest anti-waste prompt comparing nearby & regional mandis after transport & spoilage loss."""
        return (
            f"A farmer near {origin_location} has harvested {quantity_qtl} quintals of {commodity}.\n"
            "1. Call `get_weather` at the origin to check ambient heat stress.\n"
            "2. Call `compare_markets_net_profit` both with `cold_chain=false` and `cold_chain=true`.\n"
            "3. Call `find_schemes` with query='cold chain' to highlight post-harvest subsidy support.\n"
            "Recommend the highest net-realization market, explain spoilage risk clearly, and note whether prices are live AGMARKNET or reference benchmarks."
        )

    @mcp.prompt()
    def diagnose_irrigation_and_weather(
        crop: str = "Paddy",
        location: str = "Guntur",
        growth_stage: str = "mid",
        area_acres: float = 3.0,
    ) -> str:
        """Live weather + FAO-56 evapotranspiration irrigation scheduling prompt."""
        return (
            f"Check whether a {area_acres}-acre {crop} field at {growth_stage} stage near {location} needs irrigation.\n"
            "1. Call `get_rainfall` (last 14 days + 7-day forecast) and `get_irrigation_advice`.\n"
            "2. Explain ET0, Kc, ETc, effective rainfall, and exact liters/acre.\n"
            "3. Highlight any weather alerts (heat, heavy rain, wind, fungal humidity) and give practical next-48h actions."
        )

    return mcp


def main() -> None:
    """CLI entrypoint for `rice-mcp`."""
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Run the RICE Agricultural Intelligence MCP Server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http", "sse"],
        default="stdio",
        help="MCP transport protocol (default: stdio for Claude Desktop / Cursor).",
    )
    parser.add_argument("--host", default=settings.mcp_host, help="Host for HTTP/SSE transport.")
    parser.add_argument("--port", type=int, default=settings.mcp_port, help="Port for HTTP/SSE transport.")
    args = parser.parse_args()

    server = create_mcp_server(host=args.host, port=args.port)
    server.run(transport=args.transport)


if __name__ == "__main__":
    main()
