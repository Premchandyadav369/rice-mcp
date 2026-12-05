"""Government agricultural scheme discovery & eligibility matching engine."""

from __future__ import annotations

from agridatakit.datasets.schemes import SCHEME_VERIFICATION, SCHEMES_DATASET, SCHEMES_VERIFIED_DATE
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
    # Say how far each matched scheme was verified (docs/DATA_VERIFICATION.md).
    for s in matches:
        rec = SCHEME_VERIFICATION.get(s.scheme_id)
        if rec is None or rec.status != "verified":
            status = rec.status.replace("_", " ").upper() if rec else "UNVERIFIED"
            notes.append(f"{s.name.split(' (')[0]}: {status}. {rec.note if rec else 'Not checked against any source.'}")
    notes.append("The documents_required lists were not checked against any official source for any scheme.")
    n_verified = sum(1 for s in matches if SCHEME_VERIFICATION.get(s.scheme_id) and SCHEME_VERIFICATION[s.scheme_id].status == "verified")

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
            source_urls=[s.official_url for s in matches],
            data_mode="curated_dataset",
            geographic_coverage=f"Central (All India) + {state}",
            freshness=f"Benefit summaries checked {SCHEMES_VERIFIED_DATE}: {n_verified} of {len(matches)} matched schemes verified, the rest partly verified (see limitations)",
            attribution="Official Government of India & Government of Andhra Pradesh scheme portals.",
        ),
        confidence=Confidence(
            level=("low" if not matches else "high" if n_verified == len(matches) else "medium"),
            score=(0.30 if not matches else 0.85 if n_verified == len(matches) else 0.65),
            rationale="Benefit amounts were checked against official sources on the date shown; eligibility details and document lists were not fully checked, and scheme terms change by government order.",
        ),
        limitations=notes,
    )
