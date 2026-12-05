"""Who may do what over REST. See docs/SECURITY.md.

- Admin: `Authorization: Bearer <RICE_API_AUTH_TOKEN>`.
- Farm owner: `Authorization: Bearer <that farm's access token>` (returned once at creation).

Use these as FastAPI dependencies in routers. They are `async def` on purpose: FastAPI runs
plain `def` dependencies in a thread pool, and under load those threads fought the event loop
for the GIL and the store lock (throughput fell from 187 to 80 requests/second at 50 clients).
The work here is a sub-millisecond SQLite lookup.

    @router.get("/api/farms/{farm_id}/thing", dependencies=[Depends(require_farm_access)])
    @router.get("/api/admin/thing", dependencies=[Depends(require_admin)])
    @router.post("/api/shared/thing", dependencies=[Depends(require_any_farm_or_admin)])
"""

from __future__ import annotations

import hmac

from fastapi import HTTPException, Request

from agridatakit.config import get_settings
from agridatakit.storage import get_farm_store

_BEARER = {"WWW-Authenticate": "Bearer"}


def bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization") or ""
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


def is_admin(request: Request) -> bool:
    """True if an admin token is configured and the request carries it."""
    expected = get_settings().api_auth_token
    token = bearer_token(request)
    if not expected or not token:
        return False
    return hmac.compare_digest(token.encode(), expected.encode())


async def require_admin(request: Request) -> None:
    """Admin-only route. With no admin token configured the route is refused for everyone."""
    if not get_settings().api_auth_token:
        raise HTTPException(
            status_code=403,
            detail="This endpoint needs the admin token, and none is configured (set RICE_API_AUTH_TOKEN).",
        )
    if not is_admin(request):
        raise HTTPException(status_code=401, detail="Admin Bearer token required.", headers=_BEARER)


async def require_admin_if_configured(request: Request) -> None:
    """Open when no admin token is configured; admin-only once one is."""
    if get_settings().api_auth_token and not is_admin(request):
        raise HTTPException(status_code=401, detail="Admin Bearer token required.", headers=_BEARER)


def has_farm_access(farm_id: str, request: Request) -> bool:
    if is_admin(request):
        return True
    return get_farm_store().verify_access_token(farm_id, bearer_token(request))


async def require_farm_access(farm_id: str, request: Request) -> None:
    """Route under /api/farms/{farm_id}: needs that farm's token or the admin token.

    A wrong token and an unknown farm give the same 401, so farm IDs cannot be probed.
    """
    if not has_farm_access(farm_id, request):
        raise HTTPException(
            status_code=401,
            detail="This farm's access token (or the admin token) is required.",
            headers=_BEARER,
        )


async def require_any_farm_or_admin(request: Request) -> None:
    """Route with no farm ID in its path that only registered farmers may use (for example
    posting a shared load): needs the access token of any farm, or the admin token."""
    if is_admin(request):
        return
    if get_farm_store().farm_id_for_access_token(bearer_token(request)) is None:
        raise HTTPException(
            status_code=401,
            detail="A farm access token (or the admin token) is required.",
            headers=_BEARER,
        )
