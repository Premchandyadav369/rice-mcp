"""Markets workstream: AGMARKNET sync (mocked responses in the real record shape), price store, trends."""

from __future__ import annotations

from datetime import date, timedelta

import httpx
import pytest
import respx
from test_markets_ws_helpers import agmarknet_record, markets_env, store_series  # noqa: F401

from agridatakit.markets.price_store import import_prices_csv, query_prices, store_status
from agridatakit.markets.settings import AGMARKNET_DAILY_RESOURCE_URL
from agridatakit.markets.sync import SyncError, redact, sync_agmarknet
from agridatakit.markets.trends import get_price_trends

pytestmark = pytest.mark.usefixtures("markets_env")

DAY = date(2026, 5, 10)
FAKE_KEY = "test-key-not-real"


def _payload(records: list[dict], total: int, offset: int) -> dict:
    """Envelope fields as data.gov.in returns them (numbers arrive as strings for limit/offset)."""
    return {
        "index_name": "9ef84268-d588-465a-a308-a864a43d0070",
        "title": "Current Daily Price of Various Commodities from Various Markets (Mandi)",
        "status": "ok", "total": total, "count": len(records), "limit": "2", "offset": str(offset),
        "records": records,
    }


ALL = [
    agmarknet_record(DAY, 4100, market="Nuzvid"),
    agmarknet_record(DAY, 4900, market="Vijayawada", district="NTR"),
    agmarknet_record(DAY, 1500, market="Madanapalle", district="Annamayya", commodity="Tomato", variety="Local"),
    agmarknet_record(DAY, 4600, market="Guntur", district="Guntur"),
    {**agmarknet_record(DAY, 0, market="Tenali", district="Guntur")},  # no modal price -> skipped
]


def _paged(request: httpx.Request) -> httpx.Response:
    offset = int(request.url.params["offset"])
    limit = int(request.url.params["limit"])
    assert request.url.params["api-key"] == FAKE_KEY
    assert request.url.params["filters[state.keyword]"] == "Andhra Pradesh"
    return httpx.Response(200, json=_payload(ALL[offset : offset + limit], len(ALL), offset))


@respx.mock
async def test_sync_pages_upserts_and_is_idempotent(monkeypatch):
    monkeypatch.setenv("RICE_MARKETS_SYNC_PAGE_SIZE", "2")
    from agridatakit.markets.settings import get_market_settings

    get_market_settings.cache_clear()
    route = respx.get(AGMARKNET_DAILY_RESOURCE_URL).mock(side_effect=_paged)

    first = await sync_agmarknet(states=["Andhra Pradesh"], api_key=FAKE_KEY)
    assert first["status"] == "ok"
    assert route.call_count == 3  # 2 + 2 + 1 records
    assert (first["fetched"], first["inserted"], first["skipped"]) == (5, 4, 1)

    rows = {r["market"]: r for r in query_prices("Mango")}
    assert sorted(rows) == ["Guntur", "Nuzvid", "Vijayawada"]
    assert rows["Nuzvid"]["arrival_date"] == "2026-05-10"  # dd/mm/yyyy converted to ISO
    assert rows["Nuzvid"]["modal_price"] == 4100 and rows["Nuzvid"]["last_fetched_at"].endswith("Z")

    second = await sync_agmarknet(states=["Andhra Pradesh"], api_key=FAKE_KEY)
    assert (second["inserted"], second["updated"], second["unchanged"]) == (0, 0, 4)
    status = store_status()
    assert status["rows"] == 4 and status["latest_arrival_date"] == "2026-05-10"
    assert status["last_sync_run"]["status"] == "ok" and status["last_sync_run"]["finished_at"]


@respx.mock
async def test_sync_records_a_revised_price_as_updated():
    day_rows = [agmarknet_record(DAY, 4100)]
    respx.get(AGMARKNET_DAILY_RESOURCE_URL).mock(side_effect=lambda r: httpx.Response(200, json=_payload(day_rows, 1, 0)))
    await sync_agmarknet(states=["Andhra Pradesh"], api_key=FAKE_KEY)
    day_rows[0] = agmarknet_record(DAY, 4250)
    again = await sync_agmarknet(states=["Andhra Pradesh"], api_key=FAKE_KEY)
    assert (again["inserted"], again["updated"]) == (0, 1)
    assert query_prices("Mango")[0]["modal_price"] == 4250


