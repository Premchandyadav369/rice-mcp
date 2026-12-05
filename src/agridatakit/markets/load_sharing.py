"""Load sharing: farmers post a load, find compatible loads, and split a truck's cost by weight.

Matching logic and storage only. No payments, no booking, no transporter: farmers arrange the
truck and settle between themselves. A truck quote must come from the caller; RICE does not
assume what a truck costs.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import date, timedelta
from typing import Any

from agridatakit.geo import haversine_km
from agridatakit.markets.db import connect
from agridatakit.markets.settings import get_market_settings
from agridatakit.schemas import utc_now_iso

MAX_CONTACT_LEN = 80


def _destination_key(name: str) -> str:
    """Normalised destination for matching: lower case, letters and digits only."""
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def _parse_date(value: str | date) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise ValueError("ship_date must be an ISO date (YYYY-MM-DD).") from exc


def _public(row: dict[str, Any], include_contact: bool) -> dict[str, Any]:
    out = {
        k: row[k]
        for k in ("load_id", "status", "origin_name", "origin_lat", "origin_lon", "destination_market",
                  "ship_date", "quantity_qtl", "commodity", "created_at")
    }
    out["contact"] = row["contact"] if (include_contact and row["share_contact"]) else None
    return out


def post_load(
    origin_name: str,
    origin_lat: float,
    origin_lon: float,
    destination_market: str,
    ship_date: str | date,
    quantity_qtl: float,
    commodity: str,
    contact: str | None = None,
    share_contact: bool = False,
    today: date | None = None,
) -> dict[str, Any]:
    """Store a load. Returns the public record plus ``owner_token`` (shown once; needed to cancel).

    ``contact`` is stored only if given, and shown to other farmers only when ``share_contact``
    is true. Do not pass someone's phone number without their agreement.
    """
    if not origin_name.strip() or not destination_market.strip() or not commodity.strip():
        raise ValueError("origin_name, destination_market and commodity are required.")
    if not (-90.0 <= origin_lat <= 90.0 and -180.0 <= origin_lon <= 180.0):
        raise ValueError("Invalid origin coordinates.")
    if quantity_qtl <= 0 or quantity_qtl > 10000:
        raise ValueError("quantity_qtl must be > 0 and <= 10,000.")
    when = _parse_date(ship_date)
    if when < (today or date.today()):
        raise ValueError("ship_date is in the past.")
    if contact is not None and len(contact) > MAX_CONTACT_LEN:
        raise ValueError(f"contact must be at most {MAX_CONTACT_LEN} characters.")
    if share_contact and not (contact or "").strip():
        raise ValueError("share_contact needs a contact.")
    token = secrets.token_urlsafe(18)
    row = {
        "load_id": uuid.uuid4().hex[:12],
        "created_at": utc_now_iso(),
        "status": "open",
        "origin_name": origin_name.strip(),
        "origin_lat": float(origin_lat),
        "origin_lon": float(origin_lon),
        "destination_market": destination_market.strip(),
        "destination_key": _destination_key(destination_market),
        "ship_date": when.isoformat(),
        "quantity_qtl": float(quantity_qtl),
        "commodity": commodity.strip(),
        "contact": (contact or "").strip() or None,
        "share_contact": 1 if share_contact else 0,
        "owner_token_sha256": hashlib.sha256(token.encode()).hexdigest(),
    }
    cutoff = (today or date.today()) - timedelta(days=get_market_settings().load_retention_days)
    with connect() as conn:
        # Old posts (and any contact in them) are not kept: delete loads whose date is long past.
        conn.execute("DELETE FROM loads WHERE ship_date < ?", (cutoff.isoformat(),))
        conn.execute(
            f"INSERT INTO loads ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", tuple(row.values())
        )
    return {**_public(row, include_contact=True), "contact": row["contact"], "owner_token": token}


def get_load(load_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM loads WHERE load_id = ?", (load_id,)).fetchone()
    return dict(row) if row else None


def cancel_load(load_id: str, owner_token: str) -> bool:
    """Cancel a load. Returns False if the load does not exist or the token is wrong."""
    row = get_load(load_id)
    if row is None:
        return False
    given = hashlib.sha256(owner_token.encode()).hexdigest()
    if not secrets.compare_digest(given, row["owner_token_sha256"]):
        return False
    with connect() as conn:
        conn.execute("UPDATE loads SET status = 'cancelled' WHERE load_id = ?", (load_id,))
    return True


def find_compatible_loads(
    load_id: str,
    radius_km: float | None = None,
    date_window_days: int | None = None,
    same_commodity_only: bool = False,
) -> dict[str, Any]:
    """Open loads going to the same market, starting within ``radius_km`` (straight line) of this
    load's origin and within ``date_window_days`` of its date. Nearest first."""
    ms = get_market_settings()
    radius = ms.load_match_radius_km if radius_km is None else radius_km
    window = ms.load_match_date_window_days if date_window_days is None else date_window_days
    if radius <= 0 or radius > 500:
        raise ValueError("radius_km must be > 0 and <= 500.")
    if window < 0 or window > 30:
        raise ValueError("date_window_days must be between 0 and 30.")
    mine = get_load(load_id)
    if mine is None:
        raise ValueError(f"Load '{load_id}' not found.")
    day = date.fromisoformat(mine["ship_date"])
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM loads WHERE status = 'open' AND destination_key = ? AND load_id != ?"
            " AND ship_date BETWEEN ? AND ?",
            (mine["destination_key"], load_id, (day - timedelta(days=window)).isoformat(),
             (day + timedelta(days=window)).isoformat()),
        ).fetchall()
    matches = []
    for r in map(dict, rows):
        km = haversine_km(mine["origin_lat"], mine["origin_lon"], r["origin_lat"], r["origin_lon"])
        if km > radius:
            continue
        same = r["commodity"].strip().lower() == mine["commodity"].strip().lower()
        if same_commodity_only and not same:
            continue
        matches.append(
            {
                **_public(r, include_contact=True),
                "origin_distance_km_straight_line": round(km, 1),
                "days_apart": abs((date.fromisoformat(r["ship_date"]) - day).days),
                "same_commodity": same,
            }
        )
    matches.sort(key=lambda m: (m["days_apart"], m["origin_distance_km_straight_line"]))
    return {
        "load": _public(mine, include_contact=False),
        "criteria": {
            "same_destination_market": mine["destination_market"],
            "radius_km_straight_line": radius,
            "date_window_days": window,
            "same_commodity_only": same_commodity_only,
        },
        "matches": matches,
        "combined_quantity_qtl": round(mine["quantity_qtl"] + sum(m["quantity_qtl"] for m in matches), 2),
        "notes": [
            "Destinations match on the market name as typed (ignoring case and punctuation); different spellings do not match.",
            "Distance between origins is straight-line, not by road.",
            "Different commodities may not travel well together (odour, ethylene, crushing); farmers decide.",
            "RICE does not check the truck's capacity, book transport or handle money.",
        ],
    }


