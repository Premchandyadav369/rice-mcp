"""Per-tree orchard fertilizer by tree age (mango, coconut) and per-plant banana schedules.

The per-hectare N-P-K figure in the RICE crop profile is for field crops and is not right for an
orchard, where the dose is given per tree and grows with the tree's age. Tables here are copied
from documents fetched on 2026-12-05:

- Mango: National Horticulture Board (NHB) bulletin "Mango - Fertilizer Requirements".
- Coconut: ICAR-CPCRI Technical Bulletin No. 133 "Coconut", Table 4.
- Banana: NHB bulletin "Banana - Manuring & Fertilization" (source: NRC Banana).
"""

from __future__ import annotations

from typing import Any

from agridatakit.datasets.crops import find_crop
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope

NHB_MANGO_URL = "https://nhb.gov.in/bulletin_files/fruits/mango/man007.pdf"
NHB_BANANA_URL = "https://nhb.gov.in/bulletin_files/fruits/banana/ban007.pdf"
CPCRI_COCONUT_URL = "https://cpcri.gov.in/filemgr/webfs/publication/Coconut_English_No133.pdf"
SOURCES_FETCHED_ON = "2026-12-05"

# NHB mango table: age (years) -> (FYM kg, N g, P g, K g) per plant per year.
# The table has rows for years 1-7 and "10th onwards"; it prints nothing for years 8 and 9.
NHB_MANGO_PER_TREE: dict[int, tuple[float, float, float, float]] = {
    1: (5, 100, 50, 100),
    2: (10, 200, 100, 200),
    3: (15, 300, 200, 300),
    4: (20, 400, 300, 400),
    5: (25, 500, 400, 500),
    6: (30, 600, 500, 600),
    7: (35, 700, 500, 700),
    10: (50, 1000, 500, 1000),
}
NHB_MANGO_APPLICATION = (
    "Entire dose of the FYM and half dose of N, P and K should be given during monsoon while the "
    "balance half is applied during the end of monsoon. Broadcast under the canopy leaving about "
    "50 cm from the tree trunk in old trees and mix into the top 15 cm of soil."
)
# ICAR Kharif Agro-Advisories for Farmers 2025, Andhra Pradesh chapter, printed pp. 13-14.
ICAR_AP_MANGO_URL = (
    "https://www.icar.org.in/sites/default/files/Circulars/"
    "ICAR-En-Kharif-Agro-Advisories-for-Farmers-2025.pdf"
)
ICAR_AP_MANGO_ADULT = (
    "Andhra Pradesh advisory for comparison: \"Fertilisers should be applied as per the leaf "
    "analysis i.e. trees more than 10 years age and in full bearing should be applied with N P "
    "and K @1 kg each (2.2 kg Urea, 1.6 kg MOP and 6 kg SSP) in basins 1.5 to 2 m distance from "
    "the main trunk.\" This gives 1 kg P for old trees where the NHB table gives 500 g."
)
NHB_MANGO_MICRONUTRIENTS = (
    "The application of micronutrients is not recommended as a routine. Need based "
    "supplementation is essential when these become limiting; apply through foliar sprays."
)

# CPCRI Table 4 "General fertilizer recommendation for coconut (g/palm)":
# year -> {"may_june": (N, P2O5, K2O) | None, "sep_oct": (N, P2O5, K2O)}
CPCRI_COCONUT_PER_PALM: dict[int, dict[str, tuple[float, float, float] | None]] = {
    1: {"may_june": None, "sep_oct": (50, 40, 135)},  # May-June column: "Planting in May-June"
    2: {"may_june": (50, 40, 135), "sep_oct": (110, 80, 270)},
    3: {"may_june": (110, 80, 270), "sep_oct": (220, 160, 540)},
    4: {"may_june": (170, 120, 400), "sep_oct": (330, 200, 800)},  # fourth year onwards
}
CPCRI_COCONUT_NOTE = (
    "Application of 500 g N, 320 g P2O5 and 1200 g K2O per palm per year is generally recommended "
    "for adult plantations (about 1 kg urea, 2 kg super phosphate and 2 kg muriate of potash). "
    "With irrigation, four split doses (March, June, September, December) are advisable. When "
    "soil available P is above 20 ppm, phosphate can be skipped for a few years."
)