@respx.mock
async def test_sync_retries_then_succeeds_and_never_leaks_the_key():
    calls = {"n": 0}

    def flaky(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("connection refused", request=request)
        if calls["n"] == 2:
            return httpx.Response(503)
        return httpx.Response(200, json=_payload([agmarknet_record(DAY, 4100)], 1, 0))

    respx.get(AGMARKNET_DAILY_RESOURCE_URL).mock(side_effect=flaky)
    slept: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        slept.append(seconds)

    result = await sync_agmarknet(states=["Andhra Pradesh"], api_key=FAKE_KEY, sleep=fake_sleep)
    assert result["status"] == "ok" and result["requests"] == 3 and len(slept) == 2
    assert FAKE_KEY not in str(result)


@respx.mock
async def test_sync_failure_is_recorded_without_the_key_and_other_states_continue():
    def by_state(request: httpx.Request) -> httpx.Response:
        if request.url.params["filters[state.keyword]"] == "Telangana":
            return httpx.Response(403, text=f"Key not authorised api-key={FAKE_KEY}")
        return httpx.Response(200, json=_payload([agmarknet_record(DAY, 4100)], 1, 0))

    route = respx.get(AGMARKNET_DAILY_RESOURCE_URL).mock(side_effect=by_state)
    result = await sync_agmarknet(states=["Telangana", "Andhra Pradesh"], api_key=FAKE_KEY)
    assert result["status"] == "partial" and result["inserted"] == 1
    assert route.call_count == 2  # the 403 is not retried
    assert "Telangana" in result["errors"][0] and FAKE_KEY not in str(result)
    assert FAKE_KEY not in (store_status()["last_sync_run"]["error"] or "")


async def test_sync_without_key_fails_clearly():
    with pytest.raises(SyncError, match="DATA_GOV_IN_API_KEY"):
        await sync_agmarknet(states=["Andhra Pradesh"])


@respx.mock
async def test_sync_drops_rows_of_other_states_if_the_filter_is_ignored():
    rows = [agmarknet_record(DAY, 4100), agmarknet_record(DAY, 5000, state="Punjab", market="Ludhiana", district="Ludhiana")]
    respx.get(AGMARKNET_DAILY_RESOURCE_URL).mock(return_value=httpx.Response(200, json=_payload(rows, 2, 0)))
    result = await sync_agmarknet(states=["Andhra Pradesh"], api_key=FAKE_KEY)
    assert (result["inserted"], result["skipped"]) == (1, 1)


def test_redact_removes_key_from_urls():
    assert redact("GET https://api.data.gov.in/x?api-key=abc123&format=json") == (
        "GET https://api.data.gov.in/x?api-key=REDACTED&format=json"
    )


def test_import_prices_csv_backfills_and_requires_a_source(tmp_path):
    path = tmp_path / "history.csv"
    path.write_text(
        "State,District,Market,Commodity,Variety,Grade,Arrival_Date,Min_Price,Max_Price,Modal_Price\n"
        "Andhra Pradesh,Eluru,Nuzvid,Mango,Banganapalli,FAQ,01/05/2026,3000,4500,4000\n"
        "Andhra Pradesh,Eluru,Nuzvid,Mango,Banganapalli,FAQ,not-a-date,3000,4500,4000\n"
    )
    with pytest.raises(ValueError, match="source"):
        import_prices_csv(path, source=" ")
    counts = import_prices_csv(path, source="unit test file")
    assert (counts["inserted"], counts["skipped"]) == (1, 1)
    assert query_prices("mango")[0]["source"] == "csv:unit test file"


# ---------------------------------------------------------------- trends


def test_trends_say_so_when_nothing_is_stored():
    env = get_price_trends("Mango", market="Nuzvid")
    assert env.status == "partial" and env.data["has_history"] is False
    assert env.data["markets"] == [] and "No stored price history" in env.data["message"]
    assert env.confidence.score == 0.0


def test_trends_suggest_the_stored_name_instead_of_guessing():
    store_series(DAY, [900.0], commodity="Mango (Raw-Ripe)")
    env = get_price_trends("Mango")
    assert env.data["has_history"] is False
    assert env.data["similar_commodities_in_store"] == ["Mango (Raw-Ripe)"]


def test_trends_latest_change_and_volatility():
    # 40 consecutive days rising by 10 a day: 4000 ... 4390
    store_series(DAY, [4000.0 + 10 * i for i in range(40)])
    last = DAY + timedelta(days=39)
    env = get_price_trends("mango", market="nuzvid", today=last + timedelta(days=1))
    assert env.status == "ok"
    t = env.data["markets"][0]
    assert t["latest"] == {
        "arrival_date": last.isoformat(), "days_old": 1, "modal_price_inr_per_qtl": 4390.0,
        "min_price_inr_per_qtl": 4090.0, "max_price_inr_per_qtl": 4790.0, "fetched_at": t["latest"]["fetched_at"],
    }
    assert t["change_7d"]["change_inr_per_qtl"] == 70.0
    assert t["change_7d"]["compared_with_date"] == (last - timedelta(days=7)).isoformat()
    assert t["change_30d"]["change_inr_per_qtl"] == 300.0
    assert t["change_30d"]["change_pct"] == round(300 / 4090 * 100, 2)
    vol = t["volatility_30d"]
    assert vol["available"] and vol["observations"] == 30 and vol["min_inr_per_qtl"] == 4100.0
    assert t["seasonal"]["available"] is False and "365" in t["seasonal"]["reason"]


def test_trends_do_not_invent_changes_across_gaps():
    store_series(DAY, [4000.0, 4010.0, 4020.0])
    t = get_price_trends("Mango", today=DAY + timedelta(days=10)).data["markets"][0]
    assert t["change_7d"]["available"] is False and t["change_30d"]["available"] is False
    assert t["volatility_30d"]["available"] is False
    assert t["naive_baseline"]["historical_error"]["available"] is False
    warnings = get_price_trends("Mango", today=DAY + timedelta(days=10)).warnings
    assert any("more than 3 days old" in w for w in warnings)


def test_naive_baseline_error_is_measured_on_stored_data_and_labelled():
    # Price rises 10 a day, so "last value" is wrong by exactly 70 at a 7-day horizon.
    store_series(DAY, [4000.0 + 10 * i for i in range(40)])
    base = get_price_trends("Mango", horizon_days=7).data["markets"][0]["naive_baseline"]
    assert "NOT a price forecast" in base["what_this_is"]
    assert base["baselines_inr_per_qtl"]["last_value"] == 4390.0
    assert base["baselines_inr_per_qtl"]["moving_average_7d"] == 4360.0
    err = base["historical_error"]
    assert err["available"] and err["pairs_tested"] == 33
    assert err["last_value"]["mean_abs_error_inr_per_qtl"] == 70.0


def test_seasonal_pattern_only_with_a_year_of_data():
    start = date(2025, 1, 1)
    prices = [3000.0 + (2000.0 if (start + timedelta(days=i)).month == 6 else 0.0) for i in range(400)]
    store_series(start, prices)
    seasonal = get_price_trends("Mango").data["markets"][0]["seasonal"]
    assert seasonal["available"] and seasonal["typically_highest_month"] == "June"
    assert seasonal["years_covered"] == [2025, 2026]
    assert "not a reliable seasonal pattern" in seasonal["note"]


def test_varieties_are_flagged_when_averaged():
    store_series(DAY, [4000.0], variety="Banganapalli")
    store_series(DAY, [3000.0], variety="Totapuri")
    env = get_price_trends("Mango")
    t = env.data["markets"][0]
    assert t["latest"]["modal_price_inr_per_qtl"] == 3500.0
    assert t["varieties_included"] == ["Banganapalli", "Totapuri"]
    assert any("variety=" in w for w in env.warnings)
    only = get_price_trends("Mango", variety="Totapuri").data["markets"][0]
    assert only["latest"]["modal_price_inr_per_qtl"] == 3000.0
