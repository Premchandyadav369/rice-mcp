"""Workstream Z (final fixes): AGMARKNET fail-fast, load-route auth, copilot scope, LLM tool-output scrub."""

from __future__ import annotations

import httpx
import pytest

from agridatakit.config import get_settings
from agridatakit.connectors import agmarknet


@pytest.fixture()
def data_gov_key(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_GOV_IN_API_KEY", "test-data-gov-key-123456")
    monkeypatch.setenv("RICE_CACHE_DB_PATH", str(tmp_path / "cache.db"))
    monkeypatch.setenv("RICE_FARM_DB_PATH", str(tmp_path / "farms.db"))
    from agridatakit import cache

    get_settings.cache_clear()
    cache._GLOBAL_CACHE = None
    yield
    get_settings.cache_clear()
    cache._GLOBAL_CACHE = None


async def test_agmarknet_short_connect_timeout_and_negative_cache(data_gov_key, monkeypatch):
    calls: list[httpx.Request] = []

    def refuse(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ConnectError("connection refused", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(refuse)) as client:
        first = await agmarknet.fetch_mandi_prices("Mango", state="Andhra Pradesh", client=client)
        assert len(calls) == 1
        assert calls[0].extensions["timeout"]["connect"] == agmarknet.CONNECT_TIMEOUT_SECONDS == 3.0
        assert first.provenance.data_mode == "reference_fallback"
        assert any("ConnectError" in w for w in first.warnings)
        assert not any("test-data-gov-key" in w for w in first.warnings)

        # Later calls (any commodity) fall back at once, without touching the network.
        second = await agmarknet.fetch_mandi_prices("Tomato", client=client)
        assert len(calls) == 1
        assert second.provenance.data_mode == "reference_fallback"
        assert any("not retried for 10 minutes" in w for w in second.warnings)

        # After the 10 minutes the live API is tried again.
        now = agmarknet.time.monotonic()
        monkeypatch.setattr(agmarknet.time, "monotonic", lambda: now + agmarknet.NEGATIVE_CACHE_SECONDS + 1)
        await agmarknet.fetch_mandi_prices("Tomato", client=client)
        assert len(calls) == 2


async def test_agmarknet_http_error_is_not_negative_cached(data_gov_key):
    calls = []

    def forbidden(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(403, json={"error": "bad key"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(forbidden)) as client:
        await agmarknet.fetch_mandi_prices("Mango", client=client)
        out = await agmarknet.fetch_mandi_prices("Mango", client=client)
    assert len(calls) == 2
    assert not any("test-data-gov-key" in w for w in out.warnings)
