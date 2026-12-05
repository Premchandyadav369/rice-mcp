"""Farmer page: installable manifest with real icons, ISO language codes for Whisper, escaping."""

from __future__ import annotations

import importlib.util
import re
import struct
import zlib
from pathlib import Path

import httpx
import pytest
import respx

from agridatakit.connectors.groq_ai import (
    GROQ_AUDIO_URL,
    transcribe_farmer_voice,
    whisper_filename,
    whisper_language_code,
)
from rice_mcp.farmer_pwa import FARMER_PWA_HTML, PWA_ICON_FILES, PWA_MANIFEST, read_pwa_icon

REPO = Path(__file__).parent.parent


def png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[12:16] == b"IHDR"
    width, height = struct.unpack(">II", data[16:24])
    # every chunk CRC is valid and the image data inflates to the right number of bytes
    pos, idat = 8, b""
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        tag, body = data[pos + 4 : pos + 8], data[pos + 8 : pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length : pos + 12 + length])
        assert zlib.crc32(tag + body) & 0xFFFFFFFF == crc
        if tag == b"IDAT":
            idat += body
        pos += 12 + length
    assert len(zlib.decompress(idat)) == height * (1 + width * 4)
    return width, height


def test_manifest_has_installable_icons_and_they_are_served(make_client):
    client = make_client()
    manifest = client.get("/manifest.json").json()
    assert manifest == PWA_MANIFEST
    assert manifest["start_url"] == "/farmer" and manifest["display"] == "standalone"

    by_purpose: dict[str, set[str]] = {}
    for icon in manifest["icons"]:
        r = client.get(icon["src"])
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"
        w, h = png_size(r.content)
        assert icon["sizes"] == f"{w}x{h}" and icon["type"] == "image/png"
        by_purpose.setdefault(icon["purpose"], set()).add(icon["sizes"])
    # Chrome's install criteria: a 192px and a 512px icon; plus a maskable one for Android
    assert {"192x192", "512x512"} <= by_purpose["any"]
    assert "512x512" in by_purpose["maskable"]

    assert client.get("/icons/apple-touch-icon.png").status_code == 200
    assert client.get("/icons/../farmer_pwa.py").status_code == 404
    assert client.get("/icons/secret.png").status_code == 404

    page = client.get("/farmer").text
    assert 'rel="manifest"' in page and "/icons/apple-touch-icon.png" in page
    sw = client.get("/sw.js").text
    assert "/icons/icon-192.png" in sw and "'/api/" not in sw.split("SHELL")[1].split(";")[0]


