"""``compare_markets_net_profit`` with routed road distances and stored prices.

Same inputs, same report fields and the same arithmetic as
``agridatakit.intelligence.economics.compare_markets_net_profit``; what changes is where the
numbers come from:

- distance: OSRM road distance (cached), falling back per market to straight line × 1.28, flagged;
- price: the latest stored AGMARKNET price per market when the local history has one recent
  enough, otherwise whatever ``fetch_mandi_prices`` returns (live, or the placeholder reference
  dataset, flagged);
- every cost and spoilage assumption can be overridden per call and is echoed in the result.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import httpx
from pydantic import BaseModel, Field

from agridatakit.connectors.agmarknet import fetch_mandi_prices
from agridatakit.connectors.open_meteo import fetch_weather
from agridatakit.datasets.crops import find_crop
from agridatakit.geo import haversine_km, lookup_gazetteer, resolve_location
from agridatakit.markets.assumptions import (
    UNCALIBRATED_NOTE,
    daily_spoilage_pct,
    resolve_assumptions,
)
from agridatakit.markets.price_store import query_prices
from agridatakit.markets.routing import (
    ESTIMATE_SOURCE,
    OSM_ATTRIBUTION,
    route_one_to_many,
)
from agridatakit.markets.settings import get_market_settings
from agridatakit.schemas import (
    Confidence,
    MarketNetRealizationOption,
    PostHarvestComparisonReport,
    Provenance,
    ToolEnvelope,
)

TOOL = "compare_markets_net_profit_routed"


class RoutedMarketOption(MarketNetRealizationOption):
    distance_source: str
    car_duration_hours_osrm: float | None = None
    price_date: str
    price_source: str
    market_location_source: str


class RoutedPostHarvestReport(PostHarvestComparisonReport):
    options: list[RoutedMarketOption]  # type: ignore[assignment]
    assumptions: dict[str, Any] = Field(default_factory=dict)
    skipped_markets: list[dict[str, str]] = Field(default_factory=list)
    routing_summary: dict[str, int] = Field(default_factory=dict)
    price_summary: dict[str, int] = Field(default_factory=dict)


class _Candidate(BaseModel):
    market: str
    district: str
    state: str
    modal_price: float
    price_date: str
    price_source: str
    latitude: float | None = None
    longitude: float | None = None
    location_source: str = ""


def _same(a: str | None, b: str | None) -> bool:
    return bool(a and b) and a.strip().lower() == b.strip().lower()


async def locate_market(
    market: str, district: str, state: str, geocode: bool, client: httpx.AsyncClient | None
) -> tuple[float, float, str] | None:
    """Coordinates for a market named in AGMARKNET (which publishes none).

    Tries the market name, then the district, in the offline gazetteer and then (if allowed) the
    geocoder. A match is accepted only if its state equals the record's state. Returns
    (lat, lon, how it was located) or None; the point is a town or district centre, not the yard.
    """
    for name, level in ((market, "market town"), (district, "district centre (approximate)")):
        name = (name or "").strip()
        if len(name) < 3:
            continue
        hit = lookup_gazetteer(name)
        if hit is not None and _same(hit.state, state):
            return hit.latitude, hit.longitude, f"gazetteer: {level} '{hit.name}'"
        if geocode:
            try:
                geo = await resolve_location(f"{name}, {state}", client=client)
            except Exception:
                continue
            if _same(geo.state, state):
                return geo.latitude, geo.longitude, f"geocoder: {level} '{geo.name}'"
    return None


def _stored_candidates(commodity: str, state: str | None, max_age_days: int, today: date) -> list[_Candidate]:
    """Latest stored row per market, no older than ``max_age_days``."""
    names = [commodity.strip()]
    profile = find_crop(commodity)
    if profile is not None and not _same(profile.name, commodity):
        names.append(profile.name)
    since = today - timedelta(days=max_age_days)
    for name in names:
        rows = query_prices(name, state=state, since=since)
        if not rows:
            continue
        latest: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        for r in rows:  # rows are oldest first: keep only each market's last date
            key = (r["state"], r["district"], r["market"])
            if key not in latest or latest[key][0]["arrival_date"] < r["arrival_date"]:
                latest[key] = [r]
            elif latest[key][0]["arrival_date"] == r["arrival_date"]:
                latest[key].append(r)
        out = []
        for (st, dist, mkt), group in latest.items():
            modal = sum(g["modal_price"] for g in group) / len(group)
            out.append(
                _Candidate(
                    market=mkt, district=dist, state=st, modal_price=round(modal, 2),
                    price_date=group[0]["arrival_date"], price_source="stored_agmarknet",
                )
            )
        return out
    return []


async def compare_markets_net_profit_routed(
    commodity: str,
    origin_location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    quantity_qtl: float = 20.0,
    days_since_harvest: float = 0.5,
    ambient_temp_c: float | None = None,
    transport_rate_inr_per_qtl_per_100km: float | None = None,
    mandi_commission_pct: float | None = None,
    handling_inr_per_qtl: float | None = None,
    cold_chain: bool = False,
    client: httpx.AsyncClient | None = None,
    *,
    state: str | None = None,
    use_stored_prices: bool = True,
    use_routing: bool = True,
    geocode_markets: bool = True,
    max_markets: int = 30,
    spoilage_rate_pct_per_day_30c: float | None = None,
    min_haulage_inr_per_qtl: float | None = None,
    truck_speed_kmh: float | None = None,
    loading_wait_hours: float | None = None,
    cold_chain_transport_multiplier: float | None = None,
    cold_chain_temp_c: float | None = None,
    spoilage_q10: float | None = None,
    spoilage_cap_pct: float | None = None,
    today: date | None = None,
) -> ToolEnvelope[RoutedPostHarvestReport]:
    """Rank markets by net realization after transport, commission, handling and modelled spoilage,
    using routed road distance. Drop-in for ``compare_markets_net_profit`` (same positional
    parameters and report fields; extra fields say where each distance and price came from)."""
    if quantity_qtl <= 0 or quantity_qtl > 10000:
        raise ValueError("quantity_qtl must be > 0 and <= 10,000.")
    if days_since_harvest < 0:
        raise ValueError("days_since_harvest cannot be negative.")
    if not 1 <= max_markets <= 100:
        raise ValueError("max_markets must be between 1 and 100.")
    a = resolve_assumptions(
        transport_rate_inr_per_qtl_per_100km=transport_rate_inr_per_qtl_per_100km,
        mandi_commission_pct=mandi_commission_pct,
        handling_inr_per_qtl=handling_inr_per_qtl,
        min_haulage_inr_per_qtl=min_haulage_inr_per_qtl,
        truck_speed_kmh=truck_speed_kmh,
        loading_wait_hours=loading_wait_hours,
        cold_chain_transport_multiplier=cold_chain_transport_multiplier,
        cold_chain_temp_c=cold_chain_temp_c,
        spoilage_q10=spoilage_q10,
        spoilage_cap_pct=spoilage_cap_pct,
    )
    ms = get_market_settings()
    the_day = today or date.today()
    warnings: list[str] = []
    limitations = [UNCALIBRATED_NOTE]

    origin = await resolve_location(origin_location, latitude, longitude, client=client)
    profile = find_crop(commodity)
    if spoilage_rate_pct_per_day_30c is not None:
        if spoilage_rate_pct_per_day_30c < 0:
            raise ValueError("spoilage_rate_pct_per_day_30c cannot be negative.")
        base_rate = float(spoilage_rate_pct_per_day_30c)
    else:
        base_rate = profile.spoilage_rate_pct_per_day_30c if profile else a.default_spoilage_rate_pct_per_day_30c
    shelf_life = profile.shelf_life_days_ambient if profile else 7.0

    live_temp_used = False
    if ambient_temp_c is None:
        try:
            w = await fetch_weather(
                location=origin.name, latitude=origin.latitude, longitude=origin.longitude,
                forecast_days=1, client=client,
            )
            ambient_temp_c = w.data.current.temperature_c
            live_temp_used = True
        except Exception:
            ambient_temp_c = a.default_ambient_temp_c
            warnings.append(f"Could not read the current temperature; assumed {ambient_temp_c} °C.")

    # --- prices: stored history first, then the existing connector ---
    candidates: list[_Candidate] = []
    skipped: list[dict[str, str]] = []
    fallback_env = None
    if use_stored_prices:
        candidates = _stored_candidates(commodity, state, ms.stored_price_max_age_days, the_day)
    if not candidates:
        fallback_env = await fetch_mandi_prices(commodity, state=state, limit=max_markets, client=client)
        is_live = fallback_env.provenance.data_mode == "live_api"
        for r in fallback_env.data.records:
            candidates.append(
                _Candidate(
                    market=r.market, district=r.district, state=r.state,
                    modal_price=r.modal_price_inr_per_qtl, price_date=r.arrival_date,
                    price_source="live_agmarknet" if is_live else "reference_placeholder",
                    latitude=r.latitude, longitude=r.longitude,
                    location_source="coordinates from the price record" if r.latitude is not None else "",
                )
            )
        warnings.extend(fallback_env.warnings)
        limitations.extend(fallback_env.limitations)
        if not is_live:
            warnings.append(
                "Prices are placeholder reference values, not market prices: the ranking only illustrates the "
                "method. Sync AGMARKNET history or get live quotes before deciding."
            )

    # --- locate markets (AGMARKNET has no coordinates) ---
    located: list[_Candidate] = []
    for c in candidates:
        if c.latitude is None or c.longitude is None:
            hit = await locate_market(c.market, c.district, c.state, geocode_markets, client)
            if hit is None:
                skipped.append({"market": c.market, "district": c.district, "state": c.state, "reason": "could not locate the market"})
                continue
            c.latitude, c.longitude, c.location_source = hit
        located.append(c)
    if not located:
        raise ValueError(
            f"No market with a price and a known location was found for '{commodity}'"
            + (f" in {state}" if state else "")
            + ". Check the commodity name against the stored AGMARKNET names (price trends tool lists similar names)."
        )
    if len(located) > max_markets:
        # Keep the nearest ones by straight line; routing every market in a state is wasteful.
        located.sort(key=lambda c: haversine_km(origin.latitude, origin.longitude, c.latitude, c.longitude))
        for c in located[max_markets:]:
            skipped.append({"market": c.market, "district": c.district, "state": c.state, "reason": f"beyond the nearest {max_markets} markets"})
        located = located[:max_markets]

    legs = await route_one_to_many(
        (origin.latitude, origin.longitude),
        [(c.latitude, c.longitude) for c in located],  # type: ignore[misc]
        client=client,
        use_routing=use_routing,
    )

    # --- arithmetic: identical to intelligence/economics.py, with the assumptions made explicit ---
    effective_temp = a.cold_chain_temp_c if cold_chain else ambient_temp_c
    daily_pct = daily_spoilage_pct(base_rate, effective_temp, a)
    options: list[RoutedMarketOption] = []
    for c, leg in zip(located, legs, strict=True):
        road_km = leg.distance_km
        transit_hours = round((road_km / a.truck_speed_kmh) + a.loading_wait_hours, 1)
        total_days = days_since_harvest + (transit_hours / 24.0)
        spoilage_pct = min(a.spoilage_cap_pct, round(daily_pct * total_days, 2))
        sellable_qtl = round(quantity_qtl * (1.0 - spoilage_pct / 100.0), 2)
        gross_rev = round(sellable_qtl * c.modal_price, 0)
        per_qtl_transport = max(a.min_haulage_inr_per_qtl, (road_km / 100.0) * a.transport_rate_inr_per_qtl_per_100km)
        if cold_chain:
            per_qtl_transport *= a.cold_chain_transport_multiplier
        transport_cost = round(quantity_qtl * per_qtl_transport, 0)
        commission_and_handling = round(
            gross_rev * (a.mandi_commission_pct / 100.0) + quantity_qtl * a.handling_inr_per_qtl, 0
        )
        net_realization = round(gross_rev - transport_cost - commission_and_handling, 0)
        if spoilage_pct >= 18.0:
            note = f"High modelled spoilage ({spoilage_pct}%): needs pre-cooling / reefer, or sell closer."
        elif road_km <= 80.0:
            note = "Nearby market; little modelled transit loss."
        else:
            note = f"{road_km} km by road: check dispatch timing against the market's auction hours."
        options.append(
            RoutedMarketOption(
                market=c.market, district=c.district, state=c.state,
                modal_price_inr_per_qtl=c.modal_price,
                distance_km_road=road_km,
                estimated_transit_hours=transit_hours,
                spoilage_loss_pct=spoilage_pct,
                sellable_quantity_qtl=sellable_qtl,
                gross_revenue_inr=gross_rev,
                transport_cost_inr=transport_cost,
                mandi_commission_and_handling_inr=commission_and_handling,
                net_realization_inr=net_realization,
                net_inr_per_qtl=round(net_realization / quantity_qtl, 2),
                recommendation_note=note,
                distance_source=leg.source,
                car_duration_hours_osrm=leg.car_duration_hours,
                price_date=c.price_date,
                price_source=c.price_source,
                market_location_source=c.location_source,
            )
        )

    options.sort(key=lambda o: o.net_realization_inr, reverse=True)
    nearest = min(options, key=lambda o: o.distance_km_road)
    best = options[0]
    net_gain_vs_nearest = round(best.net_realization_inr - nearest.net_realization_inr, 0)

    remaining_life = shelf_life - days_since_harvest
    if base_rate >= 5.0 and (remaining_life <= 2.0 or ambient_temp_c >= 36.0):
        risk_level = "Critical"
    elif base_rate >= 5.0 and (remaining_life <= 4.0 or ambient_temp_c >= 31.0):
        risk_level = "High"
    elif base_rate >= 1.0:
        risk_level = "Moderate"
    else:
        risk_level = "Low"

    actions = [
        f"Highest modelled net: {best.market} ({best.state}), about ₹{int(best.net_realization_inr):,} "
        f"(₹{best.net_inr_per_qtl}/qtl after transport, commission, handling and {best.spoilage_loss_pct}% modelled loss), "
        f"price dated {best.price_date}."
    ]
    if best.market != nearest.market and net_gain_vs_nearest > 0:
        actions.append(
            f"That is ₹{int(net_gain_vs_nearest):,} more than the nearest market ({nearest.market}, "
            f"{nearest.distance_km_road} km) on {quantity_qtl} qtl, under these assumptions."
        )
    if risk_level in ("High", "Critical"):
        actions.append(
            f"Perishable at {ambient_temp_c}°C: harvest early in the day, keep the produce shaded, use ventilated crates, "
            "and move it in the cool hours."
        )
        actions.append(
            "For lots unlikely to survive the trip, look up pack houses and cold storages with the market directory search."
        )

    n_routed = sum(1 for o in options if o.distance_source != ESTIMATE_SOURCE)
    n_estimated = len(options) - n_routed
    price_counts: dict[str, int] = {}
    for o in options:
        price_counts[o.price_source] = price_counts.get(o.price_source, 0) + 1
    if n_estimated:
        warnings.append(
            f"{n_estimated} of {len(options)} distances are straight-line estimates (× {a.road_circuity_factor}), not routed."
        )
        limitations.append("Estimated distances can be far from the real road distance (rivers, ghats, bypasses).")
    if skipped:
        warnings.append(f"{len(skipped)} market(s) with a price were left out; see skipped_markets.")
    limitations.extend(
        [
            "Market positions are town or district centres from a gazetteer/geocoder, not the yard's gate.",
            f"Transit time = road km / {a.truck_speed_kmh} km/h + {a.loading_wait_hours} h; OSRM's car time is shown only for reference.",
            "Modal prices are the market's reported typical price for the date shown; a lot's price depends on grade and variety.",
            "Tolls, return-load availability, crate rental and payment delays are not included.",
        ]
    )
    stored_used = price_counts.get("stored_agmarknet", 0) > 0
    live_price = stored_used or price_counts.get("live_agmarknet", 0) > 0
    oldest_price = min(o.price_date for o in options)

    report = RoutedPostHarvestReport(
        origin=origin,
        commodity=profile.name if profile else commodity.strip(),
        quantity_qtl=quantity_qtl,
        ambient_temp_c=round(ambient_temp_c, 1),
        days_since_harvest=days_since_harvest,
        best_market=best.market,
        net_gain_vs_nearest_inr=net_gain_vs_nearest,
        spoilage_risk_level=risk_level,
        options=options,
        post_harvest_actions=actions,
        assumptions=a.model_dump(),
        skipped_markets=skipped,
        routing_summary={"routed": n_routed, "estimated": n_estimated},
        price_summary=price_counts,
    )
    urls = ["https://agmarknet.gov.in/"]
    if n_routed:
        urls.append(ms.osrm_base_url)
    if live_temp_used:
        urls.append("https://api.open-meteo.com/v1/forecast")
    return ToolEnvelope(
        tool=TOOL,
        status="ok" if (live_price and not n_estimated) else "partial",
        data=report,
        provenance=Provenance(
            source=(
                ("Stored AGMARKNET prices" if stored_used else fallback_env.provenance.source if fallback_env else "prices")
                + (" + OSRM road distances" if n_routed else " + straight-line distance estimates")
                + " + RICE transport / spoilage arithmetic"
            ),
            source_urls=urls,
            data_mode="hybrid",
            geographic_coverage=f"Origin {origin.name} -> {len(options)} markets",
            freshness=f"Prices dated {oldest_price} to {max(o.price_date for o in options)}",
            attribution=OSM_ATTRIBUTION if n_routed else "",
        ),
        confidence=Confidence(
            level="medium" if (live_price and not n_estimated) else "low",
            score=0.6 if (live_price and not n_estimated) else 0.35,
            rationale=(
                "Reported market prices and routed distances, combined with uncalibrated cost and spoilage assumptions."
                if (live_price and not n_estimated)
                else "Placeholder prices and/or estimated distances, combined with uncalibrated assumptions."
            ),
        ),
        limitations=limitations,
        warnings=warnings,
    )
