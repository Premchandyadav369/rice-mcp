"""Farm Digital Twin MCP tools: register_farm, log_farm_event, get_farm_twin_status.

These read and write farmer records, so they are registered only when the server context allows
it (always over stdio; over HTTP transports only when explicitly enabled). See docs/SECURITY.md.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from agridatakit.intelligence.farm_twin import (
    get_farm_twin_status,
    log_farm_activity,
    register_farm_twin,
)
from rice_mcp.envelopes import error_envelope
from rice_mcp.plugins import get_mcp_context


def register(mcp: FastMCP) -> None:
    if not get_mcp_context(mcp).farmer_data_tools_enabled:
        return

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
            return error_envelope("register_farm", exc)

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
            return error_envelope("log_farm_event", exc)

    @mcp.tool(name="get_farm_twin_status")
    async def get_farm_twin_status_tool(farm_id: str) -> dict[str, Any]:
        """Get a closed-loop Farm Digital Twin brief (automatically subtracts farmer-logged irrigations in last 48h)."""
        try:
            res = await get_farm_twin_status(farm_id=farm_id)
            return res.model_dump(mode="json")
        except Exception as exc:
            return error_envelope("get_farm_twin_status", exc)
