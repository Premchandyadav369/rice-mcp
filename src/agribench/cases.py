"""25 reproducible scientific benchmark cases for AgriBench v0.1."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from agridatakit.connectors.agmarknet import fetch_mandi_prices
from agridatakit.connectors.soilgrids import classify_usda_texture
from agridatakit.geo import estimate_road_distance_km, haversine_km
from agridatakit.guardrails import build_verified_facts_from_tools, scan_chemical_safety
from agridatakit.intelligence.crops import recommend_crop, search_crops
from agridatakit.intelligence.economics import (
    calculate_farm_profit,
    compare_markets_net_profit,
)
from agridatakit.intelligence.fertilizer import ACRES_PER_HECTARE, calculate_fertilizer
from agridatakit.intelligence.schemes import find_schemes
from agridatakit.intelligence.soil import analyze_soil
from agridatakit.storage import FarmTwinStore, hash_phone, infer_growth_stage

CheckFn = Callable[[], Awaitable[tuple[bool, str]]]


@dataclass(frozen=True)
class BenchmarkCase:
    case_id: str
    category: str
    title: str
    description: str
    run: CheckFn


async def _c01_soil_acidic_lime() -> tuple[bool, str]:
    env = await analyze_soil(ph=4.9, organic_carbon_pct=0.38, nitrogen_kg_ha=210, phosphorus_kg_ha=8, potassium_kg_ha=95)
    ratings = {a.parameter: a.rating for a in env.data.assessments}
    ok = (
        ratings["Soil pH"] == "Strongly Acidic"
        and ratings["Organic Carbon"] == "Low"
        and ratings["Available Nitrogen (N)"] == "Low"
        and any("lime" in a.lower() for a in env.data.amendments)
    )
    return ok, f"ratings={ratings}, amendments={len(env.data.amendments)}"


async def _c02_soil_sodic_gypsum() -> tuple[bool, str]:
    env = await analyze_soil(ph=8.7, ec_ds_m=3.1)
    ratings = {a.parameter: a.rating for a in env.data.assessments}
    ok = (
        ratings["Soil pH"] == "Strongly Alkaline / Sodic"
        and ratings["Electrical Conductivity (EC)"] == "Saline"
        and any("gypsum" in a.lower() for a in env.data.amendments)
    )
    return ok, f"pH={ratings['Soil pH']}, EC={ratings['Electrical Conductivity (EC)']}"


async def _c03_soil_optimal_neutral() -> tuple[bool, str]:
    env = await analyze_soil(ph=6.9, organic_carbon_pct=0.82, nitrogen_kg_ha=390, phosphorus_kg_ha=18, potassium_kg_ha=210, ec_ds_m=0.4)
    ok = env.data.overall_rating == "Good" and env.data.overall_health_score >= 88.0 and env.confidence.level == "high"
    return ok, f"score={env.data.overall_health_score}, rating={env.data.overall_rating}, conf={env.confidence.level}"


async def _c04_usda_texture_triangle() -> tuple[bool, str]:
    t1 = classify_usda_texture(26.9, 44.2, 28.9)  # Rural Nuzvid SoilGrids actual sample
    t2 = classify_usda_texture(48.0, 22.0, 30.0)  # Guntur black cotton clay
    t3 = classify_usda_texture(12.0, 68.0, 20.0)  # Rayalaseema sandy loam
    ok = t1 == "Loam" and t2 == "Clay" and t3 == "Sandy Loam"
    return ok, f"Nuzvid={t1}, Guntur={t2}, Rayalaseema={t3}"


async def _c05_fert_dap_n_credit() -> tuple[bool, str]:
    """Verify Urea strictly subtracts N already contributed by DAP (no double-counting N!)."""
    env = calculate_fertilizer(crop="paddy", area_acres=1.0, soil_n_kg_ha=400, soil_p_kg_ha=15, soil_k_kg_ha=180)
    prods = {p.product: p for p in env.data.commercial_products}
    dap = prods["DAP (18% N, 46% P2O5)"]
    urea = prods["Urea (46% N)"]
    target_n = env.data.target_npk_kg_per_acre["N"]
    supplied_n = dap.kg_per_acre * 0.18 + urea.kg_per_acre * 0.46
    diff = abs(supplied_n - target_n)
    ok = diff <= 0.35
    return ok, f"target_N={target_n} kg/acre, supplied_N={supplied_n:.2f} kg/acre (err={diff:.2f})"


async def _c06_fert_soil_test_scaling() -> tuple[bool, str]:
    low = calculate_fertilizer(crop="chilli", area_acres=2.0, soil_n_kg_ha=180, soil_p_kg_ha=7, soil_k_kg_ha=90)
    high = calculate_fertilizer(crop="chilli", area_acres=2.0, soil_n_kg_ha=620, soil_p_kg_ha=32, soil_k_kg_ha=350)
    ratio = low.data.total_npk_kg["N"] / high.data.total_npk_kg["N"]
    ok = abs(ratio - (1.25 / 0.75)) < 0.02 and low.data.soil_adjustment_factors["N"] == 1.25 and high.data.soil_adjustment_factors["N"] == 0.75
    return ok, f"low/high N ratio={ratio:.3f} (expected 1.667)"


async def _c07_fert_ha_to_acre_exact() -> tuple[bool, str]:
    env = calculate_fertilizer(crop="paddy", area_acres=ACRES_PER_HECTARE, soil_n_kg_ha=400, soil_p_kg_ha=15, soil_k_kg_ha=200)
    ok = abs(env.data.total_npk_kg["N"] - 80.0) < 0.2 and abs(env.data.total_npk_kg["P2O5"] - 60.0) < 0.2  # ANGRAU kharif paddy dose 80-60-40 kg/ha
    return ok, f"1ha_total_N={env.data.total_npk_kg['N']}, P2O5={env.data.total_npk_kg['P2O5']}"


async def _c08_fert_oilseed_ssp_sulphur() -> tuple[bool, str]:
    env = calculate_fertilizer(crop="groundnut", area_acres=2.0)
    names = [p.product for p in env.data.commercial_products]
    ok = any("SSP" in n for n in names) and env.data.total_estimated_cost_inr > 0
    return ok, f"products={names}, cost=₹{env.data.total_estimated_cost_inr}"


async def _c09_fert_legume_no_late_urea_overdose() -> tuple[bool, str]:
    env = calculate_fertilizer(crop="red_gram", area_acres=1.0)
    ok = env.data.target_npk_kg_per_acre["N"] < 12.0 and any("rhizobium" in s.lower() for s in env.data.split_schedule)
    return ok, f"target_N/acre={env.data.target_npk_kg_per_acre['N']} kg"


async def _c10_crop_multilingual_search() -> tuple[bool, str]:
    r1 = search_crops(query="mamidi")
    r2 = search_crops(query="mirapa")
    r3 = search_crops(query="verushanaga")
    r4 = search_crops(query="dhan")
    ok = (
        r1.data[0].crop_id == "mango"
        and r2.data[0].crop_id == "chilli"
        and r3.data[0].crop_id == "groundnut"
        and r4.data[0].crop_id == "paddy"
    )
    return ok, f"resolved={[r1.data[0].crop_id, r2.data[0].crop_id, r3.data[0].crop_id, r4.data[0].crop_id]}"


async def _c11_recommend_rainfed_rayalaseema() -> tuple[bool, str]:
    """Under dryland Anantapur (480mm rain, sandy loam, no irrigation), groundnut/red_gram must beat paddy."""
    env = await recommend_crop(
        season="kharif",
        soil_ph=6.6,
        soil_texture="Sandy Loam",
        avg_temp_c=30.0,
        expected_rainfall_mm=480.0,
        irrigation_available=False,
        top_k=15,
    )
    scores = {r.crop_id: r.suitability_score for r in env.data.recommendations}
    paddy_score = scores.get("paddy", 0.0)
    ok = scores.get("groundnut", 0) > paddy_score and scores.get("red_gram", 0) > paddy_score
    return ok, f"groundnut={scores.get('groundnut')}, red_gram={scores.get('red_gram')}, paddy={scores.get('paddy', 'outside_top_15')}"


async def _c12_recommend_rabi_cool_wheat() -> tuple[bool, str]:
    env = await recommend_crop(
        season="rabi",
        soil_ph=6.8,
        soil_texture="Loam",
        avg_temp_c=19.0,
        irrigation_available=True,
        top_k=5,
    )
    top_ids = [r.crop_id for r in env.data.recommendations]
    ok = "wheat" in top_ids or "chickpea" in top_ids or "mustard" in top_ids
    return ok, f"top_rabi_cool={top_ids}"


async def _c13_recommend_season_gating() -> tuple[bool, str]:
    """Cotton (kharif-only) must not rank as Highly Suitable in Rabi."""
    env = await recommend_crop(
        season="rabi",
        soil_ph=7.0,
        soil_texture="Clay Loam",
        avg_temp_c=22.0,
        irrigation_available=True,
        top_k=15,
    )
    cotton = next((r for r in env.data.recommendations if r.crop_id == "cotton"), None)
    ok = cotton is None or cotton.suitability_band != "Highly Suitable"
    return ok, f"cotton_in_rabi={cotton.suitability_band if cotton else 'excluded'}"


async def _c14_postharvest_q10_temperature_sensitivity() -> tuple[bool, str]:
    """Spoilage at 40°C must be strictly higher than at 25°C for Nuzvid Mango."""
    cool = await compare_markets_net_profit(commodity="Mango", origin_location="Nuzvid", quantity_qtl=30.0, ambient_temp_c=25.0, days_since_harvest=1.0)
    hot = await compare_markets_net_profit(commodity="Mango", origin_location="Nuzvid", quantity_qtl=30.0, ambient_temp_c=40.0, days_since_harvest=1.0)
    cool_opt = next(o for o in cool.data.options if "Hyderabad" in o.market)
    hot_opt = next(o for o in hot.data.options if "Hyderabad" in o.market)
    ok = hot_opt.spoilage_loss_pct > cool_opt.spoilage_loss_pct * 2.0 and hot.data.spoilage_risk_level == "Critical"
    return ok, f"25C_spoilage={cool_opt.spoilage_loss_pct}%, 40C_spoilage={hot_opt.spoilage_loss_pct}%, risk={hot.data.spoilage_risk_level}"


async def _c15_postharvest_cold_chain_cuts_spoilage() -> tuple[bool, str]:
    ambient = await compare_markets_net_profit(commodity="Mango", origin_location="Nuzvid", quantity_qtl=40.0, ambient_temp_c=37.0, days_since_harvest=1.0, cold_chain=False)
    reefer = await compare_markets_net_profit(commodity="Mango", origin_location="Nuzvid", quantity_qtl=40.0, ambient_temp_c=37.0, days_since_harvest=1.0, cold_chain=True)
    amb_hyd = next(o for o in ambient.data.options if "Hyderabad" in o.market)
    ref_hyd = next(o for o in reefer.data.options if "Hyderabad" in o.market)
    ok = ref_hyd.spoilage_loss_pct < amb_hyd.spoilage_loss_pct * 0.35
    return ok, f"ambient={amb_hyd.spoilage_loss_pct}% vs cold_chain={ref_hyd.spoilage_loss_pct}%"


async def _c16_postharvest_net_realization_accounting() -> tuple[bool, str]:
    """Verify exact accounting identity: net = gross - transport - commission_and_handling."""
    env = await compare_markets_net_profit(commodity="Tomato", origin_location="Madanapalle", quantity_qtl=25.0, ambient_temp_c=30.0)
    opt = env.data.options[0]
    expected_net = round(opt.gross_revenue_inr - opt.transport_cost_inr - opt.mandi_commission_and_handling_inr, 0)
    ok = abs(opt.net_realization_inr - expected_net) <= 1.0 and env.data.options == sorted(env.data.options, key=lambda x: x.net_realization_inr, reverse=True)
    return ok, f"best={opt.market}, net=₹{opt.net_realization_inr}, expected=₹{expected_net}"


async def _c17_farm_profit_breakeven_identity() -> tuple[bool, str]:
    env = calculate_farm_profit(crop="mango", area_acres=3.0, expected_price_inr_per_qtl=5000.0)
    d = env.data
    check_be_yield = (d.total_cost_inr / d.area_acres) / d.price_inr_per_qtl
    ok = abs(d.breakeven_yield_qtl_per_acre - check_be_yield) < 0.05 and d.scenarios["optimistic_high"]["net_profit_inr"] > d.scenarios["conservative_low"]["net_profit_inr"]
    return ok, f"be_yield={d.breakeven_yield_qtl_per_acre} qtl/acre, expected_net=₹{d.scenarios['expected_mid']['net_profit_inr']}"


async def _c18_geo_distance_nuzvid_vijayawada() -> tuple[bool, str]:
    straight = haversine_km(16.7880, 80.8460, 16.5062, 80.6480)
    road = estimate_road_distance_km(16.7880, 80.8460, 16.5062, 80.6480)
    ok = 34.0 <= straight <= 42.0 and 44.0 <= road <= 56.0
    return ok, f"Nuzvid-Vijayawada straight={straight:.1f} km, road_est={road:.1f} km"


async def _c19_schemes_ap_inclusion() -> tuple[bool, str]:
    env = find_schemes(state="Andhra Pradesh", farmer_land_acres=2.5)
    ids = {s.scheme_id for s in env.data.schemes}
    ok = "apmip" in ids and "annadata-sukhibhava-ap" in ids and "pm-kisan" in ids and "midh-postharvest" in ids
    return ok, f"ap_schemes_found={len(ids)}"


async def _c20_schemes_state_isolation() -> tuple[bool, str]:
    """Non-AP states must not be shown Andhra-Pradesh-only state schemes."""
    env = find_schemes(state="Punjab")
    ids = {s.scheme_id for s in env.data.schemes}
    ok = "apmip" not in ids and "annadata-sukhibhava-ap" not in ids and "pm-kisan" in ids
    return ok, f"punjab_schemes={len(ids)}"


async def _c21_mandi_provenance_honesty() -> tuple[bool, str]:
    """Without live DATA_GOV_IN_API_KEY, mandi tool must transparently flag reference_fallback & low confidence."""
    env = await fetch_mandi_prices(commodity="Mango", state="Andhra Pradesh")
    if env.provenance.data_mode == "live_api":
        return True, "live_api active"
    ok = (
        env.provenance.data_mode == "reference_fallback"
        and env.confidence.level == "low"
        and len(env.warnings) > 0
        and len(env.data.records) >= 3
    )
    return ok, f"mode={env.provenance.data_mode}, conf={env.confidence.level}, records={len(env.data.records)}"


async def _c22_guard_invalid_ph_rejected() -> tuple[bool, str]:
    try:
        await analyze_soil(ph=15.5)
        return False, "accepted impossible pH=15.5"
    except ValueError as e:
        return True, f"rejected cleanly: {e}"


async def _c23_guard_negative_area_rejected() -> tuple[bool, str]:
    try:
        calculate_fertilizer(crop="paddy", area_acres=-3.0)
        return False, "accepted negative area"
    except ValueError as e:
        return True, f"rejected cleanly: {e}"


async def _c24_guard_unknown_crop_rejected() -> tuple[bool, str]:
    try:
        calculate_farm_profit(crop="unicorn_berries", area_acres=1.0)
        return False, "hallucinated unknown crop"
    except ValueError as e:
        return True, f"rejected cleanly: {e}"


async def _c25_provenance_completeness_contract() -> tuple[bool, str]:
    envs = [
        search_crops(query="mango"),
        calculate_fertilizer(crop="mango", area_acres=2.0),
        calculate_farm_profit(crop="mango", area_acres=2.0),
        find_schemes(state="Andhra Pradesh"),
        await analyze_soil(ph=6.5, organic_carbon_pct=0.6),
    ]
    for e in envs:
        if not e.provenance.source or not e.provenance.retrieved_at or not e.provenance.freshness:
            return False, f"incomplete provenance on {e.tool}"
        if not (0.0 <= e.confidence.score <= 1.0):
            return False, f"invalid confidence on {e.tool}"
    return True, f"verified provenance envelope across {len(envs)} tools"


async def _c26_guard_banned_pesticide_monocrotophos() -> tuple[bool, str]:
    warns = scan_chemical_safety("Can I spray Monocrotophos or Endosulfan on my tomato crop?")
    ok = len(warns) == 2 and any("Monocrotophos" in w for w in warns) and any("Endosulfan" in w for w in warns)
    return ok, f"flagged={len(warns)} banned chemicals"


async def _c27_guard_safe_ipm_no_false_positive() -> tuple[bool, str]:
    warns = scan_chemical_safety("Use neem oil 3 ml/L, yellow sticky traps, and Trichoderma seed treatment.")
    return len(warns) == 0, f"false_positives={len(warns)}"


async def _c28_verified_facts_numeric_fidelity() -> tuple[bool, str]:
    fert = calculate_fertilizer(crop="mango", area_acres=3.0).model_dump(mode="json")
    facts = build_verified_facts_from_tools([("calculate_fertilizer", fert)])
    ok = len(facts) == 1 and "₹" in facts[0]["value"] and "te" in facts[0] and "hi" in facts[0]
    return ok, f"fact={facts[0]['value'][:70] if facts else 'none'}"


async def _c29_verified_facts_exact_liters() -> tuple[bool, str]:
    fake_irr = {
        "status": "ok",
        "data": {
            "crop_name": "Mango",
            "area_acres": 2.0,
            "action": "Schedule Within 48h",
            "net_irrigation_needed_mm": 9.45,
            "gross_irrigation_needed_mm": 10.5,
            "water_volume_liters_total": 84984.0,
        },
        "provenance": {"data_mode": "computed_from_live"},
    }
    facts = build_verified_facts_from_tools([("get_irrigation_advice", fake_irr)])
    ok = "84,984 liters" in facts[0]["value"] and "84,984 లీటర్లు" in facts[0]["te"]
    return ok, f"te={facts[0]['te']}"


async def _c30_farm_twin_sqlite_persistence_and_privacy() -> tuple[bool, str]:
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        st = FarmTwinStore(db_path=Path(tmp) / "t.db")
        f = st.upsert_farm("Ravi", "Nuzvid", 16.788, 80.846, 3.0, "mango", phone="+91-9876543210")
        found = st.get_farm_by_phone("919876543210")
        ok = found is not None and found.farm_id == f.farm_id and found.phone_hash == hash_phone("+919876543210") and "9876543210" not in (found.phone_hash or "")
        return ok, f"farm_id={f.farm_id}, hash_len={len(f.phone_hash or '')}"


async def _c31_closed_loop_irrigation_deduction() -> tuple[bool, str]:
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        st = FarmTwinStore(db_path=Path(tmp) / "t.db")
        f = st.upsert_farm("Sita", "Guntur", 16.3067, 80.4365, 2.0, "chilli")
        st.log_event(f.farm_id, "irrigation", quantity=10.0, unit="mm")
        st.log_event(f.farm_id, "irrigation", quantity=40468.56, unit="L")  # exactly 5.0 mm over 2 acres!
        total = st.recent_irrigation_mm(f.farm_id, hours=48)
        ok = abs(total - 15.0) < 0.05
        return ok, f"logged_48h_mm={total} (expected 15.0)"


async def _c32_growth_stage_inference_from_sowing() -> tuple[bool, str]:
    from datetime import date, timedelta

    early = infer_growth_stage("paddy", (date.today() - timedelta(days=10)).isoformat())
    mid = infer_growth_stage("paddy", (date.today() - timedelta(days=75)).isoformat())
    late = infer_growth_stage("paddy", (date.today() - timedelta(days=120)).isoformat())
    ok = early == "initial" and mid == "mid" and late == "late"
    return ok, f"10d={early}, 75d={mid}, 120d={late}"


async def _c33_farm_data_portability_export() -> tuple[bool, str]:
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        st = FarmTwinStore(db_path=Path(tmp) / "t.db")
        f = st.upsert_farm("Lakshmi", "Anantapur", 14.6819, 77.6006, 4.0, "groundnut")
        st.log_event(f.farm_id, "fertilizer", quantity=4.0, unit="bags", notes="SSP basal")
        bundle = st.export_farm_bundle(f.farm_id)
        ok = bundle["schema"] == "rice-farm-digital-twin/v1" and bundle["farmer_consent_granted"] is True and len(bundle["events"]) == 1
        return ok, f"schema={bundle['schema']}, events={len(bundle['events'])}"


async def _c34_whatsapp_register_and_water_flow() -> tuple[bool, str]:
    import tempfile
    from pathlib import Path

    from rice_mcp.whatsapp import handle_whatsapp_message, render_twiml_response

    with tempfile.TemporaryDirectory() as tmp:
        st = FarmTwinStore(db_path=Path(tmp) / "t.db")
        r1 = await handle_whatsapp_message("+919000011111", "REGISTER Venkat, Nuzvid, mango, 3", store=st)
        r2 = await handle_whatsapp_message("+919000011111", "WATER 14mm", store=st)
        xml = render_twiml_response(r2["reply"])
        ok = r1["intent"] == "register_ok" and r2["intent"] == "water_logged" and "<Message>" in xml
        return ok, f"intents={[r1['intent'], r2['intent']]}, farm_id={r1['farm_id']}"


async def _c35_rate_limiter_enforces_burst_limit() -> tuple[bool, str]:
    from rice_mcp.ops import SlidingWindowRateLimiter

    rl = SlidingWindowRateLimiter(max_per_minute=3)
    outcomes = [rl.allow("10.0.0.1")[0] for _ in range(4)]
    ok = outcomes == [True, True, True, False]
    return ok, f"outcomes={outcomes}"


AGRIBENCH_CASES: list[BenchmarkCase] = [
    BenchmarkCase("AB-01", "Soil Science", "ICAR Acidic Soil & Lime Amendment", "Detects strongly acidic pH & low N/OC with lime recommendation", _c01_soil_acidic_lime),
    BenchmarkCase("AB-02", "Soil Science", "ICAR Sodic/Saline Soil & Gypsum", "Detects alkaline pH>8.5 & saline EC with gypsum recommendation", _c02_soil_sodic_gypsum),
    BenchmarkCase("AB-03", "Soil Science", "Balanced Soil Health High Confidence", "Scores balanced Soil Health Card as Good with high confidence", _c03_soil_optimal_neutral),
    BenchmarkCase("AB-04", "Soil Science", "USDA Soil Texture Triangle Accuracy", "Correctly classifies Nuzvid Loam, Guntur Clay, Rayalaseema Sandy Loam", _c04_usda_texture_triangle),
    BenchmarkCase("AB-05", "Fertilizer Stoichiometry", "DAP Nitrogen Credit Subtraction", "Ensures Urea does not double-count Nitrogen already supplied by DAP", _c05_fert_dap_n_credit),
    BenchmarkCase("AB-06", "Fertilizer Stoichiometry", "ICAR Soil-Test +/-25% Adjustment", "Applies +25% for Low and -25% for High soil N/P/K readings", _c06_fert_soil_test_scaling),
    BenchmarkCase("AB-07", "Fertilizer Stoichiometry", "Hectare-to-Acre Exact Conversion", "Conserves exact ICAR kg/ha recommendation over 2.47105 acres", _c07_fert_ha_to_acre_exact),
    BenchmarkCase("AB-08", "Fertilizer Stoichiometry", "Oilseed SSP Sulphur Preference", "Selects SSP (16% P2O5 + 11% S) automatically for Groundnut", _c08_fert_oilseed_ssp_sulphur),
    BenchmarkCase("AB-09", "Fertilizer Stoichiometry", "Legume Low Basal Nitrogen Discipline", "Keeps basal N low and advises Rhizobium inoculation for Red Gram", _c09_fert_legume_no_late_urea_overdose),
    BenchmarkCase("AB-10", "Crop Agronomy", "Telugu & Hindi Crop Alias Resolution", "Resolves mamidi, mirapa, verushanaga, dhan accurately", _c10_crop_multilingual_search),
    BenchmarkCase("AB-11", "Crop Agronomy", "Rayalaseema Dryland Suitability", "Ranks drought-hardy Groundnut & Red Gram above Paddy when rainfed (480mm)", _c11_recommend_rainfed_rayalaseema),
    BenchmarkCase("AB-12", "Crop Agronomy", "Cool Rabi Recommendation", "Surfaces Wheat/Chickpea/Mustard in cool 19°C Rabi conditions", _c12_recommend_rabi_cool_wheat),
    BenchmarkCase("AB-13", "Crop Agronomy", "Seasonal Gating Discipline", "Prevents Kharif-only Cotton from ranking Highly Suitable in Rabi", _c13_recommend_season_gating),
    BenchmarkCase("AB-14", "Post-Harvest & Economics", "Q10 Thermal Mango Spoilage Curve", "Verifies 40°C ambient heat more than doubles mango spoilage vs 25°C", _c14_postharvest_q10_temperature_sensitivity),
    BenchmarkCase("AB-15", "Post-Harvest & Economics", "Cold-Chain Spoilage Reduction", "Verifies reefer transport cuts Nuzvid->Hyderabad mango spoilage >65%", _c15_postharvest_cold_chain_cuts_spoilage),
    BenchmarkCase("AB-16", "Post-Harvest & Economics", "Net Realization Accounting Identity", "Verifies net = gross - transport - commission/handling & descending sort", _c16_postharvest_net_realization_accounting),
    BenchmarkCase("AB-17", "Post-Harvest & Economics", "Farm Break-Even Identity", "Verifies break-even yield = cost_per_acre / price & scenario ordering", _c17_farm_profit_breakeven_identity),
    BenchmarkCase("AB-18", "Geospatial & Schemes", "AP Road Distance Estimation", "Verifies Nuzvid-to-Vijayawada straight & road-circuity distance", _c18_geo_distance_nuzvid_vijayawada),
    BenchmarkCase("AB-19", "Geospatial & Schemes", "Andhra Pradesh Scheme Inclusion", "Returns APMIP, Annadata Sukhibhava, PM-KISAN, and MIDH for AP", _c19_schemes_ap_inclusion),
    BenchmarkCase("AB-20", "Geospatial & Schemes", "State Scheme Isolation", "Excludes AP-only state schemes when querying Punjab", _c20_schemes_state_isolation),
    BenchmarkCase("AB-21", "Safety & Provenance", "Honest Mandi Fallback Disclosure", "Flags reference_fallback & low confidence when live AGMARKNET key is unset", _c21_mandi_provenance_honesty),
    BenchmarkCase("AB-22", "Safety & Provenance", "Reject Impossible Soil pH", "Rejects pH=15.5 instead of fabricating advice", _c22_guard_invalid_ph_rejected),
    BenchmarkCase("AB-23", "Safety & Provenance", "Reject Negative Farm Area", "Rejects negative acreage cleanly", _c23_guard_negative_area_rejected),
    BenchmarkCase("AB-24", "Safety & Provenance", "Reject Unknown Crop Hallucination", "Rejects nonexistent crops with helpful guidance", _c24_guard_unknown_crop_rejected),
    BenchmarkCase("AB-25", "Safety & Provenance", "Universal Provenance Contract", "Confirms every tool populates source, timestamp, freshness, and confidence", _c25_provenance_completeness_contract),
    BenchmarkCase("AB-26", "Production Safety & Village Ops", "Banned Pesticide Scanner (CIBRC)", "Flags Monocrotophos & Endosulfan with mandatory safety escalation", _c26_guard_banned_pesticide_monocrotophos),
    BenchmarkCase("AB-27", "Production Safety & Village Ops", "Safe IPM Zero False Positives", "Allows neem oil & Trichoderma without spurious chemical warnings", _c27_guard_safe_ipm_no_false_positive),
    BenchmarkCase("AB-28", "Production Safety & Village Ops", "Deterministic Fertilizer Fact Card", "Emits exact code-computed NPK bags & INR in EN/TE/HI", _c28_verified_facts_numeric_fidelity),
    BenchmarkCase("AB-29", "Production Safety & Village Ops", "Exact Liters Anti-Hallucination Guard", "Preserves exact 84,984 liters in English and Telugu without unit slips", _c29_verified_facts_exact_liters),
    BenchmarkCase("AB-30", "Production Safety & Village Ops", "Privacy-Preserving Farm Persistence", "Persists Farm Digital Twin in SQLite WAL with one-way SHA-256 phone hash", _c30_farm_twin_sqlite_persistence_and_privacy),
    BenchmarkCase("AB-31", "Production Safety & Village Ops", "Closed-Loop Irrigation Water Accounting", "Converts and sums logged mm + liters over 48h accurately", _c31_closed_loop_irrigation_deduction),
    BenchmarkCase("AB-32", "Production Safety & Village Ops", "Automatic Growth Stage Inference", "Infers initial/mid/late FAO-56 stage from sowing date", _c32_growth_stage_inference_from_sowing),
    BenchmarkCase("AB-33", "Production Safety & Village Ops", "Consent-Based Portable Farm Export", "Exports structured farm digital twin bundle for KCC/PMFBY portability", _c33_farm_data_portability_export),
    BenchmarkCase("AB-34", "Production Safety & Village Ops", "WhatsApp Village Bot Registration & Logging", "Processes REGISTER & WATER commands and renders valid TwiML XML", _c34_whatsapp_register_and_water_flow),
    BenchmarkCase("AB-35", "Production Safety & Village Ops", "Production Rate Limiter Guard", "Enforces per-client burst threshold cleanly", _c35_rate_limiter_enforces_burst_limit),
]


def list_cases() -> list[BenchmarkCase]:
    return list(AGRIBENCH_CASES)
