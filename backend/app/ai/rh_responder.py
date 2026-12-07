"""Fluxo 'Responder ao RH em 1 Clique' — 100% ancorado nos números do Motor Determinístico."""
from __future__ import annotations

import json
import logging
import re
import time

from app.ai.llm_client import generate_text_with_llm_observed
from app.core.billing_engine import fmt_brl
from app.core.ledger import EventLedger, get_ledger
from app.schemas.models import DateDiffResult, RhDraftLLMOutput, RhResponderRequest, RhResponderResponse

logger = logging.getLogger(__name__)


def _build_deterministic_message(
    req: RhResponderRequest, diff: DateDiffResult, clause_summary: str
) -> tuple[str, str, str]:
    """Constrói assunto, rascunho pronto para envio ao RH e orientação interna de CS sem qualquer alucinação."""
    plan_a_str = " + ".join(f"{cnt} {pl}" for pl, cnt in diff.count_a_by_plan.items()) or "0"
    plan_b_str = " + ".join(f"{cnt} {pl}" for pl, cnt in diff.count_b_by_plan.items()) or "0"

    # Tratamento explícito quando não há divergência entre as duas datas (evita frase incoerente)
    if diff.net_diff == 0 and diff.total_exits == 0 and diff.total_entries == 0:
        subject = f"Conferência da Fatura ({req.cliente}) — Base Sem Divergência ({diff.count_a})"
        draft = (
            f"Olá, equipe de RH da {req.cliente},\n\n"
            f"Realizei a conferência no nosso histórico de movimentações comparando {diff.date_a[:10]} ({diff.clock_a}) "
            f"e {diff.date_b[:10]} ({diff.clock_b}), e ambos os momentos registram exatamente {diff.count_a} ({plan_a_str}), "
            f"sem entradas ou saídas nesse intervalo.\n\n"
            f"Caso o número na sua planilha interna esteja diferente, vale verificarmos se o filtro usado considerou "
            f"dependentes/titulares, um CNPJ específico ou movimentações com data informada retroativa. "
            f"Pode me confirmar a data exata e o critério do arquivo que você baixou para auditarmos juntos?\n\n"
            f"Um abraço,\nTime de Customer Success · Medipreço"
        )
        guidance = (
            f"Nenhuma diferença encontrada entre {diff.date_a} e {diff.date_b} ({diff.count_a} = {diff.count_b}). "
            "Informação insuficiente para explicar divergência externa: solicitar ao RH a data/hora exata da extração "
            "e confirmar se a conferência foi feita por vidas ou titulares."
        )
        return subject, draft, guidance

    # Comparação de posições não é necessariamente o corte fiscal nem uma contagem de eventos.
    # Tratar entradas e saídas separadamente; nunca inferir um valor final de fatura.
    if diff.total_entries:
        subject = f"Conferência de posições ({req.cliente})"
        draft = (
            f"Olá, equipe de RH da {req.cliente}!\n\n"
            f"Comparei as posições em {diff.date_a} ({diff.clock_a}) e {diff.date_b} ({diff.clock_b}), "
            f"com {diff.count_a} e {diff.count_b} pessoas na unidade contratual, respectivamente. "
            f"A diferença líquida é {diff.net_diff:+d}: {diff.total_entries} entradas e {diff.total_exits} saídas entre as posições. "
            f"Das saídas, {diff.exits_before_or_on_date_a} têm data informada até {diff.date_a[:10]} "
            f"(valor equivalente {fmt_brl(diff.monetary_impact_before_cutoff)}) e {diff.exits_after_date_a} após essa data "
            f"(valor equivalente {fmt_brl(diff.monetary_impact_after_cutoff)}). "
            f"Esses valores não representam o total da fatura. Vamos conferir a regra aplicável ({diff.clause_ref}) "
            "e o critério do arquivo do RH antes de avaliar qualquer ajuste com Financeiro."
        )
        return subject, draft, 'Confirmar unidade, datas e regra de cobrança; validar entradas, saídas e eventuais ajustes com Financeiro. Não confundir saldo líquido com total de movimentos.'

    subject = f"Detalhamento da Fatura ({req.cliente}) — Conciliação {diff.count_a} vs {diff.count_b} pessoas na unidade contratual"

    # Agrupa saídas por data_processamento para explicar lotes semanais com clareza
    proc_dates = sorted({p.data_processamento[:10] for p in diff.people if p.direction == "saiu"})
    proc_str = ", ".join(proc_dates) if proc_dates else "período posterior ao corte"

    if req.channel == "whatsapp":
        draft = (
            f"Olá! Acabei de auditar a diferença entre os números da fatura da {req.cliente} e já tenho o detalhamento exato para você:\n\n"
            f"• Na data de corte contratual ({diff.date_a[:10]}, {diff.clause_ref}), nossa base registrava *{diff.count_a} { 'vidas' if diff.count_a != 1 else 'vida' }* ({plan_a_str}).\n"
            f"• Na posição consultada em {diff.date_b[:10]}, a base estava em *{diff.count_b}* ({plan_b_str}) — uma diferença exata de *{abs(diff.net_diff)} movimentações*.\n"
            f"• Essas *{diff.total_exits} saídas* foram processadas no lote de *{proc_str}* (após o horário de corte da fatura):\n"
            f"  - *{diff.exits_before_or_on_date_a}* desligamentos com data informada até {diff.date_a[:10]} (valor equivalente: *{fmt_brl(diff.monetary_impact_before_cutoff)}*).\n"
            f"  - *{diff.exits_after_date_a}* desligamentos com data posterior a {diff.date_a[:10]} (valor equivalente: *{fmt_brl(diff.monetary_impact_after_cutoff)}*).\n\n"
            f"Estou anexando o *Extrato Auditável* com o ID, plano e data de cada colaborador para facilitar sua conferência. "
            f"Os desligamentos com data informada até {diff.date_a[:10]} têm impacto equivalente de {fmt_brl(diff.monetary_impact_before_cutoff)} na conciliação. Após validar a regra contratual, o histórico de utilização do benefício e obter aprovação do Financeiro, poderá ser avaliado um eventual ajuste em competência futura."
        )
    else:
        draft = (
            f"Olá, equipe de RH da {req.cliente},\n\n"
            f"Obrigado por nos procurar antes do pagamento! Já realizei a conciliação completa no nosso histórico diário de movimentações e trouxe o detalhamento exato da diferença entre {diff.count_a} e {diff.count_b}:\n\n"
            f"1. Posição na data de corte contratual ({diff.clause_ref} — {diff.date_a[:10]}): {diff.count_a} ({plan_a_str}).\n"
            f"2. Posição na consulta de {diff.date_b[:10]}: {diff.count_b} ({plan_b_str}).\n"
            f"3. Origem exata das {abs(diff.net_diff)} vidas de diferença:\n"
            f"   - Todas as {diff.total_exits} saídas entraram no processamento do dia {proc_str} (após o corte da nota).\n"
            f"   - Dessas, {diff.exits_before_or_on_date_a} tinham data de desligamento informada até {diff.date_a[:10]} (impacto de {fmt_brl(diff.monetary_impact_before_cutoff)}).\n"
            f"   - As outras {diff.exits_after_date_a} têm data informada após {diff.date_a[:10]} (impacto equivalente de {fmt_brl(diff.monetary_impact_after_cutoff)}); o tratamento depende da regra contratual aplicável.\n\n"
            f"Encaminho em anexo o Extrato Auditável completo (ID do beneficiário, plano, data de desligamento e data de processamento) para conferência direta pelo time financeiro.\n\n"
            f"Próximo passo sugerido: revisar em conjunto a cláusula e a trilha de movimentações. Após validar as regras contratuais, o histórico de utilização do benefício e obter aprovação do Financeiro, poderá ser avaliado um eventual ajuste em competência futura. Também podemos combinar uma cadência de envio que reduza diferenças de corte.\n\n"
            f"Fico à disposição para revisarmos juntos em uma call rápida se precisarem.\n"
            f"Um abraço,\nTime de Customer Success · Medipreço"
        )

    guidance = (
        f"Cláusula aplicável: {diff.clause_ref} ({clause_summary[:180]}...). "
        f"Próxima ação de CS: validar a regra contratual e o histórico de utilização do benefício para as "
        f"{diff.exits_before_or_on_date_a} saídas com data informada até {diff.date_a[:10]}. "
        "Somente após essas validações e aprovação do Financeiro poderá ser avaliado eventual ajuste em competência futura; "
        "usar o contato para entender o contexto da conta."
    )
    return subject, draft, guidance


