"""Markets workstream: load sharing and the directories (bundled official lists, CSV import)."""

from __future__ import annotations

from datetime import date

import pytest
from test_markets_ws_helpers import markets_env  # noqa: F401

from agridatakit.markets import (
    cancel_load,
    find_compatible_loads,
    import_directory_csv,
    post_load,
    search_directory,
    split_truck_cost,
)
from agridatakit.markets.directory import directory_sources, ensure_bundled_directories
from agridatakit.markets.settings import get_market_settings

pytestmark = pytest.mark.usefixtures("markets_env")

TODAY = date(2026, 5, 10)


def _post(name: str, lat: float, lon: float, dest: str = "Vijayawada Nunna Mango Yard", day: str = "2026-05-12",
          qtl: float = 20.0, commodity: str = "Mango", **kw) -> dict:
    return post_load(name, lat, lon, dest, day, qtl, commodity, today=TODAY, **kw)


# ---------------------------------------------------------------- load sharing


def test_matching_by_destination_radius_and_date():
    mine = _post("Nuzvid", 16.788, 80.846)
    near = _post("Agiripalli", 16.68, 80.78, dest="vijayawada  nunna mango-yard", qtl=30, contact="98xxxxxx01", share_contact=True)
    next_day = _post("Musunuru", 16.83, 80.93, day="2026-05-13", commodity="Banana", contact="private", share_contact=False)
    _post("Tiruvuru", 17.11, 80.61)                       # ~44 km away: outside 25 km
    _post("Nuzvid east", 16.79, 80.85, day="2026-05-15")   # 3 days later: outside the window
    _post("Nuzvid west", 16.78, 80.84, dest="Guntur")     # other market
    cancelled = _post("Nuzvid south", 16.78, 80.85)
    assert cancel_load(cancelled["load_id"], "wrong-token") is False
    assert cancel_load(cancelled["load_id"], cancelled["owner_token"]) is True

    result = find_compatible_loads(mine["load_id"])
    assert [m["load_id"] for m in result["matches"]] == [near["load_id"], next_day["load_id"]]
    first, second = result["matches"]
    assert first["days_apart"] == 0 and first["same_commodity"] is True and first["contact"] == "98xxxxxx01"
    assert second["days_apart"] == 1 and second["same_commodity"] is False
    assert second["contact"] is None  # contact given but not shared
    assert result["combined_quantity_qtl"] == 70.0
    assert "owner_token" not in first and "owner_token_sha256" not in first

    only_same = find_compatible_loads(mine["load_id"], same_commodity_only=True)
    assert [m["load_id"] for m in only_same["matches"]] == [near["load_id"]]
    wide = find_compatible_loads(mine["load_id"], radius_km=60, date_window_days=3)
    assert len(wide["matches"]) == 4


def test_old_loads_are_deleted_when_a_new_one_is_posted():
    from datetime import timedelta

    from agridatakit.markets.load_sharing import get_load

    old = _post("Nuzvid", 16.788, 80.846, contact="someone", share_contact=True)
    assert get_load(old["load_id"]) is not None
    post_load("Nuzvid", 16.788, 80.846, "Vijayawada", "2026-07-01", 10, "Mango", today=TODAY + timedelta(days=45))
    assert get_load(old["load_id"]) is None  # 30 days after its date, the post and its contact are gone


def test_post_load_validation():
    with pytest.raises(ValueError, match="past"):
        _post("Nuzvid", 16.788, 80.846, day="2026-05-01")
    with pytest.raises(ValueError, match="ISO date"):
        _post("Nuzvid", 16.788, 80.846, day="12/05/2026")
    with pytest.raises(ValueError, match="quantity"):
        _post("Nuzvid", 16.788, 80.846, qtl=0)
    with pytest.raises(ValueError, match="share_contact"):
        _post("Nuzvid", 16.788, 80.846, share_contact=True)
    with pytest.raises(ValueError, match="not found"):
        find_compatible_loads("nope")


