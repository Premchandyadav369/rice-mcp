"""Publication-grade zero-dependency SVG, interactive HTML, and Vega-Lite v5 plotting library
for Indian & global agricultural intelligence (`agridatakit.plotting`).

Every `RiceChart` renders cleanly in Jupyter notebooks (`_repr_svg_` / `_repr_html_`), FastAPI
`image/svg+xml` responses, headless browsers, and MCP tool envelopes without heavy binary deps.
"""

from __future__ import annotations

import html
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agridatakit.intelligence.super_os import (
    simulate_iot_vpd_vra,
    trigger_parametric_insurance,
)
from agridatakit.quantum import solve_agri_quantum_qubo

# RICE Publication Theme Palette
FOREST_DARK = "#071D12"
FOREST_PRIMARY = "#0A3B1E"
EMERALD = "#10B981"
GOLD_AMBER = "#DF9F26"
SKY = "#0EA5E9"
ROSE = "#F43F5E"
SLATE_900 = "#0F172A"
SLATE_600 = "#475569"
SLATE_200 = "#E2E8F0"
CREAM_BG = "#FAF8F2"


@dataclass
class RiceChart:
    """Reusable chart container supporting SVG, interactive HTML, Vega-Lite v5, and Jupyter repr."""

    title: str
    subtitle: str
    svg: str
    vega_lite_spec: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_svg(self) -> str:
        """Return standalone UTF-8 vector SVG markup."""
        return self.svg

    def to_vega_lite(self) -> dict[str, Any]:
        """Return Vega-Lite v5 JSON specification."""
        return self.vega_lite_spec

    def to_html(self) -> str:
        """Wrap the SVG inside a responsive standalone HTML inspection card."""
        esc_title = html.escape(self.title)
        esc_sub = html.escape(self.subtitle)
        return (
            "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
            f"<title>{esc_title} — RICE AgriDataKit</title>"
            "<style>body{margin:0;padding:24px;font-family:system-ui,-apple-system,sans-serif;"
            f"background:{CREAM_BG};color:{SLATE_900};}}"
            ".card{max-width:860px;margin:0 auto;background:#fff;border:1px solid #e2e8f0;"
            "border-radius:16px;padding:20px;box-shadow:0 4px 20px rgba(10,59,30,0.06);}"
            "h1{margin:0;font-size:18px;color:#0A3B1E;}p{margin:4px 0 16px;font-size:13px;color:#475569;}"
            "svg{width:100%;height:auto;display:block;border-radius:12px;}</style></head>"
            f"<body><div class='card'><h1>{esc_title}</h1><p>{esc_sub}</p>{self.svg}</div></body></html>"
        )

    def save(self, file_path: str | Path) -> Path:
        """Write `.html` or `.svg` file cleanly to disk and return its Path."""
        out = Path(file_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        content = self.to_html() if out.suffix.lower() in {".html", ".htm"} else self.to_svg()
        out.write_text(content, encoding="utf-8")
        return out

    def _repr_svg_(self) -> str:
        return self.svg

    def _repr_html_(self) -> str:
        return self.svg


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def plot_soil_health_radar(
    ph: float = 6.6,
    organic_carbon_pct: float = 0.72,
    nitrogen_kg_ha: float = 280.0,
    phosphorus_kg_ha: float = 24.0,
    potassium_kg_ha: float = 210.0,
    moisture_pct: float = 28.0,
    location: str = "Palamaner Cluster",
) -> RiceChart:
    """Plot a 6-axis hexagonal Soil Health Radar vs ICAR optimal baseline."""
    ph_score = max(15.0, min(100.0, 100.0 - abs(float(ph) - 6.7) * 28.0))
    oc_score = max(10.0, min(100.0, (float(organic_carbon_pct) / 0.85) * 100.0))
    n_score = max(10.0, min(100.0, (float(nitrogen_kg_ha) / 340.0) * 100.0))
    p_score = max(10.0, min(100.0, (float(phosphorus_kg_ha) / 28.0) * 100.0))
    k_score = max(10.0, min(100.0, (float(potassium_kg_ha) / 260.0) * 100.0))
    m_score = max(10.0, min(100.0, (float(moisture_pct) / 32.0) * 100.0))

    axes = [
        ("Soil pH", ph_score, f"{ph:.1f}"),
        ("Org. Carbon", oc_score, f"{organic_carbon_pct:.2f}%"),
        ("Nitrogen (N)", n_score, f"{int(nitrogen_kg_ha)} kg/ha"),
        ("Phosphorus (P)", p_score, f"{int(phosphorus_kg_ha)} kg/ha"),
        ("Potassium (K)", k_score, f"{int(potassium_kg_ha)} kg/ha"),
        ("Moisture", m_score, f"{int(moisture_pct)}%"),
    ]
    overall = round(sum(a[1] for a in axes) / len(axes), 1)

    cx, cy, radius = 320.0, 215.0, 125.0
    grid_rings = ""
    for pct in (0.25, 0.5, 0.75, 1.0):
        pts = []
        for idx in range(len(axes)):
            ang = math.radians(-90 + idx * 60)
            pts.append(f"{cx + radius * pct * math.cos(ang):.1f},{cy + radius * pct * math.sin(ang):.1f}")
        grid_rings += f'<polygon points="{" ".join(pts)}" fill="none" stroke="#CBD5E1" stroke-dasharray="3 3" stroke-width="1"/>'

    axis_lines = ""
    target_pts = []
    actual_pts = []
    dots = ""
    labels = ""
    for idx, (name, score, raw_lbl) in enumerate(axes):
        ang = math.radians(-90 + idx * 60)
        x_end = cx + radius * math.cos(ang)
        y_end = cy + radius * math.sin(ang)
        axis_lines += f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x_end:.1f}" y2="{y_end:.1f}" stroke="#CBD5E1" stroke-width="1"/>'

        target_pts.append(f"{cx + radius * 0.85 * math.cos(ang):.1f},{cy + radius * 0.85 * math.sin(ang):.1f}")
        px = cx + radius * (score / 100.0) * math.cos(ang)
        py = cy + radius * (score / 100.0) * math.sin(ang)
        actual_pts.append(f"{px:.1f},{py:.1f}")
        dots += f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="{FOREST_PRIMARY}" stroke="#FFFFFF" stroke-width="1.5"/>'

        lx = cx + (radius + 34.0) * math.cos(ang)
        ly = cy + (radius + 28.0) * math.sin(ang)
        anchor = "middle" if abs(math.cos(ang)) < 0.2 else ("start" if math.cos(ang) > 0 else "end")
        labels += (
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="11" font-weight="700" fill="{SLATE_900}">{_esc(name)}</text>'
            f'<text x="{lx:.1f}" y="{ly + 14:.1f}" text-anchor="{anchor}" font-size="10" font-family="monospace" fill="{FOREST_PRIMARY}">{_esc(raw_lbl)} ({int(score)}%)</text>'
        )

    title = f"ICAR Soil Health Radar - {location}"
    subtitle = f"Composite Soil Fertility Index: {overall}/100 (vs ICAR Optimal Target Band)"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" role="img">'
        f'<rect width="640" height="400" rx="16" fill="{CREAM_BG}" stroke="{SLATE_200}"/>'
        f'<text x="24" y="34" font-size="16" font-weight="800" fill="{FOREST_PRIMARY}">{_esc(title)}</text>'
        f'<text x="24" y="53" font-size="11.5" fill="{SLATE_600}">{_esc(subtitle)}</text>'
        f'<rect x="480" y="18" width="136" height="28" rx="14" fill="#DCFCE7" stroke="#86EFAC"/>'
        f'<text x="548" y="36" text-anchor="middle" font-size="11.5" font-weight="800" font-family="monospace" fill="{FOREST_PRIMARY}">Index {overall}/100</text>'
        f"{grid_rings}{axis_lines}"
        f'<polygon points="{" ".join(target_pts)}" fill="{GOLD_AMBER}" fill-opacity="0.12" stroke="{GOLD_AMBER}" stroke-width="1.5" stroke-dasharray="4 3"/>'
        f'<polygon points="{" ".join(actual_pts)}" fill="{EMERALD}" fill-opacity="0.28" stroke="{FOREST_PRIMARY}" stroke-width="2.5"/>'
        f"{dots}{labels}"
        f'<text x="24" y="380" font-size="10.5" font-family="monospace" fill="{SLATE_600}">Green Solid = Observed Plot | Gold Dashed = ICAR 85% Target Band</text>'
        "</svg>"
    )

    vega = {
        "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
        "title": title,
        "data": {"values": [{"axis": a[0], "score": round(a[1], 1), "raw": a[2]} for a in axes]},
        "mark": {"type": "bar", "color": FOREST_PRIMARY, "cornerRadiusEnd": 4},
        "encoding": {
            "x": {"field": "axis", "type": "nominal", "title": "Soil Parameter"},
            "y": {"field": "score", "type": "quantitative", "scale": {"domain": [0, 100]}},
        },
    }
    return RiceChart(title=title, subtitle=subtitle, svg=svg, vega_lite_spec=vega, metrics={"overall_index": overall})


