"""Rotas REST do MediClose — CS Dashboard, Fechamento, Dossiê, Simulador Comercial e Contratos."""
from __future__ import annotations

import csv
import json
import io
import re
from typing import Literal, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse

from app.ai.contract_extractor import extract_contract_from_pdf, list_kit_contract_pdfs
from app.ai.rh_responder import generate_rh_response
from app.ai.intervention_planner import InterventionPlan, build_intervention_plan
from app.config import CONTRACTS_DIR, active_llm_provider
from app.core.billing_engine import DeterministicBillingEngine
from app.core.cs_health import CustomerSuccessEngine
from app.core.ledger import get_ledger
from app.core.reconciler import PortfolioReconciler
from app.schemas.models import (
    BillingCalculationResult,
    CommercialSimulationRequest,
    CommercialSimulationResponse,
    ContractExtractionResponse,
    ContractRuleSpec,
    CsDashboardResponse,
    DateDiffResult,
    PortfolioReconciliationResponse,
    RhResponderRequest,
    RhResponderResponse,
    SimulationPolicy,
)

router = APIRouter(prefix="/api")


@router.get('/cs/quality')
def quality_report() -> dict:
    from app.config import PROJECT_ROOT
    path=PROJECT_ROOT/'data'/'quality_results.json'
    if not path.exists():
        return {'status':'not_run','metrics':None,'errors':[],'reason':'Execute scripts/evaluate_quality.py.'}
    result=json.loads(path.read_text(encoding='utf-8'))
    return {k:v for k,v in result.items() if k!='rows'}

COMPETENCIA_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
DATE_OR_TS_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])(\s\d{2}:\d{2}:\d{2})?$")
MAX_PDF_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


def _validate_competencia(competencia: str) -> None:
    if not COMPETENCIA_RE.match(competencia):
        raise HTTPException(
            status_code=400,
            detail=f"Competência inválida '{competencia}'. Use o formato AAAA-MM (ex.: 2026-10).",
        )


def _validate_date_str(label: str, value: str) -> None:
    if not DATE_OR_TS_RE.match(value.strip()):
        raise HTTPException(
            status_code=400,
            detail=f"{label} inválida '{value}'. Use AAAA-MM-DD ou AAAA-MM-DD HH:MM:SS.",
        )


def _csv_safe(value: object) -> str:
    """Neutraliza CSV formula injection (=, +, -, @) ao abrir em Excel/Sheets."""
    s = str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{s}"
    return s


@router.get("/health")
def health_check() -> dict:
    ledger = get_ledger()
    return {
        "status": "ok",
        "service": "MediClose API",
        "llm_provider": active_llm_provider(),
        "clients_loaded": len(ledger.rules_by_cliente),
        "events_loaded": sum(len(v) for v in ledger.events_by_cliente.values()),
        "invoices_loaded": len(ledger.notas),
    }


@router.get("/cs/dashboard", response_model=CsDashboardResponse)
def get_cs_dashboard() -> CsDashboardResponse:
    return CustomerSuccessEngine().build_dashboard()


@router.post('/cs/intervention-plan/{cliente}', response_model=InterventionPlan)
def intervention_plan(cliente: str, use_llm: bool = Query(default=False)) -> InterventionPlan:
    dashboard = get_cs_dashboard()
    if cliente not in {account.cliente for account in dashboard.accounts}:
        raise HTTPException(status_code=404, detail='Cliente não encontrado')
    return build_intervention_plan(cliente, dashboard.reference_period, dashboard.alerts, use_llm)


@router.get("/contracts", response_model=list[ContractRuleSpec])
def list_contracts() -> list[ContractRuleSpec]:
    ledger = get_ledger()
    return [ledger.get_rule(c) for c in ledger.list_clients()]


@router.get("/contracts/pdfs")
def list_contract_pdfs() -> list[dict]:
    return list_kit_contract_pdfs()


@router.post("/contracts/extract-kit/{filename}", response_model=ContractExtractionResponse)
def extract_kit_contract(filename: str, use_llm: bool = Query(default=True)) -> ContractExtractionResponse:
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Nome de arquivo inválido.")
    pdf_path = (CONTRACTS_DIR / filename).resolve()
    if pdf_path.parent != CONTRACTS_DIR.resolve() or not pdf_path.exists() or pdf_path.suffix.lower() != ".pdf":
        raise HTTPException(status_code=404, detail=f"Contrato PDF não encontrado: {filename}")
    try:
        return extract_contract_from_pdf(filename, pdf_path.read_bytes(), use_llm=use_llm)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/contracts/extract-upload", response_model=ContractExtractionResponse)
def extract_uploaded_contract(
    file: UploadFile = File(...),
    use_llm: bool = Query(default=True),
) -> ContractExtractionResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Envie um arquivo em formato PDF.")
    content = file.file.read(MAX_PDF_UPLOAD_BYTES + 1)
    if len(content) > MAX_PDF_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Arquivo PDF excede o limite de 5 MB.")
    try:
        return extract_contract_from_pdf(file.filename, content, use_llm=use_llm)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/reconciliation/{competencia}", response_model=PortfolioReconciliationResponse)
