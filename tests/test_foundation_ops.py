"""Leaks and limits: key redaction in logs and responses, proxy-aware rate limits, /metrics auth."""

from __future__ import annotations

import logging

import httpx
import pytest
import respx
from starlette.requests import Request

from agridatakit.config import get_settings, redact_secrets
from rice_mcp.ops import METRICS, SlidingWindowRateLimiter, client_ip

OWM_KEY = "owm-secret-key-0123456789abcdef"
DATA_GOV_KEY = "datagov-secret-key-0123456789abcdef"
ADMIN = "admin-token-for-tests-0123456789"


def test_redact_secrets_patterns():
    line = 'HTTP Request: GET https://api.openweathermap.org/data/2.5/weather?lat=16.7&appid=abc123&units=metric "HTTP/1.1 200 OK"'
    assert redact_secrets(line) == line.replace("abc123", "REDACTED")
    assert "579b" not in redact_secrets("for url 'https://api.data.gov.in/resource/x?api-key=579b464db66ec&format=json'")
    assert "gsk_live" not in redact_secrets("Authorization: Bearer gsk_live_abcdefgh12345")
    assert redact_secrets("lat=16.7&lon=80.8 crop=mango") == "lat=16.7&lon=80.8 crop=mango"


@respx.mock
async def test_httpx_info_logs_do_not_contain_api_keys(monkeypatch, caplog):
    """The real leak: httpx logs the full request URL at INFO, and OpenWeather / data.gov.in
    take the key as a query parameter. Make real (mocked) requests and read what was logged."""
    monkeypatch.setenv("OPENWEATHER_API_KEY", OWM_KEY)
    monkeypatch.setenv("DATA_GOV_IN_API_KEY", DATA_GOV_KEY)
    get_settings.cache_clear()
    get_settings()  # installs redaction for the configured values

    owm = respx.get("https://api.openweathermap.org/data/2.5/weather").mock(return_value=httpx.Response(200, json={}))
    gov = respx.get("https://api.data.gov.in/resource/demo").mock(return_value=httpx.Response(200, json={}))

    with caplog.at_level(logging.DEBUG):  # httpx logs at INFO; DEBUG also covers httpcore
        async with httpx.AsyncClient() as http:
            await http.get("https://api.openweathermap.org/data/2.5/weather", params={"lat": 16.7, "appid": OWM_KEY})
            await http.get("https://api.data.gov.in/resource/demo", params={"api-key": DATA_GOV_KEY, "format": "json"})
        httpx.get("https://api.data.gov.in/resource/demo", params={"api-key": DATA_GOV_KEY})
        logging.getLogger("some.other.library").warning("failed for url %s", f"https://x.test/?token={OWM_KEY}")
        logging.getLogger("app").error("raw value in a message: " + DATA_GOV_KEY)

    assert owm.called and gov.called
    logged = "\n".join(r.getMessage() for r in caplog.records) + caplog.text
    assert "HTTP Request: GET https://api.openweathermap.org/data/2.5/weather" in logged  # the line is there
    assert "appid=REDACTED" in logged and "api-key=REDACTED" in logged
    assert OWM_KEY not in logged
    assert DATA_GOV_KEY not in logged


def test_redaction_is_installed_by_every_entry_point():
    """Web app, MCP server and CLI all read settings on import/startup, which installs it."""
    import rice_mcp.cli  # noqa: F401
    from agridatakit import config
    from rice_mcp.server import create_mcp_server
    from rice_mcp.web import create_web_app

    create_web_app()
    create_mcp_server()
    assert config._redaction_installed
    assert logging.getLogRecordFactory().__name__ == "redacting_factory"


@respx.mock
def test_api_key_in_upstream_error_never_reaches_the_response(make_client):
    """httpx.HTTPStatusError carries the request URL (with the key); the AGMARKNET connector
    copies the error text into `warnings`. The response must not contain the key."""
    from agridatakit.connectors.agmarknet import DATA_GOV_AGMARKNET_URL

    respx.get(DATA_GOV_AGMARKNET_URL).mock(return_value=httpx.Response(403, json={"error": "forbidden"}))
    client = make_client(DATA_GOV_IN_API_KEY=DATA_GOV_KEY)
    r = client.get("/api/mandi", params={"commodity": "Mango"})
    assert r.status_code == 200
    assert "request failed" in r.text  # the warning about the failed live call is still there
    assert DATA_GOV_KEY not in r.text
    assert int(r.headers["content-length"]) == len(r.content)


