"""Detecção de intervenções de CS baseada em dados, sem regras por nome de conta."""
from __future__ import annotations

import re
from typing import Any

from app.core.billing_engine import fmt_brl
from app.schemas.models import ContractRuleSpec, CsAlert


def detect_interventions(
    *,
    cliente: str,
    rule: ContractRuleSpec,
    rows: list[Any],
    trend_pct: float,
    start_quantity: int,
    end_quantity: int,
    median_lag_days: float,
    sla_compliance_pct: float | None,
    sla_breaches: int,
    total_events: int,
    reversals: list[Any],
    revenue_share_pct: float,
    revenue_reference: float,
    plan_changes: int,
    period_label: str,
    cutoff_diff: Any | None = None,
) -> list[CsAlert]:
    """Traduz fatos do ledger/reconciliação em recomendações revisáveis.

    Os limiares são explícitos e independentes do nome do cliente. Valores não
    disponíveis não são inferidos; qualquer hipótese fica em campo separado.
    """
    alerts: list[CsAlert] = []
    slug = re.sub(r"[^a-z0-9]+", "-", cliente.lower()).strip("-")

    def add(code: str, pillar: str, severity: str, title: str, evidence: str,
            action: str, rationale: str, metric: str, impact: float = 0.0,
            impact_type: str = "observed", approvals: list[str] | None = None,
            hypothesis: str | None = None) -> None:
        alerts.append(CsAlert(
            id=f"{slug}:{code}", cliente=cliente, pillar=pillar, severity=severity,
            title=title, metric_highlight=fmt_brl(impact) if impact else "Sem impacto financeiro calculado",
            evidence=evidence, recommended_action=action, action_rationale=rationale,
            financial_at_stake=round(impact, 2), impact_type=impact_type,
            evidence_type="verified_fact", hypothesis=hypothesis,
            owner="Financeiro" if pillar == "Auditoria" else "Customer Success",
            status="open", approval_required=approvals or [], success_metric=metric,
        ))

    if rule.counting_method == "snapshot_day" and cutoff_diff is not None and (cutoff_diff.total_exits or cutoff_diff.total_entries):
        add("cutoff-reconciliation", "Atendimento", "critical" if cutoff_diff.total_exits + cutoff_diff.total_entries >= 10 else "warning",
            f"{cutoff_diff.total_exits + cutoff_diff.total_entries} movimentação(ões) entre o corte e a posição consultada",
            f"Corte ({cutoff_diff.date_a}): {cutoff_diff.count_a} {rule.billing_unit}; posição ({cutoff_diff.date_b}): {cutoff_diff.count_b}; "
            f"{cutoff_diff.total_exits} saídas e {cutoff_diff.total_entries} entradas. "
            f"Impacto equivalente registrado: {fmt_brl(cutoff_diff.monetary_impact_total)}; cláusula {cutoff_diff.clause_ref}.",
            "Preparar dossiê com a trilha de eventos e explicar ao RH quais movimentos entram em cada posição.",
            "A conciliação rastreável reduz investigação manual e ajuda o CS a resolver contestação com transparência.",
            "Tempo de resolução e reincidência da contestação", cutoff_diff.monetary_impact_total,
            "exposure", ["Customer Success", "Financeiro"])

    # Tendência da base: ±5% pede acompanhamento; -15% sobe a prioridade.
    if trend_pct <= -5:
        add("base-contraction", "Retenção", "critical" if trend_pct <= -15 else "warning",
            f"Base retraiu {trend_pct:.1f}% no período",
            f"Quantidade na unidade contratual: {start_quantity} → {end_quantity} ({period_label}).",
            "Investigar com o cliente a causa da variação e combinar um plano de acompanhamento.",
            "Uma conversa contextualizada ajuda a distinguir sazonalidade, mudança operacional ou risco de relacionamento.",
            "Variação da base e desfecho registrado nas próximas competências", revenue_reference,
            "exposure", hypothesis="A retração pode sinalizar mudança operacional ou risco de continuidade; não confirma churn.")
    elif trend_pct >= 10:
        add("base-growth", "Expansão", "opportunity", f"Base cresceu {trend_pct:.1f}% no período",
            f"Quantidade na unidade contratual: {start_quantity} → {end_quantity} ({period_label}).",
            "Validar com CS/Comercial se o crescimento é recorrente e se existe necessidade adicional.",
            "Qualificar demanda antes de registrar oportunidade ou projetar expansão.",
            "Oportunidade qualificada pelo cliente", revenue_reference, "opportunity", ["Comercial"])

    # Unidade divergente na nota (ex.: vidas versus titulares).
    for row in rows:
        if row.human_spreadsheet_error:
            impact = abs(float(row.human_error_amount))
            add("billing-unit-mismatch", "Atendimento", "critical",
                "Quantidade faturada diverge da unidade definida no contrato",
                f"Competência {row.competencia}: {row.billed_quantity:g} faturado; {row.snapshot_verified_quantity:g} {rule.billing_unit} verificados. {row.root_cause}",
                "Reconciliar a nota com Financeiro e preparar explicação baseada na cláusula antes de contatar o cliente.",
                "A divergência afeta confiança e exige validação contábil antes de qualquer ajuste.",
                "Divergência aprovada e reincidência na próxima competência", impact, "observed", ["Financeiro"])
    material = [r for r in rows if abs(r.delta_amount) > 5 and not r.human_spreadsheet_error]
    for sign, direction in ((1, "subfaturamento potencial"), (-1, "cobrança a maior potencial")):
        selected = [r for r in material if r.delta_amount * sign > 0]
        total = sum(abs(float(r.delta_amount)) for r in selected)
        if not selected:
            continue
        evidence = "; ".join(
            f"{r.competencia}: delta motor−nota {fmt_brl(r.delta_amount)} ({r.root_cause})"
            for r in selected
        )
        add(f"billing-delta-{direction.split()[0]}", "Auditoria", "warning",
            f"Divergência no período: {direction} de {fmt_brl(total)}",
            evidence,
            "Validar regra e evidência com Financeiro antes de aprovar débito ou crédito.",
            "Classificar cada diferença antes da emissão ou correção; liquidação é acompanhada separadamente.",
            "Diferenças validadas e resolvidas, com valores liquidados registrados separadamente", total, "exposure", ["Financeiro"])
        if any(r.calculation.counting_method in ("pro_rata_day", "monthly_peak", "active_any_day") for r in selected):
            add("contract-rule-review", "Atendimento", "warning",
                "Reconciliação depende de regra de contagem contratual específica",
                f"Método de contagem {rule.counting_method}; diferenças observadas em {', '.join(r.competencia for r in selected)}.",
                "Revisar o extrato e confirmar com Financeiro que a regra contratual e seus parâmetros foram aplicados.",
                "A explicação da regra reduz retrabalho e alinha a prévia à cláusula assinada.",
                "Regra validada e contestação resolvida", total, "exposure", ["Financeiro"])

    # Degraus tarifários, a partir das faixas do próprio contrato.
    if rule.pricing_model == "tiered_cliff" and rule.tiers and rows:
        quantity = rows[-1].calculation.billable_quantity
        bounds = [t.max_lives for t in rule.tiers if t.max_lives]
        if bounds:
            bound = min(bounds, key=lambda b: abs(quantity - b))
            distance = abs(quantity - bound)
            window = max(1, round(bound * 0.02))
            if distance <= window:
                unit_before = next((float(t.unit_price) for t in rule.tiers if t.max_lives == bound), 0.0)
                next_tier = next((t for t in rule.tiers if t.min_lives == bound + 1), None)
                jump = round(abs((bound * unit_before) - ((bound + 1) * float(next_tier.unit_price))) if next_tier else 0.0, 2)
                add("price-threshold", "Retenção", "critical",
                    f"Base a {int(distance)} vida(s) de uma mudança de faixa tarifária",
                    f"Contrato {rule.contract_id}; quantidade apurada {quantity:g}; limite {bound}; diferença estimada no limite: {fmt_brl(jump)}.",
                    "Simular alternativas com Comercial e validar impactos de receita e margem antes de propor negociação.",
                    "A antecipação permite avaliar alternativas contratuais sem presumir cancelamento.",
                    "Cenário revisto por CS/Comercial e margem validada", jump, "exposure", ["Comercial", "Financeiro"],
                    "Proximidade pode aumentar sensibilidade a preço; não comprova intenção de saída.")

    if rule.sla_business_days and total_events and sla_compliance_pct is not None and sla_compliance_pct < 80:
        add("sla-breach", "Onboarding", "warning",
            f"{100-sla_compliance_pct:.1f}% das movimentações fora do SLA",
            f"{sla_breaches}/{total_events} eventos excederam {rule.sla_business_days} dias úteis; mediana de atraso {median_lag_days:g} dias.",
            "Fazer re-onboarding do RH, escolher canal e cadência viáveis e revisar a meta mensal.",
            "A rotina de envio é uma causa operacional tratável e acompanhável.",
            "Percentual de eventos recebidos dentro do SLA", revenue_reference, "exposure")

    reversed_people = sum(getattr(r, "people_count", 0) for r in reversals)
    if reversed_people:
        amount = sum(float(r.calculation.reversals_avoided_amount) for r in rows)
        add("operational-reversal", "Auditoria", "warning",
            f"{reversed_people} vínculo(s) associado(s) a estorno operacional",
            f"Estorno reconhecido pelo ledger; valor excluído do cálculo: {fmt_brl(amount)}.",
            "Confirmar lote, trilha de auditoria e eventual uso do benefício antes de qualquer comunicação ou ajuste.",
            "Evita cobrança baseada em lote revertido; não representa receita ou economia realizada.",
            "Lotes revisados e ausência/presença de uso confirmada", amount, "prevented", ["Financeiro"])

    minimum_rows = [r for r in rows if r.calculation.minimum_applied]
    if minimum_rows:
        row = minimum_rows[-1]
        add("minimum-guarantee", "Auditoria", "warning",
            f"Piso contratual de {rule.minimum_lives} {rule.billing_unit} acionado",
            f"Competência {row.competencia}: base calculada {row.calculation.raw_quantity:g}; base faturável após mínimo {row.calculation.billable_quantity:g}.",
            "Revisar com Financeiro se a regra e a comunicação do piso aparecem corretamente na prévia.",
            "Explicitar o mínimo reduz surpresa na fatura e retrabalho de atendimento.",
            "Mínimo validado na prévia e questionamentos resolvidos", float(row.calculation.total_amount), "observed", ["Financeiro"])

    duplicates = rows[-1].calculation.duplicate_links_prevented if rows else 0
    if duplicates:
        amount = float(rows[-1].calculation.duplicate_avoided_amount)
        add("cross-cnpj-duplicate", "Auditoria", "warning",
            f"{duplicates} vínculo(s) duplicado(s) entre CNPJs foram deduplicados",
            f"Competência {rows[-1].competencia}; vínculos duplicados excluídos pelo motor.",
            "Conferir a política de identidade e rateio com a controladoria do grupo.",
            "Prevenir cobrança duplicada e retrabalho de conciliação.",
            "Duplicidades confirmadas antes da emissão", amount, "prevented", ["Financeiro"])

    if plan_changes >= max(10, round(max(start_quantity, 1) * 0.02)):
        add("plan-mix-change", "Expansão", "opportunity",
            f"{plan_changes} alterações de plano no período",
            f"Quantidade de alterações no ledger no período {period_label}.",
            "Verificar se a mudança de mix reflete demanda persistente antes de avaliar uma oferta.",
            "Alterações de plano podem sinalizar mudança de necessidade, mas não provam oportunidade comercial.",
            "Mudanças confirmadas e necessidade qualificada", revenue_reference, "opportunity", ["Comercial"])

    complexity = sum((rule.billing_unit != "vidas", rule.counting_method != "snapshot_day",
                      rule.pricing_model != "flat", rule.payment_timing != "postpaid",
                      rule.invoice_splitting != "single_invoice", bool(rule.minimum_lives), bool(rule.sla_business_days)))
    if complexity >= 3:
        add("contract-complexity", "Auditoria", "warning",
            f"Contrato combina {complexity} dimensões operacionais parametrizadas",
            f"Modelo={rule.pricing_model}; contagem={rule.counting_method}; pagamento={rule.payment_timing}; divisão={rule.invoice_splitting}; SLA={rule.sla_business_days}; mínimo={rule.minimum_lives}.",
            "Revisar checklist contratual e manter dupla conferência das regras de fechamento.",
            "Combinações complexas exigem governança e aumentam o risco de retrabalho.",
            "Regras aprovadas e sem divergência material no fechamento", 0, "observed", ["Financeiro", "Comercial"])

    if revenue_share_pct >= 25:
        add("revenue-concentration", "Retenção", "warning",
            f"Conta representa {revenue_share_pct:.1f}% da receita de referência",
            f"Receita da competência observada: {fmt_brl(revenue_reference)}; participação no total: {revenue_share_pct:.1f}%.",
            "Incluir a conta na revisão conjunta de continuidade e contingência da carteira.",
            "Concentração aumenta exposição da carteira, mas não implica risco de cancelamento.",
            "Plano de cobertura documentado e atualizado", revenue_reference, "exposure",
            hypothesis="Concentração é exposição financeira; não é previsão de perda.")

    return alerts
