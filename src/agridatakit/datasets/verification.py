"""Verification records for the curated RICE datasets.

Every curated row (crop, scheme, pesticide, MSP, fertilizer price, placeholder mandi price)
carries a `VerificationRecord`: a status, the sources that were actually fetched, the date of
the check and a short note. Nothing here is "verified" unless a source was fetched and matched.

One way to ask "how trustworthy is this?" from code:

    from agridatakit.datasets.verification import verification_for, dataset_trust, trust_note

    verification_for("crops", "chilli", "fertilizer_dose").status   # -> "verified"
    trust_note("crops", "banana", "fertilizer_dose")                 # -> one line for `limitations`
    dataset_trust()                                                  # -> counts per dataset

Statuses
--------
verified         a fetched official source states this value (possibly after we corrected it).
partly_verified  a fetched source supports it only in part: a proxy row, one season or zone,
                 a derived figure, a secondary citation, or only some sub-values.
unverified       nothing was checked, or the check failed. The value came from model memory.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

VerificationStatus = Literal["verified", "partly_verified", "unverified"]

#: Date of the verification pass that produced these records.
CHECKED_ON = "2026-12-05"

#: How a source was read. Several Indian government hosts refuse connections from the
#: (non-Indian) machine this check ran on, so some official documents were read through
#: an archive copy or through the text extract a web-search provider holds for that URL.
ACCESS_DIRECT = "fetched directly"
ACCESS_PROXY = "fetched through a fetch proxy (host blocks direct access from outside India)"
ACCESS_EXTRACT = "text extract of this URL returned by a web-search provider (host blocks direct access)"
ACCESS_ARCHIVE = "Internet Archive copy (host blocks direct access)"
ACCESS_MIRROR = "copy of the official document on a non-government host"

#: Sources fetched on CHECKED_ON. key -> (title, url, how it was read).
SOURCES: dict[str, tuple[str, str, str]] = {
    # --- pesticides ---
    "cibrc_banned_2026": (
        "CIB&RC / DPPQS: List of pesticides which are banned, refused registration and restricted in use (updated 31.07.2026)",
        "https://ppqs.gov.in/sites/default/files/list_of_pesticides_which_are_banned_refused_registration_and_restricted_in_use.pdf",
        ACCESS_EXTRACT + "; the extract omits banned-list entries 37 onward and sections B-C",
    ),
    "cibrc_banned_2021": (
        "CIB&RC / DPPQS: List of pesticides which are banned, refused registration and restricted use (as on 01.03.2021), full text",
        "http://web.archive.org/web/20221030230446/http://ppqs.gov.in/sites/default/files/list_of_pesticides_which_are_banned_refused_registration_and_restricted_in_use.pdf",
        ACCESS_ARCHIVE,
    ),
    "cibrc_herbicides_mup_2026": (
        "CIB&RC: Major uses of pesticides - herbicides (as on 30.09.2026)",
        "https://ppqs.gov.in/sites/default/files/4.%20Herbicides%20MUP%20as%20on%2030.09.2026.pdf",
        ACCESS_EXTRACT,
    ),
    # --- agronomy ---
    "angrau_rars_tirupati_2016": (
        "ANGRAU, RARS Tirupati: Southern Zone production recommendations for kharif & rabi 2016-17",
        "https://rarstpt.org/wp-content/uploads/2021/07/Management-practices-for-2015-16.pdf",
        ACCESS_DIRECT,
    ),
    "cess_ap_fertiliser_2026": (
        "CESS Hyderabad for RySS / Dept of Agriculture, Govt of AP (March 2026): Fertiliser consumption, costs and returns in AP, "
        "Tables 3.12-3.13 quoting ANGRAU Vyavasaya Panchangam doses",
        "https://apcnf.in/wp-content/uploads/2026/05/Fertliser-Consumption-Costs-Returns-Final-Report_30_03_2026_CESS-1.pdf",
        ACCESS_DIRECT + "; secondary citation of ANGRAU",
    ),
    "icar_iiss_gfr_2026": (
        "ICAR-Indian Institute of Soil Science: District-wise general fertilizer recommendations for major crops in India (June 2026)",
        "https://icar-ciah.org/include/pdf/advisory/2026/jun_2026/GFR_district_wise_03062026.pdf",
        ACCESS_DIRECT,
    ),
    "tnau_mango": (
        "TNAU Agritech Portal: Horticulture - Fruits - Mango",
        "https://agritech.tnau.ac.in/horticulture/horti_fruits_mango.html",
        ACCESS_PROXY,
    ),
    "tnau_banana": (
        "TNAU Agritech Portal: Horticulture - Fruits - Banana",
        "https://agritech.tnau.ac.in/horticulture/horti_fruits_banana.html",
        ACCESS_PROXY,
    ),
    "fao56_table12": (
        "FAO Irrigation and Drainage Paper 56, Chapter 6, Table 12: single crop coefficients Kc ini / Kc mid / Kc end",
        "https://www.fao.org/3/x0490e/x0490e0b.htm",
        ACCESS_DIRECT,
    ),
    # --- prices ---
    "pib_msp_kharif_2026_27": (
        "PIB 13 May 2026: Cabinet approves MSP for kharif crops for marketing season 2026-27",
        "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2260617",
        ACCESS_PROXY,
    ),
    "pib_msp_rabi_2027_28": (
        "PIB 30 Sep 2026: Cabinet approves MSP for rabi crops for marketing season 2027-28",
        "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2316956",
        ACCESS_PROXY,
    ),
    "ls_usq_2408_fert_prices": (
        "Lok Sabha unstarred question 2408 answered 13.02.2026, Dept of Fertilizers: MRP of urea, DAP and MOP",
        "https://sansad.in/getFile/loksabhaquestions/annex/187/AU2408_7DUvno.pdf?source=pqals",
        ACCESS_DIRECT,
    ),
    "ls_sq_401_fert_prices": (
        "Lok Sabha starred question 401 answered 28.03.2025, Dept of Fertilizers: prices of fertilizers (annexure: average MRP per quintal)",
        "https://sansad.in/getFile/loksabhaquestions/annex/184/AS401_134ihG.pdf?source=pqals",
        ACCESS_DIRECT,
    ),
    # --- schemes ---
    "pib_pmkisan": (
        "PIB 8 Aug 2023: PM-KISAN, Rs 6000 a year in three instalments of Rs 2000",
        "https://www.pib.gov.in/PressReleasePage.aspx?PRID=1946816",
        ACCESS_EXTRACT,
    ),
    "ap_go_ms_33_annadata": (
        "Govt of Andhra Pradesh G.O.Ms.No.33 dated 01.08.2025: Annadatha Sukhibhava - PM Kisan scheme guidelines",
        "https://sz9hqtwyx4u8lkom.public.blob.vercel-storage.com/sources/state-ap-annadatha-sukhibhava-go-ms-33-2025-08-01.pdf",
        ACCESS_MIRROR,
    ),
    "hindu_annadata_2026": (
        "The Hindu, 18 June 2026: Annadatha Sukhibhava, PM-KISAN benefits to be released in A.P. on June 20",
        "https://www.thehindu.com/news/national/andhra-pradesh/annadatha-sukhibhava-pm-kisan-benefits-to-be-released-in-ap-on-june-20/article71117796.ece",
        ACCESS_DIRECT + "; press report, not a government source",
    ),
    "pib_pmfby_2026": (
        "PIB 10 Mar 2026: PMFBY farmer premium caps (2% kharif, 1.5% rabi, 5% commercial/horticultural)",
        "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2237736",
        ACCESS_EXTRACT,
    ),
    "pib_kcc_miss_2026": (
        "PIB 11 Mar 2026: Kisan Credit Card and Modified Interest Subvention Scheme",
        "https://pib.gov.in/PressReleasePage.aspx?PRID=2238004",
        ACCESS_PROXY,
    ),
    "shc_support_page": (
        "Soil Health Card portal: support page (12 parameters)",
        "https://www.soilhealth.dac.gov.in/support",
        ACCESS_EXTRACT,
    ),
    "pib_pdmc_2026": (
        "PIB 29 Aug 2026: Per Drop More Crop, 55% for small and marginal farmers and 45% for others, up to 5 ha",
        "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2304480",
        ACCESS_PROXY,
    ),
    "apmip_krishna_district": (
        "Krishna District, Govt of Andhra Pradesh: Andhra Pradesh Micro Irrigation Project (APMIP)",
        "https://krishna.ap.gov.in/apmip",
        ACCESS_DIRECT,
    ),
    "apmip_tirupati_district": (
        "Tirupati District, Govt of Andhra Pradesh: Andhra Pradesh Micro Irrigation Project (APMIP)",
        "https://tirupati.ap.gov.in/andhra-pradesh-micro-irrigation-project-apmip",
        ACCESS_DIRECT,
    ),
    "ls_usq_1554_enam_ap": (
        "Lok Sabha unstarred question 1554 answered 09.12.2025: APMCs integrated with e-NAM, Annexure I list of 33 e-NAM mandis in Andhra Pradesh (SFAC copy)",
        "https://sfacindia.com/UploadFile/Statistics/L.S.Q.%20Dy.%20No.%201554%20dt.%2009.12.2025.pdf",
        ACCESS_EXTRACT,
    ),
    "midh_guidelines_2025": (
        "MIDH Operational Guidelines 2025 (NCCD copy): credit-linked back-ended assistance 35% general / 50% NE, Himalayan and scheduled areas",
        "https://www.nccd.gov.in/uploads/MIDH_Operational_Guidelines_2025_478eb946da.pdf",
        ACCESS_EXTRACT,
    ),
    "aif_main_features": (
        "Agriculture Infrastructure Fund portal: main features and FAQs",
        "https://agriinfra.dac.gov.in/Home/MainFeatures",
        ACCESS_EXTRACT,
    ),
    "smam_guidelines_2026": (
        "Revised SMAM Guidelines, August 2026",
        "https://agrimachinery.nic.in/Files/Guidelines/SMAM_2026.pdf",
        ACCESS_DIRECT,
    ),
    # --- geography ---
    "open_meteo_geocoding": (
        "Open-Meteo Geocoding API (GeoNames data, CC BY 4.0)",
        "https://geocoding-api.open-meteo.com/v1/search",
        ACCESS_DIRECT,
    ),
}


class VerificationRecord(BaseModel):
    """What was checked for one row or one field, and what the check found."""

    status: VerificationStatus
    sources: list[str] = Field(default_factory=list, description="URLs that were fetched for this check.")
    checked_on: str | None = Field(default=None, description="ISO date of the check; None if never checked.")
    note: str = ""


def record(status: VerificationStatus, note: str, *source_keys: str) -> VerificationRecord:
    """Build a record from keys of `SOURCES`. An unverified record with no sources has no check date."""
    urls = [SOURCES[k][1] for k in source_keys]
    return VerificationRecord(
        status=status,
        sources=urls,
        checked_on=CHECKED_ON if (urls or status != "unverified") else None,
        note=note,
    )


NOT_CHECKED = VerificationRecord(
    status="unverified",
    note="Not checked against any source; the value was written from model memory.",
)


def combine(records: list[VerificationRecord], note: str = "") -> VerificationRecord:
    """Roll field records up into one row record: all verified -> verified, none -> unverified, else partly."""
    statuses = {r.status for r in records}
    if statuses == {"verified"}:
        status: VerificationStatus = "verified"
    elif statuses <= {"unverified"}:
        status = "unverified"
    else:
        status = "partly_verified"
    sources: list[str] = []
    for r in records:
        for u in r.sources:
            if u not in sources:
                sources.append(u)
    counts = {s: sum(1 for r in records if r.status == s) for s in ("verified", "partly_verified", "unverified")}
    summary = (
        f"{counts['verified']} field groups verified, {counts['partly_verified']} partly verified, "
        f"{counts['unverified']} unverified."
    )
    return VerificationRecord(
        status=status,
        sources=sources,
        checked_on=CHECKED_ON if sources else None,
        note=(note + " " + summary).strip(),
    )


# ---------------------------------------------------------------------------
# One lookup for every dataset
# ---------------------------------------------------------------------------

DATASETS = ("crops", "schemes", "pesticides", "msp", "fertilizer_prices", "mandi_placeholders")


def _tables() -> dict[str, dict[str, VerificationRecord]]:
    """Row-level records per dataset. Imported lazily: the dataset modules import this module."""
    from agridatakit.datasets.crops import CROP_FIELD_VERIFICATION
    from agridatakit.datasets.mandis import MANDI_VERIFICATION
    from agridatakit.datasets.msp import FERTILIZER_PRICE_VERIFICATION, MSP_VERIFICATION
    from agridatakit.datasets.pesticides import PESTICIDE_VERIFICATION
    from agridatakit.datasets.schemes import SCHEME_VERIFICATION

    return {
        "crops": {cid: combine(list(fields.values())) for cid, fields in CROP_FIELD_VERIFICATION.items()},
        "schemes": SCHEME_VERIFICATION,
        "pesticides": PESTICIDE_VERIFICATION,
        "msp": MSP_VERIFICATION,
        "fertilizer_prices": FERTILIZER_PRICE_VERIFICATION,
        "mandi_placeholders": MANDI_VERIFICATION,
    }


def verification_for(dataset: str, row_id: str, field: str | None = None) -> VerificationRecord:
    """Return the verification record of a row, or of one field group of a crop row.

    Unknown rows and fields are reported as unverified rather than raising, so a caller can
    never get a better answer than the data supports.
    """
    if dataset == "crops" and field is not None:
        from agridatakit.datasets.crops import CROP_FIELD_VERIFICATION

        return CROP_FIELD_VERIFICATION.get(row_id, {}).get(field, NOT_CHECKED)
    return _tables().get(dataset, {}).get(row_id, NOT_CHECKED)


def trust_note(dataset: str, row_id: str, field: str | None = None, label: str | None = None) -> str:
    """One line for a tool's `limitations`, e.g. 'fertilizer dose for Banana: UNVERIFIED - ...'."""
    rec = verification_for(dataset, row_id, field)
    what = label or (f"{field.replace('_', ' ')} for {row_id}" if field else f"{dataset} row {row_id}")
    status = rec.status.replace("_", " ").upper() if rec.status != "verified" else "verified"
    when = f" (checked {rec.checked_on})" if rec.checked_on else ""
    return f"{what}: {status}{when}. {rec.note}".strip()


def dataset_trust(dataset: str | None = None) -> dict:
    """Counts of verified / partly verified / unverified rows, for one dataset or for all of them."""
    tables = _tables()
    if dataset is not None:
        rows = tables[dataset]
        out = {"rows": len(rows), "verified": 0, "partly_verified": 0, "unverified": 0}
        for rec in rows.values():
            out[rec.status] += 1
        out["checked_on"] = CHECKED_ON
        if dataset == "crops":
            from agridatakit.datasets.crops import CROP_FIELD_VERIFICATION

            fields = {"field_groups": 0, "verified": 0, "partly_verified": 0, "unverified": 0}
            for per_crop in CROP_FIELD_VERIFICATION.values():
                for rec in per_crop.values():
                    fields["field_groups"] += 1
                    fields[rec.status] += 1
            out["crop_field_groups"] = fields
        return out
    return {name: dataset_trust(name) for name in tables}


def worst_status(records: list[VerificationRecord]) -> VerificationStatus:
    """The least trustworthy status in a list (unverified < partly_verified < verified)."""
    order = {"unverified": 0, "partly_verified": 1, "verified": 2}
    if not records:
        return "unverified"
    return min((r.status for r in records), key=lambda s: order[s])
