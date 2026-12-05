"""Shared fixtures for the markets workstream tests (synthetic prices are test data, not market data)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from agridatakit.config import get_settings
from agridatakit.markets.price_store import upsert_many
from agridatakit.markets.settings import get_market_settings


@pytest.fixture()
def markets_env(tmp_path, monkeypatch):
    """Own SQLite file per test, no API keys, no request spacing."""
    monkeypatch.setenv("RICE_MARKETS_DB_PATH", str(tmp_path / "markets.db"))
    monkeypatch.setenv("RICE_MARKETS_OSRM_MIN_INTERVAL_SECONDS", "0")
    monkeypatch.setenv("RICE_MARKETS_SYNC_BACKOFF_SECONDS", "0")
    for key in ("DATA_GOV_IN_API_KEY", "OPENWEATHER_API_KEY", "GROQ_API_KEY"):
        monkeypatch.setenv(key, "")
    get_settings.cache_clear()
    get_market_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()
    get_market_settings.cache_clear()


def agmarknet_record(day: date, modal: float, market: str = "Nuzvid", commodity: str = "Mango",
                     state: str = "Andhra Pradesh", district: str = "Eluru", variety: str = "Banganapalli") -> dict:
    """One record in the shape data.gov.in returns for resource 9ef84268-...."""
    return {
        "state": state, "district": district, "market": market, "commodity": commodity,
        "variety": variety, "grade": "FAQ", "arrival_date": day.strftime("%d/%m/%Y"),
        "min_price": modal - 300, "max_price": modal + 400, "modal_price": modal,
    }


def store_series(start: date, prices: list[float], **kwargs) -> None:
    """Store one synthetic price per consecutive day from ``start``."""
    rows = [agmarknet_record(start + timedelta(days=i), p, **kwargs) for i, p in enumerate(prices)]
    upsert_many(rows, source="test")
