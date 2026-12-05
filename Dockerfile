# RICE Open Agriculture Stack: one image for the web app (rice-web) and the MCP server (rice-mcp).
#
# Secrets: nothing from .env is copied into the image (.dockerignore excludes it, and only the
# files and directories named below are copied). Pass keys at run time: `docker run --env-file .env ...` or
# the `env_file` entries in docker-compose.yml.

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

# Dependencies first (cached layer), exactly as locked in uv.lock.
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --no-dev --frozen --no-install-project

# Then the project itself, installed as a wheel (not editable), so the runtime image needs no src/.
COPY src/ ./src/
RUN uv sync --no-dev --frozen --no-editable

FROM python:3.12-slim-bookworm AS runtime
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    RICE_DATA_DIR=/data \
    RICE_ENV_FILE=""

RUN useradd --system --uid 10001 --home-dir /app rice \
    && mkdir -p /data && chown rice:rice /data
COPY --from=builder /app/.venv /app/.venv
COPY README.md LICENSE ./
# Operator jobs, run with the image's Python, e.g. `python scripts/sync_mandi_prices.py status`.
COPY scripts/ ./scripts/
USER rice
VOLUME ["/data"]

# 8080: web app (REST, studio, farmer page). 8000: MCP over streamable HTTP.
EXPOSE 8000 8080

# Default: the web app. For MCP: `rice-mcp --transport streamable-http --host 0.0.0.0 --port 8000`
# (no login on that endpoint: keep it on a private network; see docs/SECURITY.md).
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=4).status == 200 else 1)"]
CMD ["rice-web", "--host", "0.0.0.0", "--port", "8080"]
