"""ICAR Soil-Test-adjusted fertilizer & commercial NPK bag calculator."""

from __future__ import annotations

from agridatakit.datasets.crops import crop_trust_notes, crop_trust_summary, find_crop
from agridatakit.datasets.msp import (
    FERTILIZER_PRICE_50KG_INR,
    FERTILIZER_PRICE_AS_OF,
    FERTILIZER_PRICE_VERIFICATION,
)
from agridatakit.datasets.verification import verification_for
from agridatakit.schemas import (
    Confidence,
    FertilizerPlan,
    FertilizerProductDose,
    Provenance,
    ToolEnvelope,
)

ACRES_PER_HECTARE = 2.47105381

# Price of 50 kg of each product (INR), from Department of Fertilizers replies in the Lok Sabha.
# Values, dates and verification records live in `agridatakit.datasets.msp`.
# Urea is sold in 45 kg bags (Rs 242 before coating charge and taxes); Rs 269 is the price of 50 kg.
FERTILIZER_MRP_50KG_INR = FERTILIZER_PRICE_50KG_INR


def _adjustment_factor(
    value_kg_ha: float | None, low_thresh: float, high_thresh: float
) -> tuple[float, str]:
    """Standard Indian Soil Testing Lab adjustment: Low +25%, Medium 0%, High -25%."""
    if value_kg_ha is None:
        return 1.0, "standard (no soil test)"
    if value_kg_ha < 0:
        raise ValueError(f"Soil nutrient reading cannot be negative (got {value_kg_ha}).")
    if value_kg_ha < low_thresh:
        return 1.25, "low (+25%)"
    if value_kg_ha > high_thresh:
        return 0.75, "high (-25%)"
    return 1.0, "medium (standard)"


