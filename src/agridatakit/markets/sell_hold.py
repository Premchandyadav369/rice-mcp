"""Sell now or hold: net value today against net value after N days in storage.

This is arithmetic on stated assumptions (a linear, temperature-scaled loss rate and the prices
the caller supplies or the recent stored range). It does not predict prices and it is not advice.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from agridatakit.datasets.crops import find_crop
from agridatakit.markets.assumptions import (
    UNCALIBRATED_NOTE,
    daily_spoilage_pct,
    resolve_assumptions,
)
from agridatakit.markets.settings import get_market_settings
from agridatakit.markets.trends import SOURCE_URLS, recent_price_range
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope

TOOL = "sell_now_or_hold"
MIN_OBS_FOR_RANGE = 5


def sell_now_or_hold(
    commodity: str,
    quantity_qtl: float,
    hold_days: float,
    days_since_harvest: float = 0.0,
    storage: Literal["ambient", "cold"] = "ambient",
    storage_cost_inr_per_qtl_per_day: float | None = None,
    price_today_inr_per_qtl: float | None = None,
    price_scenarios_inr_per_qtl: dict[str, float] | None = None,
    market: str | None = None,
    state: str | None = None,
    ambient_temp_c: float | None = None,
    storage_temp_c: float | None = None,
    spoilage_rate_pct_per_day_30c: float | None = None,
    transport_inr_per_qtl: float = 0.0,
    mandi_commission_pct: float | None = None,
    handling_inr_per_qtl: float | None = None,
    spoilage_q10: float | None = None,
    spoilage_cap_pct: float | None = None,
    today: date | None = None,
) -> ToolEnvelope[dict[str, Any]]:
    """Compare selling ``quantity_qtl`` today with selling it after ``hold_days`` in storage.

    Prices: ``price_today_inr_per_qtl`` and ``price_scenarios_inr_per_qtl`` (name -> price after
    the hold) come from the caller; when omitted and ``market`` is given, the latest stored price
    and the low / median / high of the last 30 stored days are used and labelled as such.
    Cold storage needs ``storage_cost_inr_per_qtl_per_day`` from the caller (ask the cold store).
    The result always includes the break-even price: the price after the hold at which waiting
    pays exactly as much as selling today.
    """
    if quantity_qtl <= 0 or quantity_qtl > 10000:
        raise ValueError("quantity_qtl must be > 0 and <= 10,000.")
    if hold_days <= 0 or hold_days > 365:
        raise ValueError("hold_days must be > 0 and <= 365.")
    if days_since_harvest < 0:
        raise ValueError("days_since_harvest cannot be negative.")
    if storage not in ("ambient", "cold"):
        raise ValueError("storage must be 'ambient' or 'cold'.")
    if transport_inr_per_qtl < 0:
        raise ValueError("transport_inr_per_qtl cannot be negative.")
    if storage == "cold" and storage_cost_inr_per_qtl_per_day is None:
        raise ValueError(
            "Cold storage needs storage_cost_inr_per_qtl_per_day (ask the cold store for its rate); "
            "RICE has no verified rate to assume."
        )
    storage_cost = float(storage_cost_inr_per_qtl_per_day or 0.0)
    if storage_cost < 0:
        raise ValueError("storage_cost_inr_per_qtl_per_day cannot be negative.")

    a = resolve_assumptions(
        mandi_commission_pct=mandi_commission_pct,
        handling_inr_per_qtl=handling_inr_per_qtl,
        spoilage_q10=spoilage_q10,
        spoilage_cap_pct=spoilage_cap_pct,
    )
    ms = get_market_settings()
    limitations = [
        "Arithmetic on stated assumptions, not a prediction and not advice: the result is only as good as the prices and rates put in.",
        UNCALIBRATED_NOTE,
        "Loss is modelled as a constant % of the original quantity per day (scaled by temperature); real produce "
        "often holds for some days and then collapses, and quality downgrades are not priced separately.",
    ]
    warnings: list[str] = []

    # --- spoilage inputs ---
    profile = find_crop(commodity)
    if spoilage_rate_pct_per_day_30c is not None:
        if spoilage_rate_pct_per_day_30c < 0:
            raise ValueError("spoilage_rate_pct_per_day_30c cannot be negative.")
        rate, rate_source = float(spoilage_rate_pct_per_day_30c), "caller"
    elif profile is not None:
        rate, rate_source = profile.spoilage_rate_pct_per_day_30c, "RICE crop dataset (curated, not verified against trials)"
    else:
        rate, rate_source = a.default_spoilage_rate_pct_per_day_30c, "generic default (crop not in the RICE crop dataset)"
        warnings.append(f"'{commodity}' is not in the crop dataset; used a generic loss rate of {rate}%/day at 30 °C.")
    if ambient_temp_c is None:
        ambient_temp_c = a.default_ambient_temp_c
        limitations.append(f"No ambient temperature given; assumed {ambient_temp_c} °C.")
    if storage_temp_c is None:
        storage_temp_c = a.cold_chain_temp_c if storage == "cold" else ambient_temp_c
    elif storage == "ambient" and storage_temp_c != ambient_temp_c:
        limitations.append("storage_temp_c overrides the ambient temperature for the holding period.")

    # --- prices ---
    stored = recent_price_range(commodity, market, state) if market else None
    if price_today_inr_per_qtl is not None:
        if price_today_inr_per_qtl <= 0:
            raise ValueError("price_today_inr_per_qtl must be positive.")
        price_now, price_now_source = float(price_today_inr_per_qtl), "caller"
    elif stored is not None:
        age = ((today or date.today()) - date.fromisoformat(stored["latest_date"])).days
        if age > ms.stored_price_max_age_days:
            raise ValueError(
                f"The latest stored price for {commodity} at {stored['market']} is {age} days old "
                f"({stored['latest_date']}); pass price_today_inr_per_qtl."
            )
        price_now = stored["latest_price_inr_per_qtl"]
        price_now_source = f"stored AGMARKNET modal price at {stored['market']} dated {stored['latest_date']}"
        if age > 1:
            warnings.append(f"Today's price is taken from a stored price that is {age} days old.")
    else:
        raise ValueError(
            "No price for today: pass price_today_inr_per_qtl, or give a market that has stored price "
            "history (run scripts/sync_mandi_prices.py). RICE does not assume a price."
        )

    if price_scenarios_inr_per_qtl:
        scenarios = {str(k): float(v) for k, v in price_scenarios_inr_per_qtl.items()}
        if any(v <= 0 for v in scenarios.values()):
            raise ValueError("Every scenario price must be positive.")
        scenario_source = "caller"
    elif stored is not None and stored["observations"] >= MIN_OBS_FOR_RANGE:
        scenarios = {
            "stored_30d_low": stored["low_inr_per_qtl"],
            "stored_30d_median": stored["median_inr_per_qtl"],
            "stored_30d_high": stored["high_inr_per_qtl"],
        }
        scenario_source = (
            f"low / median / high of {stored['observations']} stored days at {stored['market']} up to "
            f"{stored['latest_date']} (what prices were, not a forecast)"
        )
    else:
        scenarios, scenario_source = {}, "none"
        limitations.append(
            "No price scenarios: none were supplied and no market with at least "
            f"{MIN_OBS_FOR_RANGE} stored days of prices was given. Only the break-even price is shown."
        )

    # --- arithmetic ---
    commission = a.mandi_commission_pct / 100.0
    fixed_costs = quantity_qtl * (a.handling_inr_per_qtl + transport_inr_per_qtl)
    loss_now_pct = min(a.spoilage_cap_pct, daily_spoilage_pct(rate, ambient_temp_c, a) * days_since_harvest)
    storage_daily_pct = daily_spoilage_pct(rate, storage_temp_c, a)
    loss_later_pct = min(a.spoilage_cap_pct, loss_now_pct + storage_daily_pct * hold_days)
    sellable_now = quantity_qtl * (1.0 - loss_now_pct / 100.0)
    sellable_later = quantity_qtl * (1.0 - loss_later_pct / 100.0)
    storage_total = sellable_now * storage_cost * hold_days  # paid on what goes into storage

    def net(sellable: float, price: float, storage_bill: float) -> float:
        return sellable * price * (1.0 - commission) - fixed_costs - storage_bill

    net_now = net(sellable_now, price_now, 0.0)
    breakeven_price = None
    breakeven_rise_pct = None
    if sellable_later > 0 and commission < 1.0:
        breakeven_price = (net_now + fixed_costs + storage_total) / (sellable_later * (1.0 - commission))
        breakeven_rise_pct = (breakeven_price / price_now - 1.0) * 100.0

    scenario_rows = []
    for name, price in scenarios.items():
        net_hold = net(sellable_later, price, storage_total)
        diff = net_hold - net_now
        scenario_rows.append(
            {
                "scenario": name,
                "price_after_hold_inr_per_qtl": price,
                "price_change_vs_today_pct": round((price / price_now - 1.0) * 100.0, 2),
                "net_value_after_hold_inr": round(net_hold, 0),
                "difference_vs_selling_today_inr": round(diff, 0),
                "outcome": "holding pays more" if diff > 0 else "selling today pays more" if diff < 0 else "equal",
            }
        )

    if loss_later_pct >= a.spoilage_cap_pct:
        warnings.append(f"Modelled loss reaches the {a.spoilage_cap_pct}% cap within the holding period.")
    if profile is not None and storage == "ambient" and days_since_harvest + hold_days > profile.shelf_life_days_ambient:
        warnings.append(
            f"{days_since_harvest + hold_days:g} days after harvest is beyond the dataset's ambient shelf life for "
            f"{profile.name} ({profile.shelf_life_days_ambient:g} days, curated, unverified); the produce may be unsaleable."
        )
    if storage == "cold":
        limitations.append(
            f"Cold storage is modelled only as a lower temperature ({storage_temp_c} °C) in the same loss formula; "
            "chilling injury, minimum storage periods and crop-specific storage life are not modelled."
        )

    data = {
        "commodity": profile.name if profile else commodity.strip(),
        "quantity_qtl": quantity_qtl,
        "days_since_harvest": days_since_harvest,
        "hold_days": hold_days,
        "storage": storage,
        "sell_today": {
            "price_inr_per_qtl": price_now,
            "price_source": price_now_source,
            "loss_so_far_pct": round(loss_now_pct, 2),
            "sellable_qtl": round(sellable_now, 2),
            "net_value_inr": round(net_now, 0),
        },
        "hold": {
            "loss_by_then_pct": round(loss_later_pct, 2),
            "sellable_qtl": round(sellable_later, 2),
            "storage_cost_total_inr": round(storage_total, 0),
            "extra_quantity_lost_qtl": round(sellable_now - sellable_later, 2),
        },
        "break_even": {
            "price_after_hold_inr_per_qtl": round(breakeven_price, 2) if breakeven_price is not None else None,
            "price_rise_needed_pct": round(breakeven_rise_pct, 2) if breakeven_rise_pct is not None else None,
            "meaning": (
                "Holding pays more than selling today only if the price after the hold is above this."
                if breakeven_price is not None
                else "No price can justify holding: the model has nothing left to sell by then."
            ),
        },
        "scenarios": scenario_rows,
        "scenario_source": scenario_source,
        "inputs_used": {
            "spoilage_rate_pct_per_day_at_30c": rate,
            "spoilage_rate_source": rate_source,
            "ambient_temp_c": ambient_temp_c,
            "storage_temp_c": storage_temp_c,
            "loss_pct_per_day_in_storage": round(storage_daily_pct, 3),
            "storage_cost_inr_per_qtl_per_day": storage_cost,
            "transport_inr_per_qtl": transport_inr_per_qtl,
        },
        "assumptions": a.model_dump(),
    }
    all_from_caller = price_now_source == "caller" and scenario_source in ("caller", "none")
    return ToolEnvelope(
        tool=TOOL,
        status="ok",
        data=data,
        provenance=Provenance(
            source="RICE sell-or-hold arithmetic (Q10 loss model + caller or stored AGMARKNET prices)",
            source_urls=[] if all_from_caller else SOURCE_URLS,
            data_mode="computed_from_user_input" if all_from_caller else "hybrid",
            geographic_coverage=market or "Not market-specific",
            freshness=price_now_source if not all_from_caller else "Prices supplied by the caller",
            attribution="Loss-rate formula as in RICE intelligence/economics.py (uncalibrated).",
        ),
        confidence=Confidence(
            level="low",
            score=0.4,
            rationale="Exact arithmetic, but on an uncalibrated loss model and on price scenarios that are inputs, not predictions.",
        ),
        limitations=limitations,
        warnings=warnings,
    )
