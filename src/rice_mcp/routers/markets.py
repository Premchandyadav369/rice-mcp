"""Markets and post-harvest REST routes (`/api/markets/...`). See `docs/MARKETS.md`.

All routes are read-only and open except posting and cancelling a shared load, which need a farm
access token or the admin token (`docs/SECURITY.md`). There is no HTTP route that writes prices or directory entries: those are filled by `scripts/sync_mandi_prices.py`.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from agridatakit.geo import resolve_location
from agridatakit.markets import (
    cancel_load,
    compare_markets_net_profit_routed,
    describe_assumptions,
    find_compatible_loads,
    get_price_trends,
    get_road_route,
    post_load,
    search_directory,
    sell_now_or_hold,
    split_truck_cost,
    store_status,
)
from rice_mcp.security import require_any_farm_or_admin

router = APIRouter(tags=["markets"])


def _bad_request(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/api/markets/assumptions")
async def api_market_assumptions() -> dict[str, Any]:
    """Every cost and spoilage assumption, its default and how to override it."""
    return describe_assumptions()


@router.get("/api/markets/prices/status")
async def api_price_store_status() -> dict[str, Any]:
    """How much price history is stored and when it was last synced."""
    return store_status()


@router.get("/api/markets/prices/trends")
async def api_price_trends(
    commodity: str,
    market: str | None = None,
    state: str | None = None,
    district: str | None = None,
    variety: str | None = None,
    horizon_days: int = Query(default=7, ge=1, le=90),
    max_markets: int = Query(default=25, ge=1, le=200),
) -> dict[str, Any]:
    try:
        return get_price_trends(
            commodity, market=market, state=state, district=district, variety=variety,
            horizon_days=horizon_days, max_markets=max_markets,
        ).model_dump(mode="json")
    except ValueError as exc:
        raise _bad_request(exc) from exc


class SellOrHoldRequest(BaseModel):
    commodity: str
    quantity_qtl: float = Field(..., gt=0)
    hold_days: float = Field(..., gt=0)
    days_since_harvest: float = Field(default=0.0, ge=0)
    storage: Literal["ambient", "cold"] = "ambient"
    storage_cost_inr_per_qtl_per_day: float | None = Field(default=None, ge=0)
    price_today_inr_per_qtl: float | None = Field(default=None, gt=0)
    price_scenarios_inr_per_qtl: dict[str, float] | None = None
    market: str | None = None
    state: str | None = None
    ambient_temp_c: float | None = None
    storage_temp_c: float | None = None
    spoilage_rate_pct_per_day_30c: float | None = Field(default=None, ge=0)
    transport_inr_per_qtl: float = Field(default=0.0, ge=0)
    mandi_commission_pct: float | None = None
    handling_inr_per_qtl: float | None = None
    spoilage_q10: float | None = None
    spoilage_cap_pct: float | None = None


@router.post("/api/markets/sell-or-hold")
async def api_sell_or_hold(req: SellOrHoldRequest) -> dict[str, Any]:
    try:
        return sell_now_or_hold(**req.model_dump()).model_dump(mode="json")
    except ValueError as exc:
        raise _bad_request(exc) from exc


@router.get("/api/markets/route")
async def api_road_route(
    origin: str | None = None,
    destination: str | None = None,
    origin_latitude: float | None = None,
    origin_longitude: float | None = None,
    destination_latitude: float | None = None,
    destination_longitude: float | None = None,
    truck_speed_kmh: float | None = Query(default=None, gt=0),
) -> dict[str, Any]:
    try:
        return (
            await get_road_route(
                origin_location=origin, destination_location=destination,
                origin_latitude=origin_latitude, origin_longitude=origin_longitude,
                destination_latitude=destination_latitude, destination_longitude=destination_longitude,
                truck_speed_kmh=truck_speed_kmh,
            )
        ).model_dump(mode="json")
    except ValueError as exc:
        raise _bad_request(exc) from exc


class RoutedCompareRequest(BaseModel):
    commodity: str
    origin_location: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    quantity_qtl: float = Field(default=20.0, gt=0)
    days_since_harvest: float = Field(default=0.5, ge=0)
    ambient_temp_c: float | None = None
    cold_chain: bool = False
    state: str | None = None
    use_stored_prices: bool = True
    use_routing: bool = True
    max_markets: int = Field(default=30, ge=1, le=100)
    transport_rate_inr_per_qtl_per_100km: float | None = None
    mandi_commission_pct: float | None = None
    handling_inr_per_qtl: float | None = None
    spoilage_rate_pct_per_day_30c: float | None = None
    min_haulage_inr_per_qtl: float | None = None
    truck_speed_kmh: float | None = None
    loading_wait_hours: float | None = None
    cold_chain_transport_multiplier: float | None = None
    cold_chain_temp_c: float | None = None
    spoilage_q10: float | None = None
    spoilage_cap_pct: float | None = None


@router.post("/api/markets/compare-routed")
async def api_compare_routed(req: RoutedCompareRequest) -> dict[str, Any]:
    """`/api/postharvest/compare` with routed road distances, stored prices and explicit assumptions."""
    try:
        return (await compare_markets_net_profit_routed(**req.model_dump())).model_dump(mode="json")
    except ValueError as exc:
        raise _bad_request(exc) from exc


class LoadRequest(BaseModel):
    origin: str | None = Field(default=None, description="Village or town name; or give coordinates.")
    origin_latitude: float | None = None
    origin_longitude: float | None = None
    destination_market: str
    ship_date: str = Field(..., description="YYYY-MM-DD")
    quantity_qtl: float = Field(..., gt=0)
    commodity: str
    contact: str | None = Field(default=None, max_length=80)
    share_contact: bool = False


@router.post("/api/markets/loads", dependencies=[Depends(require_any_farm_or_admin)])
async def api_post_load(req: LoadRequest) -> dict[str, Any]:
    """Post a load to share a truck (farm or admin token). `owner_token` is shown once; keep it to cancel."""
    try:
        origin = await resolve_location(req.origin, req.origin_latitude, req.origin_longitude)
        return post_load(
            origin_name=req.origin or origin.name,
            origin_lat=origin.latitude,
            origin_lon=origin.longitude,
            destination_market=req.destination_market,
            ship_date=req.ship_date,
            quantity_qtl=req.quantity_qtl,
            commodity=req.commodity,
            contact=req.contact,
            share_contact=req.share_contact,
        )
    except ValueError as exc:
        raise _bad_request(exc) from exc


@router.get("/api/markets/loads/{load_id}/matches")
async def api_load_matches(
    load_id: str,
    radius_km: float | None = Query(default=None, gt=0, le=500),
    date_window_days: int | None = Query(default=None, ge=0, le=30),
    same_commodity_only: bool = False,
    truck_cost_inr: float | None = Query(default=None, ge=0, description="Transporter's quote for the trip."),
    truck_capacity_qtl: float | None = Query(default=None, gt=0),
) -> dict[str, Any]:
    """Compatible loads; with `truck_cost_inr`, also the split by weight if all of them share one truck."""
    try:
        result = find_compatible_loads(load_id, radius_km, date_window_days, same_commodity_only)
    except ValueError as exc:
        status = 404 if "not found" in str(exc) else 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    if result["matches"]:
        quantities = {result["load"]["load_id"]: result["load"]["quantity_qtl"]}
        quantities.update({m["load_id"]: m["quantity_qtl"] for m in result["matches"]})
        result["cost_split_if_all_share"] = split_truck_cost(quantities, truck_cost_inr, truck_capacity_qtl)
    return result


class CancelLoadRequest(BaseModel):
    owner_token: str


@router.post("/api/markets/loads/{load_id}/cancel", dependencies=[Depends(require_any_farm_or_admin)])
async def api_cancel_load(load_id: str, req: CancelLoadRequest) -> dict[str, Any]:
    if not cancel_load(load_id, req.owner_token):
        raise HTTPException(status_code=403, detail="Unknown load or wrong owner_token.")
    return {"cancelled": True, "load_id": load_id}


class SplitCostRequest(BaseModel):
    quantities_qtl: dict[str, float]
    truck_cost_inr: float | None = Field(default=None, ge=0)
    truck_capacity_qtl: float | None = Field(default=None, gt=0)


@router.post("/api/markets/loads/split-cost")
async def api_split_cost(req: SplitCostRequest) -> dict[str, Any]:
    try:
        return split_truck_cost(req.quantities_qtl, req.truck_cost_inr, req.truck_capacity_qtl)
    except ValueError as exc:
        raise _bad_request(exc) from exc


@router.get("/api/markets/directory")
async def api_directory(
    kind: Literal["pack_house", "cold_storage", "processor", "buyer"] | None = None,
    state: str | None = None,
    district: str | None = None,
    product: str | None = None,
    q: str | None = None,
    pincode: str | None = None,
    near_latitude: float | None = None,
    near_longitude: float | None = None,
    radius_km: float = Query(default=100.0, gt=0, le=2000),
    limit: int = Query(default=50, ge=1, le=500),
) -> dict[str, Any]:
    try:
        return search_directory(
            kind=kind, state=state, district=district, product=product, q=q, pincode=pincode,
            near_latitude=near_latitude, near_longitude=near_longitude, radius_km=radius_km, limit=limit,
        ).model_dump(mode="json")
    except ValueError as exc:
        raise _bad_request(exc) from exc
