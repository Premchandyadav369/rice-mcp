"""Pesticides banned or restricted in India, from the official CIB&RC / DPPQS list.

Source: "List of pesticides which are banned, refused registration and restricted in use",
Directorate of Plant Protection, Quarantine & Storage (ppqs.gov.in).

How it was read on 2026-12-05 (ppqs.gov.in refuses connections from outside India):
  * the list updated 31.07.2026, as the text extract a web-search provider holds for the official
    PDF URL. That extract shows banned-list entries 1-36 and the whole "restricted" section, but
    not banned-list entries 37 onward;
  * the full list as on 01.03.2021, from the Internet Archive copy of the same official PDF.

So an entry is `verified` when it appears in the 2026 text, and `partly_verified` when it could
only be confirmed in the 2021 list (it was banned then; that it is still listed in 2026 was not
seen). Nothing in this file comes from memory alone.

Not included: section II (refused registration), section D (withdrawn) and restrictions with no
farm relevance here (cypermethrin 3% smoke generator, dazomet on tea).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from agridatakit.datasets.verification import VerificationRecord, record

PesticideLegalStatus = Literal["banned", "restricted", "registered_high_hazard"]

_SO_2018 = "S.O. 3951(E) dated 08.08.2018"
_SO_2023 = "S.O. 4294(E) dated 03.10.2023"
_SO_2001 = "S.O. 682(E) dated 17.07.2001"


class PesticideRule(BaseModel):
    """One banned or restricted active ingredient."""

    name: str
    match_terms: list[str] = Field(..., description="Lower-case spellings to look for in text.")
    legal_status: PesticideLegalStatus
    rule: str = Field(..., description="What the official list says, in plain words.")
    legal_reference: str = ""
    verification: VerificationRecord


def _banned(name: str, ref: str = "", terms: list[str] | None = None, in_2026_text: bool = True) -> PesticideRule:
    if in_2026_text:
        ver = record(
            "verified",
            "Listed under 'banned for manufacture, import and use' in the official list updated 31.07.2026.",
            "cibrc_banned_2026",
            "cibrc_banned_2021",
        )
    else:
        ver = record(
            "partly_verified",
            "Listed as banned in the official list as on 01.03.2021 (full text read). The part of the "
            "31.07.2026 list that could be read does not reach this entry, so its current listing was not seen.",
            "cibrc_banned_2021",
        )
    return PesticideRule(
        name=name,
        match_terms=terms or [name.lower()],
        legal_status="banned",
        rule=f"Banned in India for manufacture, import and use{f' ({ref})' if ref else ''}.",
        legal_reference=ref,
        verification=ver,
    )


def _restricted(name: str, rule: str, ref: str, terms: list[str] | None = None) -> PesticideRule:
    return PesticideRule(
        name=name,
        match_terms=terms or [name.lower()],
        legal_status="restricted",
        rule=rule,
        legal_reference=ref,
        verification=record(
            "verified",
            "Listed under 'pesticides restricted for use in the country' in the official list updated 31.07.2026.",
            "cibrc_banned_2026",
        ),
    )


PESTICIDE_RULES: list[PesticideRule] = [
    # ---- I.A Banned for manufacture, import and use (entries seen in the 31.07.2026 text) ----
    _banned("Alachlor", _SO_2018),
    _banned("Aldicarb", _SO_2001),
    _banned("Aldrin"),
    _banned("Benzene Hexachloride", terms=["benzene hexachloride", "hexachlorocyclohexane"]),
    _banned("Benomyl", _SO_2018),
    _banned("Calcium Cyanide"),
    _banned("Carbaryl", _SO_2018),
    _banned("Chlorbenzilate", _SO_2001, terms=["chlorbenzilate", "chlorobenzilate"]),
    _banned("Chlordane"),
    _banned("Chlorofenvinphos", terms=["chlorofenvinphos", "chlorfenvinphos"]),
    _banned("Copper Acetoarsenite"),
    _banned("Diazinon", _SO_2018),
    _banned("Dibromochloropropane (DBCP)", "S.O. 569(E) dated 25.07.1989", terms=["dibromochloropropane", "dbcp"]),
    _banned("Dichlorvos", _SO_2018, terms=["dichlorvos", "dichlorovos", "ddvp"]),
    _banned("Dicofol", _SO_2023),
    _banned("Dieldrin", _SO_2001),
    _banned("Dinocap", _SO_2023),
    _banned(
        "Endosulfan",
        "Supreme Court order in Writ Petition (Civil) 213 of 2011, 13.05.2011, disposed 10.01.2017",
        terms=["endosulfan", "endosulphan"],
    ),
    _banned("Endrin"),
    _banned(
        "Ethyl Mercury Chloride / Methoxy Ethyl Mercury Chloride",
        "methoxy ethyl mercury chloride: " + _SO_2018,
        terms=["ethyl mercury chloride"],
    ),
    _banned("Ethylene Dibromide (EDB)", _SO_2001, terms=["ethylene dibromide"]),
    _banned("Fenarimol", _SO_2018),
    _banned("Fenthion", _SO_2018),
    _banned("Heptachlor"),
    _banned("Lindane (Gamma-HCH)", terms=["lindane", "gamma-hch", "gamma hch"]),
    _banned("Linuron", _SO_2018),
    _banned("Maleic Hydrazide", _SO_2001),
    _banned("Menazon"),
    _banned("Methomyl", _SO_2023),
    _banned(
        "Parathion (Methyl Parathion and Ethyl Parathion)",
        "methyl parathion: " + _SO_2018,
        terms=["parathion"],
    ),
    _banned("Metoxuron"),
    _banned("Nitrofen"),
    _banned("Pentachloro Nitrobenzene (PCNB)", "S.O. 569(E) dated 25.07.1989", terms=["pentachloro nitrobenzene", "pentachloronitrobenzene", "pcnb"]),
    # ---- I.A entries confirmed only in the 01.03.2021 list ----
    _banned("Pentachlorophenol", in_2026_text=False),
    _banned("Phenyl Mercury Acetate", in_2026_text=False),
    _banned("Phorate", _SO_2018, in_2026_text=False),
    _banned("Phosphamidon", _SO_2018, in_2026_text=False),
    _banned("Sodium Cyanide", _SO_2018 + "; banned for insecticidal purpose only", in_2026_text=False),
    _banned("Sodium Methane Arsonate", in_2026_text=False),
    _banned("Tetradifon", in_2026_text=False),
    _banned("Thiometon", _SO_2018, in_2026_text=False),
    _banned("Toxaphene (Camphechlor)", "S.O. 569(E) dated 25.07.1989", terms=["toxaphene", "camphechlor"], in_2026_text=False),
    _banned("Triazophos", _SO_2018, in_2026_text=False),
    _banned("Tridemorph", _SO_2018, in_2026_text=False),
    _banned("Trichloro Acetic Acid (TCA)", _SO_2001, terms=["trichloro acetic acid", "trichloroacetic acid"], in_2026_text=False),
    _banned("Trichlorfon", _SO_2018, terms=["trichlorfon", "trichlorphon"], in_2026_text=False),
    # ---- III. Restricted for use in the country (31.07.2026 text) ----
    _restricted(
        "Aluminium Phosphide",
        "Restricted in India: may be used only by government bodies or pest control operators under expert "
        "supervision (15% 12 g and 6% tablets excepted); tube packs of 10 and 20 tablets of 3 g are banned.",
        "G.S.R. 371(E) dated 20.05.1999; S.O. 677(E) dated 17.07.2001",
        terms=["aluminium phosphide", "aluminum phosphide"],
    ),
    _restricted(
        "Captafol",
        "Restricted in India: foliar spray is banned; allowed only as a seed dresser. Captafol 80% powder is banned for use in the country.",
        "S.O. 569(E) dated 25.07.1989; S.O. 679(E) dated 17.07.2001",
    ),
    _restricted(
        "Carbofuran",
        "Restricted in India: every formulation except carbofuran 3% encapsulated granule (CG), with its label crops, "
        "is to be stopped from use; carbofuran 50% SP is banned.",
        _SO_2023 + "; S.O. 678(E) dated 17.07.2001",
        terms=["carbofuran", "carbofuron"],
    ),
    _restricted(
        "Chlorpyriphos",
        "Restricted in India (not a general ban): banned for use on ber, citrus and tobacco.",
        _SO_2023,
        terms=["chlorpyriphos", "chlorpyrifos"],
    ),
    _restricted(
        "DDT",
        "Restricted in India: use in agriculture is withdrawn; allowed only for the public health programme.",
        "S.O. 378(E) dated 26.05.1989; S.O. 295(E) dated 08.03.2006",
        terms=["ddt"],
    ),
    _restricted(
        "Dimethoate",
        "Restricted in India (not a general ban): banned for use on fruits and vegetables that are eaten raw.",
        _SO_2023,
    ),
    _restricted(
        "Fenitrothion",
        "Restricted in India: banned in agriculture except locust control in scheduled desert areas and public health.",
        "S.O. 706(E) dated 03.05.2007",
    ),
    _restricted(
        "Malathion",
        "Restricted in India (not a general ban): banned for use on sorghum, pea, soybean, castor, sunflower, bhindi, "
        "brinjal, cauliflower, radish, turnip, tomato, apple, mango and grape.",
        _SO_2023,
    ),
    _restricted(
        "Mancozeb",
        "Restricted in India (not a general ban): banned for use on guava, jowar and tapioca.",
        _SO_2023,
    ),
    _restricted(
        "Methyl Bromide",
        "Restricted in India: may be used only by government bodies or pest control operators under expert supervision.",
        "G.S.R. 371(E) dated 20.05.1999",
    ),
    _restricted(
        "Monocrotophos",
        "Restricted in India: banned for use on vegetables.",
        "S.O. 1482(E) dated 10.10.2005",
    ),
    _restricted(
        "Oxyfluorfen",
        "Restricted in India (not a general ban): banned for use on potato and groundnut.",
        _SO_2023,
    ),
    _restricted(
        "Quinalphos",
        "Restricted in India (not a general ban): banned for use on jute, cardamom and sorghum.",
        _SO_2023,
        terms=["quinalphos", "quinolphos"],
    ),
    _restricted(
        "Trifluralin",
        "Restricted in India: every use except on wheat is banned; toxic to aquatic organisms, not to be used near water bodies.",
        _SO_2018,
    ),
    # ---- Not banned, kept because an earlier version of this table implied a ban ----
    PesticideRule(
        name="Paraquat",
        match_terms=["paraquat"],
        legal_status="registered_high_hazard",
        rule=(
            "Paraquat dimethyl sulphate is banned in India. Paraquat dichloride 24% SL is NOT banned: it is a registered "
            "herbicide for the crops on its label. Use it only as the label says, with protective equipment."
        ),
        legal_reference="Banned list entry 'Paraquat Dimethyl Sulphate'; CIB&RC major uses of herbicides as on 30.09.2026",
        verification=record(
            "partly_verified",
            "Legal status verified: only the dimethyl sulphate salt is in the banned list (31.07.2026 text), and paraquat "
            "dichloride 24% SL is in the CIB&RC registered-uses list (30.09.2026). The handling advice is RICE's own caution; "
            "no toxicity source was fetched.",
            "cibrc_banned_2026",
            "cibrc_herbicides_mup_2026",
        ),
    ),
]

PESTICIDE_BY_NAME: dict[str, PesticideRule] = {p.name: p for p in PESTICIDE_RULES}

PESTICIDE_VERIFICATION: dict[str, VerificationRecord] = {p.name: p.verification for p in PESTICIDE_RULES}


def _alert_text(p: PesticideRule) -> str:
    ver = p.verification
    if ver.status == "verified":
        basis = f"Source: official CIB&RC list updated 31.07.2026, checked {ver.checked_on}."
    elif p.legal_status == "banned":
        basis = (
            f"Source: official CIB&RC list as on 01.03.2021, checked {ver.checked_on}; "
            "its entry in the 2026 list could not be read (partly verified)."
        )
    else:
        basis = f"Legal status checked {ver.checked_on} against the official CIB&RC lists (partly verified: the handling advice is RICE's own)."
    return f"{p.rule} {basis}"


def build_scan_table() -> dict[str, str]:
    """term -> alert text, for `agridatakit.guardrails.scan_chemical_safety` (substring match on lower-cased text).

    One term per rule is used unless the rule has spelling variants; terms are chosen so that
    no term is a substring of another rule's term (so one chemical gives one alert).
    """
    table: dict[str, str] = {}
    for p in PESTICIDE_RULES:
        text = _alert_text(p)
        for term in p.match_terms:
            table[term] = text
    return table
