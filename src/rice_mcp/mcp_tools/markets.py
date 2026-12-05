"""Markets and post-harvest MCP tools. See docs/MARKETS.md.

Load-sharing tools store what farmers post (place, date, optional contact), so they are registered
only when the server context allows farmer-data tools, like the farm twin tools.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from agridatakit.geo import resolve_location
from agridatakit.markets import (
    compare_markets_net_profit_routed,
    describe_assumptions,
    find_compatible_loads,
    get_price_trends,
    get_road_route,
    post_load,
    search_directory,
    sell_now_or_hold,
    split_truck_cost,
)
from rice_mcp.envelopes import error_envelope
from rice_mcp.plugins import get_mcp_context


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="get_mandi_price_trends")
    def get_mandi_price_trends_tool(
        commodity: str,
        market: str | None = None,
        state: str | None = None,
        district: str | None = None,
        variety: str | None = None,
        horizon_days: int = 7,
    ) -> dict[str, Any]:
        """Price trend per market from the locally stored AGMARKNET history: latest price and its
        date, 7- and 30-day change, 30-day volatility, monthly pattern (only with a year of data).
        Use the exact AGMARKNET commodity name. If nothing is stored, the result says so
        (has_history=false) and no trend is given. `naive_baseline` is a yardstick with its
        measured past error, NOT a forecast: never present it as a predicted price."""
        try:
            return get_price_trends(
                commodity, market=market, state=state, district=district, variety=variety, horizon_days=horizon_days
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("get_mandi_price_trends", exc)

    @mcp.tool(name="sell_now_or_hold")
    def sell_now_or_hold_tool(
        commodity: str,
        quantity_qtl: float,
        hold_days: float,
        days_since_harvest: float = 0.0,
        storage: str = "ambient",
        storage_cost_inr_per_qtl_per_day: float | None = None,
        price_today_inr_per_qtl: float | None = None,
        price_scenarios_inr_per_qtl: dict[str, float] | None = None,
        market: str | None = None,
        state: str | None = None,
        ambient_temp_c: float | None = None,
        storage_temp_c: float | None = None,
        spoilage_rate_pct_per_day_30c: float | None = None,
        transport_inr_per_qtl: float = 0.0,
        mandi_commission_pct: float | None = None,
        handling_inr_per_qtl: float | None = None,
    ) -> dict[str, Any]:
        """Compare the net value of selling now with selling after `hold_days` in storage
        ('ambient' or 'cold'; cold needs the cold store's rate in storage_cost_inr_per_qtl_per_day).
        Returns the break-even price rise needed to justify waiting, and the outcome under each
        price scenario (supplied by the caller, or the low/median/high of the last 30 stored days
        at `market`). This is arithmetic on stated, uncalibrated assumptions; it does not predict
        prices. Tell the farmer which prices and loss rate were assumed."""
        try:
            return sell_now_or_hold(
                commodity=commodity, quantity_qtl=quantity_qtl, hold_days=hold_days,
                days_since_harvest=days_since_harvest, storage=storage,  # type: ignore[arg-type]
                storage_cost_inr_per_qtl_per_day=storage_cost_inr_per_qtl_per_day,
                price_today_inr_per_qtl=price_today_inr_per_qtl,
                price_scenarios_inr_per_qtl=price_scenarios_inr_per_qtl,
                market=market, state=state, ambient_temp_c=ambient_temp_c, storage_temp_c=storage_temp_c,
                spoilage_rate_pct_per_day_30c=spoilage_rate_pct_per_day_30c,
                transport_inr_per_qtl=transport_inr_per_qtl,
                mandi_commission_pct=mandi_commission_pct, handling_inr_per_qtl=handling_inr_per_qtl,
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("sell_now_or_hold", exc)

    @mcp.tool(name="get_road_route")
    async def get_road_route_tool(
        origin: str | None = None,
        destination: str | None = None,
        origin_latitude: float | None = None,
        origin_longitude: float | None = None,
        destination_latitude: float | None = None,
        destination_longitude: float | None = None,
        truck_speed_kmh: float | None = None,
    ) -> dict[str, Any]:
        """Road distance between two places (names or coordinates) from an OSRM routing server,
        with an estimated truck time at an assumed speed. If routing is unavailable the distance
        is a straight-line estimate and the result says so (distance_source, status=partial)."""
        try:
            return (
                await get_road_route(
                    origin_location=origin, destination_location=destination,
                    origin_latitude=origin_latitude, origin_longitude=origin_longitude,
                    destination_latitude=destination_latitude, destination_longitude=destination_longitude,
                    truck_speed_kmh=truck_speed_kmh,
                )
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("get_road_route", exc)

    @mcp.tool(name="compare_markets_net_profit_routed")
    async def compare_markets_net_profit_routed_tool(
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
        state: str | None = None,
        truck_speed_kmh: float | None = None,
        spoilage_rate_pct_per_day_30c: float | None = None,
    ) -> dict[str, Any]:
        """Rank markets by net realization (price minus transport, commission, handling and
        modelled spoilage) using routed road distances and, when available, stored AGMARKNET
        prices. Each option says where its distance and price came from (distance_source,
        price_source, price_date). If price_source is 'reference_placeholder' the prices are NOT
        market prices and the ranking only illustrates the method. Cost and spoilage numbers are
        uncalibrated assumptions echoed in `assumptions`."""
        try:
            return (
                await compare_markets_net_profit_routed(
                    commodity=commodity, origin_location=origin_location, latitude=latitude, longitude=longitude,
                    quantity_qtl=quantity_qtl, days_since_harvest=days_since_harvest, ambient_temp_c=ambient_temp_c,
                    transport_rate_inr_per_qtl_per_100km=transport_rate_inr_per_qtl_per_100km,
                    mandi_commission_pct=mandi_commission_pct, handling_inr_per_qtl=handling_inr_per_qtl,
                    cold_chain=cold_chain, state=state, truck_speed_kmh=truck_speed_kmh,
                    spoilage_rate_pct_per_day_30c=spoilage_rate_pct_per_day_30c,
                )
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("compare_markets_net_profit_routed", exc)

    @mcp.tool(name="search_market_directory")
    def search_market_directory_tool(
        kind: str | None = None,
        state: str | None = None,
        district: str | None = None,
        product: str | None = None,
        q: str | None = None,
        pincode: str | None = None,
        limit: int = 25,
    ) -> dict[str, Any]:
        """Search official lists of pack houses (APEDA-recognised, export) and cold storages
        (NHB list for Andhra Pradesh, old). kind: pack_house | cold_storage | processor | buyer.
        Entries are copied from the cited source; RICE has not checked any business, the lists
        have no phone numbers or coordinates, and there are no processors or buyers listed.
        Never add a business that is not in the result."""
        try:
            return search_directory(
                kind=kind, state=state, district=district, product=product, q=q, pincode=pincode, limit=limit
            ).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("search_market_directory", exc)

    @mcp.tool(name="get_market_assumptions")
    def get_market_assumptions_tool() -> dict[str, Any]:
        """The cost and spoilage assumptions behind the market tools (transport rate, commission,
        handling, truck speed, Q10 loss model), their defaults and how to override them. None is
        calibrated against real consignments."""
        return describe_assumptions()

    if not get_mcp_context(mcp).farmer_data_tools_enabled:
        return

    @mcp.tool(name="post_shared_load")
    async def post_shared_load_tool(
        destination_market: str,
        ship_date: str,
        quantity_qtl: float,
        commodity: str,
        origin: str | None = None,
        origin_latitude: float | None = None,
        origin_longitude: float | None = None,
        contact: str | None = None,
        share_contact: bool = False,
    ) -> dict[str, Any]:
        """Post a farmer's load (origin, destination market, date YYYY-MM-DD, quintals, commodity)
        so others going to the same market can share a truck. Returns load_id and an owner_token
        (needed to cancel). Pass `contact` and share_contact=true only if the farmer agrees to
        show it to other farmers. No booking or payment happens here."""
        try:
            place = await resolve_location(origin, origin_latitude, origin_longitude)
            return post_load(
                origin_name=origin or place.name, origin_lat=place.latitude, origin_lon=place.longitude,
                destination_market=destination_market, ship_date=ship_date, quantity_qtl=quantity_qtl,
                commodity=commodity, contact=contact, share_contact=share_contact,
            )
        except Exception as exc:
            return error_envelope("post_shared_load", exc)

    @mcp.tool(name="find_shared_loads")
    def find_shared_loads_tool(
        load_id: str,
        radius_km: float | None = None,
        date_window_days: int | None = None,
        same_commodity_only: bool = False,
        truck_cost_inr: float | None = None,
    ) -> dict[str, Any]:
        """Loads compatible with `load_id`: same destination market, origin within radius_km
        (straight line), date within date_window_days. With `truck_cost_inr` (the transporter's
        quote) it also splits the cost by weight. RICE does not know truck prices or capacity."""
        try:
            result = find_compatible_loads(load_id, radius_km, date_window_days, same_commodity_only)
            if result["matches"]:
                quantities = {result["load"]["load_id"]: result["load"]["quantity_qtl"]}
                quantities.update({m["load_id"]: m["quantity_qtl"] for m in result["matches"]})
                result["cost_split_if_all_share"] = split_truck_cost(quantities, truck_cost_inr)
            return result
        except Exception as exc:
            return error_envelope("find_shared_loads", exc)