@respx.mock
async def test_api_key_in_upstream_error_never_reaches_an_mcp_client(monkeypatch):
    from agridatakit.connectors.agmarknet import DATA_GOV_AGMARKNET_URL
    from rice_mcp.server import create_mcp_server

    monkeypatch.setenv("DATA_GOV_IN_API_KEY", DATA_GOV_KEY)
    get_settings.cache_clear()
    respx.get(DATA_GOV_AGMARKNET_URL).mock(return_value=httpx.Response(403, json={"error": "forbidden"}))
    result = await create_mcp_server().call_tool("get_mandi_prices", {"commodity": "Mango"})
    text = str(result)
    assert "request failed" in text
    assert DATA_GOV_KEY not in text


def _request(peer: str, xff: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "client": (peer, 1234), "headers": headers, "method": "GET", "path": "/"})


def test_client_ip_ignores_forwarded_for_unless_proxies_are_trusted():
    assert client_ip(_request("10.0.0.9", "1.2.3.4"), 0) == "10.0.0.9"
    # one trusted proxy: the right-most entry is what our proxy saw; anything left of it is forgeable
    assert client_ip(_request("10.0.0.9", "6.6.6.6, 203.0.113.7"), 1) == "203.0.113.7"
    assert client_ip(_request("10.0.0.9", "6.6.6.6, 203.0.113.7, 10.0.0.2"), 2) == "203.0.113.7"
    # header missing or shorter than the proxy chain: fall back to the socket address
    assert client_ip(_request("10.0.0.9"), 1) == "10.0.0.9"
    assert client_ip(_request("10.0.0.9", "203.0.113.7"), 2) == "10.0.0.9"


def test_spoofed_forwarded_for_does_not_escape_the_rate_limit(make_client):
    client = make_client(RICE_RATE_LIMIT_PER_MIN="5")
    codes = [client.get("/api/crops", headers={"X-Forwarded-For": f"9.9.9.{i}"}).status_code for i in range(8)]
    assert codes == [200] * 5 + [429] * 3


def test_trusted_proxy_separates_real_clients(make_client):
    client = make_client(RICE_RATE_LIMIT_PER_MIN="2", RICE_TRUSTED_PROXY_COUNT="1")
    a = [client.get("/api/crops", headers={"X-Forwarded-For": "203.0.113.1"}).status_code for _ in range(3)]
    b = client.get("/api/crops", headers={"X-Forwarded-For": "203.0.113.2"}).status_code
    spoof = client.get("/api/crops", headers={"X-Forwarded-For": "8.8.8.8, 203.0.113.1"}).status_code
    assert a == [200, 200, 429] and b == 200 and spoof == 429


def test_llm_endpoints_have_a_stricter_limit(make_client):
    client = make_client(RICE_LLM_RATE_LIMIT_PER_MIN="2", RICE_RATE_LIMIT_PER_MIN="100")
    # no GROQ key in tests: the copilot answers with a deterministic fallback or 4xx, never the network
    ask = [client.post("/api/ask", json={"question": "hello"}).status_code for _ in range(3)]
    assert ask[2] == 429 and 429 not in ask[:2]
    assert client.post("/api/doctor", json={"symptoms": "spots"}).status_code == 429  # shared LLM budget
    files = {"audio": ("a.wav", b"RIFF", "audio/wav")}
    assert client.post("/api/voice/ask", files=files, data={"language": "te"}).status_code == 429
    r = client.post("/api/ask", json={"question": "hello"})
    assert r.headers["retry-after"].isdigit() and "AI questions" in r.json()["detail"]
    assert client.get("/api/crops").status_code == 200  # other endpoints are not affected


def test_rate_limiter_table_is_bounded():
    limiter = SlidingWindowRateLimiter(max_per_minute=5, max_clients=100)
    for i in range(1000):
        limiter.allow(f"client-{i}")
    assert len(limiter._buckets) <= 100


def test_metrics_needs_admin_token_when_configured(make_client):
    assert make_client().get("/metrics").status_code == 200  # nothing configured: open, as before
    client = make_client(RICE_API_AUTH_TOKEN=ADMIN)
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 401
    ok = client.get("/metrics", headers={"Authorization": f"Bearer {ADMIN}"})
    assert ok.status_code == 200 and "rice_registered_farms" in ok.text
    assert client.get("/health").status_code == 200


def test_metrics_labels_use_route_templates_not_raw_paths(make_client):
    client = make_client()
    for i in range(5):
        client.get(f"/no/such/path/{i}")
        client.get(f"/api/farms/AP-{i}/status")
    text = client.get("/metrics").text
    assert "/no/such/path" not in text and "AP-3" not in text
    assert 'path="unmatched",status="404"' in text
    assert 'path="/api/farms/{farm_id}/status",status="401"' in text
    assert METRICS is not None


@pytest.mark.parametrize("path", ["/farmer", "/", "/manifest.json"])
def test_security_headers_and_pages_still_served(make_client, path):
    r = make_client().get(path)
    assert r.status_code == 200 and r.headers["x-content-type-options"] == "nosniff"
