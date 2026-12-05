"""Configuration for the RICE Open Agriculture Stack v1.0."""

from __future__ import annotations

import logging
import os
import re
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class RiceSettings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_gov_in_api_key: str | None = Field(
        default=None,
        alias="DATA_GOV_IN_API_KEY",
        description="API key from https://data.gov.in for live AGMARKNET mandi prices.",
    )
    openweather_api_key: str | None = Field(
        default=None,
        alias="OPENWEATHER_API_KEY",
        description="OpenWeatherMap API key for multi-source weather cross-check, AQI & spray windows.",
    )
    groq_api_key: str | None = Field(
        default=None,
        alias="GROQ_API_KEY",
        description="Groq API key for multilingual Farmer Copilot, Crop Doctor & Whisper voice input.",
    )
    groq_model: str = Field(
        default="openai/gpt-oss-120b",
        alias="GROQ_MODEL",
        description="Groq chat/tool-calling model ID.",
    )
    groq_whisper_model: str = Field(
        default="whisper-large-v3-turbo",
        alias="GROQ_WHISPER_MODEL",
        description="Groq Whisper speech-to-text model ID.",
    )
    imd_api_key: str | None = Field(default=None, alias="IMD_API_KEY")
    imd_api_base_url: str = Field(
        default="https://city.imd.gov.in/api", alias="IMD_API_BASE_URL"
    )

    # Production storage, caching, auth & WhatsApp webhooks
    data_dir: str = Field(default="data", alias="RICE_DATA_DIR")
    farm_db_path: str | None = Field(default=None, alias="RICE_FARM_DB_PATH")
    cache_db_path: str | None = Field(default=None, alias="RICE_CACHE_DB_PATH")
    api_auth_token: str | None = Field(
        default=None,
        alias="RICE_API_AUTH_TOKEN",
        description=(
            "Admin Bearer token. Needed to list farms, reach any farm without its own token, "
            "use the WhatsApp simulator, and (when set) read /metrics."
        ),
    )
    open_farm_registration: bool = Field(
        default=True,
        alias="RICE_OPEN_FARM_REGISTRATION",
        description="Let anyone create a farm (farmer self-registration). If false, the admin token is needed.",
    )
    rate_limit_per_min: int = Field(default=120, alias="RICE_RATE_LIMIT_PER_MIN")
    llm_rate_limit_per_min: int = Field(
        default=10,
        alias="RICE_LLM_RATE_LIMIT_PER_MIN",
        description="Stricter per-client limit for endpoints that spend LLM money (/api/ask, /api/doctor, /api/voice/ask).",
    )
    trusted_proxy_count: int = Field(
        default=0,
        alias="RICE_TRUSTED_PROXY_COUNT",
        description=(
            "Number of reverse proxies in front of the app that append to X-Forwarded-For. "
            "0 = ignore the header and use the socket address."
        ),
    )
    public_base_url: str | None = Field(
        default=None,
        alias="RICE_PUBLIC_BASE_URL",
        description="Public origin of the web app (e.g. https://rice.example.org); used to check Twilio signatures behind a proxy.",
    )

    # WhatsApp: Twilio
    twilio_auth_token: str | None = Field(default=None, alias="TWILIO_AUTH_TOKEN")
    twilio_account_sid: str | None = Field(default=None, alias="TWILIO_ACCOUNT_SID")
    whatsapp_allow_unsigned: bool = Field(
        default=False,
        alias="RICE_WHATSAPP_ALLOW_UNSIGNED",
        description="Development only: accept WhatsApp webhooks without a signature when no secret is configured.",
    )
    whatsapp_reply_timeout_seconds: float = Field(
        default=10.0,
        alias="RICE_WHATSAPP_REPLY_TIMEOUT_SECONDS",
        description="How long the Twilio webhook waits for an answer before it sends a fallback (Twilio gives up at about 15 s).",
    )
    # WhatsApp: Meta Cloud API
    whatsapp_verify_token: str | None = Field(default=None, alias="WHATSAPP_VERIFY_TOKEN")
    meta_app_secret: str | None = Field(default=None, alias="META_APP_SECRET")
    meta_whatsapp_token: str | None = Field(default=None, alias="META_WHATSAPP_TOKEN")
    meta_phone_number_id: str | None = Field(default=None, alias="META_PHONE_NUMBER_ID")
    meta_graph_api_version: str = Field(default="v20.0", alias="META_GRAPH_API_VERSION")

    # Plugins and MCP exposure
    load_entry_point_plugins: bool = Field(
        default=True,
        alias="RICE_LOAD_ENTRY_POINT_PLUGINS",
        description="Load third-party plugins from the `rice_mcp.plugins` entry-point group.",
    )
    mcp_http_farm_tools: bool = Field(
        default=False,
        alias="RICE_MCP_HTTP_FARM_TOOLS",
        description=(
            "Expose farmer-record MCP tools (register_farm, log_farm_event, get_farm_twin_status) "
            "over HTTP transports. Off by default: the MCP HTTP endpoint has no per-farm login."
        ),
    )

    http_timeout_seconds: float = Field(default=15.0, alias="RICE_HTTP_TIMEOUT_SECONDS")
    cache_ttl_seconds: int = Field(default=900, alias="RICE_CACHE_TTL_SECONDS")
    default_state: str = Field(default="Andhra Pradesh", alias="RICE_DEFAULT_STATE")
    default_country: str = Field(default="India", alias="RICE_DEFAULT_COUNTRY")

    web_host: str = Field(default="0.0.0.0", alias="RICE_WEB_HOST")
    web_port: int = Field(default=8080, alias="RICE_WEB_PORT")
    mcp_host: str = Field(default="0.0.0.0", alias="RICE_MCP_HOST")
    mcp_port: int = Field(default=8000, alias="RICE_MCP_PORT")

    @property
    def resolved_cache_path(self) -> Path:
        if self.cache_db_path:
            return Path(self.cache_db_path)
        return Path(self.data_dir) / "rice_cache.db"

    @property
    def resolved_farm_db_path(self) -> Path:
        if self.farm_db_path:
            return Path(self.farm_db_path)
        return Path(self.data_dir) / "rice_farms.db"


