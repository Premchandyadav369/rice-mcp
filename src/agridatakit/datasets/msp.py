"""Minimum support prices (MSP) and subsidised fertilizer bag prices, from official notifications.

MSP: Press Information Bureau releases of the Cabinet (CCEA) decisions
  * kharif crops, marketing season 2026-27 (PIB, 13 May 2026)
  * rabi crops, marketing season 2027-28 (PIB, 30 September 2026)
Fertilizer prices: replies of the Department of Fertilizers in the Lok Sabha.

MSP is the price at which government agencies buy when they procure. It is not a market price:
open-market (mandi) prices can be above or below it, and procurement is not available for every
crop in every district.
"""

from __future__ import annotations

from pydantic import BaseModel

from agridatakit.datasets.verification import VerificationRecord, record


class MspRecord(BaseModel):
    msp_id: str
    crop_id: str | None  # RICE crop_id when the commodity is one of the curated crops
    commodity: str
    variety: str
    season: str  # "kharif" or "rabi"
    marketing_season: str
    msp_inr_per_qtl: float
    previous_msp_inr_per_qtl: float
    notified_on: str
    source_url: str


_K = "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2260617"
_R = "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2316956"


def _k(msp_id: str, crop_id: str | None, commodity: str, variety: str, msp: float, prev: float) -> MspRecord:
    return MspRecord(
        msp_id=msp_id, crop_id=crop_id, commodity=commodity, variety=variety, season="kharif",
        marketing_season="KMS 2026-27", msp_inr_per_qtl=msp, previous_msp_inr_per_qtl=prev,
        notified_on="2026-05-13", source_url=_K,
    )  # fmt: skip


def _r(msp_id: str, crop_id: str | None, commodity: str, msp: float, prev: float) -> MspRecord:
    return MspRecord(
        msp_id=msp_id, crop_id=crop_id, commodity=commodity, variety="", season="rabi",
        marketing_season="RMS 2027-28", msp_inr_per_qtl=msp, previous_msp_inr_per_qtl=prev,
        notified_on="2026-09-30", source_url=_R,
    )  # fmt: skip


MSP_RECORDS: list[MspRecord] = [
    # Kharif marketing season 2026-27 (Rs per quintal; previous = 2025-26)
    _k("paddy-common", "paddy", "Paddy", "Common", 2441, 2369),
    _k("paddy-grade-a", "paddy", "Paddy", "Grade A", 2461, 2389),
    _k("jowar-hybrid", None, "Jowar", "Hybrid", 4023, 3699),
    _k("jowar-maldandi", None, "Jowar", "Maldandi", 4073, 3749),
    _k("bajra", None, "Bajra", "", 2900, 2775),
    _k("ragi", None, "Ragi", "", 5205, 4886),
    _k("maize", "maize", "Maize", "", 2410, 2400),
    _k("tur", "red_gram", "Tur / Arhar (Red Gram)", "", 8450, 8000),
    _k("moong", "green_gram", "Moong (Green Gram)", "", 8780, 8768),
    _k("urad", "black_gram", "Urad (Black Gram)", "", 8200, 7800),
    _k("groundnut", "groundnut", "Groundnut", "", 7517, 7263),
    _k("sunflower-seed", None, "Sunflower Seed", "", 8343, 7721),
    _k("soybean-yellow", "soybean", "Soybean", "Yellow", 5708, 5328),
    _k("sesamum", None, "Sesamum", "", 10346, 9846),
    _k("nigerseed", None, "Nigerseed", "", 10052, 9537),
    _k("cotton-medium-staple", "cotton", "Cotton", "Medium Staple", 8267, 7710),
    _k("cotton-long-staple", "cotton", "Cotton", "Long Staple", 8667, 8110),
    # Rabi marketing season 2027-28 (previous = RMS 2026-27)
    _r("wheat", "wheat", "Wheat", 2610, 2585),
    _r("barley", None, "Barley", 2286, 2150),
    _r("gram", "chickpea", "Gram (Chickpea)", 5958, 5875),
    _r("lentil", None, "Lentil (Masur)", 7390, 7000),
    _r("rapeseed-mustard", "mustard", "Rapeseed & Mustard", 6613, 6200),
    _r("safflower", None, "Safflower", 7215, 6540),
]

