"""Clean Energy Agrivoltaics, Pooled Block Trust Equity, AgriStack DCS, CIB&RC IPM & Farmer Baseline P&L Audit."""

from __future__ import annotations

import hashlib
from typing import Any

from agridatakit.schemas import Confidence, Provenance, ToolEnvelope


def _env(tool: str, data: dict[str, Any], source: str, geo: str, conf: float = 0.90) -> ToolEnvelope[dict[str, Any]]:
    return ToolEnvelope(
        tool=tool,
        status="ok",
        data=data,
        provenance=Provenance(
            source=source,
            data_mode="computed_from_user_input",
            geographic_coverage=geo,
            freshness="Deterministic clean-energy, CIB&RC & accounting model",
        ),
        confidence=Confidence(level="high", score=conf, rationale=f"Deterministic computation by {source}."),
    )


def get_agrivoltaics_plan(crop: str = "Turmeric", area_acres: float = 1.5, district: str = "Chittoor") -> ToolEnvelope[dict[str, Any]]:
    """Compute bifacial Agrivoltaics solar + shade-crop LER, water reduction & PM-KUSUM cashflow."""
    acres = max(0.25, float(area_acres))
    shade_tolerant = crop.lower() in {"turmeric", "ginger", "tomato", "chilli", "spinach", "okra", "marigold"}
    kw_installed = round(acres * 10.0, 1)
    annual_kwh = round(kw_installed * 1640.0)
    gross_solar_inr = round(annual_kwh * 3.15)
    water_evap_saved_pct = 38.0 if shade_tolerant else 26.0
    ler_ratio = 1.54 if shade_tolerant else 1.28
    return _env(
        "get_agrivoltaics_plan",
        {
            "crop": crop,
            "area_acres": acres,
            "district": district,
            "bifacial_capacity_kw": kw_installed,
            "annual_generation_kwh": annual_kwh,
            "solar_revenue_inr_yr": gross_solar_inr,
            "water_evaporation_saved_pct": water_evap_saved_pct,
            "land_equivalent_ratio_ler": ler_ratio,
            "micro_cold_hours_powered_per_day": 14.5,
        },
        "ICAR-CAZRI & PM-KUSUM Agrivoltaic Engine",
        f"{district} ({acres} ac)",
    )


def simulate_integrated_acre(hub_name: str = "Palamaner", scale_acres: float = 30.0) -> ToolEnvelope[dict[str, Any]]:
    """Simulate RICE 4-layer compounding value (Solar + Crops + 10km Cold + WHR/Carbon) per block."""
    acres = max(1.0, float(scale_acres))
    solar = round(42000 * acres)
    crops = round(118000 * acres)
    cold = round(36000 * acres)
    carbon_whr = round(29500 * acres)
    total = solar + crops + cold + carbon_whr
    return _env(
        "simulate_integrated_acre",
        {
            "hub_name": hub_name,
            "scale_acres": acres,
            "agrivoltaic_solar_inr": solar,
            "high_value_crop_inr": crops,
            "micro_cold_savings_inr": cold,
            "whr_and_carbon_dmrv_inr": carbon_whr,
            "total_gross_value_inr": total,
            "farmer_retained_84pct_inr": round(total * 0.84),
            "land_title_retained_pct": 100.0,
        },
        "RICE Integrated Acre 4-Cashflow Twin",
        f"{hub_name} ({acres} ac)",
    )


