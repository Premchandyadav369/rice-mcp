"""ICAR Soil Health Card interpreter with optional live SoilGrids baseline fusion."""

from __future__ import annotations

import httpx

from agridatakit.connectors.soilgrids import fetch_soil_profile
from agridatakit.geo import resolve_location
from agridatakit.schemas import (
    Confidence,
    GeoPoint,
    Provenance,
    SoilAnalysisReport,
    SoilParameterAssessment,
    ToolEnvelope,
)


def rate_ph(ph: float) -> tuple[str, float, str]:
    if ph < 5.5:
        return (
            "Strongly Acidic",
            45.0,
            "Nutrient lockup (P, Ca, Mg) & Al toxicity risk; apply agricultural lime (CaCO3).",
        )
    if ph < 6.5:
        return (
            "Slightly Acidic",
            85.0,
            "Suitable for paddy, mango, potato, and turmeric; monitor P availability.",
        )
    if ph <= 7.5:
        return (
            "Neutral (Optimal)",
            100.0,
            "Ideal nutrient availability for almost all Indian field and horticulture crops.",
        )
    if ph <= 8.5:
        return (
            "Moderately Alkaline",
            72.0,
            "Zinc and Iron micronutrient deficiency likely; add FYM/green manure and gypsum if sodic.",
        )
    return (
        "Strongly Alkaline / Sodic",
        40.0,
        "High sodicity risk; apply gypsum as per gypsum-requirement test and leach with good water.",
    )


def rate_icar_nutrient(param: str, val: float) -> tuple[str, float, str, str]:
    """Official ICAR Soil Health Card low/medium/high classification."""
    if param == "Organic Carbon":
        if val < 0.50:
            return ("Low", 50.0, "0.50 - 0.75 %", "Apply 5-10 tonnes/acre FYM, vermicompost, or green manure (dhaincha/sunhemp).")
        if val <= 0.75:
            return ("Medium", 82.0, "0.50 - 0.75 %", "Maintain organic matter via crop residue incorporation and compost.")
        return ("High", 100.0, "0.50 - 0.75 %", "Rich organic matter supporting strong microbial activity and water retention.")
    if param == "Available Nitrogen (N)":
        if val < 280.0:
            return ("Low", 55.0, "280 - 560 kg/ha", "Increase recommended N dose by +25% and split applications.")
        if val <= 560.0:
            return ("Medium", 88.0, "280 - 560 kg/ha", "Apply standard state-recommended N dose in splits.")
        return ("High", 95.0, "280 - 560 kg/ha", "Reduce recommended N dose by 25% to avoid lodging and pest buildup.")
    if param == "Available Phosphorus (P)":
        if val < 10.0:
            return ("Low", 55.0, "10 - 25 kg/ha", "Increase recommended P2O5 dose by +25%; apply basal with PSB biofertilizer.")
        if val <= 25.0:
            return ("Medium", 88.0, "10 - 25 kg/ha", "Apply standard basal P2O5 dose.")
        return ("High", 95.0, "10 - 25 kg/ha", "Reduce recommended P2O5 dose by 25%; avoid excess DAP.")
    if param == "Available Potassium (K)":
        if val < 108.0:
            return ("Low", 55.0, "108 - 280 kg/ha", "Increase recommended K2O dose by +25% (crucial for fruit quality & drought tolerance).")
        if val <= 280.0:
            return ("Medium", 88.0, "108 - 280 kg/ha", "Apply standard K2O dose.")
        return ("High", 95.0, "108 - 280 kg/ha", "Reduce recommended K2O dose by 25%.")
    if param == "Electrical Conductivity (EC)":
        if val < 1.0:
            return ("Normal (Non-Saline)", 100.0, "< 1.0 dS/m", "Safe salinity level for all crops.")
        if val <= 2.0:
            return ("Critical for Germination", 70.0, "< 1.0 dS/m", "Sensitive pulses/vegetables may suffer; improve drainage.")
        if val <= 4.0:
            return ("Saline", 45.0, "< 1.0 dS/m", "Leach salts with good-quality irrigation; prefer salt-tolerant varieties (cotton, barley, coconut).")
        return ("Strongly Saline", 25.0, "< 1.0 dS/m", "Severe salinity stress; reclamation and sub-surface drainage required.")
    raise ValueError(f"Unknown nutrient parameter: {param}")


