"""Tests for 57-tool RICE MCP parity, Quantum Heron r2 QUBO solver & Field Baseline P&L Auditor."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from agridatakit.intelligence.clean_energy_trust import (
    audit_farmer_baseline_pnl,
    detect_pest_and_disease,
)
from agridatakit.plotting import plot_qubo_ising_energy_landscape
from agridatakit.quantum import IBM_KINGSTON_HERON_R2_BENCHMARK, solve_agri_quantum_qubo
from rice_mcp.server import create_mcp_server
from rice_mcp.web import create_web_app


def test_quantum_qubo_solver_and_heron_benchmark():
    res = solve_agri_quantum_qubo(problem_type="crop_antiglut_qubo", scale_acres=30.0)
    assert res["qubits_required"] == 12
    assert res["optimal_ising_energy"] < res["greedy_monocrop_energy"]
    assert res["rupee_uplift_inr"] > 0
    assert "OPENQASM 3.0;" in res["open_qasm3"]
    assert IBM_KINGSTON_HERON_R2_BENCHMARK["job_id"] == "dco870e3bgfs73dvovjg"
    assert IBM_KINGSTON_HERON_R2_BENCHMARK["ground_state_hits"] == 734

    chart = plot_qubo_ising_energy_landscape()
    root = ET.fromstring(chart.svg)
    assert root.tag.endswith("svg")


def test_baseline_pnl_audit_and_pathology_hygiene():
    pnl = audit_farmer_baseline_pnl(
        acres=2.0,
        pumping_spend_inr=18000,
        fertilizer_spend_inr=14500,
        pesticide_spend_inr=11500,
        gross_revenue_inr=82000,
        spoilage_loss_pct=22.0,
        loan_principal_inr=45000,
        loan_interest_apr_pct=36.0,
    )
    assert pnl.status == "ok"
    assert pnl.data["baseline_net_income_per_acre_inr"] < pnl.data["projected_net_income_per_acre_inr"]
    assert len(pnl.data["fpo_pilot_loi_checklist"]) == 3

    path = detect_pest_and_disease(crop="Tomato", symptom_text="concentric target rings")
    assert path.data["cibrc_compliant"] is True
    assert "Monocrotophos" in path.data["blocked_molecules"]


@pytest.mark.asyncio
async def test_57_mcp_tools_and_rest_routes():
    server = create_mcp_server()
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    assert len(tool_names) >= 57
    expected = {
        "get_agrivoltaics_plan",
        "simulate_integrated_acre",
        "calculate_pooled_block_trust",
        "generate_agristack_dcs_bundle",
        "detect_pest_and_disease",
        "get_cibrc_ipm_schedule",
        "optimize_cluster_qubo_quantum",
        "plot_qubo_ising_energy_landscape",
        "audit_farmer_baseline_pnl",
    }
    assert expected.issubset(tool_names)

    raw = await server.call_tool("optimize_cluster_qubo_quantum", {"problem_type": "crop_antiglut_qubo"})
    content = raw[0] if isinstance(raw, tuple) else raw
    payload = json.loads(content[0].text)
    assert payload["status"] == "ok"
    assert payload["data"]["qubits_required"] == 12

    app = create_web_app()
    client = TestClient(app)
    assert client.get("/api/charts/qubo").status_code == 200
    assert client.post("/api/quantum/qubo", json={"problem_type": "cold_vrp_qubo"}).status_code == 200
    assert client.post("/api/impact/baseline-pnl", json={"acres": 2.4}).status_code == 200
    assert client.get("/api/clean-energy/agrivoltaics").status_code == 200
