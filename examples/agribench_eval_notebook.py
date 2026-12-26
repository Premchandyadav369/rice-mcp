"""Notebook-ready (`# %%` cells for VS Code / Jupyter / Google Colab) evaluation & India DPI walkthrough.

Run as a script: `uv run python examples/agribench_eval_notebook.py`
"""

# %% [markdown]
# # RICE Open Agriculture Stack — Reproducible AgriBench & India DPI Lab
# Evaluates `AgriBench v1.0`, generates an AgriStack UFSI consent artifact, exports an `ONDC:AGR10`
# Beckn v1.2 catalog lot, and renders a publication SVG chart with `agridatakit.plotting`.

# %%
from __future__ import annotations

import asyncio

from agribench.runner import run_benchmark
from agridatakit.dpi import build_ondc_beckn_agr10_payload, verify_agristack_ufsi_consent
from agridatakit.plotting import plot_parametric_risk_curve


async def main() -> None:
    report = await run_benchmark()
    print(f"AgriBench v1.0: {report.passed_cases}/{report.total_cases} ({report.pass_rate_pct:.1f}%) in {report.total_duration_ms:.1f} ms")

    ufsi = verify_agristack_ufsi_consent(
        farmer_id="AP-FMR-884210",
        lgd_state_code="28",
        lgd_district_code="503",
        survey_number="142/2A",
        crop="Mango",
        purpose="CREDIT_UNDERWRITING",
    )
    print(f"AgriStack UFSI Consent Artifact: {ufsi.data.consent_artifact_id} | ULI Ready: {ufsi.data.uli_kcc_ready}")

    ondc = build_ondc_beckn_agr10_payload(
        action="on_search",
        commodity="Banganapalli Mango",
        origin_location="Nuzvid",
        quantity_qtl=30.0,
        unit_price_inr_per_qtl=4800.0,
    )
    print(f"ONDC:AGR10 Beckn Lot Value: Rs {ondc.data.total_lot_value_inr:,.0f} | Valid: {ondc.data.schema_valid}")

    chart = plot_parametric_risk_curve(acres=2.4, sum_insured_per_acre_inr=50000.0)
    print(f"Generated SVG Chart: {chart.title} ({len(chart.svg)} bytes)")


if __name__ == "__main__":
    asyncio.run(main())
