"""Verify AgriBench scientific suite passes 100% and generates valid Markdown scorecards."""

from __future__ import annotations

import pytest

from agribench.runner import run_benchmark


@pytest.mark.asyncio
async def test_agribench_100_percent():
    report = await run_benchmark()
    assert report.total_cases == 35
    failed = [r for r in report.results if not r.passed]
    assert not failed, f"AgriBench failures: {failed}"
    assert report.pass_rate_pct == 100.0
    md = report.to_markdown()
    assert "# AgriBench v1.0 Scorecard" in md
    assert "35/35 (100.0%)" in md
