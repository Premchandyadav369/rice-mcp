"""Reproducible runner for AgriBench v0.1 producing structured scorecards."""

from __future__ import annotations

import time
from collections import defaultdict

from pydantic import BaseModel

from agribench.cases import AGRIBENCH_CASES
from agridatakit.schemas import utc_now_iso


class CaseResult(BaseModel):
    case_id: str
    category: str
    title: str
    passed: bool
    evidence: str
    latency_ms: float


class BenchmarkReport(BaseModel):
    benchmark_version: str = "AgriBench v1.0"
    executed_at: str
    total_cases: int
    passed_cases: int
    pass_rate_pct: float
    total_duration_ms: float
    category_scores: dict[str, dict[str, float | int]]
    results: list[CaseResult]

    def to_markdown(self) -> str:
        lines = [
            f"# {self.benchmark_version} Scorecard",
            "",
            f"- **Executed at:** `{self.executed_at}`",
            f"- **Overall Score:** **{self.passed_cases}/{self.total_cases} ({self.pass_rate_pct:.1f}%)**",
            f"- **Total Runtime:** `{self.total_duration_ms:.1f} ms`",
            "",
            "## Category Breakdown",
            "| Category | Passed | Total | Pass Rate |",
            "|---|---:|---:|---:|",
        ]
        for cat, stats in self.category_scores.items():
            lines.append(f"| {cat} | {stats['passed']} | {stats['total']} | {stats['pass_rate_pct']:.1f}% |")
        lines.extend(
            [
                "",
                "## Case Results",
                "| ID | Category | Case | Status | Evidence | Latency (ms) |",
                "|---|---|---|---|---|---:|",
            ]
        )
        for r in self.results:
            icon = "PASS" if r.passed else "FAIL"
            lines.append(
                f"| `{r.case_id}` | {r.category} | {r.title} | **{icon}** | {r.evidence} | {r.latency_ms:.1f} |"
            )
        return "\n".join(lines) + "\n"


async def run_benchmark(category_filter: str | None = None) -> BenchmarkReport:
    """Execute AgriBench suite and return structured BenchmarkReport."""
    cases = [
        c
        for c in AGRIBENCH_CASES
        if not category_filter or category_filter.lower() in c.category.lower()
    ]
    results: list[CaseResult] = []
    t_all = time.perf_counter()

    for case in cases:
        t0 = time.perf_counter()
        try:
            passed, evidence = await case.run()
        except Exception as exc:
            passed = False
            evidence = f"Unhandled {type(exc).__name__}: {exc}"
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        results.append(
            CaseResult(
                case_id=case.case_id,
                category=case.category,
                title=case.title,
                passed=passed,
                evidence=evidence,
                latency_ms=dt_ms,
            )
        )

    total_ms = round((time.perf_counter() - t_all) * 1000.0, 2)
    passed_count = sum(1 for r in results if r.passed)
    total_count = len(results)

    cat_bucket: dict[str, list[CaseResult]] = defaultdict(list)
    for r in results:
        cat_bucket[r.category].append(r)

    cat_scores: dict[str, dict[str, float | int]] = {}
    for cat, items in cat_bucket.items():
        p = sum(1 for i in items if i.passed)
        cat_scores[cat] = {
            "passed": p,
            "total": len(items),
            "pass_rate_pct": round((p / len(items)) * 100.0, 1) if items else 0.0,
        }

    return BenchmarkReport(
        executed_at=utc_now_iso(),
        total_cases=total_count,
        passed_cases=passed_count,
        pass_rate_pct=round((passed_count / total_count) * 100.0, 1) if total_count else 0.0,
        total_duration_ms=total_ms,
        category_scores=cat_scores,
        results=results,
    )