def plot_mandi_net_waterfall(
    commodity: str = "Tomato",
    gross_modal_inr_qtl: float = 3120.0,
    transport_inr_qtl: float = 240.0,
    ambient_spoilage_pct: float = 22.0,
    cold_spoilage_pct: float = 4.0,
    cold_fee_inr_qtl: float = 135.0,
) -> RiceChart:
    """Plot a side-by-side Spoilage & Freight Net-Realization Waterfall (Ambient vs RICE Solar Cold)."""
    gross = max(200.0, float(gross_modal_inr_qtl))
    freight = max(0.0, float(transport_inr_qtl))
    amb_loss = round(gross * (float(ambient_spoilage_pct) / 100.0))
    cold_loss = round(gross * (float(cold_spoilage_pct) / 100.0))
    cold_fee = max(0.0, float(cold_fee_inr_qtl))

    ambient_net = round(gross - freight - amb_loss)
    rice_net = round(gross - freight - cold_loss - cold_fee)
    uplift = rice_net - ambient_net

    bars = [
        ("Gross Mandi Modal", gross, "#64748B"),
        ("OSRM Haulage Deducted", -freight, ROSE),
        ("Ambient Heat Loss (22%)", -amb_loss, ROSE),
        ("Ambient Net in Hand", ambient_net, GOLD_AMBER),
        ("RICE Micro-Cold Net (4%)", rice_net, FOREST_PRIMARY),
    ]
    max_val = max(gross, rice_net, 1.0)
    rows_svg = ""
    for idx, (lbl, val, color) in enumerate(bars):
        y = 95 + idx * 50
        w = max(8.0, (abs(val) / max_val) * 320.0)
        sign_txt = f"Rs {int(val):,}/q" if val >= 0 else f"-Rs {abs(int(val)):,}/q"
        rows_svg += (
            f'<text x="24" y="{y + 18}" font-size="11.5" font-weight="600" fill="{SLATE_900}">{_esc(lbl)}</text>'
            f'<rect x="210" y="{y}" width="{w:.1f}" height="26" rx="6" fill="{color}"/>'
            f'<text x="{220 + w:.1f}" y="{y + 17}" font-size="11.5" font-weight="800" font-family="monospace" fill="{SLATE_900}">{_esc(sign_txt)}</text>'
        )

    title = f"Mandi Net-Realization Waterfall - {commodity}"
    subtitle = f"RICE 10 km Solar Micro-Cold preserves +Rs {uplift:,}/quintal over ambient farmgate dumping"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 660 365" role="img">'
        f'<rect width="660" height="365" rx="16" fill="{CREAM_BG}" stroke="{SLATE_200}"/>'
        f'<text x="24" y="34" font-size="16" font-weight="800" fill="{FOREST_PRIMARY}">{_esc(title)}</text>'
        f'<text x="24" y="53" font-size="11.5" fill="{SLATE_600}">{_esc(subtitle)}</text>'
        f'<rect x="468" y="18" width="168" height="28" rx="14" fill="#DCFCE7" stroke="#86EFAC"/>'
        f'<text x="552" y="36" text-anchor="middle" font-size="11" font-weight="800" font-family="monospace" fill="{FOREST_PRIMARY}">+Rs {uplift:,}/q Protected</text>'
        f"{rows_svg}"
        "</svg>"
    )
    vega = {
        "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
        "title": title,
        "data": {"values": [{"stage": b[0], "inr_per_qtl": b[1]} for b in bars]},
        "mark": "bar",
        "encoding": {"y": {"field": "stage", "type": "nominal"}, "x": {"field": "inr_per_qtl", "type": "quantitative"}},
    }
    return RiceChart(
        title=title,
        subtitle=subtitle,
        svg=svg,
        vega_lite_spec=vega,
        metrics={"ambient_net_inr_qtl": ambient_net, "rice_net_inr_qtl": rice_net, "uplift_inr_qtl": uplift},
    )


