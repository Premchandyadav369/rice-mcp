"""The offline suite is offline: keys blanked, real network blocked, swallowed attempts still fail."""

from __future__ import annotations

import socket
from pathlib import Path

import httpx
import pytest

from agridatakit.config import get_settings

pytest_plugins = ["pytester"]

CONFTEST = Path(__file__).parent / "conftest.py"


def test_api_keys_are_blank_and_env_file_is_ignored():
    settings = get_settings()
    assert settings.groq_api_key is None
    assert settings.openweather_api_key is None
    assert settings.data_gov_in_api_key is None
    assert settings.api_auth_token is None
    assert settings.twilio_auth_token is None


def test_data_goes_to_a_throwaway_directory():
    from agridatakit.storage import get_farm_store

    db_path = get_farm_store().db_path.resolve()
    repo_data = (Path(__file__).parent.parent / "data").resolve()
    assert repo_data not in db_path.parents


def test_real_network_calls_are_blocked_here(pytester: pytest.Pytester):
    """Run an inner pytest with the same conftest: a network call fails the test even when the
    code under test catches the exception; local and mocked calls pass."""
    pytester.makeconftest(CONFTEST.read_text())
    pytester.makepyfile(
        test_inner="""
        import socket
        import httpx
        import pytest
        import respx

        def test_swallowed_httpx_call_still_fails():
            try:
                httpx.get("https://api.open-meteo.com/v1/forecast", timeout=2)
            except Exception:
                pass  # connectors with fallbacks do exactly this

        def test_swallowed_raw_socket_still_fails():
            try:
                socket.create_connection(("93.184.216.34", 80), timeout=2)
            except OSError:
                pass

        @respx.mock
        def test_mocked_call_passes():
            respx.get("https://api.open-meteo.com/v1/forecast").mock(return_value=httpx.Response(200, json={}))
            assert httpx.get("https://api.open-meteo.com/v1/forecast").status_code == 200

        def test_localhost_is_allowed():
            srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
            c = socket.create_connection(srv.getsockname(), timeout=2)
            c.close(); srv.close()

        @pytest.mark.live
        def test_live_marker_lifts_the_guard():
            assert socket.socket.connect.__name__ == "connect"
        """
    )
    result = pytester.runpytest_subprocess("-p", "no:cacheprovider", "-W", "ignore")
    outcomes = result.parseoutcomes()
    # each offending test passes its body and then fails at teardown: reported as an error
    assert outcomes.get("passed") == 5, result.stdout.str()
    assert outcomes.get("errors") == 2, result.stdout.str()
    result.stdout.fnmatch_lines(["*Un-mocked network access in an offline test*"])


@pytest.mark.live
def test_live_tests_get_the_real_network_guard_lifted():
    assert socket.socket.connect.__name__ == "connect"
    assert isinstance(httpx.Timeout(1.0), httpx.Timeout)