# Settings whose values are secrets. They are scrubbed from logs and from outgoing responses.
SECRET_FIELDS = (
    "data_gov_in_api_key",
    "openweather_api_key",
    "groq_api_key",
    "imd_api_key",
    "api_auth_token",
    "twilio_auth_token",
    "meta_app_secret",
    "meta_whatsapp_token",
)

# `?appid=...`, `&api-key=...` and similar in URLs (httpx logs full URLs at INFO, and
# httpx.HTTPStatusError puts the URL in its message), and `Bearer <token>`.
_SECRET_QUERY_RE = re.compile(
    r"(?i)([?&](?:appid|api[-_]?key|key|token|access[-_]?token|auth[-_]?token|secret)=)[^&\s\"'<>]+"
)
_BEARER_RE = re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}")
REDACTED = "REDACTED"

_secret_values: tuple[str, ...] = ()
_redaction_installed = False


def redact_secrets(text: str) -> str:
    """Remove API keys and tokens from a string (URL query secrets, Bearer tokens, and the
    exact values of the configured secrets)."""
    if not text:
        return text
    out = _SECRET_QUERY_RE.sub(r"\1" + REDACTED, text)
    out = _BEARER_RE.sub(r"\1" + REDACTED, out)
    for value in _secret_values:
        if value in out:
            out = out.replace(value, REDACTED)
    return out


def secret_values() -> tuple[str, ...]:
    """Configured secret values (after `get_settings()` has run). For response scrubbing."""
    return _secret_values


def install_secret_redaction() -> None:
    """Make every log record in this process pass through `redact_secrets`. Idempotent.

    Installed by `get_settings()`, so it covers the web app, the MCP server, both CLIs and
    direct SDK use: nothing can call an upstream with a key before settings are read.
    It wraps the log record factory, so it works for any logger, handler and level.
    """
    global _redaction_installed
    if _redaction_installed:
        return
    previous_factory = logging.getLogRecordFactory()

    def redacting_factory(*args: object, **kwargs: object) -> logging.LogRecord:
        record = previous_factory(*args, **kwargs)
        try:
            message = record.getMessage()
            clean = redact_secrets(message)
            if clean != message:
                record.msg = clean
                record.args = None
        except Exception:  # never let logging hygiene break the caller
            pass
        return record

    logging.setLogRecordFactory(redacting_factory)
    _redaction_installed = True


@lru_cache(maxsize=1)
def get_settings() -> RiceSettings:
    """Return cached runtime settings.

    Values come from the environment, then from the env file. The env file is `.env` in the
    working directory unless `RICE_ENV_FILE` names another path; an empty `RICE_ENV_FILE`
    means "read no env file" (used by the offline test suite).

    Side effect: installs log redaction for the configured secrets (see
    `install_secret_redaction`).
    """
    global _secret_values
    env_file = os.environ.get("RICE_ENV_FILE", ".env")
    settings = RiceSettings(_env_file=env_file or None)  # type: ignore[call-arg]
    _secret_values = tuple(
        sorted(
            {v for name in SECRET_FIELDS if (v := getattr(settings, name)) and len(v) >= 6},
            key=len,
            reverse=True,
        )
    )
    install_secret_redaction()
    return settings
