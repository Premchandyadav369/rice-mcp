"""AGMARKNET / data.gov.in mandi price connector. Without live data it falls back to ILLUSTRATIVE PLACEHOLDER prices (invented, not real)."""

from __future__ import annotations

import time

import httpx

from agridatakit.cache import get_cache
from agridatakit.config import get_settings, redact_secrets
from agridatakit.datasets.crops import find_crop
from agridatakit.datasets.mandis import (
    ILLUSTRATIVE_PLACEHOLDER_MANDI_RECORDS,
    PLACEHOLDER_PRICE_WARNING,
)
from agridatakit.geo import lookup_gazetteer
from agridatakit.schemas import (
    Confidence,
    MandiPriceRecord,
    MandiPriceReport,
    Provenance,
    ToolEnvelope,
)

# Official data.gov.in Open Government Data resource ID for Daily AGMARKNET Mandi Prices
DATA_GOV_AGMARKNET_URL = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"

# data.gov.in refuses or drops connections from outside India. Without these two limits every call
# (and so every farm status) waited the full HTTP timeout (15 s) before falling back.
CONNECT_TIMEOUT_SECONDS = 3.0
NEGATIVE_CACHE_SECONDS = 600.0  # after a network failure, do not try again for 10 minutes

_live_failed_until: float = 0.0  # time.monotonic() until which the live API is skipped
_live_failure_reason: str = ""


def reset_live_failure() -> None:
    """Forget a remembered network failure (tests; or after fixing connectivity)."""
    global _live_failed_until, _live_failure_reason
    _live_failed_until = 0.0
    _live_failure_reason = ""


def _remember_live_failure(reason: str) -> None:
    global _live_failed_until, _live_failure_reason
    _live_failed_until = time.monotonic() + NEGATIVE_CACHE_SECONDS
    _live_failure_reason = reason


def _normalize_commodity_name(commodity: str) -> str:
    c = find_crop(commodity)
    if c is not None:
        # Map internal crop_id to AGMARKNET commodity label
        mapping = {
            "paddy": "Paddy",
            "mango": "Mango",
            "groundnut": "Groundnut",
            "chilli": "Chilli",
            "cotton": "Cotton",
            "tomato": "Tomato",
            "maize": "Maize",
            "banana": "Banana",
            "red_gram": "Red Gram",
            "black_gram": "Black Gram",
            "green_gram": "Green Gram",
            "turmeric": "Turmeric",
            "onion": "Onion",
            "sugarcane": "Sugarcane",
            "coconut": "Coconut",
            "chickpea": "Bengal Gram",
            "wheat": "Wheat",
            "soybean": "Soybean",
            "potato": "Potato",
            "mustard": "Mustard",
        }
        return mapping.get(c.crop_id, commodity.strip().title())
    return commodity.strip().title()


