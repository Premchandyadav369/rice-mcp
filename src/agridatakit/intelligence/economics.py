"""Farm profitability, commodity comparison, and post-harvest spoilage-aware mandi net-realization engine."""

from __future__ import annotations

import math
from typing import Any

import httpx

from agridatakit.connectors.agmarknet import fetch_mandi_prices
from agridatakit.connectors.open_meteo import fetch_weather
from agridatakit.datasets.crops import crop_trust_notes, crop_trust_summary, find_crop
from agridatakit.geo import estimate_road_distance_km, resolve_location
from agridatakit.schemas import (
    Confidence,
    FarmProfitReport,
    MarketNetRealizationOption,
    PostHarvestComparisonReport,
    Provenance,
    ToolEnvelope,
)


def calculate_farm_profit(
    crop: str,
    area_acres: float = 1.0,
    expected_price_inr_per_qtl: float | None = None,
    custom_cost_inr_per_acre: float | None = None,
    land_lease_inr_per_acre: float = 0.0,
) -> ToolEnvelope[FarmProfitReport]:
    """Compute farm cost breakdown, low/expected/high yield revenue, net profit, ROI, and break-even."""
    if area_acres <= 0 or area_acres > 10000:
        raise ValueError("area_acres must be > 0 and <= 10,000.")
    if land_lease_inr_per_acre < 0:
        raise ValueError("land_lease_inr_per_acre cannot be negative.")

    profile = find_crop(crop)
    if profile is None:
        raise ValueError(f"Unknown crop '{crop}'. Call `search_crops` to list supported crops.")

    base_cost_acre = (
        float(custom_cost_inr_per_acre)
        if custom_cost_inr_per_acre is not None
        else profile.typical_cost_inr_per_acre
    )
    if base_cost_acre <= 0:
        raise ValueError("custom_cost_inr_per_acre must be positive.")

    price = (
        float(expected_price_inr_per_qtl)
        if expected_price_inr_per_qtl is not None
        else profile.reference_price_inr_per_qtl
    )
    if price <= 0:
        raise ValueError("expected_price_inr_per_qtl must be positive.")

    # Standard CACP / ANGRAU cost-of-cultivation share template
    breakdown = {
        "land_prep_and_seeds": round(base_cost_acre * 0.22 * area_acres, 0),
        "fertilizers_and_manure": round(base_cost_acre * 0.20 * area_acres, 0),
        "crop_protection": round(base_cost_acre * 0.14 * area_acres, 0),
        "irrigation_and_power": round(base_cost_acre * 0.08 * area_acres, 0),
        "labor_and_harvesting": round(base_cost_acre * 0.28 * area_acres, 0),
        "transport_and_misc": round(base_cost_acre * 0.08 * area_acres, 0),
    }
    if land_lease_inr_per_acre > 0:
        breakdown["land_lease"] = round(land_lease_inr_per_acre * area_acres, 0)

    total_cost = round(sum(breakdown.values()), 0)
    y_low, y_high = profile.typical_yield_qtl_per_acre
    y_mid = round((y_low + y_high) / 2.0, 2)

    scenarios: dict[str, dict[str, float]] = {}
    for label, y_acre in [("conservative_low", y_low), ("expected_mid", y_mid), ("optimistic_high", y_high)]:
        total_qtl = round(y_acre * area_acres, 2)
        gross = round(total_qtl * price, 0)
        net = round(gross - total_cost, 0)
        roi = round((net / total_cost) * 100.0, 1) if total_cost > 0 else 0.0
        scenarios[label] = {
            "yield_qtl_per_acre": y_acre,
            "total_output_qtl": total_qtl,
            "gross_revenue_inr": gross,
            "net_profit_inr": net,
            "roi_pct": roi,
        }

    cost_per_acre = total_cost / area_acres
    breakeven_yield = round(cost_per_acre / price, 2)
    breakeven_price = round(cost_per_acre / y_mid, 2)

    report = FarmProfitReport(
        crop_name=profile.name,
        area_acres=area_acres,
        cost_breakdown_inr=breakdown,
        total_cost_inr=total_cost,
        price_inr_per_qtl=price,
        scenarios=scenarios,
        breakeven_yield_qtl_per_acre=breakeven_yield,
        breakeven_price_inr_per_qtl=breakeven_price,
    )

    return ToolEnvelope(
        tool="calculate_farm_profit",
        status="ok",
        data=report,
        provenance=Provenance(
            source="RICE Farm Economics Calculator (CACP / ANGRAU Cost-of-Cultivation Baselines)",
            source_urls=["https://cacp.dacnet.nic.in/", "https://angrau.ac.in/"],
            data_mode="computed_from_user_input" if expected_price_inr_per_qtl else "curated_dataset",
            geographic_coverage="India / Andhra Pradesh average smallholder cost structure",
            freshness=crop_trust_summary(profile.crop_id, ("cost", "yield", "reference_price")),
            attribution="RICE Open Agriculture Stack; substitute your local labor/lease rates for exact accounting.",
        ),
        confidence=Confidence(
            level="low",
            score=0.35,
            rationale="The arithmetic is exact, but the built-in cost of cultivation is UNVERIFIED (written from model memory) and the yield band is at best partly verified; "
            "real net income depends strongly on your own costs, realized harvest price and weather.",
        ),
        limitations=([] if custom_cost_inr_per_acre is not None else crop_trust_notes(profile.crop_id, ("cost",)))
        + crop_trust_notes(profile.crop_id, ("yield",))
        + ([] if expected_price_inr_per_qtl is not None else crop_trust_notes(profile.crop_id, ("reference_price",)))
        + [
            "Does not deduct family labor imputed cost (C2) unless included in custom_cost_inr_per_acre.",
            "Perishable crops (mango, tomato, banana) face sharp intraday price swings and spoilage losses.",
        ],
    )


