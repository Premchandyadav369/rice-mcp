"""Intercropping, rotation and micronutrient advice as sourced lookup tables.

Nothing here is computed or inferred. Every entry is a sentence copied (lightly trimmed) from a
document fetched on 2026-12-05, with the document and page. A crop with no entry gets
"no sourced advice loaded", not a guess.

Sources:
- ICAR Kharif Agro-Advisories for Farmers 2025, Andhra Pradesh chapter (printed pages 7-14).
- National Horticulture Board bulletins: banana (nutritional deficiency), mango.
- ICAR-CPCRI Technical Bulletin No. 133 "Coconut".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agridatakit.datasets.crops import find_crop
from agridatakit.intelligence.crop_calendar import ICAR_KHARIF_2025_URL
from agridatakit.intelligence.orchard import CPCRI_COCONUT_URL, NHB_BANANA_URL, NHB_MANGO_URL
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope

SOURCES_FETCHED_ON = "2026-12-05"
ICAR_AP = "ICAR Kharif Agro-Advisories for Farmers 2025, Andhra Pradesh chapter"
NHB_BANANA = "National Horticulture Board: Banana - Manuring & Fertilization, 'Nutritional Deficiency'"
NHB_MANGO = "National Horticulture Board: Mango - Fertilizer Requirements"
CPCRI = "ICAR-CPCRI Technical Bulletin No. 133 'Coconut'"
TOPICS = ("intercropping", "rotation", "micronutrient")


@dataclass(frozen=True)
class Advice:
    topic: str  # intercropping | rotation | micronutrient
    crops: tuple[str, ...]  # RICE crop_ids, or plain lower-case names for crops without a profile
    text: str
    source: str
    url: str
    page: str = ""


ADVICE: list[Advice] = [
    # ---- intercropping and border crops ----
    Advice("intercropping", ("groundnut", "red_gram"), "Groundnut: adopt intercropping with redgram at 7:1 / 11:1 / 15:1 ratio as per convenience and availability of sowing equipment.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 8"),
    Advice("intercropping", ("groundnut",), "Groundnut: take up sowing of bajra / jowar (4-8 rows) as border crops all around the field to avoid transmission of vectors like thrips which spread PSND / PBND diseases.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 8"),
    Advice("intercropping", ("maize",), "Maize (fall armyworm management): sowing of border crop with grain sorghum and intercrop with cowpea (few rows).", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 8"),
    Advice("intercropping", ("sunflower", "groundnut", "red_gram"), "Sunflower: take up intercrops such as groundnut and redgram (Sunflower : Groundnut 2:4 ratio; Sunflower : Redgram 2:1 ratio).", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 9"),
    Advice("intercropping", ("cotton", "red_gram"), "Cotton: sow non-Bt cotton / redgram around the Bt cotton as refuge crop to avoid build-up of resistance against bollworms.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 11"),
    Advice("intercropping", ("jowar", "sorghum", "red_gram"), "Jowar: follow 1:2 ratio of jowar + redgram intercropping. Intercropping of sorghum reduces wilt incidence in pigeonpea.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 12"),
    Advice("intercropping", ("ragi", "finger millet", "red_gram"), "Finger millet: take up intercropping of ragi and redgram in 8:2 ratio, and ragi : field bean in 8:1 ratio.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 13"),
    Advice("intercropping", ("bajra", "pearl millet", "red_gram", "groundnut"), "Bajra: take up intercropping of Bajra : Redgram / Groundnut in 2:1 ratio.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 13"),
    Advice("intercropping", ("coconut",), "Coconut: cultivate turmeric, ginger, yam, colocasia, seasonal vegetables, pulses and groundnut in young gardens of below 5 years age. Plant cocoa, banana, pepper, pineapple, papaya, heliconia as intercrops in old and bearing gardens.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 13"),
    # ---- rotation / preceding crops ----
    Advice("rotation", ("paddy",), "Paddy: grow green manure crops (dhaincha, sunhemp, pillipesara and cowpea) as preceding crop to paddy and apply soil test-based fertilizers.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 7"),
    Advice("rotation", ("chickpea", "foxtail millet"), "In chickpea areas, take up foxtail millet as a preceding crop to chickpea (foxtail millet in kharif, chickpea in rabi). A short duration foxtail millet variety like SIA 3222 (Garuda) may be sown as preceding crop in rainfed black soils instead of keeping fallow.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 13"),
    # ---- micronutrients and secondary nutrients ----
    Advice("micronutrient", ("cotton",), "Cotton: spray 10 g MgSO4 per litre at 45 and 70 DAS to manage Mg deficiency. Spray 2 g ZnSO4 per litre 2-3 times at 5-6 days interval to manage Zn deficiency; apply 20 kg ZnSO4 per acre in soil once in three years. Spray 1-1.5 g borax per litre at 60-90 DAS twice at weekly intervals to manage boron deficiency.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 11"),
    Advice("micronutrient", ("black_gram", "green_gram"), "Blackgram and greengram: to correct iron deficiency, spray FeSO4 at 0.5 per cent twice at 7-10 days interval.", ICAR_AP, ICAR_KHARIF_2025_URL, "pp. 10-11"),
    Advice("micronutrient", ("sugarcane",), "Sugarcane: spray zinc sulphate (2 g/L) and ferrous sulphate (10-20 g/L) at 45-60 days after planting where zinc and iron deficiencies are observed.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 12"),
    Advice("micronutrient", ("sunflower",), "Sunflower: in sulphur-deficient soils apply 10 kg sulphur per acre in gypsum form (55 kg/acre). If boron deficiency is noticed, spray 2 g of borax per litre of water using 200 litres per acre.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 9"),
    Advice("micronutrient", ("chickpea",), "Bengalgram: basal application of fertilizers 20 kg N, 50 kg P2O5, 40 kg S per ha.", ICAR_AP, ICAR_KHARIF_2025_URL, "p. 10"),
    Advice("micronutrient", ("mango",), "Mango: micronutrient deficiencies can be controlled by spraying 5 g zinc sulphate + 2.5 g ferrous sulphate + 2 g borax + 2 g calcium sulphate + 3 g magnesium sulphate 3 times per year in June/July, September/October and December/January. (The advisory does not print the volume of water for these amounts.)", ICAR_AP, ICAR_KHARIF_2025_URL, "pp. 13-14"),
    Advice("micronutrient", ("mango",), "Mango: the application of micronutrients is not recommended as a routine. Need based supplementation is essential when these become limiting; apply micronutrients through foliar sprays.", NHB_MANGO, NHB_MANGO_URL),
    Advice("micronutrient", ("banana",), "Banana, zinc deficiency (mostly in limed or high pH soils): spray zinc sulphate (0.5%) on the leaves.", NHB_BANANA, NHB_BANANA_URL),
    Advice("micronutrient", ("banana",), "Banana, iron deficiency (younger leaves turn yellow or white): spray iron sulphate (0.5%) along with urea (1%) on the leaves.", NHB_BANANA, NHB_BANANA_URL),
    Advice("micronutrient", ("banana",), "Banana, boron deficiency: apply borax (25 g/plant) in the soil around the root zone.", NHB_BANANA, NHB_BANANA_URL),
    Advice("micronutrient", ("banana",), "Banana, manganese deficiency: spray manganese sulphate (0.5%) on the leaves. Copper deficiency: spray copper sulphate (0.5%) on the leaves.", NHB_BANANA, NHB_BANANA_URL),
    Advice("micronutrient", ("banana",), "Banana, magnesium deficiency: apply magnesium sulphate (25 g/plant) followed by irrigation. Calcium deficiency: apply lime (50 g/plant) followed by irrigation. Sulphur deficiency: apply complex fertilizer (20:20:0:15) at 20 g/plant followed by irrigation.", NHB_BANANA, NHB_BANANA_URL),
    Advice("micronutrient", ("coconut",), "Coconut: for palms showing yellowing of leaves due to magnesium deficiency, 0.5 kg of magnesium sulphate can be applied in the basin along with other fertilizers during September-October. Where boron deficiency is observed, about 75 g of borax is to be applied at bi-monthly intervals till the symptom disappears.", CPCRI, CPCRI_COCONUT_URL, "p. 13"),
]


def _crop_key(crop: str) -> tuple[str, str]:
    profile = find_crop(crop)
    if profile is not None:
        return profile.crop_id, profile.name
    key = " ".join(crop.strip().lower().split())
    if not key:
        raise ValueError("crop is required.")
    return key, crop.strip()


def lookup_advice(crop: str, topic: str | None = None) -> list[dict[str, Any]]:
    """Sourced advice entries that mention the crop (optionally only one topic)."""
    if topic is not None and topic not in TOPICS:
        raise ValueError(f"topic must be one of: {', '.join(TOPICS)}.")
    key, _ = _crop_key(crop)
    return [
        {
            "topic": a.topic,
            "advice": a.text,
            "source": a.source + (f", {a.page}" if a.page else ""),
            "source_url": a.url,
            "fetched": SOURCES_FETCHED_ON,
        }
        for a in ADVICE
        if key in a.crops and (topic is None or a.topic == topic)
    ]


def get_cropping_system_advice(crop: str, topic: str | None = None) -> ToolEnvelope[dict[str, Any]]:
    """Intercropping, rotation and micronutrient advice for a crop, quoted from ICAR / NHB / CPCRI
    documents. Returns "no sourced advice loaded" for crops or topics without an entry."""
    topic = topic.strip().lower() if topic else None
    key, name = _crop_key(crop)
    entries = lookup_advice(crop, topic)
    by_topic = {t: [e for e in entries if e["topic"] == t] for t in TOPICS if topic in (None, t)}
    missing = [t for t, v in by_topic.items() if not v]
    data: dict[str, Any] = {
        "crop": name,
        "crop_key": key,
        "available": bool(entries),
        "advice": by_topic,
        "topics_without_sourced_advice": missing,
        "message": None if entries else f"No sourced intercropping, rotation or micronutrient advice is loaded for {name}. RICE does not guess; ask the local agriculture officer or KVK.",
        "crops_with_entries": sorted({c for a in ADVICE for c in a.crops}),
    }
    return ToolEnvelope(
        tool="get_cropping_system_advice",
        status="ok" if entries else "partial",
        data=data,
        provenance=Provenance(
            source="Lookup of published advice: ICAR Kharif Agro-Advisories 2025 (Andhra Pradesh), NHB bulletins, ICAR-CPCRI bulletin",
            source_urls=sorted({e["source_url"] for e in entries}) or [ICAR_KHARIF_2025_URL],
            data_mode="curated_dataset",
            geographic_coverage="Andhra Pradesh (ICAR advisory); India-wide bulletins for banana, mango, coconut",
            freshness=f"Sources fetched {SOURCES_FETCHED_ON}; the ICAR advisory is for kharif 2025",
            attribution="Indian Council of Agricultural Research; National Horticulture Board; ICAR-CPCRI.",
        ),
        confidence=Confidence(
            level="medium" if entries else "low",
            score=0.7 if entries else 0.0,
            rationale="Quoted from government advisories; general advice, not based on this farm's soil test."
            if entries
            else "No entry for this crop.",
        ),
        limitations=[
            "These are general recommendations quoted from the cited documents. Micronutrients "
            "should be applied only when a soil or leaf test, or clear deficiency symptoms, show the need.",
            "The table is small: it holds only what was found in the cited documents, so a missing "
            "entry does not mean the practice is not recommended.",
        ],
    )
