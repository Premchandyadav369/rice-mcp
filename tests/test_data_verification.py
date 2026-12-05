"""Workstream D: curated data carries honest verification records, and tools pass them on."""

from __future__ import annotations

import asyncio

import pytest

from agridatakit.connectors.agmarknet import fetch_mandi_prices
from agridatakit.datasets.crops import (
    CROP_BY_ID,
    CROP_FIELD_GROUPS,
    CROP_FIELD_VERIFICATION,
    CROP_PROFILES,
)
from agridatakit.datasets.mandis import (
    ILLUSTRATIVE_PLACEHOLDER_MANDI_RECORDS,
    MANDI_VERIFICATION,
    PLACEHOLDER_PRICE_WARNING,
)
from agridatakit.datasets.msp import (
    FERTILIZER_PRICE_50KG_INR,
    FERTILIZER_PRICE_VERIFICATION,
    MSP_BY_ID,
    MSP_RECORDS,
    MSP_VERIFICATION,
    find_msp,
)
from agridatakit.datasets.pesticides import PESTICIDE_BY_NAME, PESTICIDE_RULES, build_scan_table
from agridatakit.datasets.schemes import SCHEME_VERIFICATION, SCHEMES_DATASET
from agridatakit.datasets.verification import (
    CHECKED_ON,
    DATASETS,
    SOURCES,
    dataset_trust,
    trust_note,
    verification_for,
)
from agridatakit.guardrails import HAZARDOUS_OR_BANNED_CHEMICALS, scan_chemical_safety
from agridatakit.intelligence.economics import calculate_farm_profit
from agridatakit.intelligence.fertilizer import FERTILIZER_MRP_50KG_INR, calculate_fertilizer
from agridatakit.intelligence.schemes import find_schemes


# ---------------------------------------------------------------- records exist and are honest
def test_every_row_of_every_dataset_has_a_record():
    trust = dataset_trust()
    assert set(trust) == set(DATASETS)
    assert trust["crops"]["rows"] == len(CROP_PROFILES) == 20
    assert trust["schemes"]["rows"] == len(SCHEMES_DATASET) == 11
    assert trust["pesticides"]["rows"] == len(PESTICIDE_RULES)
    assert trust["msp"]["rows"] == len(MSP_RECORDS)
    assert trust["mandi_placeholders"]["rows"] == len(ILLUSTRATIVE_PLACEHOLDER_MANDI_RECORDS)
    for name, t in trust.items():
        assert t["verified"] + t["partly_verified"] + t["unverified"] == t["rows"], name
    assert set(SCHEME_VERIFICATION) == {s.scheme_id for s in SCHEMES_DATASET}
    for cid in CROP_BY_ID:
        assert set(CROP_FIELD_VERIFICATION[cid]) == set(CROP_FIELD_GROUPS)


def test_no_record_is_verified_without_a_fetched_source():
    records = []
    for per_crop in CROP_FIELD_VERIFICATION.values():
        records += list(per_crop.values())
    records += list(SCHEME_VERIFICATION.values()) + list(MSP_VERIFICATION.values())
    records += list(FERTILIZER_PRICE_VERIFICATION.values()) + [p.verification for p in PESTICIDE_RULES]
    known_urls = {url for _title, url, _how in SOURCES.values()}
    for rec in records:
        if rec.status in ("verified", "partly_verified"):
            assert rec.sources, rec.note
            assert rec.checked_on == CHECKED_ON
            assert rec.note
        assert set(rec.sources) <= known_urls


def test_the_dataset_does_not_claim_more_than_it_checked():
    crops = dataset_trust("crops")
    # No crop row is fully verified, and most field groups are still unverified: the code must say so.
    assert crops["verified"] == 0
    groups = crops["crop_field_groups"]
    assert groups["field_groups"] == 200
    assert groups["unverified"] > groups["verified"] + groups["partly_verified"]
    for cid in CROP_BY_ID:
        for field in ("cost", "shelf_life", "spoilage_rate"):
            assert verification_for("crops", cid, field).status == "unverified"


