"""Price trends computed only from the stored AGMARKNET history.

If there is no stored history for what was asked, the result says so. Nothing is interpolated,
and there is no price forecast: the only forward-looking number is a naive baseline (last price
carried forward, or a 7-day average), reported together with its measured error on the stored data.
"""

from __future__ import annotations

import calendar
import statistics
from datetime import date, timedelta
from typing import Any

from agridatakit.markets.price_store import (
    query_prices,
    similar_commodities,
    similar_markets,
    store_status,
)
from agridatakit.markets.settings import AGMARKNET_DAILY_RESOURCE_URL
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope

TOOL = "get_mandi_price_trends"
SOURCE_URLS = [AGMARKNET_DAILY_RESOURCE_URL, "https://agmarknet.gov.in/"]
MIN_OBS_VOLATILITY = 5
MIN_BACKTEST_PAIRS = 10
MIN_SEASONAL_SPAN_DAYS = 365
MIN_SEASONAL_MONTHS = 10

Series = list[tuple[date, float]]


def _daily_series(rows: list[dict[str, Any]]) -> Series:
    """One price per day: the mean modal price over the varieties/grades reported that day."""
    by_day: dict[str, list[float]] = {}
    for r in rows:
        by_day.setdefault(r["arrival_date"], []).append(float(r["modal_price"]))
    return [(date.fromisoformat(d), round(statistics.fmean(v), 2)) for d, v in sorted(by_day.items())]


def _on_or_before(series: Series, target: date, tolerance_days: int) -> tuple[date, float] | None:
    """Latest observation dated in [target − tolerance, target]."""
    best = None
    for d, p in series:
        if d > target:
            break
        if (target - d).days <= tolerance_days:
            best = (d, p)
    return best


def _change(series: Series, days: int, tolerance_days: int) -> dict[str, Any]:
    latest_date, latest_price = series[-1]
    ref = _on_or_before(series, latest_date - timedelta(days=days), tolerance_days)
    if ref is None:
        return {
            "available": False,
            "reason": f"No stored price between {days} and {days + tolerance_days} days before {latest_date.isoformat()}.",
        }
    ref_date, ref_price = ref
    return {
        "available": True,
        "compared_with_date": ref_date.isoformat(),
        "compared_with_price_inr_per_qtl": ref_price,
        "change_inr_per_qtl": round(latest_price - ref_price, 2),
        "change_pct": round((latest_price - ref_price) / ref_price * 100.0, 2),
    }


def _volatility(series: Series, window_days: int = 30) -> dict[str, Any]:
    latest_date = series[-1][0]
    window = [p for d, p in series if (latest_date - d).days < window_days]
    if len(window) < MIN_OBS_VOLATILITY:
        return {
            "available": False,
            "reason": f"Only {len(window)} stored day(s) in the last {window_days} days; need {MIN_OBS_VOLATILITY}.",
        }
    mean = statistics.fmean(window)
    return {
        "available": True,
        "window_days": window_days,
        "observations": len(window),
        "mean_inr_per_qtl": round(mean, 2),
        "min_inr_per_qtl": min(window),
        "max_inr_per_qtl": max(window),
        "std_dev_inr_per_qtl": round(statistics.stdev(window), 2),
        "coefficient_of_variation_pct": round(statistics.stdev(window) / mean * 100.0, 2),
    }


def _seasonal(series: Series) -> dict[str, Any]:
    span = (series[-1][0] - series[0][0]).days
    by_month: dict[int, list[float]] = {}
    for d, p in series:
        by_month.setdefault(d.month, []).append(p)
    if span < MIN_SEASONAL_SPAN_DAYS or len(by_month) < MIN_SEASONAL_MONTHS:
        return {
            "available": False,
            "reason": (
                f"Stored history spans {span} day(s) and {len(by_month)} calendar month(s); a seasonal "
                f"pattern needs at least {MIN_SEASONAL_SPAN_DAYS} days covering {MIN_SEASONAL_MONTHS} months."
            ),
        }
    means = {m: round(statistics.fmean(v), 2) for m, v in sorted(by_month.items())}
    years = sorted({d.year for d, _ in series})
    high = max(means, key=lambda m: means[m])
    low = min(means, key=lambda m: means[m])
    return {
        "available": True,
        "years_covered": years,
        "monthly_mean_inr_per_qtl": {calendar.month_name[m]: v for m, v in means.items()},
        "typically_highest_month": calendar.month_name[high],
        "typically_lowest_month": calendar.month_name[low],
        "note": (
            f"Past monthly averages over {span} days of stored data ({len(years)} calendar year(s)). "
            "With one or two years this is what happened, not a reliable seasonal pattern."
        ),
    }