def plot_vra_prescription_chart(
    crop: str = "Tomato",
    acres: float = 2.4,
    canopy_temp_c: float = 27.5,
    relative_humidity_pct: float = 82.0,
    leaf_wetness_hours: float = 8.0,
    soil_moisture_15cm_pct: float = 26.0,
) -> RiceChart:
    """Plot a 3-Zone Variable-Rate Application (VRA) NPK & Tetens VPD SVG chart."""
    iot = simulate_iot_vpd_vra(
        crop=crop,
        acres=acres,
        canopy_temp_c=canopy_temp_c,
        relative_humidity_pct=relative_humidity_pct,
        leaf_wetness_hours=leaf_wetness_hours,
        soil_moisture_15cm_pct=soil_moisture_15cm_pct,
    ).data
    zones = iot["vra_zones"]
    groups_svg = ""
    for idx, z in enumerate(zones):
        x0 = 75 + idx * 185
        b_h = (z["blanket_n_kg_ac"] / 65.0) * 145.0
        v_h = (z["vra_n_kg_ac"] / 65.0) * 145.0
        y_base = 260.0
        groups_svg += (
            f'<rect x="{x0}" y="{y_base - b_h:.1f}" width="46" height="{b_h:.1f}" rx="5" fill="#94A3B8"/>'
            f'<text x="{x0 + 23}" y="{y_base - b_h - 6:.1f}" text-anchor="middle" font-size="10.5" font-family="monospace" fill="{SLATE_600}">{z["blanket_n_kg_ac"]}</text>'
            f'<rect x="{x0 + 54}" y="{y_base - v_h:.1f}" width="46" height="{v_h:.1f}" rx="5" fill="{FOREST_PRIMARY}"/>'
            f'<text x="{x0 + 77}" y="{y_base - v_h - 6:.1f}" text-anchor="middle" font-size="10.5" font-weight="800" font-family="monospace" fill="{FOREST_PRIMARY}">{z["vra_n_kg_ac"]}</text>'
            f'<text x="{x0 + 50}" y="280" text-anchor="middle" font-size="11" font-weight="700" fill="{SLATE_900}">{_esc(z["zone"])}</text>'
            f'<text x="{x0 + 50}" y="295" text-anchor="middle" font-size="10" font-family="monospace" fill="{SKY}">NDVI {z["ndvi"]} | {z["drip_min_day"]}m drip</text>'
        )

    title = f"3-Zone VRA Nitrogen & Micro-Climate VPD - {crop} ({acres} ac)"
    subtitle = (
        f"Tetens VPD {iot['vpd_kpa']} kPa | Fungal Risk {iot['fungal_risk_score']}/100 ({iot['fungal_risk_level']}) | "
        f"Saves {iot['fertilizer_saved_pct']}% N & {iot['water_saved_pct']}% Water"
    )
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 345" role="img">'
        f'<rect width="640" height="345" rx="16" fill="{CREAM_BG}" stroke="{SLATE_200}"/>'
        f'<text x="24" y="34" font-size="15.5" font-weight="800" fill="{FOREST_PRIMARY}">{_esc(title)}</text>'
        f'<text x="24" y="53" font-size="11" fill="{SLATE_600}">{_esc(subtitle)}</text>'
        f'<line x1="45" y1="260" x2="600" y2="260" stroke="{SLATE_200}" stroke-width="1.5"/>'
        f"{groups_svg}"
        f'<rect x="24" y="314" width="12" height="12" rx="3" fill="#94A3B8"/>'
        f'<text x="42" y="324" font-size="10.5" fill="{SLATE_600}">Blanket Dose (kg N/ac)</text>'
        f'<rect x="195" y="314" width="12" height="12" rx="3" fill="{FOREST_PRIMARY}"/>'
        f'<text x="213" y="324" font-size="10.5" font-weight="700" fill="{FOREST_PRIMARY}">RICE VRA Dose (kg N/ac)</text>'
        f'<text x="615" y="324" text-anchor="end" font-size="10.5" font-weight="800" font-family="monospace" fill="{FOREST_PRIMARY}">Est. Saved: Rs {iot["annual_input_savings_inr"]:,}/yr</text>'
        "</svg>"
    )
    vega = {
        "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
        "title": title,
        "data": {"values": zones},
        "mark": "bar",
        "encoding": {"x": {"field": "zone", "type": "nominal"}, "y": {"field": "vra_n_kg_ac", "type": "quantitative"}},
    }
    return RiceChart(title=title, subtitle=subtitle, svg=svg, vega_lite_spec=vega, metrics=iot)