async def compare_commodities(
    commodities: list[str],
    state: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[dict[str, Any]]:
    """Compare market prices, price spreads, and indicative per-acre economics across multiple commodities."""
    if not commodities:
        raise ValueError("Provide at least one commodity to compare.")
    rows: list[dict[str, Any]] = []
    any_live = False
    for comm in commodities[:8]:
        mp = await fetch_mandi_prices(comm, state=state, client=client)
        if mp.provenance.data_mode == "live_api":
            any_live = True
        profile = find_crop(comm)
        spread = (
            round(mp.data.summary_max_inr_per_qtl - mp.data.summary_min_inr_per_qtl, 2)
            if mp.data.summary_max_inr_per_qtl is not None and mp.data.summary_min_inr_per_qtl is not None
            else None
        )
        best_mkt = (
            max(mp.data.records, key=lambda r: r.modal_price_inr_per_qtl).market
            if mp.data.records
            else None
        )
        rows.append(
            {
                "commodity": mp.data.commodity,
                "markets_found": len(mp.data.records),
                "min_price_inr_per_qtl": mp.data.summary_min_inr_per_qtl,
                "avg_modal_price_inr_per_qtl": mp.data.summary_avg_modal_inr_per_qtl,
                "max_price_inr_per_qtl": mp.data.summary_max_inr_per_qtl,
                "price_spread_inr_per_qtl": spread,
                "highest_modal_market": best_mkt,
                "shelf_life_days_ambient": profile.shelf_life_days_ambient if profile else None,
                "data_mode": mp.provenance.data_mode,
            }
        )

    return ToolEnvelope(
        tool="compare_commodities",
        status="ok",
        data={"state_filter": state or "All India", "comparison": rows},
        provenance=Provenance(
            source="AGMARKNET live API" if any_live else "ILLUSTRATIVE PLACEHOLDER PRICES (invented; not real market data)",
            source_urls=["https://data.gov.in/", "https://agmarknet.gov.in/"],
            data_mode="live_api" if any_live else "reference_fallback",
            geographic_coverage=state or "All India",
            freshness="Live AGMARKNET" if any_live else "No date: illustrative placeholder prices, never observed in any market",
            attribution="Set DATA_GOV_IN_API_KEY for live intraday AGMARKNET comparisons.",
        ),
        confidence=Confidence(
            level="high" if any_live else "low",
            score=0.88 if any_live else 0.10,
            rationale="Direct comparison of modal prices and spreads across requested commodities.",
        ),
        limitations=(
            []
            if any_live
            else [
                "ILLUSTRATIVE PLACEHOLDER PRICES - NOT REAL MARKET DATA: invented numbers shown because no live AGMARKNET feed is active. "
                "Do not choose a crop or a market from them."
            ]
        ),
    )


async def compare_markets_net_profit(
    commodity: str,
    origin_location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    quantity_qtl: float = 20.0,
    days_since_harvest: float = 0.5,
    ambient_temp_c: float | None = None,
    transport_rate_inr_per_qtl_per_100km: float = 115.0,
    mandi_commission_pct: float = 4.0,
    handling_inr_per_qtl: float = 45.0,
    cold_chain: bool = False,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[PostHarvestComparisonReport]:
    """Flagship Post-Harvest Intelligence: rank nearby/regional mandis by TRUE net realization after
    transport cost, mandi commission, handling, and temperature-driven Q10 perishability/spoilage loss.

    Built directly for RICE's mango/perishables anti-waste pilot in Andhra Pradesh.
    """
    if quantity_qtl <= 0 or quantity_qtl > 10000:
        raise ValueError("quantity_qtl must be > 0 and <= 10,000.")
    if days_since_harvest < 0:
        raise ValueError("days_since_harvest cannot be negative.")

    origin = await resolve_location(origin_location, latitude, longitude, client=client)
    profile = find_crop(commodity)
    base_spoilage_rate_30c = profile.spoilage_rate_pct_per_day_30c if profile else 3.0
    shelf_life = profile.shelf_life_days_ambient if profile else 7.0

    # Pull live ambient temperature at origin if caller didn't provide it
    live_temp_used = False
    if ambient_temp_c is None:
        try:
            w = await fetch_weather(
                location=origin.name,
                latitude=origin.latitude,
                longitude=origin.longitude,
                forecast_days=1,
                client=client,
            )
            ambient_temp_c = w.data.current.temperature_c
            live_temp_used = True
        except Exception:
            ambient_temp_c = 32.0

    # Fetch all available mandi prices across states so interstate hubs (e.g., Hyderabad, Chennai, Bengaluru) are compared!
    mandi_env = await fetch_mandi_prices(commodity, state=None, limit=30, client=client)
    records = [r for r in mandi_env.data.records if r.latitude is not None and r.longitude is not None]
    if not records:
        raise ValueError(
            f"No geolocated mandi price records found for '{commodity}'. Try Mango, Tomato, Paddy, Chilli, Groundnut, Cotton, Onion, or Banana."
        )

    # Effective temperature inside transport (cold chain cuts respiration/spoilage rate by ~75%)
    effective_temp = 13.0 if cold_chain else ambient_temp_c
    # Q10 biological respiration & spoilage law: rate roughly doubles per +10°C above 30°C
    q10_multiplier = math.pow(2.0, (effective_temp - 30.0) / 10.0)
    daily_spoilage_pct = base_spoilage_rate_30c * q10_multiplier

    options: list[MarketNetRealizationOption] = []
    for rec in records:
        road_km = estimate_road_distance_km(origin.latitude, origin.longitude, rec.latitude, rec.longitude)
        # Rural/highway truck avg speed ~42 km/h + 3h loading/auction wait
        transit_hours = round((road_km / 42.0) + 3.0, 1)
        total_days = days_since_harvest + (transit_hours / 24.0)

        # Compounding physical + grade-downgrade loss capped at 85%
        spoilage_pct = min(85.0, round(daily_spoilage_pct * total_days, 2))
        sellable_qtl = round(quantity_qtl * (1.0 - spoilage_pct / 100.0), 2)

        gross_rev = round(sellable_qtl * rec.modal_price_inr_per_qtl, 0)
        # Transport is paid on the FULL loaded weight (including produce that spoils en route!)
        # Plus small minimum local haulage fee of ₹40/qtl
        per_qtl_transport = max(40.0, (road_km / 100.0) * transport_rate_inr_per_qtl_per_100km)
        if cold_chain:
            per_qtl_transport *= 1.45
        transport_cost = round(quantity_qtl * per_qtl_transport, 0)

        commission_and_handling = round(
            gross_rev * (mandi_commission_pct / 100.0) + quantity_qtl * handling_inr_per_qtl, 0
        )
        net_realization = round(gross_rev - transport_cost - commission_and_handling, 0)
        net_per_qtl = round(net_realization / quantity_qtl, 2)

        if spoilage_pct >= 18.0:
            note = f"High transit spoilage ({spoilage_pct}%): requires pre-cooling/reefer or sell closer."
        elif road_km <= 80.0:
            note = "Low-risk nearby market with minimal transit loss."
        else:
            note = f"Regional arbitrage market ({road_km} km road): check dispatch timing to arrive before morning auction."

        options.append(
            MarketNetRealizationOption(
                market=rec.market,
                district=rec.district,
                state=rec.state,
                modal_price_inr_per_qtl=rec.modal_price_inr_per_qtl,
                distance_km_road=road_km,
                estimated_transit_hours=transit_hours,
                spoilage_loss_pct=spoilage_pct,
                sellable_quantity_qtl=sellable_qtl,
                gross_revenue_inr=gross_rev,
                transport_cost_inr=transport_cost,
                mandi_commission_and_handling_inr=commission_and_handling,
                net_realization_inr=net_realization,
                net_inr_per_qtl=net_per_qtl,
                recommendation_note=note,
            )
        )

    options.sort(key=lambda o: o.net_realization_inr, reverse=True)
    nearest = min(options, key=lambda o: o.distance_km_road)
    best = options[0]
    net_gain_vs_nearest = round(best.net_realization_inr - nearest.net_realization_inr, 0)

    # Spoilage urgency classification
    remaining_life = shelf_life - days_since_harvest
    if base_spoilage_rate_30c >= 5.0 and (remaining_life <= 2.0 or ambient_temp_c >= 36.0):
        risk_level = "Critical"
    elif base_spoilage_rate_30c >= 5.0 and (remaining_life <= 4.0 or ambient_temp_c >= 31.0):
        risk_level = "High"
    elif base_spoilage_rate_30c >= 1.0:
        risk_level = "Moderate"
    else:
        risk_level = "Low"

    actions = [
        f"Best net realization: {best.market} ({best.state}) — estimated ₹{int(best.net_realization_inr):,} net (₹{best.net_inr_per_qtl}/qtl after transport, commission, and {best.spoilage_loss_pct}% spoilage).",
    ]
    if best.market != nearest.market and net_gain_vs_nearest > 0:
        actions.append(
            f"Beats nearest mandi ({nearest.market}, {nearest.distance_km_road} km) by +₹{int(net_gain_vs_nearest):,} net on {quantity_qtl} qtl."
        )
    if risk_level in ("High", "Critical"):
        actions.append(
            f"Perishability alert ({ambient_temp_c}°C): Harvest at dawn, shade-cool immediately, pack in ventilated plastic crates (avoid overloaded sacks), and dispatch overnight to cut thermal loss."
        )
        actions.append(
            "For B-grade / overripe lots, divert immediately to nearby pulp/processing units (e.g., Chittoor/Nuzvid processors) rather than paying long-haul freight."
        )

    report = PostHarvestComparisonReport(
        origin=origin,
        commodity=mandi_env.data.commodity,
        quantity_qtl=quantity_qtl,
        ambient_temp_c=round(ambient_temp_c, 1),
        days_since_harvest=days_since_harvest,
        best_market=best.market,
        net_gain_vs_nearest_inr=net_gain_vs_nearest,
        spoilage_risk_level=risk_level,
        options=options,
        post_harvest_actions=actions,
    )

    is_live_price = mandi_env.provenance.data_mode == "live_api"
    return ToolEnvelope(
        tool="compare_markets_net_profit",
        status="ok",
        data=report,
        provenance=Provenance(
            source=(
                "RICE Post-Harvest Q10 Spoilage & Transport Economics + "
                + ("Live AGMARKNET" if is_live_price else "ILLUSTRATIVE PLACEHOLDER PRICES (invented; not real market data)")
                + (" + Live Open-Meteo Temp" if live_temp_used else "")
            ),
            source_urls=mandi_env.provenance.source_urls
            + (["https://api.open-meteo.com/v1/forecast"] if live_temp_used else []),
            data_mode="live_api" if is_live_price else "hybrid",
            geographic_coverage=f"Origin {origin.name} ({origin.state or origin.country}) -> {len(options)} regional mandis",
            freshness=mandi_env.provenance.freshness,
            attribution="Q10 horticultural respiration model + road circuity factor 1.28x.",
        ),
        confidence=Confidence(
            level="high" if is_live_price else "low",
            score=0.84 if is_live_price else 0.10,
            rationale=(
                "Exact transport, commission, and Q10 thermal spoilage math over live mandi prices."
                if is_live_price
                else "The transport and spoilage arithmetic runs on ILLUSTRATIVE PLACEHOLDER PRICES (invented, not real); the ranking of markets is a demonstration only. "
                "Shelf-life and spoilage rates are also unverified. Get real buyer quotes before loading trucks."
            ),
        ),
        limitations=mandi_env.limitations
        + [
            "Road distance estimated via Haversine × 1.28; tolls, return-load availability, and crate rental vary by transporter."
        ],
        warnings=mandi_env.warnings,
    )
