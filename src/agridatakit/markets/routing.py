"""Road distance and driving time from an OSRM server, cached, with a flagged fallback.

Default server: the public OSRM demo (``https://router.project-osrm.org``), no key. Its usage
policy (https://github.com/Project-OSRM/osrm-backend/wiki/Api-usage-policy, which points to
https://routing.openstreetmap.de/about.html and the FOSSGIS terms, read 2026-12-05) asks for:
an identifying User-Agent, at most one request per second, no heavy or bulk use, no reliance on
availability, and OpenStreetMap attribution. This module therefore sends a configurable
User-Agent, spaces requests one second apart, asks for one-to-many tables in a single request,
and caches results for 30 days. For anything beyond a small pilot, run your own OSRM and set
``RICE_MARKETS_OSRM_BASE_URL``.

OSRM's duration is for a car. Truck hours in RICE are computed from the routed distance and an
assumed truck speed; the car duration is reported only for reference.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Literal

import httpx
from pydantic import BaseModel

from agridatakit.geo import estimate_road_distance_km, resolve_location
from agridatakit.markets.assumptions import resolve_assumptions
from agridatakit.markets.db import connect
from agridatakit.markets.settings import get_market_settings
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope

OSM_ATTRIBUTION = (
    "Routing data © OpenStreetMap contributors (ODbL), https://www.openstreetmap.org/copyright ; "
    "report map errors at https://www.openstreetmap.org/fixthemap"
)
ESTIMATE_SOURCE = "estimate_straight_line_x1.28"
MAX_DESTINATIONS_PER_REQUEST = 49
SNAP_WARNING_M = 2000.0

Coordinate = tuple[float, float]  # (latitude, longitude)

_next_request_at = 0.0


class RouteLeg(BaseModel):
    distance_km: float
    car_duration_hours: float | None = None
    source: Literal["osrm", "osrm_cached", "estimate_straight_line_x1.28"]
    fallback_reason: str | None = None
    snapped_far_from_road_m: float | None = None


def _cache_key(base_url: str, profile: str, origin: Coordinate, dest: Coordinate) -> str:
    return f"{base_url.rstrip('/')}|{profile}|{origin[0]:.4f},{origin[1]:.4f}|{dest[0]:.4f},{dest[1]:.4f}"


def _estimate(origin: Coordinate, dest: Coordinate, reason: str) -> RouteLeg:
    return RouteLeg(
        distance_km=estimate_road_distance_km(origin[0], origin[1], dest[0], dest[1]),
        source=ESTIMATE_SOURCE,
        fallback_reason=reason,
    )


async def _throttle(min_interval: float) -> None:
    """Space requests to the routing server at least ``min_interval`` seconds apart."""
    global _next_request_at
    now = time.monotonic()
    wait = max(0.0, _next_request_at - now)
    _next_request_at = max(now, _next_request_at) + min_interval
    if wait > 0:
        await asyncio.sleep(wait)


async def route_one_to_many(
    origin: Coordinate,
    destinations: list[Coordinate],
    client: httpx.AsyncClient | None = None,
    use_routing: bool = True,
) -> list[RouteLeg]:
    """Road distance from one origin to each destination. Never raises for a routing failure:
    a leg that cannot be routed comes back as the straight-line estimate with the reason."""
    for lat, lon in [origin, *destinations]:
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            raise ValueError(f"Invalid coordinates: latitude={lat}, longitude={lon}.")
    ms = get_market_settings()
    legs: list[RouteLeg | None] = [None] * len(destinations)
    if not (use_routing and ms.osrm_enabled):
        reason = "routing disabled" if not ms.osrm_enabled else "routing not requested"
        return [_estimate(origin, d, reason) for d in destinations]

    keys = [_cache_key(ms.osrm_base_url, ms.osrm_profile, origin, d) for d in destinations]
    oldest = time.time() - ms.route_cache_days * 86400.0
    with connect() as conn:
        for i, key in enumerate(keys):
            row = conn.execute(
                "SELECT distance_km, car_duration_hours FROM route_cache WHERE cache_key = ? AND fetched_at >= ?",
                (key, oldest),
            ).fetchone()
            if row is not None:
                legs[i] = RouteLeg(distance_km=row[0], car_duration_hours=row[1], source="osrm_cached")

    missing = [i for i, leg in enumerate(legs) if leg is None]
    if missing:
        owns = client is None
        http = client or httpx.AsyncClient(timeout=ms.osrm_timeout_seconds)
        try:
            for start in range(0, len(missing), MAX_DESTINATIONS_PER_REQUEST):
                chunk = missing[start : start + MAX_DESTINATIONS_PER_REQUEST]
                coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in [origin, *(destinations[i] for i in chunk)])
                url = f"{ms.osrm_base_url.rstrip('/')}/table/v1/{ms.osrm_profile}/{coords}"
                try:
                    await _throttle(ms.osrm_min_interval_seconds)
                    resp = await http.get(
                        url,
                        params={"sources": "0", "annotations": "distance,duration"},
                        headers={"User-Agent": ms.osrm_user_agent},
                    )
                    resp.raise_for_status()
                    payload = resp.json()
                    if payload.get("code") != "Ok":
                        raise ValueError(f"OSRM code {payload.get('code')}")
                    distances = payload["distances"][0]
                    durations = payload["durations"][0]
                    snaps = [w.get("distance") for w in payload.get("destinations", [])]
                    origin_snap = (payload.get("sources") or [{}])[0].get("distance") or 0.0
                except Exception as exc:  # network, HTTP status, bad JSON, unexpected shape
                    reason = f"routing server unavailable ({type(exc).__name__})"
                    for i in chunk:
                        legs[i] = _estimate(origin, destinations[i], reason)
                    continue
                with connect() as conn:
                    for pos, i in enumerate(chunk, start=1):
                        metres = distances[pos] if pos < len(distances) else None
                        seconds = durations[pos] if pos < len(durations) else None
                        if metres is None:
                            legs[i] = _estimate(origin, destinations[i], "no road route found by the routing server")
                            continue
                        snap = max(origin_snap, (snaps[pos] if pos < len(snaps) else None) or 0.0)
                        leg = RouteLeg(
                            distance_km=round(metres / 1000.0, 1),
                            car_duration_hours=round(seconds / 3600.0, 2) if seconds is not None else None,
                            source="osrm",
                            snapped_far_from_road_m=round(snap, 0) if snap > SNAP_WARNING_M else None,
                        )
                        legs[i] = leg
                        if leg.snapped_far_from_road_m is None:
                            conn.execute(
                                "INSERT OR REPLACE INTO route_cache (cache_key, distance_km, car_duration_hours,"
                                " source, base_url, fetched_at) VALUES (?,?,?,?,?,?)",
                                (keys[i], leg.distance_km, leg.car_duration_hours, "osrm", ms.osrm_base_url, time.time()),
                            )
        finally:
            if owns:
                await http.aclose()
    return [leg for leg in legs if leg is not None]


def truck_hours(distance_km: float, truck_speed_kmh: float) -> float:
    return distance_km / truck_speed_kmh


async def get_road_route(
    origin_location: str | None = None,
    destination_location: str | None = None,
    origin_latitude: float | None = None,
    origin_longitude: float | None = None,
    destination_latitude: float | None = None,
    destination_longitude: float | None = None,
    truck_speed_kmh: float | None = None,
    use_routing: bool = True,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[dict[str, Any]]:
    """Road distance between two places (names or coordinates) and an estimated truck time."""
    a = resolve_assumptions(truck_speed_kmh=truck_speed_kmh)
    origin = await resolve_location(origin_location, origin_latitude, origin_longitude, client=client)
    dest = await resolve_location(destination_location, destination_latitude, destination_longitude, client=client)
    leg = (
        await route_one_to_many(
            (origin.latitude, origin.longitude), [(dest.latitude, dest.longitude)], client=client, use_routing=use_routing
        )
    )[0]
    routed = leg.source != ESTIMATE_SOURCE
    ms = get_market_settings()
    limitations = [
        f"Truck time = road km / {a.truck_speed_kmh} km/h (an assumption); loading, waiting, tolls and night bans are not included.",
        "Place names resolve to a town-centre point, not the market yard or the farm gate, unless coordinates are given.",
    ]
    warnings = []
    if not routed:
        warnings.append(
            f"Road distance is an estimate (straight line × {a.road_circuity_factor}), not a routed distance: {leg.fallback_reason}."
        )
    else:
        limitations.append("OSRM's duration is for a car on OpenStreetMap speeds; it is shown for reference only.")
    if leg.snapped_far_from_road_m:
        warnings.append(
            f"A point is {leg.snapped_far_from_road_m:.0f} m from the nearest mapped road; check the coordinates."
        )
    return ToolEnvelope(
        tool="get_road_route",
        status="ok" if routed else "partial",
        data={
            "origin": origin.model_dump(),
            "destination": dest.model_dump(),
            "distance_km_road": leg.distance_km,
            "distance_source": leg.source,
            "fallback_reason": leg.fallback_reason,
            "car_duration_hours_osrm": leg.car_duration_hours,
            "truck_hours_estimated": round(truck_hours(leg.distance_km, a.truck_speed_kmh), 1),
            "truck_speed_kmh_assumed": a.truck_speed_kmh,
        },
        provenance=Provenance(
            source=f"OSRM ({ms.osrm_base_url})" if routed else "Straight-line estimate (routing unavailable)",
            source_urls=[ms.osrm_base_url] if routed else [],
            data_mode="live_api" if routed else "reference_fallback",
            geographic_coverage=f"{origin.name} -> {dest.name}",
            freshness="Cached route (up to 30 days old)" if leg.source == "osrm_cached" else "Computed now",
            attribution=OSM_ATTRIBUTION if routed else "",
        ),
        confidence=Confidence(
            level="medium" if routed else "low",
            score=0.75 if routed else 0.35,
            rationale=(
                "Routed on the OpenStreetMap road network; truck time rests on an assumed speed."
                if routed
                else "Straight-line distance times a fixed factor; real road distance can differ a lot."
            ),
        ),
        limitations=limitations,
        warnings=warnings,
    )