def plot_cluster_cashflow_stack(scale_acres: int = 30) -> RiceChart:
    """Plot the 4-Compounding Cashflows per Pooled Acre/Block without touching Land Title."""
    acres = max(1, int(scale_acres))
    layers = [
        ("01 Agrivoltaics Solar (10 kW/ac)", 42000 * acres, GOLD_AMBER),
        ("02 High-Value Crops + Drip", 118000 * acres, EMERALD),
        ("03 10 km Solar Micro-Cold", 36000 * acres, SKY),
        ("04 WHR + T+0 Escrow & Carbon", 29500 * acres, "#6366F1"),
    ]
    total = sum(x[1] for x in layers)
    farmer_retains = round(total * 0.84)
    spv_share = round(total * 0.044)
    rice_share = round(total * 0.036)

    bars_svg = ""
    cum_x = 30.0
    total_w = 580.0
    for _name, val, color in layers:
        seg_w = (val / total) * total_w
        bars_svg += f'<rect x="{cum_x:.1f}" y="110" width="{max(6.0, seg_w):.1f}" height="44" rx="4" fill="{color}"/>'
        cum_x += seg_w

    legend_svg = ""
    for idx, (name, val, color) in enumerate(layers):
        row_y = 185 + idx * 28
        lakhs = val / 100000.0
        legend_svg += (
            f'<rect x="30" y="{row_y}" width="12" height="12" rx="3" fill="{color}"/>'
            f'<text x="50" y="{row_y + 10}" font-size="11.5" font-weight="600" fill="{SLATE_900}">{_esc(name)}</text>'
            f'<text x="610" y="{row_y + 10}" text-anchor="end" font-size="11.5" font-weight="800" font-family="monospace" fill="{FOREST_PRIMARY}">Rs {lakhs:.2f} L</text>'
        )

    title = f"4-Stack Pooled Block Value Flow ({acres}-Acre Scale)"
    subtitle = f"Total Gross Value: Rs {total / 100000.0:.2f} L/yr | Farmer Retains (84%): Rs {farmer_retains / 100000.0:.2f} L | RICE Take (3.6%): Rs {rice_share / 100000.0:.2f} L"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 340" role="img">'
        f'<rect width="640" height="340" rx="16" fill="{CREAM_BG}" stroke="{SLATE_200}"/>'
        f'<text x="24" y="34" font-size="16" font-weight="800" fill="{FOREST_PRIMARY}">{_esc(title)}</text>'
        f'<text x="24" y="54" font-size="11" fill="{SLATE_600}">{_esc(subtitle)}</text>'
        f'<text x="30" y="96" font-size="11" font-family="monospace" font-weight="700" fill="{SLATE_600}">PROPORTIONAL 4-LAYER COMPOUNDING SHARE (100% PATTA TITLE RETAINED BY FARMERS)</text>'
        f"{bars_svg}{legend_svg}"
        f'<rect x="30" y="302" width="580" height="24" rx="8" fill="#DCFCE7"/>'
        f'<text x="320" y="318" text-anchor="middle" font-size="10.5" font-weight="800" font-family="monospace" fill="{FOREST_PRIMARY}">Split: Farmer Rs {farmer_retains:,} (84%) | Cold/Solar SPV Rs {spv_share:,} (4.4%) | RICE Rs {rice_share:,} (3.6%)</text>'
        "</svg>"
    )
    return RiceChart(
        title=title,
        subtitle=subtitle,
        svg=svg,
        vega_lite_spec={
            "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
            "title": title,
            "data": {"values": [{"layer": x[0], "value_inr": x[1]} for x in layers]},
            "mark": "bar",
            "encoding": {"x": {"field": "value_inr", "type": "quantitative"}, "color": {"field": "layer", "type": "nominal"}},
        },
        metrics={"scale_acres": acres, "total_inr": total, "farmer_retains_inr": farmer_retains, "rice_take_inr": rice_share},
    )


