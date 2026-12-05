"""Shared helpers for MCP tool modules."""

from __future__ import annotations

from typing import Any

from agridatakit.schemas import Confidence, Provenance, ToolEnvelope


def error_envelope(tool_name: str, exc: Exception) -> dict[str, Any]:
    """A failed tool call as a normal RICE envelope (status="error"), never a raw traceback."""
    env: ToolEnvelope[dict[str, str]] = ToolEnvelope(
        tool=tool_name,
        status="error",
        data={"error_type": type(exc).__name__, "message": str(exc)},
        provenance=Provenance(
            source="RICE MCP Input Validator / Runtime Guard",
            data_mode="computed_from_user_input",
            geographic_coverage="N/A",
            freshness="N/A",
        ),
        confidence=Confidence(level="low", score=0.0, rationale="Tool call did not succeed."),
        limitations=["Check input parameters or network connectivity and retry."],
        warnings=[str(exc)],
    )
    return env.model_dump(mode="json")