def split_truck_cost(
    quantities_qtl: dict[str, float],
    truck_cost_inr: float | None = None,
    truck_capacity_qtl: float | None = None,
) -> dict[str, Any]:
    """Split one truck's cost between loads in proportion to weight.

    ``truck_cost_inr`` is the transporter's quote for the trip; without it only the shares are
    returned. Rupee shares are rounded to whole rupees and always add up to the quote.
    """
    if not quantities_qtl:
        raise ValueError("Give at least one load.")
    if any(q <= 0 for q in quantities_qtl.values()):
        raise ValueError("Every quantity must be positive.")
    if truck_cost_inr is not None and truck_cost_inr < 0:
        raise ValueError("truck_cost_inr cannot be negative.")
    total = sum(quantities_qtl.values())
    shares: list[dict[str, Any]] = [
        {"load": name, "quantity_qtl": q, "share_pct": round(q / total * 100.0, 2)} for name, q in quantities_qtl.items()
    ]
    if truck_cost_inr is not None:
        rupees = [int(truck_cost_inr * q / total) for q in quantities_qtl.values()]
        remainder = int(round(truck_cost_inr)) - sum(rupees)
        # Hand out the rounding remainder one rupee at a time, largest fractional part first.
        order = sorted(
            range(len(rupees)),
            key=lambda i: (truck_cost_inr * list(quantities_qtl.values())[i] / total) - rupees[i],
            reverse=True,
        )
        for i in order[: max(0, remainder)]:
            rupees[i] += 1
        for share, amount in zip(shares, rupees, strict=True):
            share["cost_share_inr"] = amount
            share["saving_vs_hiring_alone_inr"] = int(round(truck_cost_inr)) - amount
    out: dict[str, Any] = {
        "method": "proportional to weight",
        "total_quantity_qtl": round(total, 2),
        "truck_cost_inr": truck_cost_inr,
        "shares": shares,
        "notes": ["'Saving vs hiring alone' assumes each farmer would otherwise pay the same quote for a truck alone."],
    }
    if truck_cost_inr is None:
        out["notes"].append("No truck quote given, so only percentage shares are shown.")
    if truck_capacity_qtl is not None:
        out["truck_capacity_qtl"] = truck_capacity_qtl
        out["fits_in_one_truck"] = total <= truck_capacity_qtl
    return out
