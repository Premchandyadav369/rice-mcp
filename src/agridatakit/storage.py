"""Persistent SQLite WAL Farm Digital Twin Store (farms, closed-loop field events, harvest lots & audit log)."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from agridatakit.config import get_settings
from agridatakit.datasets.crops import find_crop
from agridatakit.schemas import utc_now_iso


class FarmTwinRecord(BaseModel):
    farm_id: str
    farmer_name: str
    phone_hash: str | None = None
    village: str
    district: str | None = None
    state: str = "Andhra Pradesh"
    latitude: float
    longitude: float
    area_acres: float = Field(..., gt=0)
    crop_id: str
    variety: str | None = None
    sowing_date: str | None = None
    growth_stage: Literal["initial", "development", "mid", "late"] = "mid"
    irrigation_method: Literal["drip", "sprinkler", "furrow", "flood"] = "drip"
    soil_ph: float | None = None
    soil_oc_pct: float | None = None
    soil_n_kg_ha: float | None = None
    soil_p_kg_ha: float | None = None
    soil_k_kg_ha: float | None = None
    soil_texture: str | None = None
    preferred_language: Literal["te", "hi", "en"] = "te"
    consent_granted: bool = True
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class FarmEventRecord(BaseModel):
    event_id: str
    farm_id: str
    event_type: Literal["irrigation", "fertilizer", "spray", "harvest", "scouting", "advisory"]
    event_time: str = Field(default_factory=utc_now_iso)
    quantity: float | None = None
    unit: str | None = None
    notes: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


def hash_phone(phone: str | None) -> str | None:
    """One-way privacy-preserving hash for WhatsApp/SMS farmer lookup without storing raw PII."""
    if not phone or not phone.strip():
        return None
    normalized = "".join(ch for ch in phone if ch.isdigit())
    if not normalized:
        return None
    return hashlib.sha256(f"rice-farmer:{normalized}".encode()).hexdigest()[:24]


def hash_access_token(token: str) -> str:
    """SHA-256 hex of a per-farm access token. Only this hash is stored."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def infer_growth_stage(crop_id: str, sowing_date_iso: str | None, fallback: str = "mid") -> str:
    """Infer FAO-56 growth stage from sowing date and crop duration."""
    if not sowing_date_iso:
        return fallback
    profile = find_crop(crop_id)
    if not profile or "perennial" in profile.seasons:
        return fallback
    try:
        sown = date.fromisoformat(sowing_date_iso)
    except ValueError:
        return fallback
    days = (date.today() - sown).days
    if days < 0:
        return "initial"
    dur = (profile.duration_days_min + profile.duration_days_max) / 2.0
    frac = days / max(30.0, dur)
    if frac < 0.20:
        return "initial"
    if frac < 0.45:
        return "development"
    if frac < 0.80:
        return "mid"
    return "late"


