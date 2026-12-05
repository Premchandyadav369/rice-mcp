"""Production operational hardening: sliding-window rate limiter, optional Bearer auth & Prometheus metrics."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from agridatakit.config import get_settings
from agridatakit.storage import get_farm_store


class MetricsRegistry:
    """Thread-safe lightweight metrics store exposing Prometheus text format at `/metrics`."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.started_at = time.time()
        self.requests_total: dict[tuple[str, str, int], int] = defaultdict(int)
        self.latency_sum_ms: dict[str, float] = defaultdict(float)
        self.latency_count: dict[str, int] = defaultdict(int)
        self.rate_limited_total: int = 0

    def observe(self, method: str, path: str, status_code: int, latency_ms: float) -> None:
        # Collapse dynamic IDs to keep cardinality bounded
        norm_path = path
        if norm_path.startswith("/api/farms/") and len(norm_path.split("/")) >= 4:
            parts = norm_path.split("/")
            parts[3] = "{farm_id}"
            norm_path = "/".join(parts)
        with self._lock:
            self.requests_total[(method, norm_path, status_code)] += 1
            self.latency_sum_ms[norm_path] += latency_ms
            self.latency_count[norm_path] += 1

    def inc_rate_limited(self) -> None:
        with self._lock:
            self.rate_limited_total += 1

    def render_prometheus(self) -> str:
        uptime = round(time.time() - self.started_at, 1)
        db_stats = get_farm_store().stats()
        lines = [
            "# HELP rice_uptime_seconds Process uptime in seconds",
            "# TYPE rice_uptime_seconds gauge",
            f"rice_uptime_seconds {uptime}",
            "# HELP rice_registered_farms Total registered smallholder Farm Digital Twins",
            "# TYPE rice_registered_farms gauge",
            f"rice_registered_farms {db_stats['registered_farms']}",
            "# HELP rice_logged_farm_events Total closed-loop farm events logged",
            "# TYPE rice_logged_farm_events counter",
            f"rice_logged_farm_events {db_stats['logged_farm_events']}",
            "# HELP rice_rate_limited_total Requests rejected with HTTP 429",
            "# TYPE rice_rate_limited_total counter",
            f"rice_rate_limited_total {self.rate_limited_total}",
            "# HELP rice_http_requests_total HTTP requests by method, path, status",
            "# TYPE rice_http_requests_total counter",
        ]
        with self._lock:
            for (method, path, code), cnt in sorted(self.requests_total.items()):
                lines.append(
                    f'rice_http_requests_total{{method="{method}",path="{path}",status="{code}"}} {cnt}'
                )
        return "\n".join(lines) + "\n"


METRICS = MetricsRegistry()


class SlidingWindowRateLimiter:
    """In-memory per-client sliding-window rate limiter (default 120 req/min)."""

    def __init__(self, max_per_minute: int = 120) -> None:
        self.max_per_minute = max(1, max_per_minute)
        self._lock = threading.RLock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, client_key: str) -> tuple[bool, int]:
        now = time.monotonic()
        window_start = now - 60.0
        with self._lock:
            q = self._buckets[client_key]
            while q and q[0] < window_start:
                q.popleft()
            if len(q) >= self.max_per_minute:
                retry_after = max(1, int(60.0 - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


RATE_LIMITER = SlidingWindowRateLimiter(max_per_minute=get_settings().rate_limit_per_min)


class ProductionOpsMiddleware(BaseHTTPMiddleware):
    """Applies rate limiting, optional Bearer auth on write endpoints, and Prometheus metrics."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        method = request.method
        t0 = time.perf_counter()

        # Skip rate limit on health & static PWA assets
        if path not in ("/health", "/metrics", "/manifest.json", "/sw.js"):
            client_ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() or (
                request.client.host if request.client else "unknown"
            )
            allowed, retry_after = RATE_LIMITER.allow(client_ip)
            if not allowed:
                METRICS.inc_rate_limited()
                return Response(
                    content='{"detail":"Rate limit exceeded. Please retry shortly."}',
                    status_code=429,
                    media_type="application/json",
                    headers={"Retry-After": str(retry_after)},
                )

        # Optional Bearer Auth for write/admin operations when RICE_API_AUTH_TOKEN is configured
        settings = get_settings()
        if (
            settings.api_auth_token
            and method in ("POST", "PUT", "DELETE")
            and path.startswith("/api/farms")
        ):
            auth_hdr = request.headers.get("authorization") or ""
            expected = f"Bearer {settings.api_auth_token}"
            if auth_hdr != expected:
                return Response(
                    content='{"detail":"Unauthorized: valid Bearer token required."}',
                    status_code=401,
                    media_type="application/json",
                )

        response = await call_next(request)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        METRICS.observe(method, path, response.status_code, dt_ms)
        response.headers["X-Process-Time-Ms"] = f"{dt_ms:.1f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response


def require_optional_bearer(request: Request) -> None:
    """Dependency helper for protected routes."""
    settings = get_settings()
    if settings.api_auth_token:
        auth = request.headers.get("authorization") or ""
        if auth != f"Bearer {settings.api_auth_token}":
            raise HTTPException(status_code=401, detail="Invalid or missing Bearer token.")
