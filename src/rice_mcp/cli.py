"""Rich terminal CLI (`rice-cli`) for querying every RICE agricultural intelligence tool directly."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agridatakit import (
    analyze_soil,
    ask_rice_agent,
    calculate_farm_profit,
    calculate_fertilizer,
    compare_markets_net_profit,
    diagnose_crop_symptoms,
    fetch_mandi_prices,
    fetch_rainfall,
    fetch_soil_profile,
    fetch_spray_and_air_quality,
    fetch_weather,
    find_schemes,
    get_agri_advisory,
    get_irrigation_advice,
    recommend_crop,
    search_crops,
)

app = typer.Typer(
    name="rice-cli",
    help="RICE Open Agriculture Intelligence CLI — Weather, Soil, Crops, Fertilizer, Irrigation, Mandi & Post-Harvest Economics.",
    no_args_is_help=True,
)
console = Console()


def _emit(envelope: Any, as_json: bool) -> None:
    payload = envelope.model_dump(mode="json")
    if as_json:
        console.print_json(json.dumps(payload, ensure_ascii=False))
        return
    prov = payload["provenance"]
    conf = payload["confidence"]
    console.print(
        Panel(
            f"[bold]{prov['source']}[/bold]\n"
            f"Mode: [cyan]{prov['data_mode']}[/cyan] | Confidence: [green]{conf['level'].upper()} ({conf['score']})[/green]\n"
            f"Coverage: {prov['geographic_coverage']} | Freshness: {prov['freshness']}",
            title=f"RICE Provenance — {payload['tool']}",
            border_style="green" if payload["status"] == "ok" else "yellow",
        )
    )
    console.print_json(json.dumps(payload["data"], ensure_ascii=False))
    if payload.get("warnings"):
        console.print("[yellow]Warnings:[/yellow]", "; ".join(payload["warnings"]))
    if payload.get("limitations"):
        console.print("[dim]Limitations:[/dim]", " | ".join(payload["limitations"]))


@app.command()
def weather(
    location: str = typer.Option("Nuzvid", help="Village/town/district name"),
    days: int = typer.Option(5, help="Forecast days (1-14)"),
    as_json: bool = typer.Option(False, "--json", help="Print raw JSON envelope"),
) -> None:
    """Live local weather, ET0, soil moisture, and agro alerts."""
    env = asyncio.run(fetch_weather(location=location, forecast_days=days))
    _emit(env, as_json)


@app.command()
def rainfall(
    location: str = typer.Option("Nuzvid"),
    history_days: int = typer.Option(30),
    forecast_days: int = typer.Option(7),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Historical rainfall archive + forecast."""
    env = asyncio.run(fetch_rainfall(location=location, history_days=history_days, forecast_days=forecast_days))
    _emit(env, as_json)


