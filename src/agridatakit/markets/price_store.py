"""Local mandi price history: rows exactly as AGMARKNET published them, plus when we fetched them."""

from __future__ import annotations

import csv
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any

from agridatakit.markets.db import connect
from agridatakit.schemas import utc_now_iso

PRICE_FIELDS = ("min_price", "max_price", "modal_price")
KEY_FIELDS = ("state", "district", "market", "commodity", "variety", "grade", "arrival_date")


def parse_arrival_date(value: Any) -> str | None:
    """AGMARKNET dates are dd/mm/yyyy; accept ISO too. Returns ISO yyyy-mm-dd or None."""
    text = str(value or "").strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _price(value: Any) -> float | None:
    try:
        number = float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def normalise_row(row: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """Turn one upstream record into a store row. Returns (row, None) or (None, reason skipped)."""
    r = {str(k).strip().lower(): v for k, v in row.items()}
    out: dict[str, Any] = {}
    for field in ("state", "district", "market", "commodity"):
        text = str(r.get(field) or "").strip()
        if not text:
            return None, f"missing {field}"
        out[field] = text
    out["variety"] = str(r.get("variety") or "").strip()
    out["grade"] = str(r.get("grade") or "").strip()
    iso = parse_arrival_date(r.get("arrival_date"))
    if iso is None:
        return None, "bad arrival_date"
    out["arrival_date"] = iso
    modal = _price(r.get("modal_price"))
    if modal is None:
        return None, "missing or non-positive modal_price"
    out["modal_price"] = modal
    out["min_price"] = _price(r.get("min_price"))
    out["max_price"] = _price(r.get("max_price"))
    return out, None


def upsert_price(conn: sqlite3.Connection, row: dict[str, Any], source: str, fetched_at: str) -> str:
    """Insert or update one row. Returns 'inserted', 'updated' (a price changed) or 'unchanged'."""
    key = tuple(row[f] for f in KEY_FIELDS)
    where = " AND ".join(f"{f} = ?" for f in KEY_FIELDS)
    existing = conn.execute(
        f"SELECT min_price, max_price, modal_price FROM mandi_prices WHERE {where}", key
    ).fetchone()
    prices = tuple(row[f] for f in PRICE_FIELDS)
    if existing is None:
        conn.execute(
            "INSERT INTO mandi_prices (state, district, market, commodity, variety, grade, arrival_date,"
            " min_price, max_price, modal_price, source, first_fetched_at, last_fetched_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (*key, *prices, source, fetched_at, fetched_at),
        )
        return "inserted"
    changed = tuple(existing) != prices
    conn.execute(
        f"UPDATE mandi_prices SET min_price = ?, max_price = ?, modal_price = ?, source = ?,"
        f" last_fetched_at = ? WHERE {where}",
        (*prices, source, fetched_at, *key),
    )
    return "updated" if changed else "unchanged"


def upsert_many(rows: list[dict[str, Any]], source: str, fetched_at: str | None = None) -> dict[str, int]:
    """Normalise and upsert upstream records in one transaction; count what happened."""
    counts = {"fetched": len(rows), "inserted": 0, "updated": 0, "unchanged": 0, "skipped": 0}
    stamp = fetched_at or utc_now_iso()
    with connect() as conn:
        for raw in rows:
            row, reason = normalise_row(raw)
            if row is None or reason:
                counts["skipped"] += 1
                continue
            counts[upsert_price(conn, row, source, stamp)] += 1
    return counts


def import_prices_csv(path: str | Path, source: str) -> dict[str, int]:
    """Backfill history from a CSV with AGMARKNET columns (state, district, market, commodity,
    variety, grade, arrival_date, min_price, max_price, modal_price). ``source`` says where the
    file came from (URL or report name) and is stored on every row."""
    if not source.strip():
        raise ValueError("source is required: say where this CSV came from.")
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = [{k.strip().lower().replace(" ", "_"): v for k, v in r.items() if k} for r in csv.DictReader(fh)]
    return upsert_many(rows, source=f"csv:{source.strip()}")


def store_status() -> dict[str, Any]:
    """What the store holds and when it was last synced."""
    with connect() as conn:
        total, first, last, fetched = conn.execute(
            "SELECT COUNT(*), MIN(arrival_date), MAX(arrival_date), MAX(last_fetched_at) FROM mandi_prices"
        ).fetchone()
        markets = conn.execute(
            "SELECT COUNT(*) FROM (SELECT DISTINCT state, district, market FROM mandi_prices)"
        ).fetchone()[0]
        commodities = conn.execute("SELECT COUNT(DISTINCT commodity) FROM mandi_prices").fetchone()[0]
        run = conn.execute("SELECT * FROM sync_runs ORDER BY run_id DESC LIMIT 1").fetchone()
    return {
        "rows": total,
        "markets": markets,
        "commodities": commodities,
        "first_arrival_date": first,
        "latest_arrival_date": last,
        "last_fetched_at": fetched,
        "last_sync_run": dict(run) if run else None,
    }


def query_prices(
    commodity: str,
    market: str | None = None,
    state: str | None = None,
    district: str | None = None,
    variety: str | None = None,
    since: date | None = None,
) -> list[dict[str, Any]]:
    """Stored rows for an exact (case-insensitive) commodity name, oldest first."""
    sql = "SELECT * FROM mandi_prices WHERE commodity = ? COLLATE NOCASE"
    params: list[Any] = [commodity.strip()]
    for column, value in (("market", market), ("state", state), ("district", district), ("variety", variety)):
        if value and value.strip():
            sql += f" AND {column} = ? COLLATE NOCASE"
            params.append(value.strip())
    if since is not None:
        sql += " AND arrival_date >= ?"
        params.append(since.isoformat())
    sql += " ORDER BY arrival_date, state, district, market, variety, grade"
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def similar_commodities(text: str, limit: int = 15) -> list[str]:
    """Stored commodity names containing ``text`` (to help a caller find the exact AGMARKNET name)."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT DISTINCT commodity FROM mandi_prices WHERE commodity LIKE ? ORDER BY commodity LIMIT ?",
            (f"%{text.strip()}%", limit),
        ).fetchall()
    return [r[0] for r in rows]


def similar_markets(commodity: str, text: str, limit: int = 15) -> list[str]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT DISTINCT market FROM mandi_prices WHERE commodity = ? COLLATE NOCASE"
            " AND market LIKE ? ORDER BY market LIMIT ?",
            (commodity.strip(), f"%{text.strip()}%", limit),
        ).fetchall()
    return [r[0] for r in rows]
