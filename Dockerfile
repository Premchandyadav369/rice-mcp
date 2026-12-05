# Multi-stage production Dockerfile for the RICE Open Agriculture Stack
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/

RUN uv sync --no-dev --frozen 2>/dev/null || uv sync --no-dev

FROM python:3.12-slim-bookworm AS runtime

WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1

COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src
COPY README.md LICENSE ./

# Default port for Web Studio (8080) or MCP Streamable HTTP (8000)
EXPOSE 8000 8080

# Override CMD to run `rice-mcp --transport stdio` or `rice-web`
CMD ["rice-mcp", "--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8000"]
