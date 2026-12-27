"""FastAPI router for Quantum QUBO optimization, Clean Energy Agrivoltaics & Farmer Baseline P&L Audits."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from agridatakit.intelligence.clean_energy_trust import (
    audit_farmer_baseline_pnl,
    get_agrivoltaics_plan,
)
from agridatakit.quantum import QpuTargetBackend, QuantumProblemType, solve_agri_quantum_qubo

router = APIRouter(prefix="/api", tags=["quantum-and-impact"])


class QuboSolveRequest(BaseModel):
    problem_type: QuantumProblemType = "crop_antiglut_qubo"
    qpu_target: QpuTargetBackend = "ibm_kingston_heron_r2"
    scale_acres: float = Field(default=30.0, ge=1.0, le=5000.0)
    lambda_glut_penalty: float = Field(default=1.4, ge=0.1, le=5.0)
    annealing_sweeps: int = Field(default=180, ge=20, le=600)


class BaselinePnlRequest(BaseModel):
    acres: float = Field(default=2.0, gt=0)
    crop: str = "Tomato"
    pumping_spend_inr: float = Field(default=18000.0, ge=0)
    fertilizer_spend_inr: float = Field(default=14500.0, ge=0)
    pesticide_spend_inr: float = Field(default=11500.0, ge=0)
    gross_revenue_inr: float = Field(default=82000.0, ge=0)
    spoilage_loss_pct: float = Field(default=22.0, ge=0, le=90.0)
    loan_principal_inr: float = Field(default=45000.0, ge=0)
    loan_interest_apr_pct: float = Field(default=36.0, ge=0, le=120.0)
    district: str = "Chittoor"


@router.post("/quantum/qubo")
def api_quantum_qubo(body: QuboSolveRequest) -> dict[str, Any]:
    return {"status": "ok", "data": solve_agri_quantum_qubo(**body.model_dump())}


@router.post("/impact/baseline-pnl")
def api_baseline_pnl(body: BaselinePnlRequest) -> dict[str, Any]:
    return audit_farmer_baseline_pnl(**body.model_dump()).model_dump(mode="json")


@router.get("/clean-energy/agrivoltaics")
def api_agrivoltaics(crop: str = "Turmeric", area_acres: float = 1.5, district: str = "Chittoor") -> dict[str, Any]:
    return get_agrivoltaics_plan(crop=crop, area_acres=area_acres, district=district).model_dump(mode="json")
