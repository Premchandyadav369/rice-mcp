"""WhatsApp Business (Twilio + Meta Cloud API) & Low-Bandwidth Village Farmer Messaging Engine.

Supports:
- Stateful village farmer registration over WhatsApp (e.g. 'REGISTER Ravi, Nuzvid, mango, 3')
- Logging real field actions ('WATER 15mm', 'HARVEST 30qtl')
- Instant deterministic Farm Digital Twin status ('STATUS' / 'నీరు' / 'मौसम')
- Free-form Telugu / Hindi / English questions routed to Groq RICE Copilot with deterministic verified fact footers
- Compact <=1100 char WhatsApp/SMS replies readable on low-end rural Android phones over 2G/3G.
"""

from __future__ import annotations

import html
import re
from typing import Any

from agridatakit.connectors.groq_ai import ask_rice_agent
from agridatakit.guardrails import scan_chemical_safety
from agridatakit.intelligence.farm_twin import (
    get_farm_twin_status,
    log_farm_activity,
    register_farm_twin,
)
from agridatakit.storage import FarmTwinStore, get_farm_store


def _detect_lang(text: str) -> str:
    if any("\u0c00" <= ch <= "\u0c7f" for ch in text):
        return "te"
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "hi"
    return "en"


def _help_message(lang: str) -> str:
    if lang == "te":
        return (
            "🌱 *RICE వ్యవసాయ సహాయకుడు*\n"
            "• మీ పొలం నమోదుకు: `REGISTER పేరు, గ్రామం, పంట, ఎకరాలు`\n"
            "  ఉదా: `REGISTER రవి, Nuzvid, mango, 3`\n"
            "• నేటి సలహాకు: `STATUS`\n"
            "• నీరు పెట్టినట్టు నమోదు: `WATER 12mm`\n"
            "• లేదా తెలుగులో ఏ ప్రశ్న అయినా అడగండి!"
        )
    if lang == "hi":
        return (
            "🌱 *RICE कृषि सहायक*\n"
            "• खेत पंजीकरण: `REGISTER नाम, गांव, फसल, एकड़`\n"
            "  उदा: `REGISTER रमेश, Guntur, chilli, 2`\n"
            "• आज की सलाह: `STATUS`\n"
            "• सिंचाई दर्ज करें: `WATER 12mm`\n"
            "• या हिन्दी में कोई भी कृषि सवाल पूछें!"
        )
    return (
        "🌱 *RICE Village Farm Assistant*\n"
        "• Register plot: `REGISTER Name, Village, Crop, Acres`\n"
        "  e.g. `REGISTER Ravi, Nuzvid, mango, 3`\n"
        "• Today's farm brief: `STATUS`\n"
        "• Log irrigation: `WATER 12mm`\n"
        "• Or ask any question in English, Telugu, or Hindi!"
    )