# NHB banana tables (g/plant). Soil-planted suckers: month after planting -> (urea, SSP, MOP).
NHB_BANANA_BY_VARIETY: dict[str, dict[int, tuple[float, float | None, float]]] = {
    "poovan_rasthali_karpuravalli": {3: (140, 155, 130), 5: (230, 155, 320), 7: (90, None, 175)},
    "cavendish_robusta_nendran": {3: (15, 155, 130), 5: (250, 105, 320), 7: (150, None, 225)},
    "other": {3: (110, 110, 130), 5: (155, 110, 300), 7: (90, None, 160)},
}
NHB_BANANA_PRINT_NOTE = (
    "The NHB table prints 15 g urea at the 3rd month for Dwarf Cavendish / Robusta / Nendran. "
    "That is far below the other rows and may be a misprint in the source; it is reproduced as "
    "printed. Check with the horticulture officer."
)
# Tissue-culture banana: days after planting -> (urea g, or ammonium sulphate g, SSP g, MOP g)
NHB_BANANA_TISSUE_CULTURE: list[tuple[str, float | None, float | None, float | None, float]] = [
    ("30", 45, 100, 125, 50),
    ("75", 90, 195, 125, 85),
    ("110", 110, 245, 125, 85),
    ("150", 110, 245, 125, 100),
    ("180", 90, 195, 125, 100),
    ("at bunch emergence", None, None, None, 85),
]


def mango_dose_per_tree(age_years: int) -> dict[str, Any]:
    """NHB per-tree dose for a mango tree of a given age (years since planting, >= 1)."""
    if age_years < 1:
        raise ValueError("tree_age_years must be 1 or more.")
    note = None
    if age_years in NHB_MANGO_PER_TREE:
        row_age = age_years
    elif age_years >= 10:
        row_age = 10
    else:  # 8 or 9: not printed in the NHB table
        row_age = 7
        note = (
            f"The NHB table has no row for year {age_years} (it jumps from year 7 to '10th "
            "onwards'). The year-7 row is shown as the lower bound and the year-10 row as the "
            "upper bound; RICE does not interpolate."
        )
    fym, n, p, k = NHB_MANGO_PER_TREE[row_age]
    out: dict[str, Any] = {
        "table_row": "10th year onwards" if row_age == 10 else f"year {row_age}",
        "fym_kg": fym,
        "n_g": n,
        "p_g": p,
        "k_g": k,
        "note": note,
    }
    if note:
        f10, n10, p10, k10 = NHB_MANGO_PER_TREE[10]
        out["upper_bound_year_10_row"] = {"fym_kg": f10, "n_g": n10, "p_g": p10, "k_g": k10}
    return out


def coconut_dose_per_palm(age_years: int) -> dict[str, Any]:
    """CPCRI Table 4 dose for a coconut palm in its Nth year after planting."""
    if age_years < 1:
        raise ValueError("tree_age_years must be 1 or more.")
    row = CPCRI_COCONUT_PER_PALM[min(age_years, 4)]
    splits = {}
    total = [0.0, 0.0, 0.0]
    for label, dose in row.items():
        if dose is None:
            splits[label] = None
            continue
        splits[label] = {"n_g": dose[0], "p2o5_g": dose[1], "k2o_g": dose[2]}
        total = [t + d for t, d in zip(total, dose, strict=True)]
    return {
        "table_row": "fourth year onwards" if age_years >= 4 else f"year {age_years}",
        "splits": splits,
        "n_g": total[0],
        "p2o5_g": total[1],
        "k2o_g": total[2],
    }