def naive_baseline(series: Series, horizon_days: int = 7) -> dict[str, Any]:
    """Last value and 7-day average as baselines, with their error measured on the stored series.

    For each stored day t that has a stored price between t+h and t+h+2 days later, the baseline
    made at t is compared with that later price.
    """
    if horizon_days < 1 or horizon_days > 90:
        raise ValueError("horizon_days must be between 1 and 90.")

    def ma7(index: int) -> float:
        d0 = series[index][0]
        window = []
        for d, p in reversed(series[max(0, index - 6) : index + 1]):  # at most 7 stored days back
            if (d0 - d).days < 7:
                window.append(p)
        return statistics.fmean(window)

    errors: dict[str, list[tuple[float, float]]] = {"last_value": [], "moving_average_7d": []}
    for i, (d, p) in enumerate(series):
        target = d + timedelta(days=horizon_days)
        actual = None
        for ad, ap in series[i + 1 :]:
            gap = (ad - target).days
            if gap > 2:
                break
            if gap >= 0:
                actual = ap
                break
        if actual is None:
            continue
        errors["last_value"].append((abs(p - actual), abs(p - actual) / actual * 100.0))
        avg = ma7(i)
        errors["moving_average_7d"].append((abs(avg - actual), abs(avg - actual) / actual * 100.0))

    out: dict[str, Any] = {
        "what_this_is": (
            "A naive baseline, NOT a price forecast: it assumes the price stays where it was. "
            "Use it only as a yardstick; mandi prices can move sharply in a day."
        ),
        "horizon_days": horizon_days,
        "baselines_inr_per_qtl": {
            "last_value": series[-1][1],
            "moving_average_7d": round(ma7(len(series) - 1), 2),
        },
    }
    pairs = len(errors["last_value"])
    if pairs < MIN_BACKTEST_PAIRS:
        out["historical_error"] = {
            "available": False,
            "reason": f"Only {pairs} stored pair(s) {horizon_days} days apart; need {MIN_BACKTEST_PAIRS} to measure error.",
        }
    else:
        out["historical_error"] = {
            "available": True,
            "pairs_tested": pairs,
            "period": f"{series[0][0].isoformat()} to {series[-1][0].isoformat()}",
            **{
                name: {
                    "mean_abs_error_inr_per_qtl": round(statistics.fmean(e[0] for e in errs), 2),
                    "mean_abs_pct_error": round(statistics.fmean(e[1] for e in errs), 2),
                    "worst_abs_pct_error": round(max(e[1] for e in errs), 2),
                }
                for name, errs in errors.items()
            },
            "note": "Error of the baseline on past stored data; future error can be larger.",
        }
    return out


def market_trend(rows: list[dict[str, Any]], horizon_days: int = 7, today: date | None = None) -> dict[str, Any]:
    """Trend summary for the rows of one market and commodity."""
    series = _daily_series(rows)
    latest_date, latest_price = series[-1]
    latest_rows = [r for r in rows if r["arrival_date"] == latest_date.isoformat()]
    varieties = sorted({(r["variety"] or "unspecified") for r in rows})
    age = ((today or date.today()) - latest_date).days
    first = rows[0]
    return {
        "market": first["market"],
        "district": first["district"],
        "state": first["state"],
        "commodity": first["commodity"],
        "varieties_included": varieties,
        "latest": {
            "arrival_date": latest_date.isoformat(),
            "days_old": age,
            "modal_price_inr_per_qtl": latest_price,
            "min_price_inr_per_qtl": min((r["min_price"] for r in latest_rows if r["min_price"]), default=None),
            "max_price_inr_per_qtl": max((r["max_price"] for r in latest_rows if r["max_price"]), default=None),
            "fetched_at": max(r["last_fetched_at"] for r in latest_rows),
        },
        "stored_days": len(series),
        "first_stored_date": series[0][0].isoformat(),
        "change_7d": _change(series, 7, tolerance_days=3),
        "change_30d": _change(series, 30, tolerance_days=7),
        "volatility_30d": _volatility(series),
        "seasonal": _seasonal(series),
        "naive_baseline": naive_baseline(series, horizon_days),
    }