def test_unknown_rows_are_unverified_not_errors():
    assert verification_for("crops", "dragonfruit", "fertilizer_dose").status == "unverified"
    assert verification_for("schemes", "no-such-scheme").status == "unverified"
    assert verification_for("no-such-dataset", "x").status == "unverified"
    assert "UNVERIFIED" in trust_note("crops", "banana", "fertilizer_dose")


# ---------------------------------------------------------------- corrected values match the sources
@pytest.mark.parametrize(
    ("crop_id", "npk"),
    [
        ("paddy", (80, 60, 40)),  # ANGRAU kharif
        ("groundnut", (20, 40, 50)),
        ("chilli", (300, 60, 120)),  # ANGRAU irrigated
        ("cotton", (150, 60, 60)),  # ANGRAU hybrids + 25% N for Bt
        ("tomato", (100, 50, 50)),
        ("red_gram", (20, 50, 0)),
        ("black_gram", (20, 50, 0)),
        ("green_gram", (20, 50, 0)),
        ("onion", (100, 50, 60)),
        ("soybean", (30, 60, 40)),
        ("chickpea", (20, 50, 0)),
        ("sugarcane", (225, 100, 120)),
    ],
)
def test_fertilizer_doses_checked_against_angrau(crop_id, npk):
    dose = CROP_BY_ID[crop_id].recommended_npk_kg_per_ha
    assert (dose["N"], dose["P2O5"], dose["K2O"]) == npk
    assert verification_for("crops", crop_id, "fertilizer_dose").status in ("verified", "partly_verified")


def test_orchard_and_plantation_doses_are_flagged():
    mango = verification_for("crops", "mango", "fertilizer_dose")
    assert mango.status == "partly_verified" and "PER TREE" in mango.note
    banana = verification_for("crops", "banana", "fertilizer_dose")
    assert banana.status == "unverified" and "PER PLANT" in banana.note


def test_kc_values_match_fao56_table12():
    # (Kc ini, Kc mid, Kc end) or ranges from FAO-56 Table 12
    fao = {
        "paddy": (1.05, 1.20, (0.60, 0.90)),
        "groundnut": (0.40, 1.15, (0.60, 0.60)),
        "cotton": (0.35, (1.15, 1.20), (0.50, 0.70)),
        "tomato": (0.60, 1.15, (0.70, 0.90)),
        "maize": (0.30, 1.20, (0.35, 0.60)),
        "banana": (0.50, 1.10, (1.00, 1.00)),
        "onion": (0.70, 1.05, (0.75, 0.75)),
        "sugarcane": (0.40, 1.25, (0.75, 0.75)),
        "chickpea": (0.40, 1.00, (0.35, 0.35)),
        "soybean": (0.40, 1.15, (0.50, 0.50)),
        "potato": (0.50, 1.15, (0.75, 0.75)),
        "green_gram": (0.40, 1.05, (0.35, 0.60)),
        "mustard": (0.35, (1.00, 1.15), (0.35, 0.35)),
    }
    for cid, (ini, mid, end) in fao.items():
        kc = CROP_BY_ID[cid].kc_stages
        assert kc["initial"] == pytest.approx(ini), cid
        lo, hi = mid if isinstance(mid, tuple) else (mid, mid)
        assert lo <= kc["mid"] <= hi, cid
        assert end[0] <= kc["late"] <= end[1], cid
        assert verification_for("crops", cid, "kc").status == "verified", cid
    for cid in ("mango", "turmeric", "coconut"):  # not in Table 12
        assert verification_for("crops", cid, "kc").status == "unverified"


