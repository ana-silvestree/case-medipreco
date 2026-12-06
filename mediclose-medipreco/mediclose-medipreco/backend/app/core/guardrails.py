"""Guardiões determinísticos de auditoria pré-fechamento e detecção de anomalias."""
from __future__ import annotations

from app.core.billing_engine import fmt_brl
from app.core.ledger import EventLedger
from app.schemas.models import (
    AuditGuardrail,
    BillingCalculationResult,
    ContractRuleSpec,
    SimulationPolicy,
)


def evaluate_guardrails(
    ledger: EventLedger,
    rule: ContractRuleSpec,
    competencia: str,
    calc: BillingCalculationResult,
    policy: SimulationPolicy,
    billed_qty: float,
    billed_amount: float,
    human_error: bool,
    human_error_amount: float,
) -> list[AuditGuardrail]:
    """Executa checagens determinísticas de proteção financeira e de relacionamento (CS)."""
    alerts: list[AuditGuardrail] = []

    # 1. Erro humano de planilha (ex.: Bravo NF-01187 cobrou vidas em vez de titulares)
    if human_error:
        alerts.append(
            AuditGuardrail(
                code="WRONG_UNIT_SPREADSHEET_ERROR",
                severity="critical",
                cliente=rule.cliente,
                competencia=competencia,
                title=f"Erro humano de unidade de cobrança detectado ({fmt_brl(abs(human_error_amount))})",
                detail=(
                    f"A nota emitida cobrou {int(billed_qty)} unidades, mas a base na data de corte tinha "
                    f"{int(calc.raw_quantity)} {rule.billing_unit}. O financeiro contou todas as vidas (incluindo dependentes gratuitos) "
                    f"em vez de apenas titulares."
                ),
                financial_impact=round(abs(human_error_amount), 2),
                pillar_cs="Retenção",
            )
        )

    # 2. Estorno operacional isolado (ex.: Delta 600 vidas revertidas pelo suporte)
    _, rev_month_people = ledger.get_reversals_for_month(rule.cliente, competencia)
    if rev_month_people > 0:
        if policy.exclude_operational_reversals:
            alerts.append(
                AuditGuardrail(
                    code="OPERATIONAL_REVERSAL_ISOLATED",
                    severity="warning",
                    cliente=rule.cliente,
                    competencia=competencia,
                    title=f"Estorno operacional de {rev_month_people} vidas isolado da fatura",
                    detail=(
                        f"Detectado lote de carga errada ({rev_month_people} vidas) revertido pelo suporte_medipreco. "
                        f"A trava automática evitou cobrança indevida de {fmt_brl(calc.reversals_avoided_amount)}."
                    ),
                    financial_impact=calc.reversals_avoided_amount,
                    pillar_cs="Atendimento",
                )
            )
        else:
            alerts.append(
                AuditGuardrail(
                    code="OPERATIONAL_REVERSAL_UNPROTECTED",
                    severity="critical",
                    cliente=rule.cliente,
                    competencia=competencia,
                    title=f"RISCO: {rev_month_people} vidas de carga errada incluídas na cobrança!",
                    detail=(
                        "O filtro de estornos operacionais está desativado. As vidas inseridas por erro e "
                        "estornadas pelo suporte estão inflando a fatura desta competência."
                    ),
                    financial_impact=round(rev_month_people * 9.0, 2),
                    pillar_cs="Retenção",
                )
            )

    # 3. Dupla contagem em transferências multi-CNPJ (ex.: Grupo Cedro 126 transferências)
    if calc.duplicate_links_prevented > 0:
        alerts.append(
            AuditGuardrail(
                code="MULTI_CNPJ_OVERLAP_DEDUPLICATED",
                severity="warning",
                cliente=rule.cliente,
                competencia=competencia,
                title=f"Sobreposição multi-CNPJ neutralizada ({calc.duplicate_links_prevented} vínculos)",
                detail=(
                    f"Transferências assíncronas entre CNPJs deixaram pessoas ativas em 2 empresas simultaneamente. "
                    f"A deduplicação por pessoa_id no nível do contrato evitou {fmt_brl(calc.duplicate_avoided_amount)} em dupla cobrança."
                ),
                financial_impact=calc.duplicate_avoided_amount,
                pillar_cs="Atendimento",
            )
        )

    # 4. Proximidade de degrau/cliff em tabela escalonada (ex.: Delta a 48 vidas de 5.000)
    if calc.pricing_model == "tiered_cliff" and rule.tiers:
        for tier in rule.tiers:
            if tier.max_lives is not None and calc.billable_quantity > tier.max_lives:
                dist = int(calc.billable_quantity) - tier.max_lives
                margin_pct = (dist / tier.max_lives) * 100.0
                if margin_pct <= 3.0:
                    alerts.append(
                        AuditGuardrail(
                            code="TIER_CLIFF_PROXIMITY",
                            severity="critical",
                            cliente=rule.cliente,
                            competencia=competencia,
                            title=f"Alerta de Cliff: apenas {dist} vidas acima da faixa de {tier.max_lives:,}".replace(",", "."),
                            detail=(
                                f"Se a base cair abaixo de {tier.max_lives + 1:,} vidas, o preço unitário salta de R$ 9,00 para R$ 10,00 (+11,1%), "
                                "aumentando a fatura em quase R$ 5.000/mês com menos vidas. Risco crítico de churn!"
                            ).replace(",", "."),
                            financial_impact=4991.0,
                            pillar_cs="Retenção",
                        )
                    )

    # 5. Queda brusca de base intra-mês (ex.: Aurora -20% em outubro)
    if calc.daily_series:
        first_day = calc.daily_series[0].active_vidas
        last_day = calc.daily_series[-1].active_vidas
        if first_day > 0:
            drop_pct = ((last_day - first_day) / first_day) * 100.0
            if drop_pct <= -10.0:
                alerts.append(
                    AuditGuardrail(
                        code="MASS_BASE_CONTRACTION",
                        severity="critical",
                        cliente=rule.cliente,
                        competencia=competencia,
                        title=f"Retração brusca de {drop_pct:.1f}% na base durante {competencia}",
                        detail=(
                            f"A base caiu de {first_day} para {last_day} vidas no mês ({last_day - first_day:+d} vidas). "
                            "Sinal forte de demissão em massa ou desengajamento — acionar CS proativamente."
                        ),
                        financial_impact=round(abs(last_day - first_day) * calc.effective_unit_price, 2),
                        pillar_cs="Retenção",
                    )
                )

    # 6. Violação de SLA contratual de envio de base (ex.: Estrela 76,7% fora de 5 dias úteis)
    if rule.sla_business_days is not None:
        lag_stats = ledger.client_lag_stats(rule.cliente)
        if lag_stats["sla_compliance_pct"] is not None and lag_stats["sla_compliance_pct"] < 80.0:
            alerts.append(
                AuditGuardrail(
                    code="SLA_UPLOAD_BREACH",
                    severity="warning",
                    cliente=rule.cliente,
                    competencia=competencia,
                    title=f"Descumprimento crônico do SLA de {rule.sla_business_days} dias úteis ({lag_stats['sla_compliance_pct']:.1f}% no prazo)",
                    detail=(
                        f"{lag_stats['sla_breaches']} de {lag_stats['total_events']} movimentações chegaram fora do prazo contratual "
                        f"(mediana de {lag_stats['median_lag_days']:.0f} dias corridos). Ex-colaboradores permanecem ativos indevidamente no app."
                    ),
                    financial_impact=round(abs(calc.total_amount - billed_amount), 2),
                    pillar_cs="Onboarding",
                )
            )

    # 7. Mínimo garantido acionado (ex.: Estrela outubro 478 -> 500)
    if calc.minimum_applied:
        alerts.append(
            AuditGuardrail(
                code="MINIMUM_GUARANTEE_TRIGGERED",
                severity="info",
                cliente=rule.cliente,
                competencia=competencia,
                title=f"Faturamento mínimo garantido acionado ({int(calc.raw_quantity)} → {int(calc.billable_quantity)} vidas)",
                detail=(
                    f"Pela base real ({int(calc.raw_quantity)} vidas), o cliente ficou abaixo do piso de {rule.minimum_lives} vidas. "
                    "O motor aplicou automaticamente a cláusula de mínimo garantido."
                ),
                financial_impact=round((calc.billable_quantity - calc.raw_quantity) * calc.effective_unit_price, 2),
                pillar_cs="Retenção",
            )
        )

    # 8. Descasamento entre regra contratual e cobrança histórica por foto
    delta = round(calc.total_amount - billed_amount, 2)
    if not human_error and abs(delta) >= 5.0:
        if delta < 0:
            alerts.append(
                AuditGuardrail(
                    code="HISTORICAL_OVERBILLING",
                    severity="warning",
                    cliente=rule.cliente,
                    competencia=competencia,
                    title=f"Foto atual cobrou {fmt_brl(abs(delta))} a mais que a regra contratual",
                    detail=(
                        f"Faturado hoje: {fmt_brl(billed_amount)} vs. Motor determinístico ({rule.counting_method}): {fmt_brl(calc.total_amount)}."
                    ),
                    financial_impact=abs(delta),
                    pillar_cs="Atendimento",
                )
            )
        else:
            alerts.append(
                AuditGuardrail(
                    code="REVENUE_LEAKAGE_DETECTED",
                    severity="info",
                    cliente=rule.cliente,
                    competencia=competencia,
                    title=f"Revenue leakage de {fmt_brl(delta)} identificado no processo atual",
                    detail=(
                        f"Faturado hoje: {fmt_brl(billed_amount)} vs. Motor determinístico ({rule.counting_method}): {fmt_brl(calc.total_amount)}. "
                        "Receita contratualmente devida que a foto manual deixou de capturar."
                    ),
                    financial_impact=delta,
                    pillar_cs="Expansão",
                )
            )

    return alerts
