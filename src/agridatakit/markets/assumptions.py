"""The stated assumptions behind every market calculation, and the spoilage arithmetic.

Nothing here has been calibrated against real consignments. Defaults come from settings
(``RICE_MARKETS_*``); any of them can be overridden per call with ``resolve_assumptions(...)``.
"""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, Field

from agridatakit.geo import ROAD_CIRCUITY_FACTOR
from agridatakit.markets.settings import get_market_settings

UNCALIBRATED_NOTE = (
    "Transport rate, commission, handling, truck speed and the spoilage model are stated "
    "assumptions, not measurements; none has been calibrated against real consignments. "
    "Replace them with your own quotes."
)

ASSUMPTION_NOTES: dict[str, str] = {
    "transport_rate_inr_per_qtl_per_100km": "Freight per quintal per 100 road km. Heuristic; ask the transporter.",
    "min_haulage_inr_per_qtl": "Floor on freight per quintal for short trips. Heuristic.",
    "mandi_commission_pct": "Commission agent and market fee as % of sale value. Varies by market and commodity.",
    "handling_inr_per_qtl": "Loading, unloading, weighing per quintal. Heuristic.",
    "truck_speed_kmh": "Average loaded-truck speed used to turn road km into hours. Heuristic.",
    "loading_wait_hours": "Hours added for loading and waiting for the auction. Heuristic.",
    "cold_chain_transport_multiplier": "Freight multiplier for a refrigerated truck. Heuristic.",
    "spoilage_q10": "Loss rate multiplies by this for each +10 °C (Q10 rule of thumb for respiration).",
    "spoilage_reference_temp_c": "Temperature at which the crop's daily loss rate is defined.",
    "spoilage_cap_pct": "Upper limit on modelled loss.",
    "default_spoilage_rate_pct_per_day_30c": "Daily loss % at the reference temperature when the crop is not in the crop dataset.",
    "cold_chain_temp_c": "Produce temperature assumed in a refrigerated truck or cold store.",
    "default_ambient_temp_c": "Ambient temperature used when the caller gives none.",
    "road_circuity_factor": "Fallback only: straight-line km × this, when routing is unavailable.",
}


class Assumptions(BaseModel):
    """One resolved set of assumptions; returned with every result so the reader can see them."""

    transport_rate_inr_per_qtl_per_100km: float = Field(ge=0.0)
    min_haulage_inr_per_qtl: float = Field(ge=0.0)
    mandi_commission_pct: float = Field(ge=0.0, le=100.0)
    handling_inr_per_qtl: float = Field(ge=0.0)
    truck_speed_kmh: float = Field(gt=0.0)
    loading_wait_hours: float = Field(ge=0.0)
    cold_chain_transport_multiplier: float = Field(ge=1.0)
    spoilage_q10: float = Field(gt=0.0)
    spoilage_reference_temp_c: float
    spoilage_cap_pct: float = Field(gt=0.0, le=100.0)
    default_spoilage_rate_pct_per_day_30c: float = Field(ge=0.0)
    cold_chain_temp_c: float
    default_ambient_temp_c: float
    road_circuity_factor: float = ROAD_CIRCUITY_FACTOR
    overridden_in_this_call: list[str] = Field(default_factory=list)
    calibrated: bool = False


def resolve_assumptions(**overrides: Any) -> Assumptions:
    """Settings defaults with per-call overrides applied (``None`` means "use the default")."""
    s = get_market_settings()
    base = {name: getattr(s, name) for name in Assumptions.model_fields if hasattr(s, name)}
    given = {k: v for k, v in overrides.items() if v is not None}
    unknown = sorted(set(given) - set(Assumptions.model_fields))
    if unknown:
        raise ValueError(f"Unknown assumption(s): {', '.join(unknown)}")
    try:
        return Assumptions(**{**base, **given}, overridden_in_this_call=sorted(given))
    except Exception as exc:  # pydantic ValidationError -> ValueError with a short message
        raise ValueError(f"Invalid assumption value: {exc}") from exc


def describe_assumptions() -> dict[str, Any]:
    """Current defaults with what each one means and how to override it."""
    a = resolve_assumptions()
    items = []
    for name, note in ASSUMPTION_NOTES.items():
        env = None if name == "road_circuity_factor" else f"RICE_MARKETS_{name.upper()}"
        items.append(
            {
                "name": name,
                "default": getattr(a, name),
                "meaning": note,
                "env_var": env,
                "per_call_override": name != "road_circuity_factor",
                "calibrated": False,
            }
        )
    return {"note": UNCALIBRATED_NOTE, "assumptions": items}


def daily_spoilage_pct(rate_pct_per_day_at_ref: float, temp_c: float, a: Assumptions) -> float:
    """Daily loss % at ``temp_c``: the reference-temperature rate scaled by Q10.

    Same formula as ``compare_markets_net_profit`` in ``intelligence/economics.py``:
    ``rate × Q10 ** ((T − T_ref) / 10)``.
    """
    return rate_pct_per_day_at_ref * math.pow(a.spoilage_q10, (temp_c - a.spoilage_reference_temp_c) / 10.0)


def spoilage_loss_pct(rate_pct_per_day_at_ref: float, temp_c: float, days: float, a: Assumptions) -> float:
    """Loss % after ``days`` at ``temp_c`` (linear in days, capped), unrounded."""
    if days < 0:
        raise ValueError("days cannot be negative.")
    return min(a.spoilage_cap_pct, daily_spoilage_pct(rate_pct_per_day_at_ref, temp_c, a) * days)