def test_msp_dataset_and_reference_prices():
    assert MSP_BY_ID["paddy-common"].msp_inr_per_qtl == 2441
    assert MSP_BY_ID["paddy-grade-a"].msp_inr_per_qtl == 2461
    assert MSP_BY_ID["cotton-long-staple"].msp_inr_per_qtl == 8667
    assert MSP_BY_ID["wheat"].msp_inr_per_qtl == 2610 and MSP_BY_ID["wheat"].marketing_season == "RMS 2027-28"
    assert len([m for m in MSP_RECORDS if m.season == "kharif"]) == 17  # 14 crops, 3 with two varieties
    assert len([m for m in MSP_RECORDS if m.season == "rabi"]) == 6
    assert all(m.msp_inr_per_qtl > m.previous_msp_inr_per_qtl for m in MSP_RECORDS)
    assert find_msp("mango") is None and find_msp("chilli") is None
    # Every MSP crop's reference price is its MSP and says so; non-MSP crops stay unverified.
    for crop in CROP_PROFILES:
        rec = verification_for("crops", crop.crop_id, "reference_price")
        msp = find_msp(crop.crop_id)
        if msp is None:
            assert rec.status == "unverified", crop.crop_id
        else:
            assert crop.reference_price_inr_per_qtl == msp.msp_inr_per_qtl, crop.crop_id
            assert rec.status == "verified" and "not a market price" in rec.note


def test_fertilizer_prices_from_lok_sabha_replies():
    assert FERTILIZER_MRP_50KG_INR is FERTILIZER_PRICE_50KG_INR
    assert FERTILIZER_PRICE_50KG_INR["Urea (46% N)"] == pytest.approx(242 / 45 * 50, abs=0.5)
    assert FERTILIZER_PRICE_50KG_INR["DAP (18% N, 46% P2O5)"] == 1350.0
    assert FERTILIZER_PRICE_50KG_INR["MOP (60% K2O)"] == 1700.0
    assert FERTILIZER_PRICE_VERIFICATION["SSP (16% P2O5, 11% S)"].status == "partly_verified"


# ---------------------------------------------------------------- pesticides
def test_pesticide_table_follows_the_official_list():
    assert PESTICIDE_BY_NAME["Endosulfan"].legal_status == "banned"
    assert PESTICIDE_BY_NAME["Phorate"].legal_status == "banned"
    assert PESTICIDE_BY_NAME["Monocrotophos"].legal_status == "restricted"
    assert "vegetables" in PESTICIDE_BY_NAME["Monocrotophos"].rule
    # Corrections of the earlier hand-written table:
    assert PESTICIDE_BY_NAME["Carbofuran"].legal_status == "restricted"
    assert "3%" in PESTICIDE_BY_NAME["Carbofuran"].rule
    assert PESTICIDE_BY_NAME["Paraquat"].legal_status == "registered_high_hazard"
    assert "NOT banned" in PESTICIDE_BY_NAME["Paraquat"].rule
    # 2023 notification entries the earlier table lacked:
    for name in ("Dicofol", "Dinocap", "Methomyl"):
        assert PESTICIDE_BY_NAME[name].legal_status == "banned"
    assert "tomato" in PESTICIDE_BY_NAME["Malathion"].rule and "mango" in PESTICIDE_BY_NAME["Malathion"].rule
    assert "groundnut" in PESTICIDE_BY_NAME["Oxyfluorfen"].rule


def test_scanner_uses_the_table_and_gives_one_alert_per_chemical():
    table = build_scan_table()
    assert table == HAZARDOUS_OR_BANNED_CHEMICALS
    terms = list(table)
    assert not [(a, b) for a in terms for b in terms if a != b and a in b]
    assert len(scan_chemical_safety("Apply Phorate and Monocrotophos")) == 2
    assert len(scan_chemical_safety("spray methyl parathion")) == 1
    assert len(scan_chemical_safety("dust with carbaryl 50 WP")) == 1
    assert scan_chemical_safety("Use neem oil and Trichoderma") == []
    (paraquat,) = scan_chemical_safety("can I use paraquat?")
    assert "NOT banned" in paraquat


