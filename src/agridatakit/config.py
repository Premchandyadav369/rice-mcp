"""Configuration for the RICE Open Agriculture Stack v1.0."""

from __future__ import annotations

import os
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
        description="Optional Bearer token required for write/admin endpoints in production.",
    )
    rate_limit_per_min: int = Field(default=120, alias="RICE_RATE_LIMIT_PER_MIN")
    whatsapp_verify_token: str = Field(
        default="rice-verify-token", alias="WHATSAPP_VERIFY_TOKEN"
    )
    twilio_auth_token: str | None = Field(default=None, alias="TWILIO_AUTH_TOKEN")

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


@lru_cache(maxsize=1)
def get_settings() -> RiceSettings:
    """Return cached runtime settings.

    Values come from the environment, then from the env file. The env file is `.env` in the
    working directory unless `RICE_ENV_FILE` names another path; an empty `RICE_ENV_FILE`
    means "read no env file" (used by the offline test suite).
    """
    env_file = os.environ.get("RICE_ENV_FILE", ".env")
    return RiceSettings(_env_file=env_file or None)  # type: ignore[call-arg]