async def analyze_soil(
    ph: float | None = None,
    organic_carbon_pct: float | None = None,
    nitrogen_kg_ha: float | None = None,
    phosphorus_kg_ha: float | None = None,
    potassium_kg_ha: float | None = None,
    ec_ds_m: float | None = None,
    soil_texture: str | None = None,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    client: httpx.AsyncClient | None = None,
) -> ToolEnvelope[SoilAnalysisReport]:
    """Analyze Soil Health Card lab parameters and/or enrich with live SoilGrids baseline."""
    geo: GeoPoint | None = None
    soilgrids_used = False
    limitations: list[str] = []

    if location or (latitude is not None and longitude is not None):
        geo = await resolve_location(location, latitude, longitude, client=client)
        if ph is None or organic_carbon_pct is None or soil_texture is None:
            try:
                sg_env = await fetch_soil_profile(
                    location=geo.name,
                    latitude=geo.latitude,
                    longitude=geo.longitude,
                    client=client,
                )
                top = sg_env.data.depth_0_5cm
                if ph is None and top.ph is not None:
                    ph = top.ph
                    soilgrids_used = True
                if organic_carbon_pct is None and top.organic_carbon_pct is not None:
                    organic_carbon_pct = top.organic_carbon_pct
                    soilgrids_used = True
                if soil_texture is None and top.usda_texture is not None:
                    soil_texture = top.usda_texture
                    soilgrids_used = True
                if soilgrids_used:
                    limitations.append(
                        "Missing lab values (pH/OC/texture) were filled from 250m ISRIC SoilGrids baseline; confirm with a lab Soil Health Card."
                    )
            except Exception:
                limitations.append("Could not fetch SoilGrids baseline; analyzed supplied parameters only.")

    assessments: list[SoilParameterAssessment] = []
    scores: list[float] = []
    amendments: list[str] = []

    if ph is not None:
        if not (2.5 <= ph <= 11.0):
            raise ValueError(f"Soil pH={ph} is outside physically plausible agricultural range (2.5-11.0).")
        rating, score, note = rate_ph(ph)
        assessments.append(
            SoilParameterAssessment(
                parameter="Soil pH",
                value=round(ph, 2),
                unit="pH",
                rating=rating,
                optimal_range="6.5 - 7.5",
                note=note,
            )
        )
        scores.append(score)
        if ph < 5.5:
            amendments.append("Apply 200-400 kg/acre agricultural lime (CaCO3) 2-3 weeks before sowing.")
        elif ph > 8.2:
            amendments.append("Apply 200-500 kg/acre agricultural gypsum + green manuring (Dhaincha) to lower alkalinity.")

    for param_name, val, unit in [
        ("Organic Carbon", organic_carbon_pct, "%"),
        ("Available Nitrogen (N)", nitrogen_kg_ha, "kg/ha"),
        ("Available Phosphorus (P)", phosphorus_kg_ha, "kg/ha"),
        ("Available Potassium (K)", potassium_kg_ha, "kg/ha"),
        ("Electrical Conductivity (EC)", ec_ds_m, "dS/m"),
    ]:
        if val is not None:
            if val < 0:
                raise ValueError(f"{param_name} cannot be negative (got {val}).")
            rating, score, opt, note = rate_icar_nutrient(param_name, val)
            assessments.append(
                SoilParameterAssessment(
                    parameter=param_name,
                    value=round(val, 2),
                    unit=unit,
                    rating=rating,
                    optimal_range=opt,
                    note=note,
                )
            )
            scores.append(score)
            if rating in ("Low", "Saline", "Strongly Saline"):
                amendments.append(f"{param_name} ({rating}): {note}")

    if not assessments:
        raise ValueError(
            "Provide at least one soil parameter (pH, OC, N, P, K, EC) or a location/coordinates to fetch SoilGrids baseline."
        )

    if nitrogen_kg_ha is None or phosphorus_kg_ha is None or potassium_kg_ha is None:
        limitations.append(
            "Available N, P, or K lab readings were not all provided; obtain a free ICAR Soil Health Card test for exact fertilizer dosing."
        )

    overall_score = round(sum(scores) / len(scores), 1)
    if overall_score >= 80.0:
        overall_rating = "Good"
    elif overall_score >= 60.0:
        overall_rating = "Moderate"
    else:
        overall_rating = "Needs Improvement"

    suitable_groups: list[str] = []
    tex_l = (soil_texture or "").lower()
    if "clay" in tex_l:
        suitable_groups.extend(["Paddy", "Cotton", "Chilli", "Chickpea", "Black Gram"])
    elif "sand" in tex_l:
        suitable_groups.extend(["Groundnut", "Mango", "Coconut", "Watermelon/Vegetables", "Red Gram"])
    else:
        suitable_groups.extend(["Mango", "Maize", "Tomato", "Banana", "Turmeric", "Pulses", "Paddy"])

    if not amendments:
        amendments.append("Soil parameters are within balanced range; maintain 4-5 tonnes/acre FYM or compost annually.")

    report = SoilAnalysisReport(
        location=geo,
        soil_texture=soil_texture,
        overall_health_score=overall_score,
        overall_rating=overall_rating,
        assessments=assessments,
        amendments=amendments,
        suitable_crop_groups=suitable_groups,
        soilgrids_baseline_used=soilgrids_used,
    )

    user_npk_count = sum(x is not None for x in (nitrogen_kg_ha, phosphorus_kg_ha, potassium_kg_ha))
    conf_score = 0.90 if (user_npk_count == 3 and ph is not None and not soilgrids_used) else (0.74 if not soilgrids_used else 0.62)
    conf_level = "high" if conf_score >= 0.85 else "medium"

    return ToolEnvelope(
        tool="analyze_soil",
        status="ok",
        data=report,
        provenance=Provenance(
            source=(
                "ICAR Soil Health Card Standards + ISRIC SoilGrids v2.0"
                if soilgrids_used
                else "ICAR Soil Health Card Interpretation Standards (Department of Agriculture, Govt. of India)"
            ),
            source_urls=["https://soilhealth.dac.gov.in/"]
            + (["https://rest.isric.org/soilgrids/v2.0/properties/query"] if soilgrids_used else []),
            data_mode="hybrid" if soilgrids_used else "computed_from_user_input",
            geographic_coverage=f"{geo.name}, {geo.state or geo.country}" if geo else "Farmer plot (user lab test)",
            freshness="Computed from supplied lab values / live SoilGrids baseline",
            attribution="ICAR Soil Testing & Soil Health Card classification thresholds.",
        ),
        confidence=Confidence(
            level=conf_level,
            score=conf_score,
            rationale=(
                "Complete lab Soil Health Card parameters provided."
                if conf_level == "high"
                else "Partial parameters or satellite SoilGrids baseline used; full lab test recommended for micronutrients (Zn, B, Fe, S)."
            ),
        ),
        limitations=limitations
        + ["Micronutrients (Zinc, Boron, Iron, Sulphur) are not assessed unless separately tested."],
    )
