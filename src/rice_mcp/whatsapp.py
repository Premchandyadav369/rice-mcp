"""WhatsApp Business (Twilio + Meta Cloud API) & Low-Bandwidth Village Farmer Messaging Engine.

Supports:
- Stateful village farmer registration over WhatsApp (e.g. 'REGISTER Ravi, Nuzvid, mango, 3')
- Logging real field actions ('WATER 15mm', 'HARVEST 30qtl')
- Instant deterministic Farm Digital Twin status ('STATUS' / 'నీరు' / 'मौसम')
- Free-form Telugu / Hindi / English questions routed to Groq RICE Copilot with deterministic verified fact footers
- Compact <=1100 char WhatsApp/SMS replies readable on low-end rural Android phones over 2G/3G.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import logging
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Mapping
from typing import Any

import httpx

from agridatakit.config import get_settings
from agridatakit.connectors.groq_ai import ask_rice_agent
from agridatakit.guardrails import scan_chemical_safety
from agridatakit.intelligence.farm_twin import (
    get_farm_twin_status,
    log_farm_activity,
    register_farm_twin,
)
from agridatakit.storage import FarmTwinStore, get_farm_store, hash_phone
from rice_mcp.ops import SlidingWindowRateLimiter

logger = logging.getLogger("rice_mcp.whatsapp")

TWILIO_API_BASE = "https://api.twilio.com/2010-04-01"
META_GRAPH_BASE = "https://graph.facebook.com"
TWILIO_BODY_LIMIT = 1600  # Twilio rejects longer WhatsApp bodies
META_BODY_LIMIT = 4096

# Free-text questions go to the LLM and cost money: limit them per sender.
WHATSAPP_LLM_LIMITER = SlidingWindowRateLimiter()

SLOW_REPLY_FALLBACK = (
    "⏳ Your question is taking longer than WhatsApp allows, so no answer could be sent. "
    "Please ask again in fewer words, or send `STATUS` for today's farm brief."
)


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
    sender_key = hash_phone(sender_phone) or "unknown"
    allowed, _retry = WHATSAPP_LLM_LIMITER.allow(sender_key, get_settings().llm_rate_limit_per_min)
    if not allowed:
        return {
            "reply": "⏳ Too many questions in a short time. Please wait a minute, or send `STATUS` for today's farm brief.",
            "intent": "copilot_rate_limited",
            "farm_id": farm.farm_id if farm else None,
        }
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


EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'


# ---------------------------------------------------------------------------
# Webhook authenticity
# ---------------------------------------------------------------------------


def twilio_signature(auth_token: str, url: str, params: Mapping[str, str]) -> str:
    """Twilio request signature: base64(HMAC-SHA1(auth_token, url + sorted(key + value)))."""
    payload = url + "".join(f"{key}{params[key]}" for key in sorted(params))
    digest = hmac.new(auth_token.encode(), payload.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def verify_twilio_signature(
    auth_token: str, url: str, params: Mapping[str, str], signature: str | None
) -> bool:
    if not signature:
        return False
    return hmac.compare_digest(twilio_signature(auth_token, url, params), signature.strip())


def meta_signature(app_secret: str, raw_body: bytes) -> str:
    """Meta webhook signature header value: 'sha256=' + hex(HMAC-SHA256(app_secret, raw body))."""
    return "sha256=" + hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()


def verify_meta_signature(app_secret: str, raw_body: bytes, signature_header: str | None) -> bool:
    if not signature_header:
        return False
    return hmac.compare_digest(meta_signature(app_secret, raw_body), signature_header.strip())


class SeenMessageIds:
    """Remember recent inbound message IDs so provider retries are not processed twice.

    In memory only: bounded size, entries expire after `ttl_seconds`. Not shared between
    worker processes and lost on restart (a retry right after a restart would be processed again).
    """

    def __init__(self, max_size: int = 20_000, ttl_seconds: float = 24 * 3600) -> None:
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._seen: OrderedDict[str, float] = OrderedDict()

    def first_time(self, message_id: str | None) -> bool:
        """True the first time an ID is seen (and records it); False for a repeat."""
        if not message_id:
            return True
        now = time.monotonic()
        with self._lock:
            seen_at = self._seen.get(message_id)
            if seen_at is not None and now - seen_at < self.ttl_seconds:
                return False
            self._seen[message_id] = now
            self._seen.move_to_end(message_id)
            while len(self._seen) > self.max_size:
                self._seen.popitem(last=False)
            return True

    def clear(self) -> None:
        with self._lock:
            self._seen.clear()


SEEN_MESSAGE_IDS = SeenMessageIds()


# ---------------------------------------------------------------------------
# Outbound replies
# ---------------------------------------------------------------------------


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


async def send_meta_text(
    to: str,
    body: str,
    phone_number_id: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Send a WhatsApp text through the Meta Cloud (Graph) API. Raises on HTTP errors."""
    settings = get_settings()
    number_id = settings.meta_phone_number_id or phone_number_id
    if not settings.meta_whatsapp_token or not number_id:
        raise ValueError("META_WHATSAPP_TOKEN and META_PHONE_NUMBER_ID must be set to send WhatsApp replies.")
    url = f"{META_GRAPH_BASE}/{settings.meta_graph_api_version}/{number_id}/messages"
    owns = client is None
    http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    try:
        resp = await http.post(
            url,
            headers={"Authorization": f"Bearer {settings.meta_whatsapp_token}"},
            json={
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to,
                "type": "text",
                "text": {"preview_url": False, "body": _clip(body, META_BODY_LIMIT)},
            },
        )
        resp.raise_for_status()
        return resp.json()
    finally:
        if owns:
            await http.aclose()


async def send_twilio_message(
    to: str,
    from_: str,
    body: str,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Send a WhatsApp message through the Twilio REST API. Raises on HTTP errors."""
    settings = get_settings()
    if not settings.twilio_account_sid or not settings.twilio_auth_token:
        raise ValueError("TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN must be set to send through Twilio.")
    url = f"{TWILIO_API_BASE}/Accounts/{settings.twilio_account_sid}/Messages.json"
    owns = client is None
    http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    try:
        resp = await http.post(
            url,
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            data={"To": to, "From": from_, "Body": _clip(body, TWILIO_BODY_LIMIT)},
        )
        resp.raise_for_status()
        return resp.json()
    finally:
        if owns:
            await http.aclose()
