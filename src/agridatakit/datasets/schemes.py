"""Central & Andhra Pradesh government agricultural schemes.

First written from model memory. On 2026-12-05 the benefit summaries and official URLs were
checked against official sources and corrected; `SCHEME_VERIFICATION` at the bottom records, per
scheme, what was checked, how the source was read and what remains unchecked. The
`documents_required` lists were NOT checked for any scheme.

Many government hosts refuse connections from outside India, so "URL check" below means what
could be observed from the machine the check ran on: HTTP 200, a refusal that still proves the
host exists (HTTP 403 / timeout with a DNS record), or no DNS record at all.
"""

from __future__ import annotations

from agridatakit.datasets.verification import CHECKED_ON, VerificationRecord, record
from agridatakit.schemas import SchemeRecord

#: Date of the last check. Kept under its old name because other modules import it; it does not
#: mean every scheme is verified (see SCHEME_VERIFICATION).
SCHEMES_VERIFIED_DATE = CHECKED_ON
_V = f"{CHECKED_ON} (benefit verified)"
_P = f"{CHECKED_ON} (partly verified)"

SCHEMES_DATASET: list[SchemeRecord] = [
    SchemeRecord(
        scheme_id="pm-kisan",
        name="PM-KISAN (Pradhan Mantri Kisan Samman Nidhi)",
        level="Central",
        state="All India",
        category="Income Support",
        benefit_summary="₹6,000 per year in three equal ₹2,000 direct bank transfer (DBT) installments.",
        eligibility=[
            "Landholding farmer families with cultivable land records (RoR / Pattadar Passbook).",
            "Excludes income-tax payers and specified institutional/constitutional post holders.",
        ],
        documents_required=["Aadhaar", "Land ownership record (Webland/Pattadar)", "Aadhaar-seeded Bank Account"],
        official_url="https://pmkisan.gov.in/",
        last_verified=_V,
    ),
    SchemeRecord(
        scheme_id="annadata-sukhibhava-ap",
        name="Annadata Sukhibhava (Andhra Pradesh Farmer Investment Support)",
        level="State",
        state="Andhra Pradesh",
        category="Income Support",
        benefit_summary="₹20,000 per farmer family per year, which includes the ₹6,000 PM-KISAN benefit (G.O.Ms.No.33 dated 01.08.2025). Landless tenant cultivators get ₹20,000 per year from the State budget. Paid in instalments together with PM-KISAN.",
        eligibility=[
            "Landholder farmer families who together own at least 10 cents of cultivable land, and families cultivating RoFR lands.",
            "Landless tenant farmers / cultivators as defined in the Government Order (how they are identified, e.g. CCRC and e-Crop, was not checked).",
            "Excludes institutional landholders and higher-economic-status families (constitutional post holders, ministers, legislators, government employees and others listed in the Order).",
        ],
        documents_required=["Aadhaar", "AP Pattadar Passbook or CCRC", "e-Crop Registration", "Bank Account"],
        official_url="https://annadathasukhibhava.ap.gov.in/",
        last_verified=_P,
    ),
    SchemeRecord(
        scheme_id="pmfby",
        name="PMFBY (Pradhan Mantri Fasal Bima Yojana)",
        level="Central",
        state="All India",
        category="Crop Insurance",
        benefit_summary="Crop insurance at capped farmer premiums: at most 2% of the sum insured for kharif crops, 1.5% for rabi food-grain and oilseed crops, and 5% for commercial / horticultural crops; governments pay the rest of the premium.",
        eligibility=[
            "All farmers growing notified crops in notified areas (loanee & non-loanee, including tenant farmers).",
            "Must enroll before seasonal cut-off date via bank, CSC, or PMFBY portal.",
        ],
        documents_required=["Aadhaar", "Land record / tenancy agreement", "Sowing certificate / e-Crop", "Bank Account"],
        official_url="https://pmfby.gov.in/",
        last_verified=_V,
    ),
    SchemeRecord(
        scheme_id="kcc",
        name="Kisan Credit Card (KCC) with Modified Interest Subvention",
        level="Central",
        state="All India",
        category="Credit & Finance",
        benefit_summary="Short-term agricultural loans through KCC at 7% interest under the Modified Interest Subvention Scheme, with a further 3% off for prompt repayment (4% effective), on loans up to ₹3 lakh. PIB (March 2026) also reports the limit being enhanced to ₹5 lakh: confirm the current limit with your bank.",
        eligibility=[
            "Individual/joint cultivators, tenant farmers, sharecroppers, SHGs, and allied fisheries/animal husbandry farmers.",
        ],
        documents_required=["Aadhaar / KYC", "Land record / cultivation proof", "Passport photo", "Bank application"],
        official_url="https://fasalrin.gov.in/",
        last_verified=_P,
    ),
    SchemeRecord(
        scheme_id="soil-health-card",
        name="Soil Health Card (SHC) Scheme",
        level="Central",
        state="All India",
        category="Soil & Advisory",
        benefit_summary="A Soil Health Card reporting 12 soil parameters (N, P, K, S, Zn, Fe, Cu, Mn, B, pH, EC, OC) with fertilizer recommendations for the farm.",
        eligibility=["All farmers across India via District Soil Testing Labs / Krishi Vigyan Kendras / Rythu Seva Kendras."],
        documents_required=["Aadhaar", "Survey number / plot location"],
        official_url="https://soilhealth.dac.gov.in/",
        last_verified=_P,
    ),
    SchemeRecord(
        scheme_id="pmksy-pdmc",
        name="PMKSY — Per Drop More Crop (Micro-Irrigation Subsidy)",
        level="Central",
        state="All India",
        category="Irrigation",
        benefit_summary="Financial assistance of 55% for small and marginal farmers and 45% for other farmers to install drip or sprinkler micro-irrigation, for up to 5 hectares per beneficiary; some States add their own top-up.",
        eligibility=[
            "Farmers with valid land records and assured water source (borewell/open well/canal).",
            "Higher rate (55%) for small and marginal farmers.",
        ],
        documents_required=["Aadhaar", "Land record", "Water source certificate", "Quotation from empanelled supplier"],
        official_url="https://pmksy.gov.in/",
        last_verified=_V,
    ),
    SchemeRecord(
        scheme_id="apmip",
        name="APMIP (Andhra Pradesh Micro Irrigation Project)",
        level="State",
        state="Andhra Pradesh",
        category="Irrigation",
        benefit_summary="Drip irrigation subsidy in Andhra Pradesh, as published by Krishna district: 100% for SC/ST small and marginal farmers and 90% for other small and marginal farmers (under 5 acres, limited to ₹2 lakh), 70% for 5-10 acres (limit ₹2.8 lakh), 50% above 10 acres (limit ₹4 lakh). Sprinklers: 55% for small and marginal farmers (Tirupati district page). Slabs differ between district pages and by year.",
        eligibility=[
            "Andhra Pradesh farmers; the subsidy rate depends on landholding size and category (see benefit). Area ceilings and crop priorities were not checked.",
        ],
        documents_required=["Aadhaar", "Webland 1B / Adangal", "Bank Passbook", "Caste certificate (if applicable)"],
        official_url="https://horticulturedept.ap.gov.in/",
        last_verified=_P,
    ),
    SchemeRecord(
        scheme_id="enam",
        name="e-NAM (Electronic National Agriculture Market)",
        level="Central",
        state="All India",
        category="Market Access",
        benefit_summary="Pan-India transparent online mandi auction platform enabling inter-mandi bidding, assaying, and direct digital payment to farmers.",
        eligibility=["Any farmer selling notified agricultural commodities at integrated APMC / AMC yards (including Guntur, Kurnool, Adoni, Madanapalle, Duggirala)."],
        documents_required=["Aadhaar", "Bank account with IFSC", "Mobile number"],
        official_url="https://enam.gov.in/web/",
        last_verified=_P,
    ),
    SchemeRecord(
        scheme_id="midh-postharvest",
        name="MIDH (Mission for Integrated Development of Horticulture) — Post-Harvest & Cold Chain",
        level="Central",
        state="All India",
        category="Post-Harvest & Cold Chain",
        benefit_summary="Credit-linked back-ended assistance for post-harvest infrastructure such as pack houses and cold-chain components: 35% of cost in general areas and 50% in North-East, Himalayan and scheduled areas (MIDH Operational Guidelines 2025; rates and cost norms differ by component).",
        eligibility=[
            "Individual horticulture farmers, FPOs, cooperatives, and rural agri-entrepreneurs.",
        ],
        documents_required=["DPR (Detailed Project Report)", "Land lease/ownership proof", "Bank term-loan sanction", "KYC"],
        official_url="https://midh.gov.in/",
        last_verified=_P,
    ),
    SchemeRecord(
        scheme_id="aif",
        name="Agriculture Infrastructure Fund (AIF)",
        level="Central",
        state="All India",
        category="Post-Harvest & Cold Chain",
        benefit_summary="3% a year interest subvention on loans up to ₹2 crore, and credit-guarantee cover (CGTMSE fee paid by Government) for loans up to ₹2 crore, for post-harvest and farm-gate infrastructure. There is no capital subsidy under AIF.",
        eligibility=[
            "Farmers, FPOs, PACS, agri-startups, and rural entrepreneurs building post-harvest management infrastructure.",
        ],
        documents_required=["Project proposal / DPR", "KYC", "Bank appraisal", "Land/site proof"],
        official_url="https://agriinfra.dac.gov.in/",
        last_verified=_V,
    ),
    SchemeRecord(
        scheme_id="smam",
        name="SMAM (Sub-Mission on Agricultural Mechanization) & Custom Hiring Centres",
        level="Central",
        state="All India",
        category="Machinery & Drones",
        benefit_summary="Machines on individual ownership: 50% of cost for small and marginal, SC/ST, women and North-East / Himalayan farmers, 40% for other farmers, up to machine-wise ceilings. Custom Hiring Centres: 40% of project cost up to ₹250 lakh. Kisan Drone CHC set up by an agriculture graduate: 50% of the drone cost or ₹5 lakh, whichever is less (SMAM guidelines, August 2026).",
        eligibility=["Individual farmers, FPOs, rural entrepreneurs, and cooperative societies."],
        documents_required=["Aadhaar", "Land record", "Quotation from approved manufacturer", "Bank Account"],
        official_url="https://agrimachinery.nic.in/",
        last_verified=_V,
    ),
]

