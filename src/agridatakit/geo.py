"""Geocoding, coordinate validation, and geospatial distance utilities."""

from __future__ import annotations

import math

import httpx

from agridatakit.cache import get_cache
from agridatakit.config import get_settings
from agridatakit.datasets.ap_locations import LOCATION_ALIASES, LOCATION_BY_KEY
from agridatakit.schemas import GeoPoint

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
ROAD_CIRCUITY_FACTOR = 1.28  # Typical rural/highway India road-to-straight-line ratio


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in km between two WGS84 points."""
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def estimate_road_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Estimate road distance in km using Haversine * Indian road circuity factor."""
    return round(haversine_km(lat1, lon1, lat2, lon2) * ROAD_CIRCUITY_FACTOR, 1)


def lookup_gazetteer(name: str) -> GeoPoint | None:
    """Look up a location in the offline India/AP agricultural gazetteer."""
    cleaned = name.strip().lower()
    if "," in cleaned:
        cleaned = cleaned.split(",", 1)[0].strip()
    cleaned = LOCATION_ALIASES.get(cleaned, cleaned)
    if cleaned in LOCATION_BY_KEY:
        return LOCATION_BY_KEY[cleaned].model_copy()
    for key, loc in LOCATION_BY_KEY.items():
        if key in cleaned or cleaned in key:
            return loc.model_copy()
    return None


async def resolve_location(
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    client: httpx.AsyncClient | None = None,
) -> GeoPoint:
    """Resolve either (latitude, longitude) or a place name to a GeoPoint.

    Uses the fast offline India/AP gazetteer first, then live Open-Meteo Geocoding
    for any village, town, or international coordinate.
    """
    if latitude is not None and longitude is not None:
        if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
            raise ValueError(
                f"Invalid coordinates: latitude={latitude}, longitude={longitude}."
            )
        label = location.strip() if location else f"{latitude:.4f}, {longitude:.4f}"
        # Enrich state/district if near a known hub within 25 km
        nearest_loc: GeoPoint | None = None
        nearest_dist = 999999.0
        for loc in LOCATION_BY_KEY.values():
            d = haversine_km(latitude, longitude, loc.latitude, loc.longitude)
            if d < nearest_dist:
                nearest_dist = d
                nearest_loc = loc
        if nearest_loc and nearest_dist <= 35.0:
            return GeoPoint(
                name=location.strip() if location else f"Near {nearest_loc.name}",
                latitude=latitude,
                longitude=longitude,
                district=nearest_loc.district,
                state=nearest_loc.state,
                country=nearest_loc.country,
                agro_climatic_zone=nearest_loc.agro_climatic_zone,
                resolution_source="coordinates_with_gazetteer_enrichment",
            )
        return GeoPoint(
            name=label,
            latitude=latitude,
            longitude=longitude,
            country="Global",
            resolution_source="direct_coordinates",
        )

    if not location or not location.strip():
        raise ValueError("Provide either 'location' (place name) or both 'latitude' and 'longitude'.")

    # 1. Offline fast match for known AP/India agri hubs
    exact = lookup_gazetteer(location)
    if exact is not None:
        return exact

    # 2. Live Open-Meteo Geocoding API (works worldwide including small villages)
    settings = get_settings()
    cache = get_cache(ttl=86400, db_path=settings.resolved_cache_path)
    query_name = location.split(",", 1)[0].strip()
    cache_key = f"geocode:{query_name.lower()}"
    cached = cache.get(cache_key)
    if cached is not None:
        return GeoPoint.model_validate(cached)

    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    try:
        resp = await http.get(
            GEOCODING_URL,
            params={"name": query_name, "count": 5, "language": "en", "format": "json"},
        )
        resp.raise_for_status()
        payload = resp.json()
    finally:
        if owns_client:
            await http.aclose()

    results = payload.get("results") or []
    if not results:
        raise ValueError(
            f"Could not geocode location '{location}'. Try providing latitude and longitude."
        )

    # Prefer India matches when user didn't specify another country
    lower_loc = location.lower()
    chosen = results[0]
    for r in results:
        country = (r.get("country") or "").lower()
        admin1 = (r.get("admin1") or "").lower()
        if admin1 and admin1 in lower_loc:
            chosen = r
            break
        if country == "india" and ("india" in lower_loc or "," not in lower_loc):
            chosen = r
            break

    geo = GeoPoint(
        name=chosen.get("name", query_name),
        latitude=float(chosen["latitude"]),
        longitude=float(chosen["longitude"]),
        district=chosen.get("admin2"),
        state=chosen.get("admin1"),
        country=chosen.get("country", "Unknown"),
        elevation_m=chosen.get("elevation"),
        timezone=chosen.get("timezone", "Asia/Kolkata"),
        resolution_source="open_meteo_geocoding",
    )
    cache.set(cache_key, geo.model_dump())
    return geo
