"""Shared test setup: non-live tests are really offline.

For every test not marked ``live``:
- no ``.env`` is read and all API keys are unset, so no connector thinks it may call out;
- data (farm DB, cache DB) goes to a throw-away directory, never the repo's ``data/``;
- any attempt to open a network connection or resolve a non-local host name is blocked AND
  recorded, and the test fails at teardown even if the code under test swallowed the error.

Tests marked ``live`` get the real environment back (``.env`` and exported keys).
"""

from __future__ import annotations

import os
import socket
import tempfile

import pytest

API_KEY_VARS = (
    "DATA_GOV_IN_API_KEY",
    "OPENWEATHER_API_KEY",
    "GROQ_API_KEY",
    "IMD_API_KEY",
    "RICE_API_AUTH_TOKEN",
    "TWILIO_AUTH_TOKEN",
    "TWILIO_ACCOUNT_SID",
    "META_APP_SECRET",
    "META_WHATSAPP_TOKEN",
    "META_PHONE_NUMBER_ID",
    "RICE_PUBLIC_BASE_URL",
    "RICE_WHATSAPP_ALLOW_UNSIGNED",
    "RICE_MCP_HTTP_FARM_TOOLS",
    "RICE_TRUSTED_PROXY_COUNT",
    "RICE_OPEN_FARM_REGISTRATION",
    "RICE_RATE_LIMIT_PER_MIN",
    "RICE_LLM_RATE_LIMIT_PER_MIN",
    "WHATSAPP_VERIFY_TOKEN",
)

# Applied at import time, before any test module imports the app (which reads settings).
_ORIGINAL_ENV = {k: os.environ.get(k) for k in (*API_KEY_VARS, "RICE_ENV_FILE", "RICE_DATA_DIR")}
_TEST_DATA_DIR = tempfile.mkdtemp(prefix="rice-test-data-")
for _key in API_KEY_VARS:
    os.environ.pop(_key, None)
os.environ["RICE_ENV_FILE"] = ""
os.environ["RICE_DATA_DIR"] = _TEST_DATA_DIR

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "testserver", ""}

_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex
_real_getaddrinfo = socket.getaddrinfo


class NetworkBlockedError(OSError):
    """Raised instead of opening a connection in an offline test."""


def _is_local(host: object) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "ignore")
    host = str(host)
    return host in _LOCAL_HOSTS or host.startswith("127.")


def _reset_app_state() -> None:
    from agridatakit import cache, storage
    from agridatakit.config import get_settings

    get_settings.cache_clear()
    storage._STORE = None
    cache._GLOBAL_CACHE = None
    from rice_mcp import ops, whatsapp

    ops.RATE_LIMITER.reset()
    ops.LLM_RATE_LIMITER.reset()
    whatsapp.WHATSAPP_LLM_LIMITER.reset()
    whatsapp.SEEN_MESSAGE_IDS.clear()


@pytest.fixture(autouse=True)
def _forget_agmarknet_failure():
    """The AGMARKNET connector remembers a network failure for 10 minutes; not across tests."""
    from agridatakit.connectors import agmarknet

    agmarknet.reset_live_failure()
    yield
    agmarknet.reset_live_failure()


@pytest.fixture(autouse=True)
def offline_unless_live(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch):
    if request.node.get_closest_marker("live") is not None:
        for key, value in _ORIGINAL_ENV.items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, value)
        _reset_app_state()
        yield
        _reset_app_state()
        return

    _reset_app_state()
    attempts: list[str] = []

    af_unix = getattr(socket, "AF_UNIX", None)

    def guarded_connect(sock: socket.socket, address, *args, **kwargs):
        if (af_unix is not None and sock.family == af_unix) or _is_local(
            address[0] if isinstance(address, tuple) else None
        ):
            return _real_connect(sock, address, *args, **kwargs)
        attempts.append(f"connect {address!r}")
        raise NetworkBlockedError(f"Offline test tried to connect to {address!r}")

    def guarded_connect_ex(sock: socket.socket, address, *args, **kwargs):
        if (af_unix is not None and sock.family == af_unix) or _is_local(
            address[0] if isinstance(address, tuple) else None
        ):
            return _real_connect_ex(sock, address, *args, **kwargs)
        attempts.append(f"connect {address!r}")
        raise NetworkBlockedError(f"Offline test tried to connect to {address!r}")

    def guarded_getaddrinfo(host, *args, **kwargs):
        if _is_local(host):
            return _real_getaddrinfo(host, *args, **kwargs)
        attempts.append(f"resolve {host!r}")
        raise NetworkBlockedError(f"Offline test tried to resolve {host!r}")

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
    yield
    if attempts:
        pytest.fail(
            "Un-mocked network access in an offline test (mock it with respx or mark the test "
            f"`live`): {sorted(set(attempts))}",
            pytrace=False,
        )


@pytest.fixture()
def make_client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """Factory for a TestClient on a fresh app with its own DBs: `make_client(RICE_X="1", ...)`."""
    from fastapi.testclient import TestClient

    def _make(**env: str):
        monkeypatch.setenv("RICE_FARM_DB_PATH", str(tmp_path / "farms.db"))
        monkeypatch.setenv("RICE_CACHE_DB_PATH", str(tmp_path / "cache.db"))
        for key, value in env.items():
            monkeypatch.setenv(key, str(value))
        _reset_app_state()
        from rice_mcp.web import create_web_app

        return TestClient(create_web_app())

    yield _make
    _reset_app_state()


@pytest.fixture()
def forecast_payload() -> dict:
    """A small Open-Meteo forecast response (3-day ET0 = 18 mm) for respx mocks."""
    return {
        "latitude": 16.788,
        "longitude": 80.846,
        "timezone": "Asia/Kolkata",
        "current": {
            "time": "2026-04-10T10:00",
            "temperature_2m": 33.0,
            "relative_humidity_2m": 52.0,
            "precipitation": 0.0,
            "wind_speed_10m": 8.0,
            "weather_code": 0,
        },
        "daily": {
            "time": ["2026-04-10", "2026-04-11", "2026-04-12", "2026-04-13", "2026-04-14"],
            "temperature_2m_max": [35.0] * 5,
            "temperature_2m_min": [23.0] * 5,
            "precipitation_sum": [0.0] * 5,
            "et0_fao_evapotranspiration": [6.0] * 5,
            "wind_speed_10m_max": [12.0] * 5,
            "weather_code": [0] * 5,
        },
        "hourly": {"soil_moisture_0_to_1cm": [0.21]},
    }