SCHEME_BY_ID: dict[str, SchemeRecord] = {s.scheme_id: s for s in SCHEMES_DATASET}

_DOCS = " The documents_required list was not checked."
_BLOCKED = "the host has a DNS record but refused the check machine (outside India)"

SCHEME_VERIFICATION: dict[str, VerificationRecord] = {
    "pm-kisan": record(
        "verified",
        "Rs 6000 a year in three instalments of Rs 2000 to landholding farmer families, subject to exclusion criteria (PIB). "
        "URL check: https://pmkisan.gov.in/ answered HTTP 200." + _DOCS,
        "pib_pmkisan",
    ),
    "annadata-sukhibhava-ap": record(
        "partly_verified",
        "Benefit rewritten from the Government Order G.O.Ms.No.33 of 01.08.2025 (Rs 20,000 per family per year including Rs 6,000 PM-KISAN), "
        "read from a copy on a non-government host, and a press report of the June 2026 instalment (Rs 5,000 State + Rs 2,000 PM-KISAN). "
        "The earlier text gave no amount. URL corrected from apagrisnet.gov.in to the scheme portal annadathasukhibhava.ap.gov.in; "
        "URL check: " + _BLOCKED + ", so the page itself was not seen." + _DOCS,
        "ap_go_ms_33_annadata",
        "hindu_annadata_2026",
    ),
    "pmfby": record(
        "verified",
        "Farmer premium caps of 2% (kharif), 1.5% (rabi) and 5% (commercial / horticultural) confirmed in PIB releases of March and August 2026. "
        "URL check: https://pmfby.gov.in/ answered HTTP 200. Tenant-farmer eligibility and cut-off rules were not checked." + _DOCS,
        "pib_pmfby_2026",
    ),
    "kcc": record(
        "partly_verified",
        "PIB (11 March 2026) states 7% interest with 3% prompt-repayment subvention (4% effective) on short-term loans up to Rs 3 lakh, and also that the "
        "MISS loan limit is enhanced to Rs 5 lakh; which limit is in force could not be settled (the RBI circular could not be fetched). "
        "URL corrected from nabard.org (not the scheme page) to the Kisan Rin portal; URL check: https://fasalrin.gov.in/ answered HTTP 200." + _DOCS,
        "pib_kcc_miss_2026",
    ),
    "soil-health-card": record(
        "partly_verified",
        "The 12 parameters are confirmed by the Soil Health Card portal. The earlier claim that testing is 'free/subsidized' was removed because no source was "
        "checked for the fee. URL check: " + _BLOCKED + " (HTTP 403)." + _DOCS,
        "shc_support_page",
    ),
    "pmksy-pdmc": record(
        "verified",
        "55% for small and marginal farmers, 45% for other farmers, up to five hectares per beneficiary (PIB, 29 August 2026). "
        "URL check: https://pmksy.gov.in/ - " + _BLOCKED + " (HTTP 403). The water-source requirement was not checked." + _DOCS,
        "pib_pdmc_2026",
    ),
    "apmip": record(
        "partly_verified",
        "Subsidy slabs taken from the Krishna and Tirupati district pages of the Government of Andhra Pradesh; the two pages do not list identical slabs "
        "and carry no date, so the current-year pattern is not confirmed. URL corrected: apmip.ap.gov.in has NO DNS record; the Krishna district page "
        "gives https://horticulturedept.ap.gov.in as the APMIP website (" + _BLOCKED + ")." + _DOCS,
        "apmip_krishna_district",
        "apmip_tirupati_district",
    ),
    "enam": record(
        "partly_verified",
        "Guntur, Kurnool, Adoni, Madanapalle and Duggirala are all in the list of 33 e-NAM mandis of Andhra Pradesh annexed to Lok Sabha question 1554 "
        "(9 December 2025). The description of platform features was not checked against a source. URL corrected to https://enam.gov.in/web/ "
        "(HTTP 200); https://www.enam.gov.in/ timed out." + _DOCS,
        "ls_usq_1554_enam_ap",
    ),
    "midh-postharvest": record(
        "partly_verified",
        "35% (general areas) and 50% (NE, Himalayan, scheduled areas) credit-linked back-ended assistance is confirmed for pack-house and cold-chain "
        "components in the MIDH Operational Guidelines 2025; which components and cost ceilings apply was not checked item by item. "
        "URL check: https://midh.gov.in/ - " + _BLOCKED + " (HTTP 403)." + _DOCS,
        "midh_guidelines_2025",
    ),
    "aif": record(
        "verified",
        "3% interest subvention up to Rs 2 crore and CGTMSE credit-guarantee cover for loans up to Rs 2 crore, no capital subsidy (AIF portal main features and FAQs). "
        "URL check: https://agriinfra.dac.gov.in/ - " + _BLOCKED + " (HTTP 403)." + _DOCS,
        "aif_main_features",
    ),
    "smam": record(
        "verified",
        "Rates rewritten from the Revised SMAM Guidelines of August 2026, fetched directly. The earlier '40%-75% for Kisan Drones' was not found there and was removed. "
        "URL check: https://agrimachinery.nic.in/ answered HTTP 200." + _DOCS,
        "smam_guidelines_2026",
    ),
}