# ---------------------------------------------------------------- tools pass the status on
def test_fertilizer_tool_reports_dose_status():
    banana = calculate_fertilizer(crop="banana", area_acres=1.0)
    assert banana.confidence.level == "low"
    assert any("UNVERIFIED" in x and "PER PLANT" in x for x in banana.limitations)
    assert "unverified" in banana.provenance.freshness
    mango = calculate_fertilizer(crop="mango", area_acres=1.0)
    assert any("PARTLY VERIFIED" in x and "PER TREE" in x for x in mango.limitations)
    assert mango.confidence.level == "medium"
    tomato = calculate_fertilizer(crop="tomato", area_acres=1.0, soil_n_kg_ha=300, soil_p_kg_ha=15, soil_k_kg_ha=200)
    assert tomato.confidence.level == "high"
    assert "fertilizer dose: verified" in tomato.provenance.freshness
    assert tomato.provenance.source_urls == verification_for("crops", "tomato", "fertilizer_dose").sources
    # groundnut uses SSP, whose price is only partly verified
    gnut = calculate_fertilizer(crop="groundnut", area_acres=1.0)
    assert any(x.startswith("Price of SSP: partly verified") for x in gnut.limitations)


def test_profit_tool_says_costs_are_unverified():
    env = calculate_farm_profit(crop="paddy", area_acres=1.0)
    assert env.confidence.level == "low"
    assert any(x.startswith("cost for Paddy") and "UNVERIFIED" in x for x in env.limitations)
    assert "cost: unverified" in env.provenance.freshness
    assert "reference price: verified" in env.provenance.freshness
    own = calculate_farm_profit(crop="paddy", area_acres=1.0, custom_cost_inr_per_acre=30000, expected_price_inr_per_qtl=2500)
    assert not any(x.startswith("cost for Paddy") for x in own.limitations)


def test_scheme_tool_reports_scheme_status():
    env = find_schemes(state="Andhra Pradesh")
    text = " ".join(env.limitations)
    assert "APMIP: PARTLY VERIFIED" in text
    assert "documents_required" in text
    assert "verified" in env.provenance.freshness
    assert env.confidence.level == "medium"
    urls = {s.official_url for s in SCHEMES_DATASET}
    assert "https://apmip.ap.gov.in/" not in urls  # host has no DNS record
    assert "https://annadathasukhibhava.ap.gov.in/" in urls


# ---------------------------------------------------------------- placeholder mandi prices
def test_mandi_prices_are_labelled_placeholders_everywhere(monkeypatch):
    monkeypatch.setenv("DATA_GOV_IN_API_KEY", "")
    from agridatakit.config import get_settings

    get_settings.cache_clear()
    try:
        assert all(r.status == "unverified" for r in MANDI_VERIFICATION.values())
        assert all("INVENTED" in r.note for r in MANDI_VERIFICATION.values())
        assert all("placeholder" in r.arrival_date for r in ILLUSTRATIVE_PLACEHOLDER_MANDI_RECORDS)
        env = asyncio.run(fetch_mandi_prices(commodity="Mango", state="Andhra Pradesh"))
        if env.provenance.data_mode != "reference_fallback":  # a live key is configured and reachable
            pytest.skip("live AGMARKNET answered")
        assert env.confidence.level == "low" and env.confidence.score <= 0.2
        assert "ILLUSTRATIVE PLACEHOLDER" in env.provenance.source
        assert env.provenance.source_urls == []
        assert PLACEHOLDER_PRICE_WARNING in env.limitations
        assert PLACEHOLDER_PRICE_WARNING in env.warnings
        assert "NOT REAL MARKET DATA" in env.warnings[0]
        assert all("placeholder" in r.arrival_date for r in env.data.records)
    finally:
        get_settings.cache_clear()