def get_orchard_fertilizer(
    crop: str,
    tree_age_years: int | None = None,
    number_of_trees: int = 1,
    banana_variety_group: str = "cavendish_robusta_nendran",
) -> ToolEnvelope[dict[str, Any]]:
    """Per-tree N-P-K by tree age and number of trees (mango, coconut), or the per-plant banana
    schedule, from NHB / ICAR-CPCRI tables. Other crops: says the table is not available."""
    profile = find_crop(crop)
    if profile is None:
        raise ValueError(f"Unknown crop '{crop}'.")
    if number_of_trees < 1 or number_of_trees > 100000:
        raise ValueError("number_of_trees must be between 1 and 100,000.")
    limitations = [
        "A general recommendation from the cited bulletin, not a soil-test based dose. Soil and "
        "leaf analysis, variety, yield level and irrigation change it.",
        "Amounts are nutrients per tree, not bags of fertilizer; the fertilizer product and its "
        "nutrient content decide the quantity to buy.",
    ]
    warnings: list[str] = []
    n = number_of_trees

    if profile.crop_id == "mango":
        if tree_age_years is None:
            raise ValueError("tree_age_years is required for mango.")
        per = mango_dose_per_tree(int(tree_age_years))
        if per["note"]:
            warnings.append(per["note"])
        limitations.append(
            "The NHB table heads its columns 'N (g)', 'P (g)', 'K (g)' and does not say whether P "
            "and K mean P2O5 and K2O (the usual convention in Indian recommendations) or the elements."
        )
        data: dict[str, Any] = {
            "crop": profile.name,
            "tree_age_years": int(tree_age_years),
            "number_of_trees": n,
            "per_tree_per_year": per,
            "total_for_orchard_per_year": {
                "fym_kg": per["fym_kg"] * n,
                "n_kg": round(per["n_g"] * n / 1000.0, 2),
                "p_kg": round(per["p_g"] * n / 1000.0, 2),
                "k_kg": round(per["k_g"] * n / 1000.0, 2),
            },
            "how_to_apply": NHB_MANGO_APPLICATION,
            "micronutrients": NHB_MANGO_MICRONUTRIENTS,
            "andhra_pradesh_cross_reference": {
                "text": ICAR_AP_MANGO_ADULT,
                "source": "ICAR Kharif Agro-Advisories for Farmers 2025, Andhra Pradesh chapter, pp. 13-14",
                "source_url": ICAR_AP_MANGO_URL,
            },
            "table": {str(a): dict(zip(("fym_kg", "n_g", "p_g", "k_g"), v, strict=True)) for a, v in NHB_MANGO_PER_TREE.items()},
        }
        source, url = "National Horticulture Board: Mango - Fertilizer Requirements", NHB_MANGO_URL
    elif profile.crop_id == "coconut":
        if tree_age_years is None:
            raise ValueError("tree_age_years is required for coconut.")
        per = coconut_dose_per_palm(int(tree_age_years))
        data = {
            "crop": profile.name,
            "tree_age_years": int(tree_age_years),
            "number_of_trees": n,
            "per_tree_per_year": per,
            "total_for_orchard_per_year": {
                "n_kg": round(per["n_g"] * n / 1000.0, 2),
                "p2o5_kg": round(per["p2o5_g"] * n / 1000.0, 2),
                "k2o_kg": round(per["k2o_g"] * n / 1000.0, 2),
            },
            "how_to_apply": CPCRI_COCONUT_NOTE,
        }
        source, url = "ICAR-CPCRI Technical Bulletin No. 133 'Coconut', Table 4", CPCRI_COCONUT_URL
    elif profile.crop_id == "banana":
        group = banana_variety_group.strip().lower()
        if group not in NHB_BANANA_BY_VARIETY:
            raise ValueError(f"banana_variety_group must be one of: {', '.join(NHB_BANANA_BY_VARIETY)}.")
        sched = [
            {"month_after_planting": m, "urea_g": u, "ssp_g": s, "mop_g": k}
            for m, (u, s, k) in NHB_BANANA_BY_VARIETY[group].items()
        ]
        if group == "cavendish_robusta_nendran":
            warnings.append(NHB_BANANA_PRINT_NOTE)
        limitations.append("Banana is dosed per plant by month after planting, not by tree age; tree_age_years is ignored.")
        data = {
            "crop": profile.name,
            "number_of_plants": n,
            "variety_group": group,
            "per_plant_schedule_fertilizer_g": sched,
            "total_for_plantation_kg": {
                "urea_kg": round(sum(r["urea_g"] for r in sched) * n / 1000.0, 1),
                "ssp_kg": round(sum(r["ssp_g"] or 0 for r in sched) * n / 1000.0, 1),
                "mop_kg": round(sum(r["mop_g"] for r in sched) * n / 1000.0, 1),
            },
            "tissue_culture_schedule_g_per_plant": [
                {"days_after_planting": d, "urea_g": u, "or_ammonium_sulphate_g": a, "ssp_g": s, "mop_g": k}
                for d, u, a, s, k in NHB_BANANA_TISSUE_CULTURE
            ],
            "organic_manure": "For a good yield, 40-50 t/ha of well-decomposed FYM is incorporated into the soil.",
            "amounts_are": "grams of fertilizer product (urea, SSP, MOP) per plant, as printed by NHB",
        }
        source, url = "National Horticulture Board: Banana - Manuring & Fertilization (source: NRC Banana)", NHB_BANANA_URL
    else:
        return ToolEnvelope(
            tool="get_orchard_fertilizer",
            status="partial",
            data={
                "crop": profile.name,
                "available": False,
                "message": f"Per-tree fertilizer table not available for {profile.name}. Tables are loaded for mango, coconut and banana only.",
            },
            provenance=Provenance(
                source="NHB / ICAR-CPCRI orchard fertilizer tables",
                source_urls=[NHB_MANGO_URL, CPCRI_COCONUT_URL, NHB_BANANA_URL],
                data_mode="curated_dataset",
                geographic_coverage="India",
                freshness=f"Sources fetched {SOURCES_FETCHED_ON}",
            ),
            confidence=Confidence(level="low", score=0.0, rationale="No table for this crop."),
            limitations=limitations,
        )
    data["available"] = True
    return ToolEnvelope(
        tool="get_orchard_fertilizer",
        status="ok",
        data=data,
        provenance=Provenance(
            source=source,
            source_urls=[url],
            data_mode="curated_dataset",
            geographic_coverage="India (general recommendation, not Andhra Pradesh specific)",
            freshness=f"Source fetched {SOURCES_FETCHED_ON}; the bulletin itself is undated",
            attribution="National Horticulture Board / ICAR.",
        ),
        confidence=Confidence(
            level="medium",
            score=0.7,
            rationale="Copied from a government bulletin; general dose, not adjusted for this orchard's soil.",
        ),
        limitations=limitations,
        warnings=warnings,
    )
