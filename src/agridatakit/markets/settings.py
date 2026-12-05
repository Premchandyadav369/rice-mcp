"""Settings for the markets package (env prefix ``RICE_MARKETS_``; also read from ``.env``).

Every default below is an assumption, not a measurement. None has been calibrated against real
consignments. Each can be overridden by an environment variable and, for the cost and spoilage
assumptions, per call. See ``docs/MARKETS.md``.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from agridatakit.config import get_settings

AGMARKNET_DAILY_RESOURCE_URL = (
    "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"
)
OSRM_PUBLIC_DEMO_URL = "https://router.project-osrm.org"


class MarketSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", env_prefix="RICE_MARKETS_", extra="ignore"
    )

    # Storage
    db_path: str | None = Field(
        default=None, description="SQLite file for this package. Default: <RICE_DATA_DIR>/rice_markets.db"
    )

    # AGMARKNET sync
    agmarknet_resource_url: str = AGMARKNET_DAILY_RESOURCE_URL
    agmarknet_state_filter_key: str = Field(
        default="filters[state.keyword]",
        description="Query parameter used to filter by state (unverified from this sandbox).",
    )
    agmarknet_commodity_filter_key: str = "filters[commodity]"
    sync_states: str = Field(default="", description="Comma-separated states; empty = RICE_DEFAULT_STATE.")
    sync_commodities: str = Field(default="", description="Comma-separated AGMARKNET commodity names; empty = all.")
    sync_page_size: int = Field(default=500, ge=1, le=10000)
    sync_max_pages: int = Field(default=200, ge=1)
    sync_max_retries: int = Field(default=4, ge=0)
    sync_backoff_seconds: float = Field(default=2.0, ge=0.0)
    sync_timeout_seconds: float = Field(default=30.0, gt=0.0)

    # Routing (OSRM)
    osrm_enabled: bool = True
    osrm_base_url: str = OSRM_PUBLIC_DEMO_URL
    osrm_profile: str = "driving"
    osrm_user_agent: str = Field(
        default="rice-open-agriculture-stack/1.0 (set RICE_MARKETS_OSRM_USER_AGENT to your app and contact)",
        description="The public server's policy requires a User-Agent that identifies the application.",
    )
    osrm_min_interval_seconds: float = Field(default=1.0, ge=0.0, description="Public server policy: max 1 request/second.")
    osrm_timeout_seconds: float = Field(default=10.0, gt=0.0)
    route_cache_days: float = Field(default=30.0, ge=0.0)

    # Cost assumptions (uncalibrated; same starting values as intelligence/economics.py)
    transport_rate_inr_per_qtl_per_100km: float = Field(default=115.0, ge=0.0)
    min_haulage_inr_per_qtl: float = Field(default=40.0, ge=0.0)
    mandi_commission_pct: float = Field(default=4.0, ge=0.0, le=100.0)
    handling_inr_per_qtl: float = Field(default=45.0, ge=0.0)
    truck_speed_kmh: float = Field(default=42.0, gt=0.0)
    loading_wait_hours: float = Field(default=3.0, ge=0.0)
    cold_chain_transport_multiplier: float = Field(default=1.45, ge=1.0)

    # Spoilage model assumptions (uncalibrated)
    spoilage_q10: float = Field(default=2.0, gt=0.0)
    spoilage_reference_temp_c: float = 30.0
    spoilage_cap_pct: float = Field(default=85.0, gt=0.0, le=100.0)
    default_spoilage_rate_pct_per_day_30c: float = Field(default=3.0, ge=0.0)
    cold_chain_temp_c: float = 13.0
    default_ambient_temp_c: float = 30.0

    # Prices
    stored_price_max_age_days: int = Field(default=7, ge=0)

    # Load sharing
    load_match_radius_km: float = Field(default=25.0, gt=0.0)
    load_match_date_window_days: int = Field(default=1, ge=0)
    load_retention_days: int = Field(default=30, ge=1, description="Loads are deleted this long after their date.")

    # Directories
    load_bundled_directories: bool = True

    @property
    def resolved_db_path(self) -> Path:
        if self.db_path:
            return Path(self.db_path)
        return Path(get_settings().data_dir) / "rice_markets.db"

    @property
    def sync_state_list(self) -> list[str]:
        states = [s.strip() for s in self.sync_states.split(",") if s.strip()]
        return states or [get_settings().default_state]

    @property
    def sync_commodity_list(self) -> list[str]:
        return [c.strip() for c in self.sync_commodities.split(",") if c.strip()]


@lru_cache(maxsize=1)
def get_market_settings() -> MarketSettings:
    """Cached settings. Like the core settings, `RICE_ENV_FILE` names the env file ('' = none)."""
    env_file = os.environ.get("RICE_ENV_FILE", ".env")
    return MarketSettings(_env_file=env_file or None)  # type: ignore[call-arg]