def generate_rh_response(
    req: RhResponderRequest, ledger: Optional[EventLedger] = None
) -> RhResponderResponse:
    ledger = ledger or get_ledger()
    rule = ledger.get_rule(req.cliente)
    diff = ledger.diff_between_dates(
        cliente=req.cliente,
        date_a=req.date_a,
        clock_a=req.clock_a,
        date_b=req.date_b,
        clock_b=req.clock_b,
        exclude_reversals=True,
    )

    subject, det_draft, guidance = _build_deterministic_message(req, diff, rule.clause_summary)
    generated_by = "offline_deterministic"
    final_draft = det_draft
    ai_interpretation = None
    evidence_refs: list[str] = []
    input_tokens = None
    output_tokens = None
    estimated_cost_usd = None
    model_attempted = None
    validation_status = "deterministic"
    started = time.perf_counter()

    if req.use_llm:
        system_prompt = (
            "Você é uma especialista sênior de Customer Success da Medipreço respondendo ao RH de um cliente B2B. "
            "REGRAS ESTRITAS: (1) Use EXCLUSIVAMENTE os números verificados fornecidos abaixo — NUNCA altere, arredonde ou invente qualquer número, data ou valor em reais; "
            "(2) Seja empática, transparente, objetiva e consultiva; (3) Escreva em português do Brasil adequado ao canal solicitado. "
            'Responda somente JSON válido no formato {"interpretation":"...", "evidence_ids":[...], "uncertainty_flags":[...]}. '
            "A interpretação é SOMENTE interna para o CS, sem números, datas, valores ou decisões financeiras. Não invente causas; declare incerteza."
        )
        user_prompt = (
            f"PERGUNTA DO RH: {req.question}\n"
            f"CANAL: {req.channel}\n"
            f"CLÁUSULA CONTRATUAL ({rule.clause_ref}): {rule.clause_summary}\n"
            f"FATOS DETERMINÍSTICOS VERIFICADOS:\n"
            f"- Posição corte ({diff.date_a}): {diff.count_a} ({diff.count_a_by_plan})\n"
            f"- Posição comparada ({diff.date_b}): {diff.count_b} ({diff.count_b_by_plan})\n"
            f"- Diferença líquida: {diff.net_diff} ({diff.total_exits} saídas, {diff.total_entries} entradas)\n"
            f"- Saídas com data_informada <= {diff.date_a[:10]}: {diff.exits_before_or_on_date_a} (impacto {fmt_brl(diff.monetary_impact_before_cutoff)})\n"
            f"- Saídas com data_informada > {diff.date_a[:10]}: {diff.exits_after_date_a} (impacto {fmt_brl(diff.monetary_impact_after_cutoff)})\n"
            f"- Resumo: {diff.summary_text}\n\n"
            "Produza uma nota curta de contexto para o CS, sem repetir dados numéricos. Inclua IDs semânticos apenas para fatos relevantes. "
            "Possíveis IDs: position_at_cutoff, position_at_query, net_difference, exits_before_cutoff, impact_before_cutoff, contract_clause, processing_dates, no_difference. "
            "Sinalize usage_unverified e contract_policy_unverified quando aplicável. Não redija mensagem externa nem prometa ajuste."
        )
        llm_call = generate_text_with_llm_observed(system_prompt, user_prompt, temperature=0.2)
        llm_text = llm_call.text
        model_attempted = llm_call.provider_model
        provider = f"llm:{llm_call.provider_model}" if llm_text else "offline_deterministic"
        input_tokens, output_tokens = llm_call.input_tokens, llm_call.output_tokens
        estimated_cost_usd = llm_call.estimated_cost_usd
        if llm_text:
            try:
                parsed = RhDraftLLMOutput.model_validate_json(llm_text)
                if re.search(r"\d|R\$|reais|crédito|estorno|compensação|cancelamento", parsed.interpretation, re.I):
                    raise ValueError("interpretação contém número ou decisão financeira")
                supported = {"contract_clause"}
                if diff.net_diff:
                    supported.update({"position_at_cutoff", "position_at_query", "net_difference"})
                if diff.total_exits:
                    supported.update({"exits_before_cutoff", "processing_dates"})
                if diff.exits_before_or_on_date_a and diff.monetary_impact_before_cutoff:
                    supported.add("impact_before_cutoff")
                if diff.net_diff == 0 and not diff.total_exits and not diff.total_entries:
                    supported.add("no_difference")
                required = {"contract_clause"}
                if diff.net_diff:
                    required.update({"position_at_cutoff", "position_at_query", "net_difference"})
                if diff.exits_before_or_on_date_a:
                    required.update({"exits_before_cutoff", "processing_dates"})
                    if diff.monetary_impact_before_cutoff:
                        required.add("impact_before_cutoff")
                        if not {"usage_unverified", "contract_policy_unverified"}.issubset(parsed.uncertainty_flags):
                            raise ValueError("a resposta não marcou validações ainda pendentes")
                if "no_difference" in supported:
                    required.add("no_difference")
                    if "insufficient_data" not in parsed.uncertainty_flags:
                        raise ValueError("a resposta não marcou informação insuficiente")
                if not set(parsed.evidence_ids).issubset(supported) or not required.issubset(parsed.evidence_ids):
                    raise ValueError("referências de evidência inválidas ou incompletas")
                ai_interpretation = parsed.interpretation.strip()
                evidence_refs = parsed.evidence_ids
                generated_by = provider
                validation_status = "llm_validated"
            except (ValueError, TypeError):
                validation_status = "llm_rejected_fallback"

    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    logger.info(json.dumps({
        "event": "cs_rh_draft_generation",
        "provider_model": model_attempted or generated_by,
        "latency_ms": latency_ms,
        "validation_status": validation_status,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "estimated_cost_usd": estimated_cost_usd,
    }, ensure_ascii=False))

    return RhResponderResponse(
        cliente=req.cliente,
        question=req.question,
        channel=req.channel,
        generated_by=generated_by,
        diff=diff,
        subject=subject,
        draft_message=final_draft,
        internal_cs_guidance=guidance,
        clause_cited=rule.clause_ref,
        validation_status=validation_status,
        llm_model_attempted=model_attempted,
        latency_ms=latency_ms,
        estimated_cost_usd=estimated_cost_usd,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        human_approval_required=True,
        ai_interpretation=ai_interpretation,
        evidence_refs=evidence_refs,
    )