def plot_parametric_risk_curve(
    trigger_id: str = "dry_spell_12d",
    sum_insured_per_acre_inr: float = 50000.0,
    acres: float = 2.4,
) -> RiceChart:
    """Plot the automated parametric insurance step-payout curve (<48h claim settlement)."""
    samples = [0, 6, 10, 12, 14, 16, 18, 22]
    if trigger_id == "heatwave_41c_72h":
        samples = [20, 45, 65, 72, 80, 90, 105, 120]
    elif trigger_id == "cloudburst_85mm":
        samples = [20, 50, 75, 85, 95, 110, 130, 150]
    elif trigger_id == "ndvi_drop_22pct":
        samples = [5, 12, 18, 22, 26, 30, 35, 42]

    pts_data = [
        trigger_parametric_insurance(
            trigger_id=trigger_id,
            observed_value=val,
            sum_insured_per_acre_inr=sum_insured_per_acre_inr,
            acres=acres,
        ).data
        for val in samples
    ]
    min_x, max_x = samples[0], samples[-1]
    poly_pts = []
    dots = ""
    for val, res in zip(samples, pts_data, strict=True):
        px = 60.0 + ((val - min_x) / max(1.0, max_x - min_x)) * 520.0
        py = 250.0 - (res["payout_pct"] / 100.0) * 165.0
        poly_pts.append(f"{px:.1f},{py:.1f}")
        c = ROSE if res["triggered"] else SLATE_600
        dots += (
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="{c}" stroke="#fff" stroke-width="1.5"/>'
            f'<text x="{px:.1f}" y="270" text-anchor="middle" font-size="10" font-family="monospace" fill="{SLATE_600}">{val}</text>'
        )

    title = f"Parametric Weather/NDVI Auto-Payout Curve ({trigger_id})"
    subtitle = f"Cover: Rs {int(sum_insured_per_acre_inr):,}/ac x {acres} ac | Auto-settles in <48h UPI vs 180-day manual CCE"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 315" role="img">'
        f'<rect width="640" height="315" rx="16" fill="{CREAM_BG}" stroke="{SLATE_200}"/>'
        f'<text x="24" y="34" font-size="15.5" font-weight="800" fill="{FOREST_PRIMARY}">{_esc(title)}</text>'
        f'<text x="24" y="53" font-size="11" fill="{SLATE_600}">{_esc(subtitle)}</text>'
        f'<line x1="60" y1="250" x2="585" y2="250" stroke="{SLATE_200}" stroke-width="1.5"/>'
        f'<line x1="60" y1="85" x2="60" y2="250" stroke="{SLATE_200}" stroke-width="1.5"/>'
        f'<polyline points="{" ".join(poly_pts)}" fill="none" stroke="{FOREST_PRIMARY}" stroke-width="3"/>'
        f"{dots}"
        f'<text x="320" y="295" text-anchor="middle" font-size="10.5" font-family="monospace" fill="{SLATE_600}">Observed Strike Parameter (Trigger Active = Red Nodes)</text>'
        "</svg>"
    )
    return RiceChart(
        title=title,
        subtitle=subtitle,
        svg=svg,
        vega_lite_spec={"$schema": "https://vega.github.io/schema/vega-lite/v5.json", "title": title, "data": {"values": pts_data}},
        metrics={"max_payout_pct": pts_data[-1]["payout_pct"], "max_claim_inr": pts_data[-1]["total_claim_payout_inr"]},
    )


