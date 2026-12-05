"""Government agricultural scheme discovery & eligibility matching engine."""

from __future__ import annotations

from agridatakit.datasets.schemes import SCHEMES_DATASET, SCHEMES_VERIFIED_DATE
from agridatakit.schemas import (
    Confidence,
    Provenance,
    SchemeRecord,
    SchemeSearchReport,
    ToolEnvelope,
)


def find_schemes(
    state: str = "Andhra Pradesh",
    category: str | None = None,
    query: str | None = None,
    farmer_land_acres: float | None = None,
) -> ToolEnvelope[SchemeSearchReport]:
    """Find matching Central and State agricultural schemes with eligibility & official URLs."""
    st = state.strip().lower()
    matches: list[SchemeRecord] = []

    for s in SCHEMES_DATASET:
        if s.level == "State" and st not in s.state.lower():
            continue
        if category and category.strip().lower() not in s.category.lower():
            continue
        if query and query.strip():
            q = query.strip().lower()
            haystack = " ".join(
                [s.name, s.category, s.benefit_summary, " ".join(s.eligibility)]
            ).lower()
            if not any(tok in haystack for tok in q.split()):
                continue
        matches.append(s)

    # Sort state-specific schemes first when user asked for that state
    matches.sort(key=lambda r: (0 if r.level == "State" else 1, r.name))

    notes: list[str] = [
        "Scheme subsidy percentages, seasonal enrollment deadlines, and CCRC/e-Crop rules can change by government order (GO); verify on the official portal or nearest Rythu Seva Kendra (RSK) / CSC."
    ]
    if farmer_land_acres is not None and farmer_land_acres <= 5.0:
        notes.append(
            f"With {farmer_land_acres} acres (<=5 acres = Small/Marginal farmer), you qualify for the highest micro-irrigation subsidy slabs under PMKSY / APMIP."
        )

    return ToolEnvelope(
        tool="find_schemes",
        status="ok" if matches else "partial",
        data=SchemeSearchReport(
            state=state,
            query=query,
            farmer_land_acres=farmer_land_acres,
            schemes=matches,
        ),
        provenance=Provenance(
            source="RICE Curated Central & Andhra Pradesh Agricultural Schemes Registry",
            source_urls=[
                "https://pmkisan.gov.in/",
                "https://pmfby.gov.in/",
                "https://apagrisnet.gov.in/",
                "https://apmip.ap.gov.in/",
            ],
            data_mode="curated_dataset",
            geographic_coverage=f"Central (All India) + {state}",
            freshness=f"Registry verified {SCHEMES_VERIFIED_DATE}",
            attribution="Official Government of India & Government of Andhra Pradesh scheme portals.",
        ),
        confidence=Confidence(
            level="high" if matches else "low",
            score=0.86 if matches else 0.30,
            rationale="Verified official scheme URLs, benefits, and core eligibility criteria.",
        ),
        limitations=notes,
    )