class FarmTwinStore:
    """Thread-safe SQLite WAL storage engine for thousands of smallholder Farm Digital Twins."""

    def __init__(self, db_path: Path | None = None) -> None:
        settings = get_settings()
        self.db_path = db_path or settings.resolved_farm_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS farms (
                    farm_id TEXT PRIMARY KEY,
                    farmer_name TEXT NOT NULL,
                    phone_hash TEXT,
                    village TEXT NOT NULL,
                    district TEXT,
                    state TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    area_acres REAL NOT NULL,
                    crop_id TEXT NOT NULL,
                    variety TEXT,
                    sowing_date TEXT,
                    growth_stage TEXT NOT NULL,
                    irrigation_method TEXT NOT NULL,
                    soil_ph REAL,
                    soil_oc_pct REAL,
                    soil_n_kg_ha REAL,
                    soil_p_kg_ha REAL,
                    soil_k_kg_ha REAL,
                    soil_texture TEXT,
                    preferred_language TEXT NOT NULL DEFAULT 'te',
                    consent_granted INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    access_token_hash TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_farms_phone_hash ON farms(phone_hash);
                CREATE INDEX IF NOT EXISTS idx_farms_state ON farms(state);

                CREATE TABLE IF NOT EXISTS farm_events (
                    event_id TEXT PRIMARY KEY,
                    farm_id TEXT NOT NULL REFERENCES farms(farm_id) ON DELETE CASCADE,
                    event_type TEXT NOT NULL,
                    event_time TEXT NOT NULL,
                    quantity REAL,
                    unit TEXT,
                    notes TEXT NOT NULL DEFAULT '',
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_events_farm_time ON farm_events(farm_id, event_time DESC);

                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    action TEXT NOT NULL,
                    farm_id TEXT,
                    status TEXT NOT NULL,
                    latency_ms REAL
                );
                """
            )
            # Migration for databases created before per-farm access tokens existed.
            # Existing farms get NULL (no token): only the admin token can reach them until
            # an operator issues one with `issue_access_token`.
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(farms)")}
            if "access_token_hash" not in columns:
                conn.execute("ALTER TABLE farms ADD COLUMN access_token_hash TEXT")

    def _row_to_farm(self, row: sqlite3.Row) -> FarmTwinRecord:
        d = dict(row)
        d.pop("access_token_hash", None)  # never part of the record that is returned or exported
        d["consent_granted"] = bool(d["consent_granted"])
        return FarmTwinRecord.model_validate(d)

    def upsert_farm(
        self,
        farmer_name: str,
        village: str,
        latitude: float,
        longitude: float,
        area_acres: float,
        crop: str,
        district: str | None = None,
        state: str = "Andhra Pradesh",
        variety: str | None = None,
        sowing_date: str | None = None,
        growth_stage: str | None = None,
        irrigation_method: str = "drip",
        soil_ph: float | None = None,
        soil_oc_pct: float | None = None,
        soil_n_kg_ha: float | None = None,
        soil_p_kg_ha: float | None = None,
        soil_k_kg_ha: float | None = None,
        soil_texture: str | None = None,
        preferred_language: str = "te",
        phone: str | None = None,
        farm_id: str | None = None,
        consent_granted: bool = True,
    ) -> FarmTwinRecord:
        profile = find_crop(crop)
        if profile is None:
            raise ValueError(f"Unsupported crop '{crop}'.")
        if area_acres <= 0 or area_acres > 10000:
            raise ValueError("area_acres must be > 0 and <= 10,000.")
        if irrigation_method not in ("drip", "sprinkler", "furrow", "flood"):
            raise ValueError("irrigation_method must be drip, sprinkler, furrow, or flood.")

        fid = farm_id or f"AP-{uuid.uuid4().hex[:8].upper()}"
        stage = growth_stage or infer_growth_stage(profile.crop_id, sowing_date, fallback="mid")
        now = utc_now_iso()
        phash = hash_phone(phone)

        existing = self.get_farm(fid)
        created = existing.created_at if existing else now

        rec = FarmTwinRecord(
            farm_id=fid,
            farmer_name=farmer_name.strip(),
            phone_hash=phash or (existing.phone_hash if existing else None),
            village=village.strip(),
            district=district,
            state=state,
            latitude=latitude,
            longitude=longitude,
            area_acres=area_acres,
            crop_id=profile.crop_id,
            variety=variety,
            sowing_date=sowing_date,
            growth_stage=stage,  # type: ignore[arg-type]
            irrigation_method=irrigation_method,  # type: ignore[arg-type]
            soil_ph=soil_ph,
            soil_oc_pct=soil_oc_pct,
            soil_n_kg_ha=soil_n_kg_ha,
            soil_p_kg_ha=soil_p_kg_ha,
            soil_k_kg_ha=soil_k_kg_ha,
            soil_texture=soil_texture,
            preferred_language=preferred_language if preferred_language in ("te", "hi", "en") else "te",  # type: ignore[arg-type]
            consent_granted=consent_granted,
            created_at=created,
            updated_at=now,
        )

        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO farms (
                    farm_id, farmer_name, phone_hash, village, district, state,
                    latitude, longitude, area_acres, crop_id, variety, sowing_date,
                    growth_stage, irrigation_method, soil_ph, soil_oc_pct,
                    soil_n_kg_ha, soil_p_kg_ha, soil_k_kg_ha, soil_texture,
                    preferred_language, consent_granted, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(farm_id) DO UPDATE SET
                    farmer_name=excluded.farmer_name, phone_hash=excluded.phone_hash,
                    village=excluded.village, district=excluded.district, state=excluded.state,
                    latitude=excluded.latitude, longitude=excluded.longitude,
                    area_acres=excluded.area_acres, crop_id=excluded.crop_id,
                    variety=excluded.variety, sowing_date=excluded.sowing_date,
                    growth_stage=excluded.growth_stage,
                    irrigation_method=excluded.irrigation_method,
                    soil_ph=excluded.soil_ph, soil_oc_pct=excluded.soil_oc_pct,
                    soil_n_kg_ha=excluded.soil_n_kg_ha, soil_p_kg_ha=excluded.soil_p_kg_ha,
                    soil_k_kg_ha=excluded.soil_k_kg_ha, soil_texture=excluded.soil_texture,
                    preferred_language=excluded.preferred_language,
                    consent_granted=excluded.consent_granted, updated_at=excluded.updated_at
                """,
                (
                    rec.farm_id,
                    rec.farmer_name,
                    rec.phone_hash,
                    rec.village,
                    rec.district,
                    rec.state,
                    rec.latitude,
                    rec.longitude,
                    rec.area_acres,
                    rec.crop_id,
                    rec.variety,
                    rec.sowing_date,
                    rec.growth_stage,
                    rec.irrigation_method,
                    rec.soil_ph,
                    rec.soil_oc_pct,
                    rec.soil_n_kg_ha,
                    rec.soil_p_kg_ha,
                    rec.soil_k_kg_ha,
                    rec.soil_texture,
                    rec.preferred_language,
                    int(rec.consent_granted),
                    rec.created_at,
                    rec.updated_at,
                ),
            )
        return rec

    def get_farm(self, farm_id: str) -> FarmTwinRecord | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM farms WHERE farm_id = ?", (farm_id,)).fetchone()
            return self._row_to_farm(row) if row else None

    def issue_access_token(self, farm_id: str) -> str:
        """Create (or rotate) the farm's access token. Returns the token once; stores its SHA-256."""
        token = secrets.token_urlsafe(32)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "UPDATE farms SET access_token_hash = ? WHERE farm_id = ?",
                (hash_access_token(token), farm_id),
            )
            if cur.rowcount == 0:
                raise ValueError(f"Farm '{farm_id}' not found.")
        return token

    def verify_access_token(self, farm_id: str, token: str | None) -> bool:
        """True only if the farm exists, has a token, and `token` matches it (constant time)."""
        if not token:
            return False
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT access_token_hash FROM farms WHERE farm_id = ?", (farm_id,)
            ).fetchone()
        stored = row["access_token_hash"] if row else None
        # Compare against a dummy when the farm is missing so timing does not reveal farm IDs.
        expected = stored or "0" * 64
        matches = hmac.compare_digest(hash_access_token(token), expected)
        return bool(stored) and matches

    def farm_id_for_access_token(self, token: str | None) -> str | None:
        """The farm this access token belongs to, or None. Looked up by the token's SHA-256."""
        if not token:
            return None
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT farm_id FROM farms WHERE access_token_hash = ?", (hash_access_token(token),)
            ).fetchone()
        return row["farm_id"] if row else None

    def get_farm_by_phone(self, phone: str) -> FarmTwinRecord | None:
        phash = hash_phone(phone)
        if not phash:
            return None
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM farms WHERE phone_hash = ? ORDER BY updated_at DESC LIMIT 1",
                (phash,),
            ).fetchone()
            return self._row_to_farm(row) if row else None

    def list_farms(self, state: str | None = None, limit: int = 100) -> list[FarmTwinRecord]:
        with self._lock, self._connect() as conn:
            if state:
                rows = conn.execute(
                    "SELECT * FROM farms WHERE lower(state) = lower(?) ORDER BY updated_at DESC LIMIT ?",
                    (state, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM farms ORDER BY updated_at DESC LIMIT ?", (limit,)
                ).fetchall()
            return [self._row_to_farm(r) for r in rows]

    def delete_farm(self, farm_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM farms WHERE farm_id = ?", (farm_id,))
            return cur.rowcount > 0

    def log_event(
        self,
        farm_id: str,
        event_type: Literal["irrigation", "fertilizer", "spray", "harvest", "scouting", "advisory"],
        quantity: float | None = None,
        unit: str | None = None,
        notes: str = "",
        metadata: dict[str, Any] | None = None,
        event_time: str | None = None,
    ) -> FarmEventRecord:
        if self.get_farm(farm_id) is None:
            raise ValueError(f"Farm '{farm_id}' not found.")
        ev = FarmEventRecord(
            event_id=f"EV-{uuid.uuid4().hex[:10].upper()}",
            farm_id=farm_id,
            event_type=event_type,
            event_time=event_time or utc_now_iso(),
            quantity=quantity,
            unit=unit,
            notes=notes,
            metadata=metadata or {},
        )
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO farm_events (event_id, farm_id, event_type, event_time, quantity, unit, notes, metadata_json)
                VALUES (?,?,?,?,?,?,?,?)
                """,
                (
                    ev.event_id,
                    ev.farm_id,
                    ev.event_type,
                    ev.event_time,
                    ev.quantity,
                    ev.unit,
                    ev.notes,
                    json.dumps(ev.metadata),
                ),
            )
        return ev

    def list_events(self, farm_id: str, limit: int = 30) -> list[FarmEventRecord]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM farm_events WHERE farm_id = ? ORDER BY event_time DESC LIMIT ?",
                (farm_id, limit),
            ).fetchall()
            out: list[FarmEventRecord] = []
            for r in rows:
                out.append(
                    FarmEventRecord(
                        event_id=r["event_id"],
                        farm_id=r["farm_id"],
                        event_type=r["event_type"],
                        event_time=r["event_time"],
                        quantity=r["quantity"],
                        unit=r["unit"],
                        notes=r["notes"],
                        metadata=json.loads(r["metadata_json"] or "{}"),
                    )
                )
            return out

    def recent_irrigation_mm(self, farm_id: str, hours: int = 48) -> float:
        """Return total irrigation depth (mm) logged by the farmer in the past `hours` hours."""
        cutoff = (datetime.now(UTC) - timedelta(hours=hours)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        farm = self.get_farm(farm_id)
        if farm is None:
            return 0.0
        events = self.list_events(farm_id, limit=50)
        total_mm = 0.0
        for ev in events:
            if ev.event_type != "irrigation" or ev.event_time < cutoff or ev.quantity is None:
                continue
            unit = (ev.unit or "mm").lower()
            if unit == "mm":
                total_mm += float(ev.quantity)
            elif unit in ("l", "liters", "litres"):
                total_mm += float(ev.quantity) / (4046.8564224 * farm.area_acres)
            elif unit in ("m3", "kl"):
                total_mm += (float(ev.quantity) * 1000.0) / (4046.8564224 * farm.area_acres)
        return round(total_mm, 2)

    def export_farm_bundle(self, farm_id: str) -> dict[str, Any]:
        """Consent-based portable farm digital twin export (for KCC/PMFBY/agronomist review)."""
        farm = self.get_farm(farm_id)
        if farm is None:
            raise ValueError(f"Farm '{farm_id}' not found.")
        return {
            "schema": "rice-farm-digital-twin/v1",
            "exported_at": utc_now_iso(),
            "farmer_consent_granted": farm.consent_granted,
            "farm": farm.model_dump(mode="json"),
            "events": [e.model_dump(mode="json") for e in self.list_events(farm_id, limit=200)],
        }

    def record_audit(
        self, channel: str, action: str, status: str, latency_ms: float, farm_id: str | None = None
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO audit_log (created_at, channel, action, farm_id, status, latency_ms) VALUES (?,?,?,?,?,?)",
                (utc_now_iso(), channel, action, farm_id, status, round(latency_ms, 2)),
            )

    def stats(self) -> dict[str, int]:
        with self._lock, self._connect() as conn:
            farms_cnt = conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0]
            events_cnt = conn.execute("SELECT COUNT(*) FROM farm_events").fetchone()[0]
            audit_cnt = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
            return {
                "registered_farms": int(farms_cnt),
                "logged_farm_events": int(events_cnt),
                "audited_requests": int(audit_cnt),
            }


_STORE: FarmTwinStore | None = None


def get_farm_store(db_path: Path | None = None) -> FarmTwinStore:
    global _STORE
    if db_path is not None:
        return FarmTwinStore(db_path=db_path)
    if _STORE is None:
        _STORE = FarmTwinStore()
    return _STORE
