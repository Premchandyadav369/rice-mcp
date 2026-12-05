"""Pull daily AGMARKNET records from data.gov.in into the local price history.

The resource (``9ef84268-d588-465a-a308-a864a43d0070``, "Current Daily Price of Various
Commodities from Various Markets (Mandi)") serves only recent days, so history exists only for
days on which this job ran (or for rows backfilled from CSV). Run it daily.

Status: built against the published record schema and tested with mocked responses only.
api.data.gov.in is not reachable from the development sandbox, so this has never run against
the real API.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from agridatakit.config import get_settings
from agridatakit.markets.db import connect
from agridatakit.markets.price_store import upsert_many
from agridatakit.markets.settings import get_market_settings
from agridatakit.schemas import utc_now_iso

logger = logging.getLogger("agridatakit.markets.sync")

_KEY_IN_TEXT = re.compile(r"(api-key=)[^&\s'\"]+", re.IGNORECASE)


def redact(text: str) -> str:
    """Remove the API key from any text (httpx puts the full URL in its error messages)."""
    return _KEY_IN_TEXT.sub(r"\1REDACTED", text)


class SyncError(RuntimeError):
    pass


async def _get_page(
    http: httpx.AsyncClient,
    url: str,
    params: dict[str, Any],
    max_retries: int,
    backoff_seconds: float,
    sleep: Callable[[float], Awaitable[None]],
    totals: dict[str, int],
) -> dict[str, Any]:
    """GET one page with retries on network errors, 429 and 5xx; counts every attempt in ``totals``."""
    last_error = "unknown error"
    for attempt in range(max_retries + 1):
        if attempt:
            await sleep(backoff_seconds * (2 ** (attempt - 1)))
        totals["requests"] += 1
        try:
            resp = await http.get(url, params=params)
        except httpx.HTTPError as exc:
            last_error = redact(f"{type(exc).__name__}: {exc}")
            continue
        if resp.status_code == 429 or resp.status_code >= 500:
            last_error = f"HTTP {resp.status_code}"
            continue
        if resp.status_code >= 400:
            raise SyncError(f"HTTP {resp.status_code} from data.gov.in (not retried): {redact(resp.text[:200])}")
        try:
            payload = resp.json()
        except ValueError:
            last_error = "response was not JSON"
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
            # data.gov.in answers some errors with HTTP 200 and a message instead of records.
            raise SyncError(f"Unexpected response shape (no 'records' list): {redact(json.dumps(payload)[:200])}")
        return payload
    raise SyncError(f"Gave up after {max_retries + 1} attempts: {last_error}")


async def sync_agmarknet(
    states: list[str] | None = None,
    commodities: list[str] | None = None,
    client: httpx.AsyncClient | None = None,
    api_key: str | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> dict[str, Any]:
    """Fetch every page for each configured (state, commodity) and upsert into ``mandi_prices``.

    Idempotent: re-running updates ``last_fetched_at`` and any revised price, and inserts nothing
    twice. An empty ``commodities`` list means all commodities of the state. One failed
    (state, commodity) does not stop the others; the run is then recorded as ``partial``.
    """
    ms = get_market_settings()
    key = api_key or get_settings().data_gov_in_api_key
    if not key:
        raise SyncError("DATA_GOV_IN_API_KEY is not set; cannot sync AGMARKNET prices.")
    states = [s for s in (states or ms.sync_state_list) if s.strip()]
    commodities = commodities if commodities is not None else ms.sync_commodity_list
    jobs: list[tuple[str, str | None]] = [
        (s, c) for s in states for c in (commodities or [None])  # type: ignore[list-item]
    ]
    source = f"data.gov.in:{ms.agmarknet_resource_url.rsplit('/', 1)[-1]}"
    started = utc_now_iso()
    with connect() as conn:
        run_id = conn.execute(
            "INSERT INTO sync_runs (started_at, status, source, params) VALUES (?, 'running', ?, ?)",
            (started, source, json.dumps({"states": states, "commodities": commodities})),
        ).lastrowid

    totals = {"requests": 0, "fetched": 0, "inserted": 0, "updated": 0, "unchanged": 0, "skipped": 0}
    errors: list[str] = []
    owns = client is None
    # The key travels in the query string (the API offers no header form): keep URLs out of logs.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    http = client or httpx.AsyncClient(timeout=ms.sync_timeout_seconds)
    try:
        for state, commodity in jobs:
            label = f"{state} / {commodity or 'all commodities'}"
            try:
                offset = 0
                for _page in range(ms.sync_max_pages):
                    params: dict[str, Any] = {
                        "api-key": key,
                        "format": "json",
                        "limit": ms.sync_page_size,
                        "offset": offset,
                        ms.agmarknet_state_filter_key: state,
                    }
                    if commodity:
                        params[ms.agmarknet_commodity_filter_key] = commodity
                    payload = await _get_page(
                        http, ms.agmarknet_resource_url, params, ms.sync_max_retries, ms.sync_backoff_seconds,
                        sleep, totals,
                    )
                    records = payload["records"]
                    # Filter again locally: if the filter key is wrong the API may ignore it.
                    wanted = [
                        r for r in records
                        if str(r.get("state") or r.get("State") or "").strip().lower() == state.strip().lower()
                    ]
                    counts = upsert_many(wanted, source=source)
                    counts["skipped"] += len(records) - len(wanted)
                    counts["fetched"] = len(records)
                    for name in ("fetched", "inserted", "updated", "unchanged", "skipped"):
                        totals[name] += counts[name]
                    offset += len(records)
                    try:
                        total = int(payload.get("total"))  # type: ignore[arg-type]
                    except (TypeError, ValueError):
                        total = None
                    if not records or len(records) < ms.sync_page_size or (total is not None and offset >= total):
                        break
                else:
                    errors.append(f"{label}: stopped at sync_max_pages={ms.sync_max_pages}; more pages remain")
            except SyncError as exc:
                errors.append(f"{label}: {exc}")
                logger.warning("AGMARKNET sync failed for %s: %s", label, exc)
    finally:
        if owns:
            await http.aclose()

    if not errors:
        status = "ok"
    elif totals["inserted"] + totals["updated"] + totals["unchanged"] > 0:
        status = "partial"
    else:
        status = "error"
    finished = utc_now_iso()
    with connect() as conn:
        conn.execute(
            "UPDATE sync_runs SET finished_at = ?, status = ?, requests = ?, fetched = ?, inserted = ?,"
            " updated = ?, unchanged = ?, skipped = ?, error = ? WHERE run_id = ?",
            (finished, status, totals["requests"], totals["fetched"], totals["inserted"], totals["updated"],
             totals["unchanged"], totals["skipped"], "; ".join(errors) or None, run_id),
        )
    return {
        "run_id": run_id,
        "status": status,
        "source": source,
        "started_at": started,
        "finished_at": finished,
        "states": states,
        "commodities": commodities or "all",
        **totals,
        "errors": errors,
    }