MSP_BY_ID: dict[str, MspRecord] = {m.msp_id: m for m in MSP_RECORDS}

MSP_VERIFICATION: dict[str, VerificationRecord] = {
    m.msp_id: record(
        "verified",
        f"MSP {m.marketing_season} as printed in the PIB release of {m.notified_on}.",
        "pib_msp_kharif_2026_27" if m.season == "kharif" else "pib_msp_rabi_2027_28",
    )
    for m in MSP_RECORDS
}

#: The variety used when a crop has more than one MSP (the lower, headline one).
_DEFAULT_MSP_ID = {"paddy": "paddy-common", "cotton": "cotton-medium-staple"}


def find_msp(crop_id: str) -> MspRecord | None:
    """Latest notified MSP for a RICE crop_id, or None if the crop has no MSP (e.g. mango, chilli, tomato)."""
    if crop_id in _DEFAULT_MSP_ID:
        return MSP_BY_ID[_DEFAULT_MSP_ID[crop_id]]
    for m in MSP_RECORDS:
        if m.crop_id == crop_id:
            return m
    return None


# ---------------------------------------------------------------------------
# Subsidised fertilizer prices
# ---------------------------------------------------------------------------

#: Rs per 50 kg of product. Keys match `agridatakit.intelligence.fertilizer`.
#: Urea is sold in 45 kg bags at Rs 242 (before neem-coating charge and taxes) = Rs 538 per quintal,
#: so 50 kg of urea costs Rs 269; the fertilizer calculator counts every product in 50 kg units.
FERTILIZER_PRICE_50KG_INR: dict[str, float] = {
    "Urea (46% N)": 269.0,
    "DAP (18% N, 46% P2O5)": 1350.0,
    "SSP (16% P2O5, 11% S)": 507.0,
    "MOP (60% K2O)": 1700.0,
}

FERTILIZER_PRICE_VERIFICATION: dict[str, VerificationRecord] = {
    "Urea (46% N)": record(
        "verified",
        "Statutory MRP Rs 242 per 45 kg bag (Rs 5.37-5.38 per kg), excluding neem-coating charge and taxes, unchanged since "
        "01.03.2018 (Lok Sabha replies of 28.03.2025 and 13.02.2026). Rs 269 is that price for 50 kg; a farmer pays slightly more with coating charge and GST.",
        "ls_usq_2408_fert_prices",
        "ls_sq_401_fert_prices",
    ),
    "DAP (18% N, 46% P2O5)": record(
        "verified",
        "Average MRP Rs 1350 per 50 kg bag in 2025-26 as on January 2026 (Lok Sabha reply of 13.02.2026).",
        "ls_usq_2408_fert_prices",
    ),
    "MOP (60% K2O)": record(
        "verified",
        "Average MRP Rs 1700.23 per 50 kg bag in 2025-26 as on January 2026 (Lok Sabha reply of 13.02.2026). MOP is decontrolled: companies set the MRP and it varies.",
        "ls_usq_2408_fert_prices",
    ),
    "SSP (16% P2O5, 11% S)": record(
        "partly_verified",
        "Average MRP of powdered SSP Rs 1013.90 per quintal (Rs 507 per 50 kg) in 2024-25 as on March 2025; granular SSP Rs 1082.49 per quintal "
        "(Lok Sabha reply of 28.03.2025). No 2025-26 or 2026-27 figure was found. SSP is decontrolled and prices vary by company.",
        "ls_sq_401_fert_prices",
    ),
}

FERTILIZER_PRICE_AS_OF = "DAP, MOP: January 2026; urea: statutory since 2018; SSP: March 2025"