def test_cost_split_by_weight_adds_up():
    split = split_truck_cost({"a": 20, "b": 30, "c": 50}, truck_cost_inr=10000, truck_capacity_qtl=90)
    assert [s["cost_share_inr"] for s in split["shares"]] == [2000, 3000, 5000]
    assert split["fits_in_one_truck"] is False
    odd = split_truck_cost({"a": 1, "b": 1, "c": 1}, truck_cost_inr=1000)
    assert sorted(s["cost_share_inr"] for s in odd["shares"]) == [333, 333, 334]
    assert sum(s["cost_share_inr"] for s in odd["shares"]) == 1000
    no_quote = split_truck_cost({"a": 25, "b": 75})
    assert [s["share_pct"] for s in no_quote["shares"]] == [25.0, 75.0]
    assert "cost_share_inr" not in no_quote["shares"][0]
    with pytest.raises(ValueError):
        split_truck_cost({"a": 0})


# ---------------------------------------------------------------- directories


def test_bundled_official_lists_load_once_with_source_and_date():
    assert sorted(ensure_bundled_directories()) == [
        "apeda_pack_houses_2026-12-05.csv", "nhb_cold_storages_andhra_pradesh_2026-12-05.csv",
    ]
    assert ensure_bundled_directories() == []  # second call imports nothing
    sources = {s["kind"]: s for s in directory_sources()}
    assert sources["pack_house"]["entries"] == 202 and sources["cold_storage"]["entries"] == 215
    assert sources["pack_house"]["source_url"] == "https://agriexchange.apeda.gov.in/AgriDirectory/SProvider"
    assert sources["cold_storage"]["source_url"].startswith("https://www.nhb.gov.in/")
    assert {s["source_date"] for s in sources.values()} == {"2026-12-05"}
    assert set(sources) == {"pack_house", "cold_storage"}  # no processors or buyers are bundled


def test_directory_search_filters_and_flags():
    env = search_directory(kind="pack_house", state="andhra pradesh", product="mango", today=date(2026, 12, 5))
    names = [e["name"] for e in env.data["entries"]]
    assert "A.P. AGRO INTEGRATED PACK HOUSE & VHT SYSTEM" in names and env.data["matches"] == 5
    for e in env.data["entries"]:
        assert e["source_url"] and e["source_date"] == "2026-12-05" and e["entry_id"].startswith("APEDA/FFV/PH/")
        assert e["phone"] == "" and e["latitude"] is None
    assert env.provenance.data_mode == "curated_dataset"
    assert any("not a recommendation" in x for x in env.limitations)
    assert any("processors or buyers" in x for x in env.limitations)

    later = search_directory(kind="pack_house", state="Andhra Pradesh", today=date(2027, 6, 1))
    assert any(e["certificate_expired"] for e in later.data["entries"])
    assert any("valid-until" in w for w in later.warnings)

    cold = search_directory(kind="cold_storage", district="Guntur", limit=5)
    assert cold.data["matches"] > 5 and cold.data["truncated"] and len(cold.data["entries"]) == 5
    assert any("pre-dates the 2014" in x for x in cold.limitations)
    assert search_directory(kind="cold_storage", pincode="522").data["matches"] > 0

    near = search_directory(kind="cold_storage", near_latitude=16.5, near_longitude=80.6, radius_km=50)
    assert near.data["matches"] == 0 and any("no coordinates" in w for w in near.warnings)
    with pytest.raises(ValueError):
        search_directory(kind="warehouse")


def test_import_refuses_entries_without_a_source(tmp_path, monkeypatch):
    monkeypatch.setenv("RICE_MARKETS_LOAD_BUNDLED_DIRECTORIES", "0")
    get_market_settings.cache_clear()
    empty = search_directory()
    assert empty.data["matches"] == 0 and any("empty" in w for w in empty.warnings)

    path = tmp_path / "list.csv"
    path.write_text("entry_id,name,address,state,latitude,longitude\nX1,Test Unit (unit test row),Somewhere,Andhra Pradesh,16.5,80.6\n")
    with pytest.raises(ValueError, match="cite its source"):
        import_directory_csv(path, kind="processor")
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        import_directory_csv(path, kind="processor", source_name="Test list", source_url="https://example.org/list", source_date="5 Dec")
    assert search_directory().data["matches"] == 0  # nothing was written by the failed imports

    done = import_directory_csv(
        path, kind="processor", source_name="Test list", source_url="https://example.org/list", source_date="2026-12-01"
    )
    assert done["imported"] == 1
    found = search_directory(kind="processor", near_latitude=16.5, near_longitude=80.7, radius_km=20)
    assert found.data["matches"] == 1 and found.data["entries"][0]["distance_km_straight_line"] < 20
    assert found.provenance.source_urls == ["https://example.org/list"]
