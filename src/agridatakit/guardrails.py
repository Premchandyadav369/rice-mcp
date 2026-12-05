"""Agricultural safety guardrails & deterministic verified-fact cards.

Eliminates LLM numeric hallucination/unit slips (e.g., turning 84,984 liters into 84 liters)
and blocks/warns on hazardous or banned pesticides in India (CIBRC / WHO Class Ia/Ib).
"""

from __future__ import annotations

from typing import Any

# Substances banned or strictly restricted on food/vegetable crops by CIBRC (Govt. of India)
HAZARDOUS_OR_BANNED_CHEMICALS: dict[str, str] = {
    "endosulfan": "Banned nationwide in India by Supreme Court order (acute human & aquatic toxicity).",
    "monocrotophos": "Banned on vegetables in India (WHO Class Ib highly hazardous); severe poisoning risk.",
    "phorate": "Banned in India (CIBRC 2018 notification, WHO Class Ia extremely hazardous).",
    "methyl parathion": "Banned in India (WHO Class Ia extremely hazardous organophosphate).",
    "carbofuran": "Strictly restricted / phased out high-toxicity carbamate; do not apply without licensed supervision.",
    "phosphamidon": "Banned in India (WHO Class Ia).",
    "dichlorvos": "Banned in India (CIBRC 2018 notification).",
    "triazophos": "Banned in India (CIBRC 2018 notification).",
    "paraquat": "Highly toxic herbicide with no antidote; handle only under strict PPE & licensed advisories.",
}


def scan_chemical_safety(text: str) -> list[str]:
    """Scan farmer query or AI output for banned/WHO-Class-I pesticides in India."""
    lower = text.lower()
    warnings: list[str] = []
    for chem, reason in HAZARDOUS_OR_BANNED_CHEMICALS.items():
        if chem in lower:
            warnings.append(
                f"SAFETY ALERT ({chem.title()}): {reason} Consult your nearest Krishi Vigyan Kendra (KVK) or Rythu Seva Kendra for legal CIBRC-approved safer IPM alternatives."
            )
    return warnings