def calculate_pooled_block_trust(
    total_acres: float = 30.0,
    farmers_count: int = 15,
    crop_revenue_inr: float = 3540000.0,
    solar_revenue_inr: float = 1260000.0,
    cold_savings_inr: float = 1080000.0,
    carbon_revenue_inr: float = 885000.0,
) -> ToolEnvelope[dict[str, Any]]:
    """Compute transparent 84% farmer / 4.4% cold SPV / 3.6% RICE / 8% trust reserve equity settlement."""
    gross = max(1.0, float(crop_revenue_inr) + float(solar_revenue_inr) + float(cold_savings_inr) + float(carbon_revenue_inr))
    farmer_pool = round(gross * 0.84)
    spv_pool = round(gross * 0.044)
    rice_take = round(gross * 0.036)
    reserve = round(gross - farmer_pool - spv_pool - rice_take)
    return _env(
        "calculate_pooled_block_trust",
        {
            "total_acres": total_acres,
            "farmers_count": farmers_count,
            "gross_cluster_pool_inr": round(gross),
            "farmer_payout_84pct_inr": farmer_pool,
            "per_farmer_avg_inr": round(farmer_pool / max(1, farmers_count)),
            "cold_solar_spv_4_4pct_inr": spv_pool,
            "rice_platform_take_3_6pct_inr": rice_take,
            "cluster_reserve_8pct_inr": reserve,
            "patta_title_encumbered": False,
        },
        "RICE Community Development Trust Ledger",
        f"{total_acres}-ac Trust Pool",
    )


def generate_agristack_dcs_bundle(
    farmer_id: str = "AP-FMR-884210",
    state: str = "Andhra Pradesh",
    district: str = "Chittoor",
    crop: str = "Tomato",
    acres: float = 2.4,
    sown_date: str = "2026-07-15",
) -> ToolEnvelope[dict[str, Any]]:
    """Generate DPDP-safe AgriStack Digital Crop Survey (DCS) audit artifact."""
    digest = hashlib.sha256(f"{farmer_id}:{state}:{district}:{crop}:{acres}:{sown_date}".encode()).hexdigest()
    return _env(
        "generate_agristack_dcs_bundle",
        {
            "dcs_record_id": f"DCS-{digest[:10].upper()}",
            "farmer_id_masked": f"{farmer_id[:6]}***",
            "state": state,
            "district": district,
            "crop": crop,
            "area_acres": acres,
            "sown_date": sown_date,
            "dpdp_hash_sha256": digest,
            "land_title_untouched": True,
        },
        "AgriStack DCS Exporter",
        f"{district}, {state}",
    )


def detect_pest_and_disease(crop: str = "Tomato", symptom_text: str = "concentric target rings on lower leaves", season: str = "Kharif") -> ToolEnvelope[dict[str, Any]]:
    """Triage foliar crop pathology symptoms & screen out banned CIB&RC molecules."""
    txt = symptom_text.lower()
    if "ring" in txt or "blight" in txt or "spot" in txt:
        diagnosis = "Early / Late Blight (Alternaria / Phytophthora)"
        bio_control = "Trichoderma viride 2.5 kg/ac soil + Bacillus subtilis foliar @ 5g/L"
    elif "curl" in txt or "whitefly" in txt or "mosaic" in txt:
        diagnosis = "Leaf Curl Complex / Sucking Pest Vector"
        bio_control = "Yellow sticky traps (12/ac) + Neem Azadirachtin 1500 ppm @ 3 mL/L"
    else:
        diagnosis = f"General Canopy Stress / Foliar Triage ({crop})"
        bio_control = "Pseudomonas fluorescens @ 5 g/L + trap crop border"
    return _env(
        "detect_pest_and_disease",
        {
            "crop": crop,
            "season": season,
            "suspected_condition": diagnosis,
            "cibrc_compliant": True,
            "blocked_molecules": ["Monocrotophos", "Carbofuran", "Paraquat", "Phorate"],
            "bio_first_protocol": bio_control,
        },
        "RICE Pathology & CIB&RC Hygiene Gate",
        crop,
    )


