"""Decision support: select and sequence approved discovery actions, never invent facts."""
from __future__ import annotations

import json
import time
from pydantic import BaseModel, ConfigDict, Field
from app.ai.llm_client import generate_text_with_llm_observed
from app.schemas.models import CsAlert


class Selection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    ordered_ids: list[str] = Field(min_length=1)
    discovery_ids: list[str] = Field(min_length=1, max_length=3)


class Discovery(BaseModel):
    id: str
    evidence_id: str
    question: str


class InterventionPlan(BaseModel):
    cliente: str
    reference_period: str
    mode: str
    steps: list[CsAlert]
    discovery: list[Discovery]
    approval_required: bool = True
    latency_ms: float
    provider: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None


# Questions are hypotheses to resolve, not facts or financial instructions.
QUESTIONS = {
    'Atendimento': 'Qual critério, data e unidade o RH utilizou na conferência, e qual evidência falta para resolver o contato?',
    'Retenção': 'A variação observada decorre de sazonalidade, mudança operacional ou necessidade ainda não atendida? Confirmar com o cliente.',
    'Onboarding': 'Qual barreira impede o envio dentro do prazo e qual cadência o RH consegue assumir?',
    'Expansão': 'Existe necessidade adicional confirmada pelo cliente e capacidade para atendê-la?',
    'Auditoria': 'Qual regra foi aprovada, quais evidências faltam e quem deve validar a divergência antes de qualquer ajuste?',
}

SPECIFIC_QUESTIONS = {
    'price-threshold': 'Qual margem mínima, previsão de volume e alternativa de preço Comercial e Financeiro aceitam simular?',
    'revenue-concentration': 'Qual plano de continuidade existe para essa exposição e quais interlocutores devem participar?',
    'billing-unit-mismatch': 'Qual unidade foi usada na nota e qual referência contratual Financeiro precisa validar?',
    'operational-reversal': 'O lote foi revertido integralmente e houve utilização do benefício no intervalo?',
    'cross-cnpj-duplicate': 'Qual critério de identidade e de rateio foi acordado com a controladoria?',
    'minimum-guarantee': 'O RH conhece o piso contratual e a regra está validada na prévia?',
    'plan-mix-change': 'A alteração de cobertura foi solicitada pelo RH ou reflete uma demanda recorrente de usuários?',
}


def build_intervention_plan(cliente: str, period: str, alerts: list[CsAlert], use_llm: bool) -> InterventionPlan:
    start = time.perf_counter()
    # IDs are scoped to this account; never accept facts/actions from a browser or model.
    eligible = [a for a in alerts if a.cliente == cliente]
    rank = {'critical': 0, 'warning': 1, 'opportunity': 2}
    ordered = sorted(eligible, key=lambda a: (rank[a.severity], a.pillar == 'Expansão', -a.financial_at_stake, a.id))
    # Stable IDs for the finite decision space, even when alerts share a detector code.
    by_id = {f'e{i}': alert for i, alert in enumerate(ordered)}
    questions = {f'q{i}': Discovery(id=f'q{i}', evidence_id=a.id, question=SPECIFIC_QUESTIONS.get(a.id.split(':', 1)[-1], QUESTIONS[a.pillar]))
                 for i, (eid, a) in enumerate(by_id.items())}
    fallback = list(by_id)
    selected = list({q.question: qid for qid, q in reversed(list(questions.items()))}.values())[::-1][:3]
    mode = 'deterministic'
    call = None
    if use_llm and ordered:
        # The model makes a bounded planning decision; all displayed facts and tasks
        # are reconstructed from the backend catalog, not generated text.
        context = {'evidence': [{'id': k, 'source_alert_id': a.id, 'severity': a.severity, 'pillar': a.pillar,
                    'fact': a.evidence, 'hypothesis': a.hypothesis,
                    'action': a.recommended_action, 'approvals': a.approval_required}
                   for k, a in by_id.items()],
                   'questions': [q.model_dump() for q in questions.values()]}
        call = generate_text_with_llm_observed(
            'Planeje a atuação interna do CS. Ordene todos os IDs de evidência exatamente uma vez; '
            'priorize resolução de erros e confiança antes de expansão. Preserve ordem de severidade. '
            'Escolha até três perguntas que resolvam as incertezas mais relevantes, sem repetir perguntas. '
            'Não escreva mensagens, fatos, valores ou decisões financeiras. Responda apenas JSON '
            'com ordered_ids e discovery_ids (listas de IDs fornecidos).',
            json.dumps(context, ensure_ascii=False), temperature=0.1)
        mode = 'provider_unavailable'
        if call.text:
            try:
                result = Selection.model_validate_json(call.text)
                ids, qids = result.ordered_ids, result.discovery_ids
                if len(ids) != len(by_id) or set(ids) != set(by_id):
                    raise ValueError('missing or repeated evidence')
                if len(set(qids)) != len(qids) or not set(qids) <= set(questions) or len({questions[q].question for q in qids}) != len(qids):
                    raise ValueError('invalid discovery')
                if [rank[by_id[i].severity] for i in ids] != sorted(rank[a.severity] for a in ordered):
                    raise ValueError('severity order')
                # An expansion action must not preempt a non-expansion item of the same severity.
                for i, eid in enumerate(ids):
                    if by_id[eid].pillar == 'Expansão' and any(by_id[j].pillar != 'Expansão' and by_id[j].severity == by_id[eid].severity for j in ids[i+1:]):
                        raise ValueError('expansion before resolution')
                fallback, selected = ids, qids
                mode = 'llm_validated'
            except (ValueError, TypeError):
                mode = 'llm_rejected_fallback'
    return InterventionPlan(cliente=cliente, reference_period=period, mode=mode,
        steps=[by_id[i] for i in fallback], discovery=[questions[i] for i in selected],
        latency_ms=round((time.perf_counter()-start)*1000, 2),
        provider=call.provider_model if call else None,
        input_tokens=call.input_tokens if call else None, output_tokens=call.output_tokens if call else None,
        estimated_cost_usd=call.estimated_cost_usd if call else None)
