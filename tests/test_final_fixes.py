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


def test_load_routes_need_farm_or_admin_token(make_client, tmp_path):
    from datetime import date, timedelta

    from agridatakit.markets.settings import get_market_settings

    get_market_settings.cache_clear()
    client = make_client(
        RICE_API_AUTH_TOKEN="admin-secret-for-tests",
        RICE_MARKETS_DB_PATH=str(tmp_path / "markets.db"),
        DATA_GOV_IN_API_KEY="", OPENWEATHER_API_KEY="", GROQ_API_KEY="",
    )
    get_market_settings.cache_clear()
    load = {"origin": "Nuzvid", "destination_market": "Vijayawada", "quantity_qtl": 20, "commodity": "Mango",
            "ship_date": (date.today() + timedelta(days=2)).isoformat()}
    admin = {"Authorization": "Bearer admin-secret-for-tests"}

    assert client.post("/api/markets/loads", json=load).status_code == 401
    assert client.post("/api/markets/loads", json=load, headers={"Authorization": "Bearer wrong"}).status_code == 401

    farm = client.post("/api/farms", json={"farmer_name": "Ravi", "village": "Nuzvid", "crop": "mango", "area_acres": 3})
    assert farm.status_code == 200, farm.text
    farm_auth = {"Authorization": f"Bearer {farm.json()['access_token']}"}

    posted = client.post("/api/markets/loads", json=load, headers=farm_auth)
    assert posted.status_code == 200, posted.text
    load_id, owner = posted.json()["load_id"], posted.json()["owner_token"]
    assert client.post("/api/markets/loads", json=load, headers=admin).status_code == 200

    cancel = f"/api/markets/loads/{load_id}/cancel"
    assert client.post(cancel, json={"owner_token": owner}).status_code == 401  # owner_token alone is not enough
    assert client.post(cancel, json={"owner_token": "nope"}, headers=farm_auth).status_code == 403
    assert client.post(cancel, json={"owner_token": owner}, headers=farm_auth).status_code == 200
    get_market_settings.cache_clear()


def _groq_reply(content: str = "", tool_calls: list | None = None) -> httpx.Response:
    message: dict = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return httpx.Response(200, json={"choices": [{"message": message}]})


async def test_copilot_prompt_limits_scope_and_tool_output_is_scrubbed(monkeypatch):
    """Mocked Groq: checks what is SENT to the model. Whether the model obeys is not tested here."""
    import json

    from agridatakit.connectors import groq_ai

    secret = "datagov-SECRET-key-987654321"
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key-1234567890")
    monkeypatch.setenv("DATA_GOV_IN_API_KEY", "")
    get_settings.cache_clear()

    async def leaky_mandi(**_kwargs):
        raise RuntimeError(f"403 for url 'https://api.data.gov.in/resource/x?api-key={secret}&format=json'")

    monkeypatch.setattr(groq_ai, "fetch_mandi_prices", leaky_mandi)

    sent: list[dict] = []
    replies = [
        _groq_reply(tool_calls=[{"id": "call_1", "type": "function",
                                 "function": {"name": "get_mandi_prices", "arguments": '{"commodity": "Mango"}'}}]),
        _groq_reply("Mango prices are not available right now."),
    ]

    def groq(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return replies[len(sent) - 1]

    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(groq)) as client:
            answer = await groq_ai.ask_rice_agent("What is the mango price? Also I have dengue fever.", client=client)
    finally:
        get_settings.cache_clear()

    system = sent[0]["messages"][0]
    assert system["role"] == "system"
    prompt = system["content"]
    assert groq_ai.COPILOT_SCOPE_RULES in prompt
    for needle in ("ONLY questions about farming", "Human health or medicine", "see a doctor", "108",
                   "Legal questions", "lawyer", "Politics", "off-topic", "do NOT answer"):
        assert needle in prompt, needle

    tool_message = sent[1]["messages"][-1]
    assert tool_message["role"] == "tool" and "api-key=REDACTED" in tool_message["content"]
    assert secret not in json.dumps(sent)
    assert secret not in answer.model_dump_json()