def calculate_fertilizer(
    crop: str,
    area_acres: float = 1.0,
    soil_n_kg_ha: float | None = None,
    soil_p_kg_ha: float | None = None,
    soil_k_kg_ha: float | None = None,
    prefer_ssp_over_dap: bool = False,
) -> ToolEnvelope[FertilizerPlan]:
    """Calculate soil-test-adjusted NPK targets, exact Urea/DAP(or SSP)/MOP kg & 50kg bags, and split schedule."""
    if area_acres <= 0 or area_acres > 10000:
        raise ValueError("area_acres must be > 0 and <= 10,000.")
    profile = find_crop(crop)
    if profile is None:
        raise ValueError(
            f"Unknown crop '{crop}'. Call `search_crops` to list supported crops (e.g., paddy, mango, groundnut, chilli, cotton, tomato)."
        )

    n_fac, n_note = _adjustment_factor(soil_n_kg_ha, 280.0, 560.0)
    p_fac, p_note = _adjustment_factor(soil_p_kg_ha, 10.0, 25.0)
    k_fac, k_note = _adjustment_factor(soil_k_kg_ha, 108.0, 280.0)

    # Convert ICAR kg/ha recommendation -> kg/acre and apply soil-test factor
    n_acre = round((profile.recommended_npk_kg_per_ha["N"] / ACRES_PER_HECTARE) * n_fac, 2)
    p_acre = round((profile.recommended_npk_kg_per_ha["P2O5"] / ACRES_PER_HECTARE) * p_fac, 2)
    k_acre = round((profile.recommended_npk_kg_per_ha["K2O"] / ACRES_PER_HECTARE) * k_fac, 2)

    n_total = round(n_acre * area_acres, 2)
    p_total = round(p_acre * area_acres, 2)
    k_total = round(k_acre * area_acres, 2)

    products: list[FertilizerProductDose] = []

    # Step 1: Meet P2O5 via SSP (for oilseeds/sulphur-loving crops or if requested) or DAP
    use_ssp = prefer_ssp_over_dap or profile.crop_id in ("groundnut", "mustard", "soybean")
    n_supplied_by_p_source_per_acre = 0.0
    if p_acre > 0:
        if use_ssp:
            ssp_per_acre = round(p_acre / 0.16, 1)
            ssp_total = round(ssp_per_acre * area_acres, 1)
            ssp_bags = round(ssp_total / 50.0, 2)
            products.append(
                FertilizerProductDose(
                    product="SSP (16% P2O5, 11% S)",
                    nutrient_supplied="Phosphorus + Sulphur",
                    kg_per_acre=ssp_per_acre,
                    total_kg=ssp_total,
                    bags_50kg=ssp_bags,
                    estimated_cost_inr=round(ssp_bags * FERTILIZER_MRP_50KG_INR["SSP (16% P2O5, 11% S)"], 0),
                )
            )
        else:
            dap_per_acre = round(p_acre / 0.46, 1)
            dap_total = round(dap_per_acre * area_acres, 1)
            dap_bags = round(dap_total / 50.0, 2)
            n_supplied_by_p_source_per_acre = dap_per_acre * 0.18
            products.append(
                FertilizerProductDose(
                    product="DAP (18% N, 46% P2O5)",
                    nutrient_supplied="Phosphorus + Basal Nitrogen",
                    kg_per_acre=dap_per_acre,
                    total_kg=dap_total,
                    bags_50kg=dap_bags,
                    estimated_cost_inr=round(dap_bags * FERTILIZER_MRP_50KG_INR["DAP (18% N, 46% P2O5)"], 0),
                )
            )

    # Step 2: Meet remaining N via Urea (46% N), strictly subtracting N already supplied by DAP
    remaining_n_per_acre = max(0.0, n_acre - n_supplied_by_p_source_per_acre)
    if remaining_n_per_acre > 0.1:
        urea_per_acre = round(remaining_n_per_acre / 0.46, 1)
        urea_total = round(urea_per_acre * area_acres, 1)
        urea_bags = round(urea_total / 50.0, 2)
        products.append(
            FertilizerProductDose(
                product="Urea (46% N)",
                nutrient_supplied="Remaining Nitrogen (after DAP credit)",
                kg_per_acre=urea_per_acre,
                total_kg=urea_total,
                bags_50kg=urea_bags,
                estimated_cost_inr=round(urea_bags * FERTILIZER_MRP_50KG_INR["Urea (46% N)"], 0),
            )
        )

    # Step 3: Meet K2O via MOP (60% K2O)
    if k_acre > 0:
        mop_per_acre = round(k_acre / 0.60, 1)
        mop_total = round(mop_per_acre * area_acres, 1)
        mop_bags = round(mop_total / 50.0, 2)
        products.append(
            FertilizerProductDose(
                product="MOP (60% K2O)",
                nutrient_supplied="Potassium",
                kg_per_acre=mop_per_acre,
                total_kg=mop_total,
                bags_50kg=mop_bags,
                estimated_cost_inr=round(mop_bags * FERTILIZER_MRP_50KG_INR["MOP (60% K2O)"], 0),
            )
        )

    total_cost = round(sum(p.estimated_cost_inr for p in products), 0)

    if profile.category in ("Pulse", "Oilseed / Legume"):
        split_schedule = [
            "Basal (at sowing): Apply 100% of N, P2O5, and K2O (legumes fix atmospheric N via Rhizobium; avoid late excess Urea).",
            "Seed treatment: Inoculate with crop-specific Rhizobium + PSB biofertilizer.",
        ]
    elif profile.crop_id == "mango":
        split_schedule = [
            "Post-harvest / Monsoon onset (June-July): Apply 50% N, 100% P2O5, 50% K2O + FYM in circular trench around canopy drip line.",
            "Post-monsoon / Pre-flowering (Sept-Oct): Apply remaining 50% N and 50% K2O to boost fruit set and TSS sweetness.",
        ]
    else:
        split_schedule = [
            "Basal (at sowing/transplanting): Apply 100% P2O5, 50% K2O, and ~33% of Urea (plus DAP N).",
            "Active vegetative / tillering (25-30 DAS): Apply ~33% of Urea.",
            "Flowering / panicle initiation (50-60 DAS): Apply remaining ~34% Urea + 50% K2O.",
        ]

    has_soil_test = all(x is not None for x in (soil_n_kg_ha, soil_p_kg_ha, soil_k_kg_ha))
    limitations = [
        f"Fertilizer prices are official average MRPs ({FERTILIZER_PRICE_AS_OF}); urea is sold in 45 kg bags (Rs 242 before coating charge and taxes), "
        "so one '50 kg bag' of urea here is 1.11 real bags. DAP, MOP and SSP prices vary by company and dealer.",
        "Micronutrients (e.g., Zinc Sulphate 10-20 kg/acre in paddy, Boron in mango/chilli) should be added if deficient.",
    ]
    if not has_soil_test:
        limitations.insert(
            0,
            "Full Soil Health Card N/P/K readings were not provided; used the curated baseline dose without full soil-test adjustment.",
        )

    # Say how far the recommended dose and the prices were verified (docs/DATA_VERIFICATION.md).
    dose_check = verification_for("crops", profile.crop_id, "fertilizer_dose")
    limitations = crop_trust_notes(profile.crop_id, ("fertilizer_dose",)) + limitations
    limitations += [
        f"Price of {name.split(' (')[0]}: {rec.status.replace('_', ' ')}. {rec.note}"
        for name, rec in FERTILIZER_PRICE_VERIFICATION.items()
        if rec.status != "verified" and any(p.product == name for p in products)
    ]

    plan = FertilizerPlan(
        crop_name=profile.name,
        area_acres=area_acres,
        soil_adjustment_factors={"N": n_fac, "P2O5": p_fac, "K2O": k_fac},
        target_npk_kg_per_acre={"N": n_acre, "P2O5": p_acre, "K2O": k_acre},
        total_npk_kg={"N": n_total, "P2O5": p_total, "K2O": k_total},
        commercial_products=products,
        organic_recommendation=f"Apply {round(4.0 * area_acres, 1)}-{round(5.0 * area_acres, 1)} tonnes well-decomposed FYM or compost before land preparation.",
        split_schedule=split_schedule,
        total_estimated_cost_inr=total_cost,
    )

    return ToolEnvelope(
        tool="calculate_fertilizer",
        status="ok",
        data=plan,
        provenance=Provenance(
            source=f"RICE curated recommended dose for {profile.name} (data check: {dose_check.status.replace('_', ' ')}) + soil-test adjustment",
            source_urls=dose_check.sources or ["https://soilhealth.dac.gov.in/"],
            data_mode="computed_from_user_input",
            geographic_coverage="India / Andhra Pradesh standard agronomic stoichiometry",
            freshness=crop_trust_summary(profile.crop_id, ("fertilizer_dose",)) + f"; fertilizer prices: {FERTILIZER_PRICE_AS_OF}",
            attribution=f"Stoichiometric nutrient balancing (N: {n_note}, P: {p_note}, K: {k_note}).",
        ),
        confidence=Confidence(
            level=("low" if dose_check.status == "unverified" else "high" if has_soil_test and dose_check.status == "verified" else "medium"),
            score=(0.30 if dose_check.status == "unverified" else (0.92 if has_soil_test else 0.72) if dose_check.status == "verified" else 0.60),
            rationale=(
                f"The arithmetic is exact, but the recommended dose for {profile.name} is {dose_check.status.replace('_', ' ')}: {dose_check.note}"
                if dose_check.status != "verified"
                else "Exact stoichiometric fertilizer calculation adjusted with farmer's Soil Health Card N/P/K."
                if has_soil_test
                else "Exact stoichiometric calculation from a recommended dose checked against an official source; provide Soil Health Card N/P/K to prevent over- or under-fertilizing."
            ),
        ),
        limitations=limitations,
    )