async def handle_whatsapp_message(
    sender_phone: str,
    body: str,
    store: FarmTwinStore | None = None,
) -> dict[str, Any]:
    """Process an inbound village farmer message and return a compact, safety-checked reply."""
    db = store or get_farm_store()
    text = (body or "").strip()
    lang = _detect_lang(text)
    upper = text.upper()

    if not text or upper in ("HI", "HELLO", "HELP", "MENU", "START", "నమస్కారం", "హలో", "नमस्ते"):
        farm = db.get_farm_by_phone(sender_phone)
        prefix = (
            f"Welcome back *{farm.farmer_name}* ({farm.village} · {farm.crop_id}, {farm.area_acres} ac · ID `{farm.farm_id}`)!\n\n"
            if farm
            else ""
        )
        return {
            "reply": prefix + _help_message(farm.preferred_language if farm else lang),
            "intent": "help",
            "farm_id": farm.farm_id if farm else None,
        }

    # 1. Quick Registration Command: REGISTER Name, Village, Crop, Acres
    if upper.startswith("REGISTER "):
        parts = [p.strip() for p in text[9:].split(",") if p.strip()]
        if len(parts) < 4:
            return {
                "reply": "Format: `REGISTER Name, Village, Crop, Acres`\nExample: `REGISTER Ravi, Nuzvid, mango, 3`",
                "intent": "register_invalid",
                "farm_id": None,
            }
        name, village, crop_str, acres_str = parts[0], parts[1], parts[2], parts[3]
        try:
            acres = float(re.sub(r"[^0-9.]", "", acres_str))
            env = await register_farm_twin(
                farmer_name=name,
                village=village,
                area_acres=acres,
                crop=crop_str,
                preferred_language=lang,
                phone=sender_phone,
                store=db,
            )
            f = env.data
            return {
                "reply": (
                    f"✅ *Farm Registered!* ID: `{f.farm_id}`\n"
                    f"Farmer: {f.farmer_name} | {f.village}, {f.state}\n"
                    f"Crop: {f.crop_id} ({f.area_acres} ac, {f.irrigation_method})\n"
                    f"Reply `STATUS` anytime for live weather, irrigation & mandi net-profit."
                ),
                "intent": "register_ok",
                "farm_id": f.farm_id,
            }
        except Exception as exc:
            return {"reply": f"Could not register farm: {exc}", "intent": "register_error", "farm_id": None}

    # 2. Log Irrigation Event: WATER 12mm (or WATER 50000L)
    if upper.startswith("WATER "):
        farm = db.get_farm_by_phone(sender_phone)
        if farm is None:
            return {
                "reply": "No farm registered on this number yet. First send: `REGISTER Name, Village, Crop, Acres`",
                "intent": "water_unregistered",
                "farm_id": None,
            }
        m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(mm|l|liters|litres|m3)?", text[6:], re.I)
        if not m:
            return {"reply": "Send e.g. `WATER 12mm` or `WATER 40000L`.", "intent": "water_invalid", "farm_id": farm.farm_id}
        qty = float(m.group(1))
        unit = (m.group(2) or "mm").lower()
        ev = log_farm_activity(farm.farm_id, "irrigation", quantity=qty, unit=unit, notes="Logged via WhatsApp", store=db)
        return {
            "reply": (
                f"💧 Logged *{qty} {unit}* irrigation on `{farm.farm_id}` ({ev.data.event_id}).\n"
                f"Future FAO-56 advice will automatically deduct this water for 48 hours."
            ),
            "intent": "water_logged",
            "farm_id": farm.farm_id,
        }

    # 3. Deterministic Farm Digital Twin Brief: STATUS
    if upper in ("STATUS", "BRIEF", "REPORT", "నీరు", "సలహా", "मौसम", "सलाह"):
        farm = db.get_farm_by_phone(sender_phone)
        if farm is None:
            return {
                "reply": "No farm registered yet. Send: `REGISTER Ravi, Nuzvid, mango, 3`",
                "intent": "status_unregistered",
                "farm_id": None,
            }
        st = await get_farm_twin_status(farm.farm_id, store=db)
        adv = st.data["advisory"]
        cl = st.data["closed_loop_irrigation"]
        w = adv["weather_snapshot"]
        sp = st.data.get("spray_window")
        sp_line = f"\n💨 Spray: {sp['suitability']} (Wind {sp['wind_speed_kmh']} km/h)" if sp else ""
        reply = (
            f"🌱 *{farm.farmer_name} — {farm.village} ({farm.crop_id}, {farm.area_acres} ac)*\n"
            f"🌡️ Live: {w['temperature_c']}°C, RH {w['relative_humidity_pct']}%, Rain {w['precipitation_mm']} mm\n"
            f"💧 Irrigation: *{cl['adjusted_action']}*\n"
            f"   Verified volume: *{int(cl['adjusted_water_liters']):,} L* ({cl['adjusted_net_needed_mm']} mm net)"
            f"{sp_line}\n"
            f"🏪 {adv['market_summary']}\n"
            f"ℹ️ Verify live auction price before dispatch."
        )
        return {"reply": reply, "intent": "status_ok", "farm_id": farm.farm_id}

    # 4. Natural-Language Question -> Grounded Groq RICE Copilot + Deterministic Verified Facts + Safety Guard
    farm = db.get_farm_by_phone(sender_phone)
    enriched_q = text
    if farm:
        enriched_q = (
            f"[Registered Farm Context: {farm.village}, {farm.state}, {farm.area_acres} acres of {farm.crop_id}, "
            f"stage={farm.growth_stage}, method={farm.irrigation_method}] Farmer asks: {text}"
        )
    safety_warns = scan_chemical_safety(text)
    try:
        ans = await ask_rice_agent(question=enriched_q, language="auto")
        facts_lines = []
        for f in ans.data.verified_facts[:3]:
            facts_lines.append(f"• {f.get(lang) or f['value']}")
        footer = ("\n\n✅ *Verified Numbers:*\n" + "\n".join(facts_lines)) if facts_lines else ""
        safety_block = ("\n\n⚠️ " + "\n⚠️ ".join(safety_warns)) if safety_warns else ""
        # Keep WhatsApp reply crisp & readable on mobile
        core = ans.data.answer.strip()
        if len(core) > 900:
            core = core[:897].rstrip() + "..."
        return {
            "reply": core + footer + safety_block,
            "intent": "copilot_answer",
            "farm_id": farm.farm_id if farm else None,
            "tools_invoked": ans.data.tools_invoked,
        }
    except Exception as exc:
        fallback_msg = (
            "⚠️ AI Copilot is temporarily unavailable. Send `STATUS` for deterministic weather/irrigation/market data."
            if not safety_warns
            else "⚠️ " + "\n⚠️ ".join(safety_warns)
        )
        return {
            "reply": fallback_msg,
            "intent": "copilot_fallback",
            "error": str(exc),
            "farm_id": farm.farm_id if farm else None,
        }


def render_twiml_response(message_text: str) -> str:
    """Render valid Twilio WhatsApp/SMS TwiML XML response."""
    escaped = html.escape(message_text)
    return f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{escaped}</Message></Response>'
