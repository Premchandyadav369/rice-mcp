"""Directories of pack houses, cold storages, processors and buyers.

Only entries copied from a citable source are allowed: every row must carry the source's URL and
the date it was fetched or published, and the import refuses rows without them. RICE does not
vouch for any business listed; a listing is not a recommendation.

Bundled lists (fetched 2026-12-05, see ``docs/MARKETS.md``):
- APEDA recognised pack houses, all India (AgriExchange directory);
- NHB Cold Storage MIS report for Andhra Pradesh (an old list that still includes Telangana).
There is no bundled list of processors or buyers: no official open list was found.
"""

from __future__ import annotations

import csv
from datetime import date
from importlib import resources
from pathlib import Path
from typing import Any

from agridatakit.geo import haversine_km
from agridatakit.markets.db import connect
from agridatakit.markets.settings import get_market_settings
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope, utc_now_iso

KINDS = ("pack_house", "cold_storage", "processor", "buyer")
COLUMNS = (
    "kind", "source_name", "entry_id", "name", "address", "district", "state", "pincode", "products",
    "capacity_mt", "phone", "latitude", "longitude", "valid_until", "source_url", "source_date", "notes",
)
REQUIRED = ("kind", "source_name", "entry_id", "name", "source_url", "source_date")
SEED_PACKAGE = "agridatakit.markets.seed"


def _float(value: Any, field: str, line: int) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(f"line {line}: {field} is not a number: {text!r}") from exc


def _iso(value: Any, field: str, line: int, required: bool) -> str:
    text = str(value or "").strip()
    if not text:
        if required:
            raise ValueError(f"line {line}: {field} is required")
        return ""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError as exc:
        raise ValueError(f"line {line}: {field} must be YYYY-MM-DD, got {text!r}") from exc


def _validate(raw: dict[str, Any], line: int) -> dict[str, Any]:
    row = {c: str(raw.get(c) or "").strip() for c in COLUMNS}
    for field in REQUIRED:
        if not row[field]:
            raise ValueError(f"line {line}: {field} is required (every entry must cite its source)")
    if row["kind"] not in KINDS:
        raise ValueError(f"line {line}: kind must be one of {', '.join(KINDS)}")
    if not row["source_url"].lower().startswith(("http://", "https://")):
        raise ValueError(f"line {line}: source_url must be an http(s) URL")
    row["source_date"] = _iso(row["source_date"], "source_date", line, required=True)
    row["valid_until"] = _iso(row["valid_until"], "valid_until", line, required=False)
    for field in ("capacity_mt", "latitude", "longitude"):
        row[field] = _float(row[field], field, line)  # type: ignore[assignment]
    lat, lon = row["latitude"], row["longitude"]
    if (lat is None) != (lon is None):
        raise ValueError(f"line {line}: give both latitude and longitude, or neither")
    if lat is not None and not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):  # type: ignore[operator]
        raise ValueError(f"line {line}: coordinates out of range")
    return row


def import_directory_rows(rows: list[dict[str, Any]], replace_source: bool = False) -> dict[str, Any]:
    """Validate every row, then upsert all of them (nothing is written if any row is invalid).

    ``replace_source`` first deletes existing rows from the same (kind, source_name), so a
    re-import of a refreshed list also removes entries the source has dropped.
    """
    valid = [_validate(r, i) for i, r in enumerate(rows, start=2)]  # line 1 is the CSV header
    stamp = utc_now_iso()
    with connect() as conn:
        if replace_source:
            for kind, source in {(r["kind"], r["source_name"]) for r in valid}:
                conn.execute("DELETE FROM directory_entries WHERE kind = ? AND source_name = ?", (kind, source))
        for r in valid:
            conn.execute(
                f"INSERT OR REPLACE INTO directory_entries ({', '.join(COLUMNS)}, imported_at)"
                f" VALUES ({', '.join('?' for _ in COLUMNS)}, ?)",
                (*(r[c] for c in COLUMNS), stamp),
            )
    return {"imported": len(valid), "sources": sorted({r["source_name"] for r in valid}), "imported_at": stamp}


