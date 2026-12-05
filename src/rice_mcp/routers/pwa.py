"""Farmer page assets: /farmer, /manifest.json, /sw.js and /icons/<name>."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import HTMLResponse, JSONResponse

from rice_mcp.farmer_pwa import (
    FARMER_PWA_HTML,
    PWA_ICON_FILES,
    PWA_MANIFEST,
    SERVICE_WORKER_JS,
    read_pwa_icon,
)

router = APIRouter(include_in_schema=False)


@router.get("/farmer", response_class=HTMLResponse)
async def farmer_pwa() -> HTMLResponse:
    return HTMLResponse(FARMER_PWA_HTML, headers={"Cache-Control": "no-cache"})


@router.get("/manifest.json")
async def pwa_manifest() -> JSONResponse:
    return JSONResponse(PWA_MANIFEST, media_type="application/manifest+json")


@router.get("/sw.js")
async def pwa_service_worker() -> Response:
    return Response(
        content=SERVICE_WORKER_JS,
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/icons/{name}")
async def pwa_icon(name: str) -> Response:
    if name not in PWA_ICON_FILES:
        raise HTTPException(status_code=404, detail="No such icon.")
    return Response(
        content=read_pwa_icon(name),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )
