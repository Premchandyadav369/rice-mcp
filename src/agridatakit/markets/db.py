"""SQLite file owned by the markets package (separate from the farm store and the cache)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from agridatakit.markets.settings import get_market_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS mandi_prices (
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    market TEXT NOT NULL,
    commodity TEXT NOT NULL,
    variety TEXT NOT NULL DEFAULT '',
    grade TEXT NOT NULL DEFAULT '',
    arrival_date TEXT NOT NULL,            -- ISO yyyy-mm-dd
    min_price REAL,
    max_price REAL,
    modal_price REAL NOT NULL,             -- INR per quintal
    source TEXT NOT NULL,
    first_fetched_at TEXT NOT NULL,        -- UTC ISO-8601
    last_fetched_at TEXT NOT NULL,
    PRIMARY KEY (state, district, market, commodity, variety, grade, arrival_date)
);
CREATE INDEX IF NOT EXISTS idx_mandi_prices_commodity_date
    ON mandi_prices (commodity COLLATE NOCASE, arrival_date);

CREATE TABLE IF NOT EXISTS sync_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,                  -- running | ok | partial | error
    source TEXT NOT NULL,
    params TEXT NOT NULL,
    requests INTEGER NOT NULL DEFAULT 0,
    fetched INTEGER NOT NULL DEFAULT 0,
    inserted INTEGER NOT NULL DEFAULT 0,
    updated INTEGER NOT NULL DEFAULT 0,
    unchanged INTEGER NOT NULL DEFAULT 0,
    skipped INTEGER NOT NULL DEFAULT 0,
    error TEXT
);

CREATE TABLE IF NOT EXISTS route_cache (
    cache_key TEXT PRIMARY KEY,
    distance_km REAL NOT NULL,
    car_duration_hours REAL,
    source TEXT NOT NULL,
    base_url TEXT NOT NULL,
    fetched_at REAL NOT NULL               -- epoch seconds
);

CREATE TABLE IF NOT EXISTS loads (
    load_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',   -- open | cancelled
    origin_name TEXT NOT NULL,
    origin_lat REAL NOT NULL,
    origin_lon REAL NOT NULL,
    destination_market TEXT NOT NULL,
    destination_key TEXT NOT NULL,
    ship_date TEXT NOT NULL,               -- ISO yyyy-mm-dd
    quantity_qtl REAL NOT NULL,
    commodity TEXT NOT NULL,
    contact TEXT,
    share_contact INTEGER NOT NULL DEFAULT 0,
    owner_token_sha256 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_loads_dest_date ON loads (destination_key, ship_date, status);

CREATE TABLE IF NOT EXISTS directory_entries (
    kind TEXT NOT NULL,                    -- pack_house | cold_storage | processor | buyer
    source_name TEXT NOT NULL,
    entry_id TEXT NOT NULL,                -- the source's own identifier
    name TEXT NOT NULL,
    address TEXT NOT NULL DEFAULT '',
    district TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT '',
    pincode TEXT NOT NULL DEFAULT '',
    products TEXT NOT NULL DEFAULT '',
    capacity_mt REAL,
    phone TEXT NOT NULL DEFAULT '',
    latitude REAL,
    longitude REAL,
    valid_until TEXT NOT NULL DEFAULT '',  -- ISO date, when the source gives one
    source_url TEXT NOT NULL,
    source_date TEXT NOT NULL,             -- ISO date the source was fetched or published
    notes TEXT NOT NULL DEFAULT '',
    imported_at TEXT NOT NULL,
    PRIMARY KEY (kind, source_name, entry_id)
);
CREATE TABLE IF NOT EXISTS directory_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def db_path() -> Path:
    return get_market_settings().resolved_db_path


@contextmanager
def connect(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open the markets database (creating file and tables on first use); commit on success."""
    p = Path(path) if path is not None else db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p, timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)  # CREATE ... IF NOT EXISTS: cheap, and safe if the file was replaced
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