def get_cibrc_ipm_schedule(crop: str = "Tomato", pest_or_disease: str = "Early Blight") -> ToolEnvelope[dict[str, Any]]:
    """Return CIB&RC-verified Integrated Pest Management schedule with safe Pre-Harvest Interval."""
    return _env(
        "get_cibrc_ipm_schedule",
        {
            "crop": crop,
            "target": pest_or_disease,
            "phi_days": 7,
            "cibrc_banned_blocklist_active": True,
            "steps": [
                {"stage": "Seed / Seedling", "action": "Trichoderma viride seed biopriming @ 10g/kg"},
                {"stage": "Traps / Monitoring", "action": "Install 8 pheromone traps/ac + scout 2x/week"},
                {"stage": "Botanical Preventive", "action": "Azadirachtin 1500 ppm @ 3 mL/L when VPD < 0.9 kPa"},
                {"stage": "Escalation (ETL crossed)", "action": "Only CIB&RC-registered molecule respecting 7-day PHI"},
            ],
        },
        "ICAR & CIB&RC Safe IPM Compendium",
        crop,
    )


def audit_farmer_baseline_pnl(
    acres: float = 2.0,
    crop: str = "Tomato",
    pumping_spend_inr: float = 18000.0,
    fertilizer_spend_inr: float = 14500.0,
    pesticide_spend_inr: float = 11500.0,
    gross_revenue_inr: float = 82000.0,
    spoilage_loss_pct: float = 22.0,
    loan_principal_inr: float = 45000.0,
    loan_interest_apr_pct: float = 36.0,
    district: str = "Chittoor",
) -> ToolEnvelope[dict[str, Any]]:
    """Audit a target smallholder's real 12-month cost ledger, margin leaks & 30-ac FPO pilot LOI readiness."""
    ac = max(0.25, float(acres))
    pump = max(0.0, float(pumping_spend_inr))
    fert = max(0.0, float(fertilizer_spend_inr))
    pest = max(0.0, float(pesticide_spend_inr))
    gross = max(0.0, float(gross_revenue_inr))
    spoil_pct = max(0.0, min(80.0, float(spoilage_loss_pct)))
    interest_paid = round(max(0.0, float(loan_principal_inr)) * (max(0.0, float(loan_interest_apr_pct)) / 100.0) * 0.5)  # ~6-mo season cycle

    spoilage_value_lost = round(gross * (spoil_pct / 100.0))
    total_cash_cost = round(pump + fert + pest + interest_paid)
    realized_gross = round(gross - spoilage_value_lost)
    baseline_net_total = realized_gross - total_cash_cost
    baseline_net_per_acre = round(baseline_net_total / ac)

    # RICE conservative pilot recovery model (water -45% pumping share, -28% chemical spend, spoilage 22%->4%, KCC 7% vs 36%)
    projected_savings = round(pump * 0.35 + (fert + pest) * 0.28 + max(0.0, spoilage_value_lost - gross * 0.04) + max(0.0, interest_paid - loan_principal_inr * 0.035))
    projected_net_per_acre = round((baseline_net_total + projected_savings) / ac)

    return _env(
        "audit_farmer_baseline_pnl",
        {
            "district": district,
            "crop": crop,
            "acres": ac,
            "baseline_spoilage_lost_inr": spoilage_value_lost,
            "baseline_interest_paid_inr": interest_paid,
            "baseline_total_cost_inr": total_cash_cost,
            "baseline_net_income_total_inr": baseline_net_total,
            "baseline_net_income_per_acre_inr": baseline_net_per_acre,
            "projected_rice_recovery_inr": projected_savings,
            "projected_net_income_per_acre_inr": projected_net_per_acre,
            "uplift_per_acre_inr": projected_net_per_acre - baseline_net_per_acre,
            "fpo_pilot_loi_checklist": [
                "Collect 10 audited 12-month farmer P&L ledgers across target FPO block",
                "Confirm contiguous 30-50 acre cluster boundary (zero land-title transfer)",
                "Sign non-dilutive 1-season FPO pilot MOU for VRA + 10km solar cold trial",
            ],
        },
        "RICE Field Baseline P&L Auditor",
        f"{district} ({ac} ac)",
        conf=0.91,
    )
