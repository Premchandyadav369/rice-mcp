"""Agronomy MCP tools: soil-water balance, water-stress yield loss, crop calendar, weather-driven
pest risk, orchard fertilizer, satellite NDVI and cropping-system advice.

Methods, equations and sources are in docs/AGRONOMY_METHODS.md. None of these tools reads or
writes farmer records.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from agridatakit.connectors.satellite import get_crop_health_ndvi
from agridatakit.intelligence.crop_calendar import get_crop_calendar
from agridatakit.intelligence.orchard import get_orchard_fertilizer
from agridatakit.intelligence.pest_risk import get_pest_disease_risk
from agridatakit.intelligence.rotation import get_cropping_system_advice
from agridatakit.intelligence.water_balance import get_soil_water_balance
from agridatakit.intelligence.yield_estimate import estimate_water_stress_yield_loss
from rice_mcp.envelopes import error_envelope


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="get_soil_water_balance")
    async def get_soil_water_balance_tool(
        crop: str,
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        growth_stage: str = "mid",
        soil_texture: str | None = None,
        root_depth_m: float | None = None,
        depletion_fraction_p: float | None = None,
        irrigation_events: list[dict[str, Any]] | None = None,
        irrigation_events_are_net: bool = False,
        irrigation_method: str = "drip",
        area_acres: float = 1.0,
        history_days: int = 60,
        initial_depletion_mm: float | None = None,
    ) -> dict[str, Any]:
        """Daily root-zone soil-water balance (FAO-56 chapter 8) with a 7-day irrigation schedule.

        Returns today's depletion (mm), days until the readily available water is used up, the
        net/gross depth and litres to refill, and a day-by-day schedule. Uses live Open-Meteo ET0
        and rain plus `irrigation_events` ([{"date": "YYYY-MM-DD", "mm": 30}], depth applied).
        Unlogged irrigations make the soil look drier than it is. Mango and turmeric need
        `root_depth_m` and `depletion_fraction_p` from the caller (FAO-56 has no values).
        """
        try:
            res = await get_soil_water_balance(
                crop=crop,
                location=location,
                latitude=latitude,
                longitude=longitude,
                growth_stage=growth_stage,
                soil_texture=soil_texture,
                root_depth_m=root_depth_m,
                depletion_fraction_p=depletion_fraction_p,
                irrigation_events=irrigation_events,
                irrigation_events_are_net=irrigation_events_are_net,
                irrigation_method=irrigation_method,
                area_acres=area_acres,
                history_days=history_days,
                initial_depletion_mm=initial_depletion_mm,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return error_envelope("get_soil_water_balance", exc)

    @mcp.tool(name="estimate_water_stress_yield_loss")
    async def estimate_water_stress_yield_loss_tool(
        crop: str,
        eta_mm: float | None = None,
        etc_mm: float | None = None,
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        growth_stage: str = "mid",
        soil_texture: str | None = None,
        irrigation_events: list[dict[str, Any]] | None = None,
        irrigation_method: str = "drip",
        history_days: int = 60,
    ) -> dict[str, Any]:
        """Expected yield loss from water stress: Ky (1 - ETa/ETc), FAO-33 with Ky from FAO-56 Table 24.

        NOT a yield forecast. Give `eta_mm` and `etc_mm`, or a location (then the soil-water
        balance supplies them for the last `history_days`). Crops without a published Ky (for
        example paddy, mango) return "not available".
        """
        try:
            res = await estimate_water_stress_yield_loss(
                crop=crop,
                eta_mm=eta_mm,
                etc_mm=etc_mm,
                location=location,
                latitude=latitude,
                longitude=longitude,
                growth_stage=growth_stage,
                soil_texture=soil_texture,
                irrigation_events=irrigation_events,
                irrigation_method=irrigation_method,
                history_days=history_days,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return error_envelope("estimate_water_stress_yield_loss", exc)

    @mcp.tool(name="get_crop_calendar")
    async def get_crop_calendar_tool(
        crop: str,
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        district: str | None = None,
        sowing_date: str | None = None,
        water_source: str | None = None,
        soil: str = "light",
    ) -> dict[str, Any]:
        """Sowing window, harvest dates and sowing-rain check for Andhra Pradesh.

        Sowing windows are copied from ICAR-CRIDA district contingency plans (Krishna, Guntur,
        Prakasam, Chittoor) and the ICAR Kharif Agro-Advisory 2025; otherwise the tool says
        "sowing window not available for this crop". Harvest dates = `sowing_date` + the curated
        crop duration (rough). With a location, recent and forecast rain are checked against the
        ICAR rule of 50 mm (light soils) / 60 mm (heavy soils) before rainfed sowing.
        """
        try:
            res = await get_crop_calendar(
                crop=crop,
                location=location,
                latitude=latitude,
                longitude=longitude,
                district=district,
                sowing_date=sowing_date,
                water_source=water_source,
                soil=soil,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return error_envelope("get_crop_calendar", exc)

    @mcp.tool(name="get_pest_disease_risk")
    async def get_pest_disease_risk_tool(
        crop: str | None = None,
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> dict[str, Any]:
        """Weather favourability (low / medium / high) for rice blast, mango anthracnose, mango
        powdery mildew and late blight of potato/tomato, from hourly Open-Meteo weather.

        Each result shows the rule, the published thresholds with their source URL, and the RICE
        cut-offs, which are heuristics not validated for Andhra Pradesh. It is weather only:
        always tell the farmer to confirm in the field. No pesticide product or dose is given.
        """
        try:
            res = await get_pest_disease_risk(
                crop=crop, location=location, latitude=latitude, longitude=longitude
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return error_envelope("get_pest_disease_risk", exc)

    @mcp.tool(name="get_orchard_fertilizer")
    def get_orchard_fertilizer_tool(
        crop: str,
        tree_age_years: int | None = None,
        number_of_trees: int = 1,
        banana_variety_group: str = "cavendish_robusta_nendran",
    ) -> dict[str, Any]:
        """Per-tree N-P-K by tree age and number of trees for mango (NHB) and coconut (ICAR-CPCRI),
        and the per-plant banana fertilizer schedule (NHB). A static table lookup, not live data
        and not a soil-test based dose. Other crops return "not available"."""
        try:
            return get_orchard_fertilizer(
                crop=crop,
                tree_age_years=tree_age_years,
                number_of_trees=number_of_trees,
                banana_variety_group=banana_variety_group,
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("get_orchard_fertilizer", exc)

    @mcp.tool(name="get_crop_health_ndvi")
    async def get_crop_health_ndvi_tool(
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        polygon: list[list[float]] | None = None,
        days: int = 60,
        max_scenes: int = 10,
        buffer_m: float = 10.0,
    ) -> dict[str, Any]:
        """Sentinel-2 (10 m) NDVI time series for a point or small polygon, with the change against
        earlier cloud-free passes. `polygon` is a list of [longitude, latitude] corners.

        Cloudy passes are listed as cloudy with no NDVI; in the monsoon there may be no clear
        image for weeks. NDVI shows green cover, not the cause of a change. Downloads roughly
        1-2 MB per clear pass, so keep `max_scenes` modest.
        """
        try:
            res = await get_crop_health_ndvi(
                location=location,
                latitude=latitude,
                longitude=longitude,
                polygon=polygon,
                days=days,
                max_scenes=max_scenes,
                buffer_m=buffer_m,
            )
            return res.model_dump(mode="json")
        except Exception as exc:
            return error_envelope("get_crop_health_ndvi", exc)

    @mcp.tool(name="get_cropping_system_advice")
    def get_cropping_system_advice_tool(crop: str, topic: str | None = None) -> dict[str, Any]:
        """Intercropping, rotation and micronutrient advice for a crop, quoted with source from the
        ICAR Kharif Agro-Advisory 2025 (Andhra Pradesh), NHB and ICAR-CPCRI bulletins.

        `topic` is "intercropping", "rotation" or "micronutrient" (omit for all). A small static
        table: crops without an entry return "no sourced advice loaded"; do not fill the gap."""
        try:
            return get_cropping_system_advice(crop=crop, topic=topic).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("get_cropping_system_advice", exc)