def recent_price_range(
    commodity: str, market: str, state: str | None = None, window_days: int = 30
) -> dict[str, Any] | None:
    """Latest stored price and the low / median / high of the last ``window_days`` for one market."""
    rows = query_prices(commodity, market=market, state=state)
    if not rows:
        return None
    series = _daily_series(rows)
    latest_date, latest_price = series[-1]
    window = [p for d, p in series if (latest_date - d).days < window_days]
    return {
        "market": rows[0]["market"],
        "state": rows[0]["state"],
        "latest_date": latest_date.isoformat(),
        "latest_price_inr_per_qtl": latest_price,
        "window_days": window_days,
        "observations": len(window),
        "low_inr_per_qtl": min(window),
        "median_inr_per_qtl": round(statistics.median(window), 2),
        "high_inr_per_qtl": max(window),
    }


def get_price_trends(
    commodity: str,
    market: str | None = None,
    state: str | None = None,
    district: str | None = None,
    variety: str | None = None,
    horizon_days: int = 7,
    max_markets: int = 25,
    today: date | None = None,
) -> ToolEnvelope[dict[str, Any]]:
    """Per market: latest stored price and date, 7/30-day change, 30-day volatility, monthly
    pattern (only with a year of data) and a naive baseline with its measured error."""
    if not commodity or not commodity.strip():
        raise ValueError("commodity is required.")
    if not 1 <= max_markets <= 200:
        raise ValueError("max_markets must be between 1 and 200.")
    rows = query_prices(commodity, market=market, state=state, district=district, variety=variety)
    status = store_status()
    provenance = Provenance(
        source="RICE local mandi price history (AGMARKNET records via data.gov.in, as stored by the sync job)",
        source_urls=SOURCE_URLS,
        data_mode="computed_from_live",
        geographic_coverage=state or "Markets present in the local store",
        freshness=(
            f"Latest stored arrival date {status['latest_arrival_date']}; last fetch {status['last_fetched_at']}"
            if status["rows"]
            else "No price history stored yet"
        ),
        attribution="AGMARKNET / data.gov.in, Government Open Data License - India.",
    )
    if not rows:
        data: dict[str, Any] = {
            "has_history": False,
            "commodity_asked": commodity.strip(),
            "message": (
                "No stored price history matches this request, so no trend can be given. "
                "Run scripts/sync_mandi_prices.py daily to build history."
            ),
            "store": {k: status[k] for k in ("rows", "markets", "commodities", "latest_arrival_date")},
            "similar_commodities_in_store": similar_commodities(commodity),
            "similar_markets_in_store": similar_markets(commodity, market) if market else [],
            "markets": [],
        }
        return ToolEnvelope(
            tool=TOOL,
            status="partial",
            data=data,
            provenance=provenance,
            confidence=Confidence(level="low", score=0.0, rationale="No stored data; nothing was computed."),
            limitations=["No trend, change or baseline is reported without stored prices."],
            warnings=["No stored price history for this commodity/market."],
        )

    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault((r["state"], r["district"], r["market"]), []).append(r)
    trends = [market_trend(g, horizon_days=horizon_days, today=today) for g in groups.values()]
    trends.sort(key=lambda t: (t["latest"]["arrival_date"], t["stored_days"]), reverse=True)
    shown = trends[:max_markets]

    warnings: list[str] = []
    stale = [t["market"] for t in shown if t["latest"]["days_old"] > 3]
    if stale:
        warnings.append(
            f"Latest stored price is more than 3 days old for: {', '.join(stale[:8])}. Check that the sync job runs."
        )
    if not variety and any(len(t["varieties_included"]) > 1 for t in shown):
        warnings.append(
            "Some markets report several varieties; the daily price is their mean. Pass variety= to separate them."
        )
    max_days = max(t["stored_days"] for t in shown)
    return ToolEnvelope(
        tool=TOOL,
        status="ok",
        data={
            "has_history": True,
            "commodity": rows[0]["commodity"],
            "markets_found": len(trends),
            "markets": shown,
        },
        provenance=provenance,
        confidence=Confidence(
            level="medium" if max_days >= 30 else "low",
            score=0.7 if max_days >= 30 else 0.4,
            rationale=(
                f"Arithmetic on {len(rows)} stored AGMARKNET rows (up to {max_days} days per market). "
                "Reported modal prices; individual lots sell above or below them."
            ),
        ),
        limitations=[
            "History exists only for days the sync job ran; gaps are left as gaps, not filled.",
            "Modal price is the market's reported typical price, not what a given lot will fetch (grade, moisture, variety).",
            "The naive baseline is not a forecast of future prices.",
        ],
        warnings=warnings,
    )
