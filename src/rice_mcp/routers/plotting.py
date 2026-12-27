"""FastAPI router serving publication-grade `image/svg+xml` charts & Vega-Lite JSON from `agridatakit.plotting`."""

from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, Response

from agridatakit.plotting import (
    RiceChart,
    plot_cluster_cashflow_stack,
    plot_mandi_net_waterfall,
    plot_parametric_risk_curve,
    plot_qubo_ising_energy_landscape,
    plot_soil_health_radar,
    plot_vra_prescription_chart,
)

router = APIRouter(prefix="/api/charts", tags=["charts"])


def _chart_response(chart: RiceChart, fmt: str) -> Response:
    if fmt == "json":
        return JSONResponse(
            {
                "title": chart.title,
                "subtitle": chart.subtitle,
                "metrics": chart.metrics,
                "svg": chart.svg,
                "vega_lite_spec": chart.vega_lite_spec,
            }
        )
    if fmt == "html":
        return Response(content=chart.to_html(), media_type="text/html; charset=utf-8")
    return Response(content=chart.to_svg(), media_type="image/svg+xml")


@router.get("/soil-radar")
def chart_soil_radar(
    ph: float = 6.6,
    oc: float = 0.72,
    n: float = 280.0,
    p: float = 24.0,
    k: float = 210.0,
    moisture: float = 28.0,
    location: str = "Palamaner Cluster",
    fmt: str = Query(default="svg", pattern="^(svg|json|html)$"),
) -> Response:
    chart = plot_soil_health_radar(ph=ph, organic_carbon_pct=oc, nitrogen_kg_ha=n, phosphorus_kg_ha=p, potassium_kg_ha=k, moisture_pct=moisture, location=location)
    return _chart_response(chart, fmt)


@router.get("/mandi-waterfall")
def chart_mandi_waterfall(
    commodity: str = "Tomato",
    gross: float = 3120.0,
    transport: float = 240.0,
    fmt: str = Query(default="svg", pattern="^(svg|json|html)$"),
) -> Response:
    chart = plot_mandi_net_waterfall(commodity=commodity, gross_modal_inr_qtl=gross, transport_inr_qtl=transport)
    return _chart_response(chart, fmt)


@router.get("/vra")
def chart_vra(
    crop: str = "Tomato",
    acres: float = 2.4,
    temp_c: float = 27.5,
    rh_pct: float = 82.0,
    fmt: str = Query(default="svg", pattern="^(svg|json|html)$"),
) -> Response:
    chart = plot_vra_prescription_chart(crop=crop, acres=acres, canopy_temp_c=temp_c, relative_humidity_pct=rh_pct)
    return _chart_response(chart, fmt)


@router.get("/cashflows")
def chart_cashflows(
    acres: int = Query(default=30, ge=1, le=5000),
    fmt: str = Query(default="svg", pattern="^(svg|json|html)$"),
) -> Response:
    chart = plot_cluster_cashflow_stack(scale_acres=acres)
    return _chart_response(chart, fmt)


@router.get("/parametric")
def chart_parametric(
    trigger_id: str = "dry_spell_12d",
    acres: float = 2.4,
    fmt: str = Query(default="svg", pattern="^(svg|json|html)$"),
) -> Response:
    chart = plot_parametric_risk_curve(trigger_id=trigger_id, acres=acres)
    return _chart_response(chart, fmt)


@router.get("/qubo")
def chart_qubo(
    problem_type: str = "crop_antiglut_qubo",
    scale_acres: float = 30.0,
    lambda_glut_penalty: float = 1.4,
    fmt: str = Query(default="svg", pattern="^(svg|json|html)$"),
) -> Response:
    chart = plot_qubo_ising_energy_landscape(
        problem_type=problem_type,
        scale_acres=scale_acres,
        lambda_glut_penalty=lambda_glut_penalty,
    )
    return _chart_response(chart, fmt)
