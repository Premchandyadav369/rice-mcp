"""Lightweight thread-safe TTL cache (in-memory with optional SQLite persistence)."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


class TTLCache:
    """Simple TTL cache for API responses to cut latency and handle flaky rural networks."""

    def __init__(self, default_ttl: int = 900, db_path: Path | None = None) -> None:
        self.default_ttl = default_ttl
        self._lock = threading.RLock()
        self._mem: dict[str, tuple[float, Any]] = {}
        self._db_path = db_path
        if db_path is not None:
            db_path.parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS kv_cache (
                        key TEXT PRIMARY KEY,
                        expires_at REAL NOT NULL,
                        payload TEXT NOT NULL
                    )
                    """
                )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        assert self._db_path is not None
        conn = sqlite3.connect(self._db_path)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get(self, key: str) -> Any | None:
        now = time.time()
        with self._lock:
            entry = self._mem.get(key)
            if entry is not None:
                expires_at, value = entry
                if expires_at > now:
                    return value
                self._mem.pop(key, None)

            if self._db_path is not None:
                with self._connect() as conn:
                    row = conn.execute(
                        "SELECT expires_at, payload FROM kv_cache WHERE key = ?", (key,)
                    ).fetchone()
                    if row is not None:
                        expires_at, payload = row
                        if expires_at > now:
                            value = json.loads(payload)
                            self._mem[key] = (expires_at, value)
                            return value
                        conn.execute("DELETE FROM kv_cache WHERE key = ?", (key,))
        return None

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        expires_at = time.time() + (ttl if ttl is not None else self.default_ttl)
        with self._lock:
            self._mem[key] = (expires_at, value)
            if self._db_path is not None:
                with self._connect() as conn:
                    conn.execute(
                        "INSERT OR REPLACE INTO kv_cache (key, expires_at, payload) VALUES (?, ?, ?)",
                        (key, expires_at, json.dumps(value)),
                    )

    def clear(self) -> None:
        with self._lock:
            self._mem.clear()
            if self._db_path is not None:
                with self._connect() as conn:
                    conn.execute("DELETE FROM kv_cache")


_GLOBAL_CACHE: TTLCache | None = None


def get_cache(ttl: int = 900, db_path: Path | None = None) -> TTLCache:
    global _GLOBAL_CACHE
    if _GLOBAL_CACHE is None:
        _GLOBAL_CACHE = TTLCache(default_ttl=ttl, db_path=db_path)
    return _GLOBAL_CACHE