def import_directory_csv(
    path: str | Path,
    source_url: str | None = None,
    source_date: str | None = None,
    source_name: str | None = None,
    kind: str | None = None,
    replace_source: bool = False,
) -> dict[str, Any]:
    """Import a CSV with the columns in ``COLUMNS``. ``source_*`` and ``kind`` arguments fill
    those columns for rows that leave them empty (one file usually has one source)."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = [{(k or "").strip().lower(): v for k, v in r.items()} for r in csv.DictReader(fh)]
    defaults = {"source_url": source_url, "source_date": source_date, "source_name": source_name, "kind": kind}
    for r in rows:
        for field, value in defaults.items():
            if value and not str(r.get(field) or "").strip():
                r[field] = value
    return import_directory_rows(rows, replace_source=replace_source)


def ensure_bundled_directories() -> list[str]:
    """Import each bundled list once per database (tracked in ``directory_meta``)."""
    if not get_market_settings().load_bundled_directories:
        return []
    loaded: list[str] = []
    files = sorted(p for p in resources.files(SEED_PACKAGE).iterdir() if p.name.endswith(".csv"))
    with connect() as conn:
        done = {r[0] for r in conn.execute("SELECT key FROM directory_meta WHERE key LIKE 'seed:%'")}
    for f in files:
        key = f"seed:{f.name}"
        if key in done:
            continue
        with resources.as_file(f) as real_path:
            import_directory_csv(real_path, replace_source=True)
        with connect() as conn:
            conn.execute("INSERT OR REPLACE INTO directory_meta (key, value) VALUES (?, ?)", (key, utc_now_iso()))
        loaded.append(f.name)
    return loaded


def directory_sources() -> list[dict[str, Any]]:
    ensure_bundled_directories()
    with connect() as conn:
        rows = conn.execute(
            "SELECT kind, source_name, source_url, MAX(source_date) AS source_date, COUNT(*) AS entries"
            " FROM directory_entries GROUP BY kind, source_name, source_url ORDER BY kind, source_name"
        ).fetchall()
    return [dict(r) for r in rows]


def search_directory(
    kind: str | None = None,
    state: str | None = None,
    district: str | None = None,
    product: str | None = None,
    q: str | None = None,
    pincode: str | None = None,
    near_latitude: float | None = None,
    near_longitude: float | None = None,
    radius_km: float = 100.0,
    limit: int = 50,
    today: date | None = None,
) -> ToolEnvelope[dict[str, Any]]:
    """Search the directory. ``q`` matches name or address; ``district`` matches the district
    column or the address text; ``pincode`` matches a prefix (e.g. '521' for an area)."""
    if kind is not None and kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}.")
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500.")
    if (near_latitude is None) != (near_longitude is None):
        raise ValueError("Give both near_latitude and near_longitude, or neither.")
    ensure_bundled_directories()
    sql = "SELECT * FROM directory_entries WHERE 1=1"
    params: list[Any] = []
    if kind:
        sql += " AND kind = ?"
        params.append(kind)
    if state and state.strip():
        sql += " AND state = ? COLLATE NOCASE"
        params.append(state.strip())
    if district and district.strip():
        sql += " AND (district LIKE ? OR address LIKE ?)"
        params += [f"%{district.strip()}%"] * 2
    if product and product.strip():
        sql += " AND products LIKE ?"
        params.append(f"%{product.strip()}%")
    if q and q.strip():
        sql += " AND (name LIKE ? OR address LIKE ?)"
        params += [f"%{q.strip()}%"] * 2
    if pincode and pincode.strip():
        sql += " AND pincode LIKE ?"
        params.append(f"{pincode.strip()}%")
    sql += " ORDER BY state, name"
    with connect() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        total_entries = conn.execute("SELECT COUNT(*) FROM directory_entries").fetchone()[0]

    limitations = [
        "A listing is copied from the cited source on the date shown; RICE has not contacted or checked any business.",
        "Listing is not a recommendation, and does not mean the business buys from individual farmers.",
        "No processors or buyers are bundled: no official open list was found. Operators can import one with a cited source.",
    ]
    warnings: list[str] = []
    the_day = (today or date.today()).isoformat()
    without_position = 0
    if near_latitude is not None and near_longitude is not None:
        kept = []
        for r in rows:
            if r["latitude"] is None:
                without_position += 1
                continue
            km = haversine_km(near_latitude, near_longitude, r["latitude"], r["longitude"])
            if km <= radius_km:
                kept.append({**r, "distance_km_straight_line": round(km, 1)})
        kept.sort(key=lambda r: r["distance_km_straight_line"])
        rows = kept
        if without_position:
            warnings.append(
                f"{without_position} matching entr{'y has' if without_position == 1 else 'ies have'} no coordinates in the "
                "source and cannot be searched by distance; search by state, district text or pincode prefix instead."
            )
    for r in rows:
        r["certificate_expired"] = bool(r["valid_until"]) and r["valid_until"] < the_day
    if any(r["certificate_expired"] for r in rows):
        warnings.append("Some entries' certificates have passed their valid-until date; see certificate_expired.")
    if any(r["kind"] == "cold_storage" and "NHB" in r["source_name"] for r in rows):
        limitations.append(
            "The NHB cold-storage list carries no publication date and pre-dates the 2014 state bifurcation "
            "(it lists Telangana addresses under Andhra Pradesh); some units may have closed. Phone numbers were not imported."
        )
    if any(r["kind"] == "pack_house" for r in rows):
        limitations.append("APEDA pack houses are recognised for export of fresh fruit and vegetables; they are not public markets.")
    if total_entries == 0:
        warnings.append("The directory is empty. Import a list with scripts/sync_mandi_prices.py import-directory.")

    sources = directory_sources()
    used = sorted({(r["source_name"], r["source_url"], r["source_date"]) for r in rows})
    return ToolEnvelope(
        tool="search_market_directory",
        status="ok",
        data={
            "matches": len(rows),
            "entries": rows[:limit],
            "truncated": len(rows) > limit,
            "sources_in_directory": sources,
        },
        provenance=Provenance(
            source="; ".join(f"{name} (fetched {day})" for name, _url, day in used) or "RICE market directory (no matching entries)",
            source_urls=sorted({url for _n, url, _d in used}),
            data_mode="curated_dataset",
            geographic_coverage=state or "India (see each source)",
            freshness=(f"Source dates: {', '.join(sorted({d for _n, _u, d in used}))}" if used else "n/a"),
            attribution="Entries reproduced from the cited official lists for non-commercial, informational use.",
        ),
        confidence=Confidence(
            level="medium" if rows else "low",
            score=0.6 if rows else 0.2,
            rationale="Entries are copied as published by the cited source; current status of each business is not checked.",
        ),
        limitations=limitations,
        warnings=warnings,
    )