def reconcile_competencia(
    competencia: str,
    policy: Optional[SimulationPolicy] = None,
) -> PortfolioReconciliationResponse:
    _validate_competencia(competencia)
    reconciler = PortfolioReconciler()
    return reconciler.reconcile_month(competencia, policy=policy or SimulationPolicy())


@router.post("/reconciliation-quarter")
def reconcile_quarter(policy: Optional[SimulationPolicy] = None) -> dict:
    reconciler = PortfolioReconciler()
    return reconciler.reconcile_quarter(policy=policy or SimulationPolicy())


@router.post("/clients/{cliente}/calculate/{competencia}", response_model=BillingCalculationResult)
def calculate_client_month(
    cliente: str,
    competencia: str,
    policy: Optional[SimulationPolicy] = None,
) -> BillingCalculationResult:
    _validate_competencia(competencia)
    ledger = get_ledger()
    if cliente not in ledger.rules_by_cliente:
        raise HTTPException(status_code=404, detail=f"Cliente não encontrado: {cliente}")
    engine = DeterministicBillingEngine(ledger)
    return engine.calculate(cliente, competencia, policy=policy or SimulationPolicy())


@router.get("/clients/{cliente}/diff", response_model=DateDiffResult)
def get_client_date_diff(
    cliente: str,
    date_a: str = Query(default="2026-10-26 09:00:00"),
    clock_a: Literal["data_processamento", "data_informada"] = Query(default="data_processamento"),
    date_b: str = Query(default="2026-10-31 23:59:59"),
    clock_b: Literal["data_processamento", "data_informada"] = Query(default="data_processamento"),
    exclude_reversals: bool = Query(default=True),
) -> DateDiffResult:
    _validate_date_str("date_a", date_a)
    _validate_date_str("date_b", date_b)
    ledger = get_ledger()
    if cliente not in ledger.rules_by_cliente:
        raise HTTPException(status_code=404, detail=f"Cliente não encontrado: {cliente}")
    return ledger.diff_between_dates(
        cliente=cliente,
        date_a=date_a,
        clock_a=clock_a,
        date_b=date_b,
        clock_b=clock_b,
        exclude_reversals=exclude_reversals,
    )


@router.get("/clients/{cliente}/diff/export-csv")
def export_client_diff_csv(
    cliente: str,
    date_a: str = Query(default="2026-10-26 09:00:00"),
    clock_a: Literal["data_processamento", "data_informada"] = Query(default="data_processamento"),
    date_b: str = Query(default="2026-10-31 23:59:59"),
    clock_b: Literal["data_processamento", "data_informada"] = Query(default="data_processamento"),
) -> StreamingResponse:
    _validate_date_str("date_a", date_a)
    _validate_date_str("date_b", date_b)
    ledger = get_ledger()
    if cliente not in ledger.rules_by_cliente:
        raise HTTPException(status_code=404, detail=f"Cliente não encontrado: {cliente}")
    diff = ledger.diff_between_dates(cliente, date_a, clock_a, date_b, clock_b, exclude_reversals=True)

    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(
        [
            "pessoa_id",
            "tipo",
            "plano",
            "cnpj",
            "razao_social",
            "movimento",
            "data_informada",
            "data_processamento",
            "origem",
            "antes_do_corte",
            "valor_unitario_brl",
            "impacto_brl",
        ]
    )
    for p in diff.people:
        writer.writerow(
            [
                _csv_safe(p.pessoa_id),
                _csv_safe(p.tipo),
                _csv_safe(p.plano),
                _csv_safe(p.cnpj),
                _csv_safe(p.razao_social),
                _csv_safe(p.direction),
                _csv_safe(p.data_informada),
                _csv_safe(p.data_processamento),
                _csv_safe(p.origem),
                "SIM" if p.occurred_before_cutoff else "NAO",
                f"{p.unit_price:.2f}",
                f"{p.monetary_impact:.2f}",
            ]
        )

    buf.seek(0)
    safe_cli = re.sub(r"[^a-z0-9_]+", "_", cliente.lower())
    headers = {"Content-Disposition": f'attachment; filename="extrato_auditavel_{safe_cli}.csv"'}
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8", headers=headers)


@router.post("/cs/rh-responder", response_model=RhResponderResponse)
def respond_to_rh(req: RhResponderRequest) -> RhResponderResponse:
    _validate_date_str("date_a", req.date_a)
    _validate_date_str("date_b", req.date_b)
    ledger = get_ledger()
    if req.cliente not in ledger.rules_by_cliente:
        raise HTTPException(status_code=404, detail=f"Cliente não encontrado: {req.cliente}")
    return generate_rh_response(req, ledger=ledger)


@router.post("/commercial/simulate-tiers", response_model=CommercialSimulationResponse)
def simulate_commercial_tiers(req: CommercialSimulationRequest) -> CommercialSimulationResponse:
    if req.simulated_lives < 1 or req.simulated_lives > 1_000_000:
        raise HTTPException(status_code=400, detail="simulated_lives deve estar entre 1 e 1.000.000.")
    ledger = get_ledger()
    if req.cliente not in ledger.rules_by_cliente:
        raise HTTPException(status_code=404, detail=f"Cliente não encontrado: {req.cliente}")
    try:
        return CustomerSuccessEngine(ledger).simulate_commercial_tiers(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
