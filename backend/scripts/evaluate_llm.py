"""Avaliação opcional do LLM real; executa apenas com chave presente no ambiente.

Uso: python scripts/evaluate_llm.py
Saída JSON para revisão humana. Não guarda prompts/respostas nem envia PII.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.rh_responder import generate_rh_response
from app.ai.intervention_planner import build_intervention_plan
from app.core.cs_health import CustomerSuccessEngine
from app.config import active_llm_provider
from app.core.ledger import get_ledger
from app.schemas.models import RhResponderRequest


def main() -> None:
    provider = active_llm_provider()
    if provider == "offline_deterministic":
        print(json.dumps({"status": "skipped", "reason": "Nenhuma chave de provedor LLM configurada.", "real_calls": 0}, ensure_ascii=False))
        return
    ledger = get_ledger()
    cases = [(client, False) for client in ledger.list_clients()]
    cases.append((ledger.list_clients()[0], True))  # caso de informação insuficiente
    results = []
    for client, insufficient in cases:
        req = RhResponderRequest(
            cliente=client,
            question='Pode explicar a diferença entre estas duas posições e indicar quais dados precisam ser confirmados?',
            date_a="2026-10-26 09:00:00",
            date_b="2026-10-26 09:00:00" if insufficient else "2026-10-31 23:59:59",
            clock_a="data_processamento", clock_b="data_processamento", use_llm=True,
        )
        deterministic = generate_rh_response(req.model_copy(update={"use_llm": False}), ledger)
        assisted = generate_rh_response(req, ledger)
        results.append({
            "client": client,
            "case": "insufficient_information" if insufficient else "client_case",
            "deterministic_validation": deterministic.validation_status,
            "model": assisted.generated_by,
            "factual_schema_status": assisted.validation_status,
            "evidence_refs": assisted.evidence_refs,
            "interpretation_for_review": assisted.ai_interpretation,
            "latency_ms": assisted.latency_ms,
            "input_tokens": assisted.input_tokens,
            "output_tokens": assisted.output_tokens,
            "estimated_cost_usd": assisted.estimated_cost_usd,
            "fallback": assisted.validation_status != "llm_validated",
            # Rubrica qualitativa fica pendente de avaliadores humanos; não é inferida pelo script.
            "human_review": {"factual_fidelity": None, "contract_adherence": None,
                             "clarity": None, "completeness": None, "recommendation_quality": None},
        })
    dashboard = CustomerSuccessEngine(ledger).build_dashboard()
    plans = []
    for account in dashboard.accounts:
        baseline = build_intervention_plan(account.cliente, dashboard.reference_period, dashboard.alerts, False)
        assisted = build_intervention_plan(account.cliente, dashboard.reference_period, dashboard.alerts, True)
        plans.append({"client": account.cliente, "baseline": baseline.model_dump(),
                      "assisted": assisted.model_dump(),
                      "human_review": {"priority_quality": None, "discovery_relevance": None, "time_to_plan": None}})
    print(json.dumps({"status": "completed", "provider_configured": provider,
                      "requested_rh_cases": len(results), "requested_plan_cases": len(plans),
                      "results": results, "intervention_plans": plans}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
