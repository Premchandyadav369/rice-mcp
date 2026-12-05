"""Operational guards for the web app: rate limits, metrics, secret scrubbing.

Authentication is not here: see `rice_mcp.security` (route dependencies).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from agridatakit.config import REDACTED, get_settings, secret_values
from agridatakit.storage import get_farm_store

# Endpoints that spend LLM money get a second, stricter per-client limit.
LLM_PATHS = frozenset({"/api/ask", "/api/doctor", "/api/voice/ask"})
# Never rate limited: health checks, metrics scrapes and the cached page shell.
UNLIMITED_PATHS = frozenset({"/health", "/metrics", "/manifest.json", "/sw.js"})
UNLIMITED_PREFIXES = ("/icons/",)


class MetricsRegistry:
    """Thread-safe lightweight metrics store exposing Prometheus text format at `/metrics`."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.started_at = time.time()
        self.requests_total: dict[tuple[str, str, int], int] = defaultdict(int)
        self.latency_sum_ms: dict[str, float] = defaultdict(float)
        self.latency_count: dict[str, int] = defaultdict(int)
        self.rate_limited_total: int = 0
        self.llm_rate_limited_total: int = 0

    def observe(self, method: str, path: str, status_code: int, latency_ms: float) -> None:
        """`path` must be a route template (bounded set), never a raw URL."""
        with self._lock:
            self.requests_total[(method, path, status_code)] += 1
            self.latency_sum_ms[path] += latency_ms
            self.latency_count[path] += 1

    def inc_rate_limited(self, llm: bool = False) -> None:
        with self._lock:
            if llm:
                self.llm_rate_limited_total += 1
            else:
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
            "# HELP rice_rate_limited_total Requests rejected with HTTP 429 (general limit)",
            "# TYPE rice_rate_limited_total counter",
            f"rice_rate_limited_total {self.rate_limited_total}",
            "# HELP rice_llm_rate_limited_total Requests rejected with HTTP 429 (LLM endpoints limit)",
            "# TYPE rice_llm_rate_limited_total counter",
            f"rice_llm_rate_limited_total {self.llm_rate_limited_total}",
            "# HELP rice_http_requests_total HTTP requests by method, route, status",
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
    """In-memory per-client sliding-window rate limiter (one process; not shared across workers)."""

    def __init__(self, max_per_minute: int = 120, max_clients: int = 50_000) -> None:
        self.max_per_minute = max(1, max_per_minute)
        self.max_clients = max_clients
        self._lock = threading.RLock()
        self._buckets: dict[str, deque[float]] = {}

    def allow(self, client_key: str, max_per_minute: int | None = None) -> tuple[bool, int]:
        limit = max(1, max_per_minute if max_per_minute is not None else self.max_per_minute)
        now = time.monotonic()
        window_start = now - 60.0
        with self._lock:
            q = self._buckets.get(client_key)
            if q is None:
                if len(self._buckets) >= self.max_clients:
                    self._prune(window_start)
                q = self._buckets[client_key] = deque()
            while q and q[0] < window_start:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(60.0 - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0

    def _prune(self, window_start: float) -> None:
        """Drop clients with no request in the window, so the table cannot grow without bound."""
        stale = [key for key, q in self._buckets.items() if not q or q[-1] < window_start]
        for key in stale:
            del self._buckets[key]
        if len(self._buckets) >= self.max_clients:  # still full of active clients: start over
            self._buckets.clear()

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


RATE_LIMITER = SlidingWindowRateLimiter()
LLM_RATE_LIMITER = SlidingWindowRateLimiter()


def client_ip(request: Request, trusted_proxy_count: int | None = None) -> str:
    """Address used for rate limiting.

    `X-Forwarded-For` can be set to anything by the caller, so it is ignored unless
    `RICE_TRUSTED_PROXY_COUNT` says how many proxies of ours append to it. With N trusted
    proxies the client is the Nth entry from the right; entries further left are untrusted.
    """
    peer = request.client.host if request.client else "unknown"
    count = get_settings().trusted_proxy_count if trusted_proxy_count is None else trusted_proxy_count
    if count <= 0:
        return peer
    hops = [h.strip() for h in (request.headers.get("x-forwarded-for") or "").split(",") if h.strip()]
    if len(hops) < count:
        return peer  # did not come through all our proxies; do not trust the header
    return hops[-count]


def _too_many(retry_after: int, detail: str) -> Response:
    return Response(
        content='{"detail":"' + detail + '"}',
        status_code=429,
        media_type="application/json",
        headers={"Retry-After": str(retry_after)},
    )


def _route_template(request: Request) -> str:
    """Matched route template for metrics labels ('unmatched' for 404 scans: bounded labels)."""
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if isinstance(path, str) and path:
        return path
    return "unmatched"


async def _scrub_secrets(response: Response) -> Response:
    """Replace configured secret values in a text/JSON response body.

    Upstream errors can carry a request URL that includes an API key (httpx puts the URL in
    `HTTPStatusError`), and connectors copy such messages into `warnings`. This is the last
    line of defence so a key never leaves in a response.
    """
    secrets = secret_values()
    content_type = response.headers.get("content-type", "")
    if not secrets or not content_type.startswith(("application/json", "text/")):
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])  # type: ignore[attr-defined]
    for value in secrets:
        encoded = value.encode()
        if encoded in body:
            body = body.replace(encoded, REDACTED.encode())
    headers = dict(response.headers)
    headers.pop("content-length", None)
    return Response(
        content=body,
        status_code=response.status_code,
        headers=headers,
        media_type=None,
        background=response.background,
    )


class ProductionOpsMiddleware(BaseHTTPMiddleware):
    """Rate limiting (general + LLM endpoints), metrics, and secret scrubbing of responses."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        method = request.method
        t0 = time.perf_counter()
        settings = get_settings()

        if path not in UNLIMITED_PATHS and not path.startswith(UNLIMITED_PREFIXES):
            ip = client_ip(request, settings.trusted_proxy_count)
            allowed, retry_after = RATE_LIMITER.allow(ip, settings.rate_limit_per_min)
            if not allowed:
                METRICS.inc_rate_limited()
                return _too_many(retry_after, "Rate limit exceeded. Please retry shortly.")
            if path in LLM_PATHS and method == "POST":
                allowed, retry_after = LLM_RATE_LIMITER.allow(ip, settings.llm_rate_limit_per_min)
                if not allowed:
                    METRICS.inc_rate_limited(llm=True)
                    return _too_many(
                        retry_after, "Too many AI questions from this connection. Please retry in a minute."
                    )

        response = await call_next(request)
        response = await _scrub_secrets(response)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        METRICS.observe(method, _route_template(request), response.status_code, dt_ms)
        response.headers["X-Process-Time-Ms"] = f"{dt_ms:.1f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