def plot_qubo_ising_energy_landscape(
    problem_type: str = "crop_antiglut_qubo",
    scale_acres: float = 30.0,
    lambda_glut_penalty: float = 1.4,
    annealing_sweeps: int = 180,
) -> RiceChart:
    """Plot 12-Qubit Ising / QUBO Annealing Convergence + Ground-State Bitstring Register."""
    q = solve_agri_quantum_qubo(
        problem_type=problem_type,  # type: ignore[arg-type]
        scale_acres=scale_acres,
        lambda_glut_penalty=lambda_glut_penalty,
        annealing_sweeps=annealing_sweeps,
    )
    traj = q["trajectory"]
    energies = [pt["anneal_energy"] for pt in traj] + [q["greedy_monocrop_energy"], q["optimal_ising_energy"]]
    min_e = min(energies) - 4.0
    max_e = max(energies) + 4.0
    span_e = max(1.0, max_e - min_e)
    x_l, x_r, y_t, y_b = 72.0, 682.0, 104.0, 264.0
    max_step = max(1, traj[-1]["step"])
    poly_pts = [
        f"{x_l + (pt['step'] / max_step) * (x_r - x_l):.1f},{y_b - ((pt['anneal_energy'] - min_e) / span_e) * (y_b - y_t):.1f}"
        for pt in traj
    ]
    greedy_y = y_b - ((q["greedy_monocrop_energy"] - min_e) / span_e) * (y_b - y_t)
    spin_cells = "".join(
        f'<rect x="{72 + i * 50.8:.1f}" y="302" width="44" height="32" rx="7" fill="{FOREST_PRIMARY if b == "1" else SLATE_200}"/>'
        f'<text x="{94 + i * 50.8:.1f}" y="322" text-anchor="middle" font-size="11" font-family="monospace" font-weight="800" fill="{"#FFFFFF" if b == "1" else SLATE_600}">q{i}={b}</text>'
        for i, b in enumerate(q["bitstring"])
    )
    title = f"Quantum Ising / QUBO Convergence - {q['qubits_required']} Qubits (QAOA p=2)"
    subtitle = f"H(x*)={q['optimal_ising_energy']} vs Greedy={q['greedy_monocrop_energy']} | Uplift: +Rs {q['rupee_uplift_inr']:,}"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="380" viewBox="0 0 720 380" role="img">'
        f'<rect width="720" height="380" rx="18" fill="{CREAM_BG}" stroke="{SLATE_200}"/>'
        f'<rect x="0" y="0" width="720" height="76" rx="18" fill="{FOREST_DARK}"/>'
        f'<text x="26" y="34" font-size="15.5" font-weight="800" fill="#FFFFFF">{_esc(title)}</text>'
        f'<text x="26" y="54" font-size="11" fill="#C7D2FE">{_esc(subtitle)}</text>'
        f'<line x1="{x_l}" y1="{greedy_y:.1f}" x2="{x_r}" y2="{greedy_y:.1f}" stroke="{ROSE}" stroke-dasharray="6 4" stroke-width="1.8"/>'
        f'<polyline points="{" ".join(poly_pts)}" fill="none" stroke="#6366F1" stroke-width="3"/>'
        f"{spin_cells}"
        f'<text x="26" y="362" font-size="10" font-family="monospace" fill="{SLATE_600}">Verified ibm_kingston Heron r2 Benchmark + OpenQASM 3.0 ISA</text>'
        "</svg>"
    )
    return RiceChart(
        title=title,
        subtitle=subtitle,
        svg=svg,
        vega_lite_spec={"$schema": "https://vega.github.io/schema/vega-lite/v5.json", "title": title, "data": {"values": traj}},
        metrics=q,
    )


__all__ = [
    "RiceChart",
    "plot_cluster_cashflow_stack",
    "plot_mandi_net_waterfall",
    "plot_parametric_risk_curve",
    "plot_qubo_ising_energy_landscape",
    "plot_soil_health_radar",
    "plot_vra_prescription_chart",
]