async def fetch_mandi_prices(
    commodity: str,
    state: str | None = None,
    district: str | None = None,
    limit: int = 20,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[MandiPriceReport]:
    """Fetch mandi prices from the live data.gov.in AGMARKNET API; if unavailable, return clearly labelled illustrative placeholder prices."""
    norm_comm = _normalize_commodity_name(commodity)
    settings = get_settings()
    live_records: list[MandiPriceRecord] = []
    live_error: str | None = None

    if settings.data_gov_in_api_key:
        cache = get_cache(ttl=settings.cache_ttl_seconds, db_path=settings.resolved_cache_path)
        ck = f"agmarknet:{norm_comm.lower()}:{(state or '').lower()}:{(district or '').lower()}"
        cached = cache.get(ck)
        if cached is not None:
            live_records = [MandiPriceRecord.model_validate(r) for r in cached]
        elif time.monotonic() < _live_failed_until:
            live_error = (
                f"{_live_failure_reason}; not retried for {int(NEGATIVE_CACHE_SECONDS // 60)} minutes after a network failure"
            )
        else:
            params: dict[str, str | int] = {
                "api-key": settings.data_gov_in_api_key,
                "format": "json",
                "limit": max(1, min(100, limit)),
                "filters[commodity]": norm_comm,
            }
            if state:
                params["filters[state]"] = state
            if district:
                params["filters[district]"] = district
            owns = client is None
            timeout = httpx.Timeout(
                settings.http_timeout_seconds,
                connect=min(CONNECT_TIMEOUT_SECONDS, settings.http_timeout_seconds),
            )
            http = client or httpx.AsyncClient(timeout=timeout)
            try:
                resp = await http.get(DATA_GOV_AGMARKNET_URL, params=params, timeout=timeout)
                resp.raise_for_status()
                rows = resp.json().get("records") or []
                for row in rows:
                    try:
                        geo = lookup_gazetteer(row.get("district") or row.get("market") or "")
                        live_records.append(
                            MandiPriceRecord(
                                commodity=row.get("commodity", norm_comm),
                                variety=row.get("variety", "Other"),
                                market=row.get("market", "Unknown"),
                                district=row.get("district", "Unknown"),
                                state=row.get("state", state or "India"),
                                arrival_date=row.get("arrival_date", ""),
                                min_price_inr_per_qtl=float(row.get("min_price") or 0.0),
                                modal_price_inr_per_qtl=float(row.get("modal_price") or 0.0),
                                max_price_inr_per_qtl=float(row.get("max_price") or 0.0),
                                latitude=geo.latitude if geo else None,
                                longitude=geo.longitude if geo else None,
                                source_type="live_agmarknet",
                            )
                        )
                    except (TypeError, ValueError):
                        continue
                if live_records:
                    cache.set(ck, [r.model_dump() for r in live_records])
            except httpx.TransportError as exc:  # connect refused/timed out, DNS, read timeout
                live_error = redact_secrets(f"{type(exc).__name__}: {exc}")
                _remember_live_failure(live_error)
            except Exception as exc:
                live_error = redact_secrets(f"{type(exc).__name__}: {exc}")
            finally:
                if owns:
                    await http.aclose()

    if live_records:
        modals = [r.modal_price_inr_per_qtl for r in live_records if r.modal_price_inr_per_qtl > 0]
        report = MandiPriceReport(
            commodity=norm_comm,
            state_filter=state,
            records=live_records[:limit],
            summary_min_inr_per_qtl=round(min(r.min_price_inr_per_qtl for r in live_records), 2),
            summary_avg_modal_inr_per_qtl=round(sum(modals) / len(modals), 2) if modals else None,
            summary_max_inr_per_qtl=round(max(r.max_price_inr_per_qtl for r in live_records), 2),
        )
        return ToolEnvelope(
            tool="get_mandi_prices",
            status="ok",
            data=report,
            provenance=Provenance(
                source="AGMARKNET via data.gov.in Open Government Data Platform",
                source_urls=[DATA_GOV_AGMARKNET_URL, "https://agmarknet.gov.in/"],
                data_mode="live_api",
                geographic_coverage=state or "All India",
                freshness=f"Latest AGMARKNET arrivals (up to {live_records[0].arrival_date})",
                attribution="Government Open Data License — India (data.gov.in / AGMARKNET).",
            ),
            confidence=Confidence(
                level="high",
                score=0.90,
                rationale="Live daily mandi auction prices retrieved directly from data.gov.in AGMARKNET.",
            ),
            limitations=[
                "Actual lot realizations depend on moisture, grade, variety, and intraday auction timing."
            ],
        )

    # Fallback: illustrative placeholder prices (invented; see agridatakit.datasets.mandis)
    matches = [
        r
        for r in ILLUSTRATIVE_PLACEHOLDER_MANDI_RECORDS
        if norm_comm.lower() in r.commodity.lower() or r.commodity.lower() in norm_comm.lower()
    ]
    if state:
        state_matches = [r for r in matches if state.lower() in r.state.lower()]
        if state_matches:
            matches = state_matches
    if district:
        dist_matches = [r for r in matches if district.lower() in r.district.lower()]
        if dist_matches:
            matches = dist_matches

    modals = [r.modal_price_inr_per_qtl for r in matches]
    report = MandiPriceReport(
        commodity=norm_comm,
        state_filter=state,
        records=matches[:limit],
        summary_min_inr_per_qtl=round(min(r.min_price_inr_per_qtl for r in matches), 2) if matches else None,
        summary_avg_modal_inr_per_qtl=round(sum(modals) / len(modals), 2) if modals else None,
        summary_max_inr_per_qtl=round(max(r.max_price_inr_per_qtl for r in matches), 2) if matches else None,
    )

    reason_warning = (
        f"Live data.gov.in request failed ({live_error}); the prices shown are illustrative placeholders, not real market prices."
        if live_error
        else "DATA_GOV_IN_API_KEY is not configured; the prices shown are illustrative placeholders, not real market prices."
    )

    return ToolEnvelope(
        tool="get_mandi_prices",
        status="ok" if matches else "partial",
        data=report,
        provenance=Provenance(
            source="ILLUSTRATIVE PLACEHOLDER PRICES (invented by RICE for demonstration; not real market data)",
            source_urls=[],
            data_mode="reference_fallback",
            geographic_coverage=state or "Andhra Pradesh & Major Indian Regional Mandis",
            freshness="No date: these prices are illustrative placeholders that were never observed in any market (data check of 2026-12-05: unverified).",
            attribution="Set DATA_GOV_IN_API_KEY in .env to stream live daily AGMARKNET data.",
        ),
        confidence=Confidence(
            level="low",
            score=0.10,
            rationale="Illustrative placeholder prices only: invented numbers, unverified, with no date. They show how the tool works, not what any market pays.",
        ),
        limitations=[
            PLACEHOLDER_PRICE_WARNING,
            "Set DATA_GOV_IN_API_KEY (free at data.gov.in) to enable live AGMARKNET streaming.",
        ],
        warnings=[PLACEHOLDER_PRICE_WARNING, reason_warning],
    )
