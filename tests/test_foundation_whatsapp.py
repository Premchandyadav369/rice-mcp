"""WhatsApp webhooks: signatures, background replies, retries, slow answers, admin-only simulator.

Everything here is mocked (respx). Nothing in this file talks to real Twilio or Meta.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qs

import httpx
import pytest
import respx

import rice_mcp.routers.whatsapp as wa_router
from rice_mcp.whatsapp import (
    SLOW_REPLY_FALLBACK,
    SeenMessageIds,
    meta_signature,
    twilio_signature,
    verify_meta_signature,
    verify_twilio_signature,
)

TWILIO_TOKEN = "twilio-auth-token-for-tests-123456"
TWILIO_SID = "ACtest00000000000000000000000000"
META_SECRET = "meta-app-secret-for-tests-123456"
META_TOKEN = "meta-access-token-for-tests-123456"
PUBLIC = "https://rice.example.org"
GRAPH_URL = "https://graph.facebook.com/v20.0/1234567890/messages"
TWILIO_SEND_URL = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_SID}/Messages.json"
ADMIN = "admin-token-for-tests-0123456789"


def test_twilio_signature_matches_an_independent_implementation():
    # The algorithm from Twilio's "Validating Signatures" documentation, written out by hand.
    url = "https://mycompany.com/myapp.php?foo=1&bar=2"
    params = {"CallSid": "CA1234567890ABCDE", "Caller": "+12349013030", "Digits": "1234", "From": "+12349013030", "To": "+18005551212"}
    token = "12345"
    data = url + "CallSidCA1234567890ABCDECaller+12349013030Digits1234From+12349013030To+18005551212"
    expected = base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()
    assert twilio_signature(token, url, params) == expected
    assert verify_twilio_signature(token, url, params, expected)
    assert not verify_twilio_signature(token, url, {**params, "Digits": "9999"}, expected)
    assert not verify_twilio_signature(token, url + "x", params, expected)
    assert not verify_twilio_signature(token, url, params, None)


def test_meta_signature_helpers():
    body = b'{"entry":[]}'
    sig = "sha256=" + hmac.new(META_SECRET.encode(), body, hashlib.sha256).hexdigest()
    assert meta_signature(META_SECRET, body) == sig
    assert verify_meta_signature(META_SECRET, body, sig)
    assert not verify_meta_signature(META_SECRET, body + b" ", sig)
    assert not verify_meta_signature("other-secret", body, sig)
    assert not verify_meta_signature(META_SECRET, body, None)


def twilio_post(client, params, token=TWILIO_TOKEN, url=f"{PUBLIC}/webhook/whatsapp/twilio", signature=None):
    sig = signature if signature is not None else twilio_signature(token, url, params)
    return client.post("/webhook/whatsapp/twilio", data=params, headers={"X-Twilio-Signature": sig})


def test_twilio_webhook_refuses_everything_when_no_token_is_configured(make_client):
    client = make_client()
    r = client.post("/webhook/whatsapp/twilio", data={"From": "whatsapp:+919000000001", "Body": "HELP"})
    assert r.status_code == 403
    r = twilio_post(client, {"From": "whatsapp:+919000000001", "Body": "HELP"})
    assert r.status_code == 403


def test_twilio_webhook_unsigned_only_with_explicit_dev_setting(make_client):
    client = make_client(RICE_WHATSAPP_ALLOW_UNSIGNED="1")
    r = client.post("/webhook/whatsapp/twilio", data={"From": "whatsapp:+919000000001", "Body": "HELP"})
    assert r.status_code == 200 and "<Message>" in r.text


def test_twilio_webhook_checks_signature_against_public_url(make_client):
    client = make_client(TWILIO_AUTH_TOKEN=TWILIO_TOKEN, RICE_PUBLIC_BASE_URL=PUBLIC + "/")
    params = {"From": "whatsapp:+919000000002", "To": "whatsapp:+14155238886", "Body": "REGISTER Lakshmi, Nuzvid, mango, 2.5", "MessageSid": "SM001"}

    ok = twilio_post(client, params)
    assert ok.status_code == 200 and "Farm Registered" in ok.text

    assert client.post("/webhook/whatsapp/twilio", data=params).status_code == 403  # no header
    assert twilio_post(client, {**params, "MessageSid": "SM002"}, token="wrong-token").status_code == 403
    # signed for the internal URL (what the app sees behind a proxy), not the public one
    assert twilio_post(client, {**params, "MessageSid": "SM003"}, url="http://testserver/webhook/whatsapp/twilio").status_code == 403
    # body tampered after signing
    sig = twilio_signature(TWILIO_TOKEN, f"{PUBLIC}/webhook/whatsapp/twilio", params)
    tampered = {**params, "From": "whatsapp:+919999999999"}
    assert twilio_post(client, tampered, signature=sig).status_code == 403


def test_twilio_retry_of_same_message_is_not_processed_twice(make_client):
    from agridatakit.storage import get_farm_store

    client = make_client(TWILIO_AUTH_TOKEN=TWILIO_TOKEN, RICE_PUBLIC_BASE_URL=PUBLIC)
    base = {"From": "whatsapp:+919000000003", "To": "whatsapp:+14155238886"}
    assert twilio_post(client, {**base, "Body": "REGISTER Ravi, Nuzvid, mango, 3", "MessageSid": "SM100"}).status_code == 200
    water = {**base, "Body": "WATER 10mm", "MessageSid": "SM101"}
    first = twilio_post(client, water)
    retry = twilio_post(client, water)
    assert "Logged" in first.text
    assert retry.status_code == 200 and "<Message>" not in retry.text
    farm = get_farm_store().get_farm_by_phone("+919000000003")
    assert get_farm_store().recent_irrigation_mm(farm.farm_id) == pytest.approx(10.0)


def test_twilio_slow_answer_without_account_sid_gets_a_clear_fallback(make_client, monkeypatch):
    async def slow_handler(sender_phone, body, store=None):
        await asyncio.sleep(5)
        return {"reply": "late answer", "intent": "copilot_answer", "farm_id": None}

    monkeypatch.setattr(wa_router, "handle_whatsapp_message", slow_handler)
    client = make_client(TWILIO_AUTH_TOKEN=TWILIO_TOKEN, RICE_PUBLIC_BASE_URL=PUBLIC, RICE_WHATSAPP_REPLY_TIMEOUT_SECONDS="0.05")
    r = twilio_post(client, {"From": "whatsapp:+919000000004", "To": "whatsapp:+14155238886", "Body": "long question", "MessageSid": "SM200"})
    assert r.status_code == 200
    assert "taking longer" in r.text and "late answer" not in r.text
    assert SLOW_REPLY_FALLBACK[:20] in r.text


@respx.mock
def test_twilio_slow_answer_with_account_sid_is_sent_later_through_rest_api(make_client, monkeypatch):
    sent = respx.post(TWILIO_SEND_URL).mock(return_value=httpx.Response(201, json={"sid": "SMout"}))

    async def slow_handler(sender_phone, body, store=None):
        await asyncio.sleep(0.3)
        return {"reply": "late answer", "intent": "copilot_answer", "farm_id": None}

    monkeypatch.setattr(wa_router, "handle_whatsapp_message", slow_handler)
    client = make_client(
        TWILIO_AUTH_TOKEN=TWILIO_TOKEN, TWILIO_ACCOUNT_SID=TWILIO_SID, RICE_PUBLIC_BASE_URL=PUBLIC,
        RICE_WHATSAPP_REPLY_TIMEOUT_SECONDS="0.05",
    )
    params = {"From": "whatsapp:+919000000005", "To": "whatsapp:+14155238886", "Body": "long question", "MessageSid": "SM300"}
    with client:  # keeps one event loop alive so the late task can finish
        r = twilio_post(client, params)
        assert r.status_code == 200 and "<Message>" not in r.text  # empty TwiML now
        deadline = time.monotonic() + 3.0
        while not sent.called and time.monotonic() < deadline:
            time.sleep(0.02)
            client.get("/health")  # lets the app's loop run
    assert sent.called
    request = sent.calls.last.request
    form = parse_qs(request.content.decode())
    assert form == {"To": ["whatsapp:+919000000005"], "From": ["whatsapp:+14155238886"], "Body": ["late answer"]}
    expected_basic = base64.b64encode(f"{TWILIO_SID}:{TWILIO_TOKEN}".encode()).decode()
    assert request.headers["authorization"] == f"Basic {expected_basic}"


def meta_payload(messages):
    return {"object": "whatsapp_business_account", "entry": [{"changes": [{"value": {"metadata": {"phone_number_id": "1234567890"}, "messages": messages}}]}]}


def meta_post(client, payload, secret=META_SECRET, signature=None):
    raw = json.dumps(payload).encode()
    sig = signature if signature is not None else meta_signature(secret, raw)
    return client.post("/webhook/whatsapp/meta", content=raw, headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})


def test_meta_webhook_refuses_without_secret_and_rejects_bad_signatures(make_client):
    payload = meta_payload([{"id": "wamid.A", "from": "919000000010", "text": {"body": "HELP"}}])
    client = make_client()
    assert meta_post(client, payload).status_code == 403  # no META_APP_SECRET configured

    client = make_client(META_APP_SECRET=META_SECRET)
    assert client.post("/webhook/whatsapp/meta", json=payload).status_code == 403  # no header
    assert meta_post(client, payload, secret="wrong").status_code == 403
    assert meta_post(client, payload, signature="sha256=" + "0" * 64).status_code == 403


def test_meta_verify_challenge_needs_a_configured_token(make_client):
    q = {"hub.mode": "subscribe", "hub.verify_token": "rice-verify-token", "hub.challenge": "42"}
    assert make_client().get("/webhook/whatsapp/meta", params=q).status_code == 403  # old default is gone
    client = make_client(WHATSAPP_VERIFY_TOKEN="my-verify-token")
    assert client.get("/webhook/whatsapp/meta", params=q).status_code == 403
    ok = client.get("/webhook/whatsapp/meta", params={**q, "hub.verify_token": "my-verify-token"})
    assert ok.status_code == 200 and ok.text == "42"


@respx.mock
def test_meta_reply_is_sent_with_graph_api_and_retries_are_ignored(make_client):
    sent = respx.post(GRAPH_URL).mock(return_value=httpx.Response(200, json={"messages": [{"id": "wamid.out"}]}))
    client = make_client(META_APP_SECRET=META_SECRET, META_WHATSAPP_TOKEN=META_TOKEN, META_PHONE_NUMBER_ID="1234567890")

    payload = meta_payload([{"id": "wamid.REG", "from": "919000000011", "text": {"body": "REGISTER Sita, Nuzvid, mango, 2"}}])
    r = meta_post(client, payload)
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "accepted": 1, "duplicates_ignored": 0, "not_text_ignored": 0, "replies_can_be_sent": True}
    assert "reply" not in r.text  # the answer is not in the HTTP response any more

    assert sent.call_count == 1
    request = sent.calls.last.request
    assert request.headers["authorization"] == f"Bearer {META_TOKEN}"
    body = json.loads(request.content)
    assert body["messaging_product"] == "whatsapp" and body["to"] == "919000000011" and body["type"] == "text"
    assert "Farm Registered" in body["text"]["body"]

    # Meta retries the same delivery: accepted 0, nothing sent again
    again = meta_post(client, payload)
    assert again.status_code == 200 and again.json()["accepted"] == 0 and again.json()["duplicates_ignored"] == 1
    assert sent.call_count == 1

    # status updates / media are ignored without error
    other = meta_post(client, meta_payload([{"id": "wamid.IMG", "from": "919000000011", "type": "image"}]))
    assert other.json()["not_text_ignored"] == 1 and sent.call_count == 1


@respx.mock
def test_meta_send_failure_does_not_break_the_webhook_or_leak_the_token(make_client, caplog):
    respx.post(GRAPH_URL).mock(return_value=httpx.Response(401, json={"error": {"message": "bad token"}}))
    client = make_client(META_APP_SECRET=META_SECRET, META_WHATSAPP_TOKEN=META_TOKEN, META_PHONE_NUMBER_ID="1234567890")
    with caplog.at_level("INFO"):
        r = meta_post(client, meta_payload([{"id": "wamid.X", "from": "919000000012", "text": {"body": "HELP"}}]))
    assert r.status_code == 200
    assert "Meta WhatsApp reply failed" in caplog.text
    assert META_TOKEN not in caplog.text


def test_simulator_needs_the_admin_token(make_client):
    body = {"phone": "+919000000013", "message": "HELP"}
    assert make_client().post("/api/whatsapp/simulate", json=body).status_code == 403  # no admin configured
    client = make_client(RICE_API_AUTH_TOKEN=ADMIN)
    assert client.post("/api/whatsapp/simulate", json=body).status_code == 401
    assert client.post("/api/whatsapp/simulate", json=body, headers={"Authorization": "Bearer nope"}).status_code == 401
    ok = client.post("/api/whatsapp/simulate", json=body, headers={"Authorization": f"Bearer {ADMIN}"})
    assert ok.status_code == 200 and ok.json()["intent"] == "help"


def test_free_text_questions_are_rate_limited_per_sender(make_client):
    client = make_client(RICE_API_AUTH_TOKEN=ADMIN, RICE_LLM_RATE_LIMIT_PER_MIN="2")
    headers = {"Authorization": f"Bearer {ADMIN}"}
    intents = [
        client.post("/api/whatsapp/simulate", json={"phone": "+919000000014", "message": "is it going to rain"}, headers=headers).json()["intent"]
        for _ in range(3)
    ]
    # no GROQ key in tests, so the first two fall back; the third is refused before any LLM call
    assert intents == ["copilot_fallback", "copilot_fallback", "copilot_rate_limited"]
    other = client.post("/api/whatsapp/simulate", json={"phone": "+919000000015", "message": "is it going to rain"}, headers=headers)
    assert other.json()["intent"] == "copilot_fallback"


def test_seen_message_ids_is_bounded_and_expires():
    seen = SeenMessageIds(max_size=3, ttl_seconds=1000)
    assert seen.first_time("a") and not seen.first_time("a")
    for key in ("b", "c", "d"):
        assert seen.first_time(key)
    assert seen.first_time("a")  # evicted when the table was full
    assert seen.first_time(None) and seen.first_time(None)  # no ID: cannot deduplicate
    expiring = SeenMessageIds(ttl_seconds=0)
    assert expiring.first_time("x") and expiring.first_time("x")
