"""Visual Plotting MCP tools returning vector SVG charts, Vega-Lite v5 specs & summary metrics."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from agridatakit.plotting import (
    RiceChart,
    plot_cluster_cashflow_stack,
    plot_mandi_net_waterfall,
    plot_parametric_risk_curve,
    plot_qubo_ising_energy_landscape,
    plot_soil_health_radar,
    plot_vra_prescription_chart,
)
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope
from rice_mcp.envelopes import error_envelope


def _chart_envelope(tool_name: str, chart: RiceChart, source: str, geo: str) -> dict[str, Any]:
    return ToolEnvelope(
        tool=tool_name,
        status="ok",
        data={
            "title": chart.title,
            "subtitle": chart.subtitle,
            "metrics": chart.metrics,
            "svg": chart.svg,
            "vega_lite_spec": chart.vega_lite_spec,
        },
        provenance=Provenance(
            source=source,
            data_mode="computed_from_user_input",
            geographic_coverage=geo,
            freshness="Real-time deterministic SVG + Vega-Lite v5 render",
        ),
        confidence=Confidence(
            level="high",
            score=0.92,
            rationale="Deterministic calculation rendered via agridatakit.plotting.",
        ),
    ).model_dump(mode="json")


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="plot_soil_health_radar")
    def plot_soil_health_radar_tool(
        ph: float = 6.6,
        organic_carbon_pct: float = 0.72,
        nitrogen_kg_ha: float = 280.0,
        phosphorus_kg_ha: float = 24.0,
        potassium_kg_ha: float = 210.0,
        moisture_pct: float = 28.0,
        location: str = "Palamaner Cluster",
    ) -> dict[str, Any]:
        """Generate a 6-axis hexagonal Soil Health Radar SVG chart & composite fertility score."""
        try:
            chart = plot_soil_health_radar(
                ph=ph,
                organic_carbon_pct=organic_carbon_pct,
                nitrogen_kg_ha=nitrogen_kg_ha,
                phosphorus_kg_ha=phosphorus_kg_ha,
                potassium_kg_ha=potassium_kg_ha,
                moisture_pct=moisture_pct,
                location=location,
            )
            return _chart_envelope("plot_soil_health_radar", chart, "ICAR Soil Radar Chart Generator", location)
        except Exception as exc:
            return error_envelope("plot_soil_health_radar", exc)

    @mcp.tool(name="plot_mandi_net_waterfall")
    def plot_mandi_net_waterfall_tool(
        commodity: str = "Tomato",
        gross_modal_inr_qtl: float = 3120.0,
        transport_inr_qtl: float = 240.0,
        ambient_spoilage_pct: float = 22.0,
        cold_spoilage_pct: float = 4.0,
        cold_fee_inr_qtl: float = 135.0,
    ) -> dict[str, Any]:
        """Render a Spoilage & OSRM Freight Net-Realization Waterfall SVG comparing ambient vs solar cold."""
        try:
            chart = plot_mandi_net_waterfall(
                commodity=commodity,
                gross_modal_inr_qtl=gross_modal_inr_qtl,
                transport_inr_qtl=transport_inr_qtl,
                ambient_spoilage_pct=ambient_spoilage_pct,
                cold_spoilage_pct=cold_spoilage_pct,
                cold_fee_inr_qtl=cold_fee_inr_qtl,
            )
            return _chart_envelope("plot_mandi_net_waterfall", chart, "RICE Cold-Chain Net Realization Plotter", commodity)
        except Exception as exc:
            return error_envelope("plot_mandi_net_waterfall", exc)

    @mcp.tool(name="plot_vra_prescription_chart")
    def plot_vra_prescription_chart_tool(
        crop: str = "Tomato",
        acres: float = 2.4,
        canopy_temp_c: float = 27.5,
        relative_humidity_pct: float = 82.0,
        leaf_wetness_hours: float = 8.0,
        soil_moisture_15cm_pct: float = 26.0,
    ) -> dict[str, Any]:
        """Render a 3-Zone NDVI Variable-Rate NPK & Tetens VPD SVG chart comparing blanket vs VRA dosing."""
        try:
            chart = plot_vra_prescription_chart(
                crop=crop,
                acres=acres,
                canopy_temp_c=canopy_temp_c,
                relative_humidity_pct=relative_humidity_pct,
                leaf_wetness_hours=leaf_wetness_hours,
                soil_moisture_15cm_pct=soil_moisture_15cm_pct,
            )
            return _chart_envelope("plot_vra_prescription_chart", chart, "RICE Tetens VPD & 3-Zone VRA Plotter", f"{acres} ac {crop}")
        except Exception as exc:
            return error_envelope("plot_vra_prescription_chart", exc)

    @mcp.tool(name="plot_cluster_cashflow_stack")
    def plot_cluster_cashflow_stack_tool(scale_acres: int = 30) -> dict[str, Any]:
        """Render a 4-Stack Compounding Cashflow SVG breakdown across 1 ac, 30 ac, or 600 ac pooled blocks."""
        try:
            chart = plot_cluster_cashflow_stack(scale_acres=scale_acres)
            return _chart_envelope("plot_cluster_cashflow_stack", chart, "RICE 4-Stack Pooled Acre Economics Plotter", f"{scale_acres} ac block")
        except Exception as exc:
            return error_envelope("plot_cluster_cashflow_stack", exc)

    @mcp.tool(name="plot_parametric_risk_curve")
    def plot_parametric_risk_curve_tool(
        trigger_id: str = "dry_spell_12d",
        sum_insured_per_acre_inr: float = 50000.0,
        acres: float = 2.4,
    ) -> dict[str, Any]:
        """Render an automated weather/Sentinel-2 parametric payout strike curve SVG chart."""
        try:
            chart = plot_parametric_risk_curve(
                trigger_id=trigger_id,
                sum_insured_per_acre_inr=sum_insured_per_acre_inr,
                acres=acres,
            )
            return _chart_envelope("plot_parametric_risk_curve", chart, "RICE Parametric Actuarial Strike Plotter", f"{acres} ac")
        except Exception as exc:
            return error_envelope("plot_parametric_risk_curve", exc)

    @mcp.tool(name="plot_qubo_ising_energy_landscape")
    def plot_qubo_ising_energy_landscape_tool(
        problem_type: str = "crop_antiglut_qubo",
        scale_acres: float = 30.0,
        lambda_glut_penalty: float = 1.4,
        annealing_sweeps: int = 180,
    ) -> dict[str, Any]:
        """Render the 12-Qubit Quantum QUBO / Ising Energy Landscape SVG + calibrated Heron r2 circuit."""
        try:
            chart = plot_qubo_ising_energy_landscape(
                problem_type=problem_type,
                scale_acres=scale_acres,
                lambda_glut_penalty=lambda_glut_penalty,
                annealing_sweeps=annealing_sweeps,
            )
            return _chart_envelope("plot_qubo_ising_energy_landscape", chart, "RICE Quantum Ising Plotter", f"{scale_acres} ac")
        except Exception as exc:
            return error_envelope("plot_qubo_ising_energy_landscape", exc)