def build_verified_facts_from_tools(
    tool_outputs: list[tuple[str, dict[str, Any]]],
) -> list[dict[str, str]]:
    """Build deterministic, code-computed key facts directly from tool envelopes.

    These facts are displayed verbatim alongside any LLM text so farmers ALWAYS see
    exact, uncorrupted liters, fertilizer bags, temperatures, and rupees.
    """
    facts: list[dict[str, str]] = []
    for name, payload in tool_outputs:
        if payload.get("status") == "error":
            continue
        data = payload.get("data") or {}
        prov = payload.get("provenance") or {}
        mode = prov.get("data_mode", "")

        if name == "get_weather" and "current" in data:
            cur = data["current"]
            loc = (data.get("location") or {}).get("name", "")
            owm = data.get("openweather_crosscheck")
            owm_str = (
                f" | OpenWeather: {owm['temperature_c']}°C" if owm else ""
            )
            facts.append(
                {
                    "metric": f"Live Weather ({loc})",
                    "value": f"{cur['temperature_c']}°C, RH {cur['relative_humidity_pct']}%, Rain {cur['precipitation_mm']} mm{owm_str}",
                    "te": f"{loc} వాతావరణం: {cur['temperature_c']}°C, తేమ {cur['relative_humidity_pct']}%, వర్షం {cur['precipitation_mm']} mm",
                    "hi": f"{loc} मौसम: {cur['temperature_c']}°C, नमी {cur['relative_humidity_pct']}%, बारिश {cur['precipitation_mm']} mm",
                    "mode": mode,
                }
            )
        elif name == "get_irrigation_advice" and "water_volume_liters_total" in data:
            liters = int(round(float(data["water_volume_liters_total"])))
            m3 = round(liters / 1000.0, 1)
            facts.append(
                {
                    "metric": f"Verified Irrigation ({data.get('crop_name')}, {data.get('area_acres')} ac)",
                    "value": f"{data['action']} — Net {data['net_irrigation_needed_mm']} mm | Gross {data['gross_irrigation_needed_mm']} mm = {liters:,} liters ({m3} m³)",
                    "te": f"నీటిపారుదల ({data.get('area_acres')} ఎకరాలు): {data['action']} — {liters:,} లీటర్లు ({m3} m³, నెట్ {data['net_irrigation_needed_mm']} mm)",
                    "hi": f"सिंचाई ({data.get('area_acres')} एकड़): {data['action']} — {liters:,} लीटर ({m3} m³, नेट {data['net_irrigation_needed_mm']} mm)",
                    "mode": mode,
                }
            )
        elif name == "calculate_fertilizer" and "commercial_products" in data:
            bags = ", ".join(
                f"{p['product'].split(' ')[0]}: {p['total_kg']} kg ({p['bags_50kg']} bags)"
                for p in data["commercial_products"]
            )
            cost = int(round(float(data.get("total_estimated_cost_inr", 0))))
            facts.append(
                {
                    "metric": f"Verified NPK Bags ({data.get('crop_name')}, {data.get('area_acres')} ac)",
                    "value": f"{bags} | Est. MRP ₹{cost:,}",
                    "te": f"ఎరువుల లెక్క ({data.get('area_acres')} ఎకరాలు): {bags} | అంచనా ఖర్చు ₹{cost:,}",
                    "hi": f"उर्वरक मात्रा ({data.get('area_acres')} एकड़): {bags} | अनुमानित खर्च ₹{cost:,}",
                    "mode": mode,
                }
            )
        elif name == "compare_markets_net_profit" and data.get("options"):
            best = data["options"][0]
            net_inr = int(round(float(best["net_realization_inr"])))
            net_qtl = int(round(float(best["net_inr_per_qtl"])))
            facts.append(
                {
                    "metric": f"Best Net Mandi ({data.get('commodity')}, {data.get('quantity_qtl')} qtl)",
                    "value": f"{best['market']} ({best['state']}) — Net ₹{net_inr:,} (₹{net_qtl:,}/qtl after {best['distance_km_road']} km freight & {best['spoilage_loss_pct']}% spoilage)",
                    "te": f"ఉత్తమ మార్కెట్: {best['market']} — నికర ఆదాయం ₹{net_inr:,} (క్వింటాల్‌కు ₹{net_qtl:,}, నష్టం {best['spoilage_loss_pct']}%)",
                    "hi": f"सर्वश्रेष्ठ मंडी: {best['market']} — शुद्ध आय ₹{net_inr:,} (₹{net_qtl:,}/क्विंटल, नुकसान {best['spoilage_loss_pct']}%)",
                    "mode": mode,
                }
            )
        elif name == "get_spray_and_air_quality" and "spray_suitability" in data:
            facts.append(
                {
                    "metric": "Verified Spray Window (OpenWeather)",
                    "value": f"{data['spray_suitability']} — Wind {data['wind_speed_kmh']} km/h, {data['temperature_c']}°C, RH {data['humidity_pct']}%, AQI {data.get('aqi_label') or 'N/A'}",
                    "te": f"పిచికారీ పరిస్థితి: {data['spray_suitability']} — గాలి {data['wind_speed_kmh']} km/h, {data['temperature_c']}°C",
                    "hi": f"छिड़काव स्थिति: {data['spray_suitability']} — हवा {data['wind_speed_kmh']} km/h, {data['temperature_c']}°C",
                    "mode": mode,
                }
            )
        elif name == "find_schemes" and data.get("schemes"):
            names = ", ".join(s["name"].split("(")[0].strip() for s in data["schemes"][:4])
            facts.append(
                {
                    "metric": f"Matching Schemes ({data.get('state')})",
                    "value": f"{len(data['schemes'])} matched: {names}",
                    "te": f"ప్రభుత్వ పథకాలు ({len(data['schemes'])}): {names}",
                    "hi": f"सरकारी योजनाएं ({len(data['schemes'])}): {names}",
                    "mode": mode,
                }
            )
    return facts
