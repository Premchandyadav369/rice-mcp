"""Shared helpers for MCP tool modules."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from agridatakit.config import redact_secrets
from agridatakit.schemas import Confidence, Provenance, ToolEnvelope


def scrub_secrets(obj: Any) -> Any:
    """Redact API keys/tokens in every string of a nested result (dict, list, tuple, model).

    Upstream HTTP errors carry the request URL, which for some providers includes the API key,
    and connectors copy error text into `warnings`. Tool results pass through here before they
    leave the MCP server.
    """
    if isinstance(obj, str):
        return redact_secrets(obj)
    if isinstance(obj, dict):
        return {key: scrub_secrets(value) for key, value in obj.items()}
    if isinstance(obj, list):
        return [scrub_secrets(item) for item in obj]
    if isinstance(obj, tuple):
        return tuple(scrub_secrets(item) for item in obj)
    if isinstance(obj, BaseModel):
        for name in type(obj).model_fields:
            value = getattr(obj, name)
            clean = scrub_secrets(value)
            if clean is not value and clean != value:
                setattr(obj, name, clean)
        return obj
    return obj


def error_envelope(tool_name: str, exc: Exception) -> dict[str, Any]:
    """A failed tool call as a normal RICE envelope (status="error"), never a raw traceback."""
    message = redact_secrets(str(exc))
    env: ToolEnvelope[dict[str, str]] = ToolEnvelope(
        tool=tool_name,
        status="error",
        data={"error_type": type(exc).__name__, "message": message},
        provenance=Provenance(
            source="RICE MCP Input Validator / Runtime Guard",
            data_mode="computed_from_user_input",
            geographic_coverage="N/A",
            freshness="N/A",
        ),
        confidence=Confidence(level="low", score=0.0, rationale="Tool call did not succeed."),
        limitations=["Check input parameters or network connectivity and retry."],
        warnings=[message],
    )
    return env.model_dump(mode="json")
