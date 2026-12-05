"""WhatsApp webhooks (Twilio and Meta Cloud API) and the admin-only simulator.

Authenticity (docs/SECURITY.md):
- Twilio: `X-Twilio-Signature` is checked with `TWILIO_AUTH_TOKEN` over the public URL
  (`RICE_PUBLIC_BASE_URL` + path) and the POST parameters.
- Meta: `X-Hub-Signature-256` is checked with `META_APP_SECRET` over the raw body.
- With no secret configured a webhook refuses every request, unless
  `RICE_WHATSAPP_ALLOW_UNSIGNED=1` (development only).

Replies:
- Meta: 200 at once; the answer is computed in a background task and sent with the Graph API.
- Twilio: answered inline (TwiML) if ready within `RICE_WHATSAPP_REPLY_TIMEOUT_SECONDS`.
  If not, and `TWILIO_ACCOUNT_SID` is set, the answer is sent later through the Twilio REST
  API; otherwise a clear "took too long" message is returned.
- Repeated message IDs (provider retries) are ignored.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from agridatakit.config import get_settings, redact_secrets
from rice_mcp.security import require_admin
from rice_mcp.whatsapp import (
    EMPTY_TWIML,
    SEEN_MESSAGE_IDS,
    SLOW_REPLY_FALLBACK,
    handle_whatsapp_message,
    render_twiml_response,
    send_meta_text,
    send_twilio_message,
    verify_meta_signature,
    verify_twilio_signature,
)

logger = logging.getLogger("rice_mcp.whatsapp")
router = APIRouter(tags=["whatsapp"])

# Keeps late Twilio replies alive until they are sent (asyncio holds tasks only weakly).
_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()


class WhatsAppSimulateRequest(BaseModel):
    phone: str = "+919876543210"
    message: str = Field(..., max_length=2000)


@router.post("/api/whatsapp/simulate", dependencies=[Depends(require_admin)])
async def api_whatsapp_simulate(req: WhatsAppSimulateRequest) -> dict[str, Any]:
    """Admin only: run the bot logic as any phone number (no WhatsApp message is sent)."""
    return await handle_whatsapp_message(sender_phone=req.phone, body=req.message)


# ---------------------------------------------------------------------------
# Twilio
# ---------------------------------------------------------------------------


def _public_url(request: Request) -> str:
    """The URL Twilio called, as Twilio saw it (it signs that exact string)."""
    base = get_settings().public_base_url
    if not base:
        return str(request.url)
    url = base.rstrip("/") + request.url.path
    if request.url.query:
        url += "?" + request.url.query
    return url


def _xml(body: str) -> Response:
    return Response(content=body, media_type="application/xml")


async def _send_late_twilio_reply(task: asyncio.Task[dict[str, Any]], to: str, from_: str) -> None:
    try:
        result = await task
        await send_twilio_message(to=to, from_=from_, body=result["reply"])
    except Exception as exc:  # nothing can be returned to anyone here; log without secrets
        logger.error("Late Twilio WhatsApp reply failed: %s", redact_secrets(f"{type(exc).__name__}: {exc}"))


@router.post("/webhook/whatsapp/twilio")
async def webhook_twilio_whatsapp(request: Request) -> Response:
    settings = get_settings()
    form = await request.form()
    params = {key: str(value) for key, value in form.items()}

    if settings.twilio_auth_token:
        signature = request.headers.get("x-twilio-signature")
        if not verify_twilio_signature(settings.twilio_auth_token, _public_url(request), params, signature):
            raise HTTPException(status_code=403, detail="Invalid Twilio signature.")
    elif not settings.whatsapp_allow_unsigned:
        raise HTTPException(
            status_code=403,
            detail="Twilio webhook is not configured: set TWILIO_AUTH_TOKEN (or RICE_WHATSAPP_ALLOW_UNSIGNED=1 for development).",
        )

    sender = params.get("From", "")
    if not sender:
        raise HTTPException(status_code=400, detail="Missing From.")
    if not SEEN_MESSAGE_IDS.first_time(params.get("MessageSid") and f"twilio:{params['MessageSid']}"):
        return _xml(EMPTY_TWIML)  # Twilio retry of a message already handled

    task = asyncio.create_task(handle_whatsapp_message(sender_phone=sender, body=params.get("Body", "")))
    done, _pending = await asyncio.wait({task}, timeout=settings.whatsapp_reply_timeout_seconds)
    if done:
        return _xml(render_twiml_response(task.result()["reply"]))

    can_send_later = bool(settings.twilio_account_sid and settings.twilio_auth_token and params.get("To"))
    if can_send_later:
        late = asyncio.create_task(_send_late_twilio_reply(task, to=sender, from_=params["To"]))
        _BACKGROUND_TASKS.add(late)
        late.add_done_callback(_BACKGROUND_TASKS.discard)
        return _xml(EMPTY_TWIML)

    task.cancel()
    return _xml(render_twiml_response(SLOW_REPLY_FALLBACK))


# ---------------------------------------------------------------------------
# Meta Cloud API
# ---------------------------------------------------------------------------


@router.get("/webhook/whatsapp/meta")
async def webhook_meta_verify(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
) -> PlainTextResponse:
    expected = get_settings().whatsapp_verify_token
    if expected and hub_mode == "subscribe" and hub_verify_token == expected:
        return PlainTextResponse(hub_challenge)
    raise HTTPException(status_code=403, detail="WhatsApp verification token mismatch or not configured.")


async def _answer_meta_message(sender: str, text: str, phone_number_id: str | None) -> None:
    try:
        result = await handle_whatsapp_message(sender_phone=sender, body=text)
        await send_meta_text(to=sender, body=result["reply"], phone_number_id=phone_number_id)
    except Exception as exc:
        logger.error("Meta WhatsApp reply failed: %s", redact_secrets(f"{type(exc).__name__}: {exc}"))


@router.post("/webhook/whatsapp/meta")
async def webhook_meta_inbound(request: Request, background: BackgroundTasks) -> dict[str, Any]:
    settings = get_settings()
    raw = await request.body()

    if settings.meta_app_secret:
        if not verify_meta_signature(settings.meta_app_secret, raw, request.headers.get("x-hub-signature-256")):
            raise HTTPException(status_code=403, detail="Invalid Meta signature.")
    elif not settings.whatsapp_allow_unsigned:
        raise HTTPException(
            status_code=403,
            detail="Meta webhook is not configured: set META_APP_SECRET (or RICE_WHATSAPP_ALLOW_UNSIGNED=1 for development).",
        )

    try:
        payload = json.loads(raw or b"{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Body is not JSON.") from exc

    can_reply = bool(settings.meta_whatsapp_token)
    accepted = duplicates = ignored = 0
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            number_id = (value.get("metadata") or {}).get("phone_number_id")
            for msg in value.get("messages") or []:
                sender = str(msg.get("from") or "")
                text_body = (msg.get("text") or {}).get("body", "")
                if not sender or not text_body:
                    ignored += 1  # status updates, media, reactions: not handled
                    continue
                if not SEEN_MESSAGE_IDS.first_time(msg.get("id") and f"meta:{msg['id']}"):
                    duplicates += 1
                    continue
                accepted += 1
                background.add_task(_answer_meta_message, sender, text_body, number_id)
    if accepted and not can_reply:
        logger.warning("Meta messages accepted but META_WHATSAPP_TOKEN is not set: replies cannot be sent.")
    # Answer at once; Meta retries when a webhook is slow. Replies go out in the background.
    return {
        "status": "ok",
        "accepted": accepted,
        "duplicates_ignored": duplicates,
        "not_text_ignored": ignored,
        "replies_can_be_sent": can_reply,
    }
