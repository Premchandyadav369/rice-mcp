"""Optional IMD (India Meteorological Department) connector.

Note: Many IMD API endpoints require IP whitelisting / registration and carry
non-commercial usage terms. This connector fails gracefully and documents status.
"""

from __future__ import annotations

from typing import Any

import httpx

from agridatakit.config import get_settings


async def fetch_imd_city_weather(
    station_id: str,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Attempt to query IMD city weather endpoint if authorized."""
    settings = get_settings()
    url = f"{settings.imd_api_base_url.rstrip('/')}/cityweather.php"
    headers = {"User-Agent": "rice-mcp/0.1"}
    if settings.imd_api_key:
        headers["Authorization"] = f"Bearer {settings.imd_api_key}"

    owns = client is None
    http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    try:
        resp = await http.get(url, params={"id": station_id}, headers=headers)
        if resp.status_code in (401, 403):
            return {
                "available": False,
                "status_code": resp.status_code,
                "message": (
                    "IMD API returned Unauthorized/Forbidden. IMD public APIs require IP whitelisting "
                    "or registration and are restricted for commercial use. Using Open-Meteo + NASA POWER."
                ),
            }
        resp.raise_for_status()
        return {
            "available": True,
            "status_code": resp.status_code,
            "data": resp.json(),
            "attribution": "India Meteorological Department (IMD) — check non-commercial terms.",
        }
    except Exception as exc:
        return {
            "available": False,
            "error": f"{type(exc).__name__}: {exc}",
        }
    finally:
        if owns:
            await http.aclose()