def test_icons_are_packaged_and_reproducible_from_the_script():
    for name in PWA_ICON_FILES:
        assert len(read_pwa_icon(name)) > 500
    with pytest.raises(FileNotFoundError):
        read_pwa_icon("../web.py")
    spec = importlib.util.spec_from_file_location("make_pwa_icons", REPO / "scripts" / "make_pwa_icons.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    name, size, full_bleed, scale = module.ICONS[0]
    assert (name, size) == ("icon-192.png", 192)
    assert module.png_bytes(size, module.render(size, full_bleed, scale)) == read_pwa_icon(name)
    pyproject = (REPO / "pyproject.toml").read_text()
    assert '"src/rice_mcp"' in pyproject  # the whole package dir (with static/) goes in the wheel


def test_whisper_language_codes():
    assert whisper_language_code("Telugu") == "te"
    assert whisper_language_code("te") == "te"
    assert whisper_language_code("te-IN") == "te"
    assert whisper_language_code("HINDI") == "hi"
    assert whisper_language_code("हिन्दी") == "hi"
    assert whisper_language_code("English") == "en"
    assert whisper_language_code("auto") is None
    assert whisper_language_code(None) is None
    assert whisper_language_code("Klingon") is None


@respx.mock
async def test_whisper_receives_iso_code_not_language_name(monkeypatch):
    from agridatakit.config import get_settings

    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key_0123456789")
    get_settings.cache_clear()
    route = respx.post(GROQ_AUDIO_URL).mock(
        return_value=httpx.Response(200, json={"text": " నీరు పెట్టాలా ", "language": "telugu", "duration": 2.1})
    )
    out = await transcribe_farmer_voice(b"RIFFfake", filename="q.webm", language="Telugu")
    sent = route.calls.last.request.content
    assert b'name="language"\r\n\r\nte\r\n' in sent
    assert b"Telugu" not in sent
    assert out["text"] == "నీరు పెట్టాలా" and out["language_hint_sent"] == "te"

    await transcribe_farmer_voice(b"RIFFfake", language="auto")
    assert b'name="language"' not in route.calls.last.request.content


@respx.mock
def test_voice_endpoint_passes_iso_code_and_handles_errors(make_client, monkeypatch):
    import rice_mcp.web as web

    seen = {}

    async def fake_agent(question: str, language: str = "auto"):
        seen["question"], seen["language"] = question, language

        class Env:
            def model_dump(self, mode="json"):
                return {"data": {"answer": "ok"}}

        return Env()

    monkeypatch.setattr(web, "ask_rice_agent", fake_agent)
    route = respx.post(GROQ_AUDIO_URL).mock(return_value=httpx.Response(200, json={"text": "नमस्ते", "language": "hindi"}))
    client = make_client(GROQ_API_KEY="gsk_test_key_0123456789")

    r = client.post("/api/voice/ask", files={"audio": ("q.webm", b"abc", "audio/webm")}, data={"language": "hi"})
    assert r.status_code == 200 and r.json()["transcript"]["text"] == "नमस्ते"
    assert b'name="language"\r\n\r\nhi\r\n' in route.calls.last.request.content
    assert seen == {"question": "नमस्ते", "language": "Hindi"}

    # the old page sent names; they still work
    client.post("/api/voice/ask", files={"audio": ("q.webm", b"abc", "audio/webm")}, data={"language": "Telugu"})
    assert b'name="language"\r\n\r\nte\r\n' in route.calls.last.request.content

    route.mock(return_value=httpx.Response(200, json={"text": "  "}))
    silent = client.post("/api/voice/ask", files={"audio": ("q.webm", b"abc", "audio/webm")}, data={"language": "te"})
    assert silent.status_code == 422

    no_key = make_client(GROQ_API_KEY="")
    r = no_key.post("/api/voice/ask", files={"audio": ("q.webm", b"abc", "audio/webm")}, data={"language": "te"})
    assert r.status_code == 400 and "GROQ_API_KEY" in r.json()["detail"]


def test_farmer_page_sends_iso_language_and_token_and_escapes_server_text():
    html = FARMER_PWA_HTML
    assert "fd.append('language', LANG)" in html
    assert "'Telugu' : (LANG" not in html  # the old name-sending expression is gone
    assert "localStorage.setItem('rice_farm_token', env.access_token)" in html
    assert "h['Authorization'] = 'Bearer ' + t" in html
    assert "reportLostAccess" in html

    script = html.split("<script>", 1)[1].split("</script>", 1)[0]
    # every ${...} in an HTML template is escaped, numeric-formatted, or built from escaped parts
    allowed = re.compile(r"^(esc\(|num\(|cacheTag|warns|alerts|facts|limits|sp \?|ok \?)")
    for line in script.splitlines():
        if "innerHTML" in line or line.strip().startswith(("<div", "${")):
            for expr in re.findall(r"\$\{([^}]*)\}", line):
                assert allowed.match(expr.strip()), f"unescaped interpolation: {expr!r} in {line.strip()[:90]}"


def test_studio_page_escapes_every_server_response():
    from rice_mcp.web import STUDIO_HTML

    script = STUDIO_HTML.split("<script>", 1)[1]
    assert "function escDeep" in script
    # no raw response.json() is used for rendering: all go through safeJson (escDeep)
    assert re.findall(r"await \w+\.json\(\)", script) == ["await res.json()"]  # inside safeJson itself
    assert "safeUrl(s.official_url)" in script


def test_whisper_filename_gets_an_extension_groq_accepts():
    # Found live: Groq answers 400 unsupported_audio_format for "x.oga" and 200 for the same bytes as "x.ogg".
    assert whisper_filename("voice.oga", b"OggS\x00\x02") == "voice.ogg"
    assert whisper_filename("voice.webm", b"anything") == "voice.webm"
    assert whisper_filename("clip.WAV", b"RIFF") == "clip.WAV"
    assert whisper_filename("blob", b"\x1a\x45\xdf\xa3") == "blob.webm"
    assert whisper_filename("rec.aac", b"\x00\x00\x00\x20ftypM4A ") == "rec.mp4"
    assert whisper_filename(None, b"ID3\x04") == "voice.mp3"
    assert whisper_filename("mystery.bin", b"????") == "mystery.webm"


@respx.mock
def test_upstream_failure_is_a_502_with_a_reason_not_a_bare_500(make_client):
    respx.post(GROQ_AUDIO_URL).mock(
        return_value=httpx.Response(400, json={"error": {"message": "file must be one of the following types: [flac mp3]"}})
    )
    client = make_client(GROQ_API_KEY="gsk_test_key_0123456789")
    r = client.post("/api/voice/ask", files={"audio": ("q.webm", b"abc", "audio/webm")}, data={"language": "te"})
    assert r.status_code == 502
    assert "HTTP 400 from api.groq.com" in r.json()["detail"] and "file must be one of" in r.json()["detail"]
    assert "gsk_test_key" not in r.text