@app.command()
def soil(
    location: str = typer.Option("Nuzvid"),
    ph: float | None = typer.Option(None),
    oc: float | None = typer.Option(None, help="Organic carbon %"),
    n: float | None = typer.Option(None, help="Available N kg/ha"),
    p: float | None = typer.Option(None, help="Available P kg/ha"),
    k: float | None = typer.Option(None, help="Available K kg/ha"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Analyze Soil Health Card lab values or fetch live SoilGrids baseline."""
    if any(v is not None for v in (ph, oc, n, p, k)):
        env = asyncio.run(
            analyze_soil(
                ph=ph,
                organic_carbon_pct=oc,
                nitrogen_kg_ha=n,
                phosphorus_kg_ha=p,
                potassium_kg_ha=k,
                location=location,
            )
        )
    else:
        env = asyncio.run(fetch_soil_profile(location=location))
    _emit(env, as_json)


@app.command()
def crops(
    query: str | None = typer.Option(None),
    season: str | None = typer.Option(None),
    state: str | None = typer.Option(None),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Search curated ICAR/ANGRAU crop profiles."""
    env = search_crops(query=query, season=season, state=state)
    _emit(env, as_json)


@app.command()
def recommend(
    location: str = typer.Option("Guntur"),
    season: str = typer.Option("kharif"),
    ph: float | None = typer.Option(None),
    texture: str | None = typer.Option(None),
    irrigated: bool = typer.Option(True),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Recommend best crops with transparent factor scoring."""
    env = asyncio.run(
        recommend_crop(
            season=season,
            location=location,
            soil_ph=ph,
            soil_texture=texture,
            irrigation_available=irrigated,
        )
    )
    _emit(env, as_json)


@app.command()
def fertilizer(
    crop: str = typer.Option("paddy"),
    acres: float = typer.Option(2.0),
    n: float | None = typer.Option(None, help="Soil N kg/ha"),
    p: float | None = typer.Option(None, help="Soil P kg/ha"),
    k: float | None = typer.Option(None, help="Soil K kg/ha"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Compute ICAR soil-test-adjusted fertilizer doses & 50kg bag plan."""
    env = calculate_fertilizer(crop=crop, area_acres=acres, soil_n_kg_ha=n, soil_p_kg_ha=p, soil_k_kg_ha=k)
    _emit(env, as_json)


@app.command()
def irrigation(
    crop: str = typer.Option("mango"),
    location: str = typer.Option("Nuzvid"),
    stage: str = typer.Option("mid"),
    acres: float = typer.Option(2.0),
    method: str = typer.Option("drip"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Live FAO-56 ETc irrigation schedule."""
    env = asyncio.run(
        get_irrigation_advice(
            crop=crop, location=location, growth_stage=stage, area_acres=acres, irrigation_method=method
        )
    )
    _emit(env, as_json)


@app.command()
def mandi(
    commodity: str = typer.Option("Mango"),
    state: str | None = typer.Option(None),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Fetch commodity mandi prices (live AGMARKNET or reference fallback)."""
    env = asyncio.run(fetch_mandi_prices(commodity=commodity, state=state))
    _emit(env, as_json)


@app.command("mango-pilot")
def mango_pilot(
    origin: str = typer.Option("Nuzvid", help="Origin village/town (default: Nuzvid, AP)"),
    quantity_qtl: float = typer.Option(30.0, help="Harvested quantity in quintals"),
    days_since_harvest: float = typer.Option(0.5),
    cold_chain: bool = typer.Option(False, help="Compare with refrigerated transport"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Flagship AP Mango Post-Harvest & Mandi Net Realization comparison."""
    env = asyncio.run(
        compare_markets_net_profit(
            commodity="Mango",
            origin_location=origin,
            quantity_qtl=quantity_qtl,
            days_since_harvest=days_since_harvest,
            cold_chain=cold_chain,
        )
    )
    if as_json:
        _emit(env, True)
        return
    d = env.data
    table = Table(title=f"RICE Mango Post-Harvest Mandi Ranking — From {d.origin.name} ({d.quantity_qtl} qtl @ {d.ambient_temp_c}°C)")
    table.add_column("Market", style="bold")
    table.add_column("State")
    table.add_column("Road km", justify="right")
    table.add_column("Modal ₹/qtl", justify="right")
    table.add_column("Spoilage %", justify="right")
    table.add_column("Transport ₹", justify="right")
    table.add_column("Net Realization ₹", justify="right", style="green bold")
    table.add_column("Net ₹/qtl", justify="right")
    for opt in d.options:
        table.add_row(
            opt.market,
            opt.state,
            f"{opt.distance_km_road:.1f}",
            f"₹{opt.modal_price_inr_per_qtl:,.0f}",
            f"{opt.spoilage_loss_pct:.1f}%",
            f"₹{opt.transport_cost_inr:,.0f}",
            f"₹{opt.net_realization_inr:,.0f}",
            f"₹{opt.net_inr_per_qtl:,.0f}",
        )
    console.print(table)
    for act in d.post_harvest_actions:
        console.print(f"• {act}")
    console.print(f"[dim]Provenance: {env.provenance.source} | Mode: {env.provenance.data_mode}[/dim]")


@app.command()
def profit(
    crop: str = typer.Option("mango"),
    acres: float = typer.Option(2.0),
    price: float | None = typer.Option(None, help="Expected price INR/qtl"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Farm profitability & break-even calculator."""
    env = calculate_farm_profit(crop=crop, area_acres=acres, expected_price_inr_per_qtl=price)
    _emit(env, as_json)


@app.command()
def schemes(
    state: str = typer.Option("Andhra Pradesh"),
    query: str | None = typer.Option(None),
    acres: float | None = typer.Option(2.0),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Find Central & State agricultural schemes."""
    env = find_schemes(state=state, query=query, farmer_land_acres=acres)
    _emit(env, as_json)


@app.command()
def advisory(
    crop: str = typer.Option("mango"),
    location: str = typer.Option("Nuzvid"),
    stage: str = typer.Option("mid"),
    acres: float = typer.Option(2.0),
    method: str = typer.Option("drip"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Integrated Farm Digital Twin Advisory (Weather + Irrigation + Soil + NPK + Market + EN/TE/HI)."""
    env = asyncio.run(
        get_agri_advisory(
            crop=crop, location=location, growth_stage=stage, area_acres=acres, irrigation_method=method
        )
    )
    _emit(env, as_json)


@app.command()
def spray(
    location: str = typer.Option("Nuzvid"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Live OpenWeatherMap spray window & AQI suitability check."""
    env = asyncio.run(fetch_spray_and_air_quality(location=location))
    _emit(env, as_json)


@app.command()
def doctor(
    crop: str = typer.Option("mango"),
    symptoms: str = typer.Option(..., help="Observed leaf/fruit/stem symptoms"),
    location: str | None = typer.Option("Nuzvid"),
    language: str = typer.Option("English"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """RICE Crop Doctor: Groq-powered differential plant health & IPM triage."""
    env = asyncio.run(
        diagnose_crop_symptoms(crop=crop, symptoms=symptoms, location=location, language=language)
    )
    _emit(env, as_json)


@app.command()
def ask(
    question: str = typer.Argument(..., help="Ask anything in English, Telugu, or Hindi"),
    language: str = typer.Option("auto"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Groq tool-calling multilingual Farmer Copilot."""
    env = asyncio.run(ask_rice_agent(question=question, language=language))
    if as_json:
        _emit(env, True)
        return
    console.print(Panel(env.data.answer, title=f"RICE Copilot ({env.data.model_used}) — Tools: {', '.join(env.data.tools_invoked) or 'none'}", border_style="green"))


if __name__ == "__main__":
    app()
