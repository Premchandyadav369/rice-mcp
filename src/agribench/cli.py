"""CLI entrypoint (`rice-bench`) for running AgriBench evaluations."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from rich.console import Console
from rich.table import Table

from agribench.runner import run_benchmark


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the AgriBench scientific evaluation suite.")
    parser.add_argument("--category", default=None, help="Optional category substring filter.")
    parser.add_argument("--json-out", default=None, help="Optional path to save JSON report.")
    parser.add_argument("--md-out", default=None, help="Optional path to save Markdown scorecard.")
    args = parser.parse_args()

    report = asyncio.run(run_benchmark(category_filter=args.category))
    console = Console()

    table = Table(title=f"{report.benchmark_version} — {report.passed_cases}/{report.total_cases} ({report.pass_rate_pct:.1f}%) in {report.total_duration_ms:.1f} ms")
    table.add_column("ID", style="cyan")
    table.add_column("Category")
    table.add_column("Case", style="bold")
    table.add_column("Status")
    table.add_column("Evidence")
    table.add_column("ms", justify="right")

    for r in report.results:
        status = "[green]PASS[/green]" if r.passed else "[red]FAIL[/red]"
        table.add_row(r.case_id, r.category, r.title, status, r.evidence, f"{r.latency_ms:.1f}")
    console.print(table)

    if args.json_out:
        Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json_out).write_text(report.model_dump_json(indent=2), encoding="utf-8")
        console.print(f"[green]Saved JSON report -> {args.json_out}[/green]")
    if args.md_out:
        Path(args.md_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.md_out).write_text(report.to_markdown(), encoding="utf-8")
        console.print(f"[green]Saved Markdown scorecard -> {args.md_out}[/green]")

    if report.passed_cases != report.total_cases:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
