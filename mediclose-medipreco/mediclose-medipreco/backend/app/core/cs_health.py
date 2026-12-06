"""Motor de Customer Success: Billing Health Score, Alertas Proativos e Simulador Comercial."""
from __future__ import annotations

from decimal import Decimal
from datetime import date
import calendar
from typing import Optional

from app.core.billing_engine import (
    DeterministicBillingEngine,
    fmt_brl,
    price_tiered_cliff,
    price_tiered_progressive,
    q2,
)
from app.core.ledger import EventLedger, get_ledger
from app.core.cs_alerts import detect_interventions
from app.core.reconciler import PortfolioReconciler
from app.schemas.models import (
    CommercialSimulationRequest,
    CommercialSimulationResponse,
    CsAccountHealth,
    CsAlert,
    CsDashboardResponse,
    CsHealthSubscore,
    CurvePoint,
    SimulationPolicy,
    TierRule,
)


class CustomerSuccessEngine:
    def __init__(
        self,
        ledger: Optional[EventLedger] = None,
        reconciler: Optional[PortfolioReconciler] = None,
    ) -> None:
        self.ledger = ledger or get_ledger()
        self.engine = DeterministicBillingEngine(self.ledger)
        self.reconciler = reconciler or PortfolioReconciler(self.ledger, self.engine)

    def build_dashboard(self) -> CsDashboardResponse:
        policy = SimulationPolicy()
        quarter = self.reconciler.reconcile_quarter(policy=policy)
        periods = quarter["competencias"]
        monthly = {result.competencia: result for result in quarter["monthly"]}
        first_month, last_month = periods[0], periods[-1]
        first_date = f"{first_month}-01"
        year, month = map(int, last_month.split("-"))
        last_date = f"{last_month}-{calendar.monthrange(year, month)[1]:02d}"
        start = date.fromisoformat(first_date)
        end = date.fromisoformat(last_date)
        period_label = f"{first_date} a {last_date}"
        total_revenue = sum(r.billed_amount for r in monthly[last_month].rows) or 1.0
        accounts: list[CsAccountHealth] = []
        alerts: list[CsAlert] = []
        total_active_lives = 0

        for cliente in self.ledger.list_clients():
            rule = self.ledger.get_rule(cliente)
            lag = self.ledger.client_lag_stats(cliente, since=first_date, until=last_date)
            client_rows = [
                next((r for r in monthly[period].rows if r.cliente == cliente), None)
                for period in periods
            ]
            client_rows = [row for row in client_rows if row is not None]
            if not client_rows:
                continue
            latest_row = next((r for r in monthly[last_month].rows if r.cliente == cliente), client_rows[-1])
            start_links = self.ledger.snapshot_links(cliente, first_date, clock="data_informada", exclude_reversals=True)
            end_links = self.ledger.snapshot_links(cliente, last_date, clock="data_informada", exclude_reversals=True)
            start_qty = len({ev.pessoa_id for ev in start_links.values() if rule.billing_unit != "titulares" or ev.pessoa_tipo == "titular"})
            end_qty = len({ev.pessoa_id for ev in end_links.values() if rule.billing_unit != "titulares" or ev.pessoa_tipo == "titular"})
            pct_change = ((end_qty - start_qty) / start_qty * 100) if start_qty else (100.0 if end_qty else 0.0)
            active_vidas = len({ev.pessoa_id for ev in end_links.values()})
            active_titulares = len({ev.pessoa_id for ev in end_links.values() if ev.pessoa_tipo == "titular"})
            total_active_lives += active_vidas
            revenue = latest_row.billed_amount
            revenue_share = round(revenue / total_revenue * 100, 1)
            plan_changes = sum(point.plan_changes for row in client_rows for point in row.calculation.daily_series)
            cutoff_day = min(rule.cutoff_day, calendar.monthrange(year, month)[1])
            cutoff_timestamp = f"{last_month}-{cutoff_day:02d} 23:59:59"
            cutoff_diff = self.ledger.diff_between_dates(
                cliente, cutoff_timestamp, "data_processamento", f"{last_date} 23:59:59",
                "data_processamento", exclude_reversals=True,
            )

            # Score operacional documentado: tendência (35), SLA/atraso (25),
            # divergência (25), complexidade/proximidade contratual (15).
            if pct_change <= -15:
                trend_score, trend_detail = 8, f"Retração de {pct_change:.1f}% no período {period_label}; requer investigação."
            elif pct_change <= -5:
                trend_score, trend_detail = 18, f"Retração de {pct_change:.1f}% no período {period_label}."
            elif pct_change >= 10:
                trend_score, trend_detail = 35, f"Crescimento de {pct_change:+.1f}% no período; qualificar necessidade antes de presumir expansão."
            else:
                trend_score, trend_detail = 28, f"Variação de {pct_change:+.1f}% no período {period_label}."

            compliance = lag["sla_compliance_pct"]
            if compliance is not None and compliance < 50:
                ops_score, ops_detail = 8, f"{compliance:.1f}% dos eventos dentro do SLA; atraso mediano {lag['median_lag_days']:.1f} dias."
            elif (compliance is not None and compliance < 80) or lag["median_lag_days"] >= 10:
                ops_score, ops_detail = 14, f"Cumprimento de SLA/atraso requer plano; mediana {lag['median_lag_days']:.1f} dias."
            elif lag["median_lag_days"] >= 3:
                ops_score, ops_detail = 19, f"Atraso mediano {lag['median_lag_days']:.1f} dias pelo canal {lag['upload_channel']}."
            else:
                ops_score, ops_detail = 25, f"Atraso mediano {lag['median_lag_days']:.1f} dias; monitoramento pelo canal {lag['upload_channel']}."

            material = [r for r in client_rows if abs(r.delta_amount) > 5 or r.human_spreadsheet_error]
            overbilled = sum(abs(r.delta_amount) for r in client_rows if r.delta_amount < -5)
            has_unit_error = any(r.human_spreadsheet_error for r in client_rows)
            if has_unit_error or len(material) >= 2 or overbilled > 1000:
                billing_score = 8
            elif overbilled > 100:
                billing_score = 15
            elif material:
                billing_score = 19
            else:
                billing_score = 25
            billing_detail = f"{len(material)} competência(s) com divergência material; cobranças a maior na reconciliação: {fmt_brl(overbilled)}."

            complexity = sum((rule.billing_unit != "vidas", rule.counting_method != "snapshot_day",
                              rule.pricing_model != "flat", rule.payment_timing != "postpaid",
                              rule.invoice_splitting != "single_invoice", bool(rule.minimum_lives),
                              bool(rule.sla_business_days)))
            proximity_penalty = 0
            proximity_detail = "nenhum degrau tarifário próximo"
            if rule.pricing_model == "tiered_cliff" and rule.tiers:
                boundaries = [t.max_lives for t in rule.tiers if t.max_lives]
                if boundaries:
                    quantity = latest_row.calculation.billable_quantity
                    boundary = min(boundaries, key=lambda item: abs(quantity - item))
                    distance = abs(quantity - boundary)
                    if distance <= max(1, round(boundary * 0.02)):
                        proximity_penalty = 7
                        proximity_detail = f"{distance:g} vida(s) do limite de faixa {boundary}"
            structural_score = max(0, 15 - min(8, complexity) - proximity_penalty)
            structural_detail = f"{complexity} dimensões de complexidade; {proximity_detail}."

            account_alerts = detect_interventions(
                cliente=cliente, rule=rule, rows=client_rows, trend_pct=pct_change,
                start_quantity=start_qty, end_quantity=end_qty,
                median_lag_days=lag["median_lag_days"], sla_compliance_pct=compliance,
                sla_breaches=lag["sla_breaches"], total_events=lag["total_events"],
                reversals=[r for r in self.ledger.reversals_by_cliente.get(cliente, [])
                           if first_month <= r.competencia <= last_month],
                revenue_share_pct=revenue_share, revenue_reference=revenue,
                plan_changes=plan_changes, period_label=period_label,
                cutoff_diff=cutoff_diff,
            )
            alerts.extend(account_alerts)
            score = trend_score + ops_score + billing_score + structural_score
            if score < 55:
                status = "Crítico"
            elif score < 72:
                status = "Atenção"
            elif pct_change >= 10 and not has_unit_error:
                status = "Expansão"
            else:
                status = "Saudável"
            primary = account_alerts[0] if account_alerts else None
            segment = f"{rule.billing_unit} · {rule.counting_method} · {rule.pricing_model}"
            accounts.append(CsAccountHealth(
                cliente=cliente, contract_id=rule.contract_id, segment=segment,
                active_lives_current=active_vidas, active_titulares_current=active_titulares,
                lives_change_pct_period=round(pct_change, 1), monthly_revenue_reference=revenue,
                revenue_share_pct=revenue_share, upload_channel=lag["upload_channel"],
                median_lag_days=lag["median_lag_days"], sla_compliance_pct=compliance,
                health_score=score, status=status,
                subscores=[
                    CsHealthSubscore(name="Base & Tendência", score=trend_score, max_score=35, detail=trend_detail),
                    CsHealthSubscore(name="Operação & SLA", score=ops_score, max_score=25, detail=ops_detail),
                    CsHealthSubscore(name="Faturamento & Confiança", score=billing_score, max_score=25, detail=billing_detail),
                    CsHealthSubscore(name="Complexidade & Exposição", score=structural_score, max_score=15, detail=structural_detail),
                ],
                headline=primary.title if primary else "Sem condição de intervenção acima dos limiares observada",
                primary_action=primary.recommended_action if primary else "Manter monitoramento na próxima competência",
                alerts_count=len(account_alerts),
            ))

        accounts.sort(key=lambda account: (account.health_score, -account.monthly_revenue_reference))
        severity_order = {"critical": 0, "warning": 1, "opportunity": 2}
        alerts.sort(key=lambda alert: (severity_order[alert.severity], -alert.financial_at_stake))
        priority_revenue = sum(a.monthly_revenue_reference for a in accounts if a.status == "Crítico")
        priority_pct = round(priority_revenue / total_revenue * 100, 1)
        return CsDashboardResponse(
            reference_date=last_date, reference_period=f"{first_month}–{last_month}", total_clients=len(accounts),
            total_cnpjs=len(self.ledger.empresas_by_cnpj), total_active_lives=total_active_lives,
            monthly_revenue_reference=round(total_revenue, 2), priority_revenue_exposure=round(priority_revenue, 2),
            priority_revenue_pct=priority_pct,
            overbilling_detected_period=quarter["total_overbilled_detected"],
            underbilling_potential_period=quarter["total_revenue_leakage_detected"],
            reversal_and_duplicate_exposure_period=round(quarter["total_reversals_avoided"] + quarter["total_duplicates_avoided"], 2),
            critical_alerts_count=sum(alert.severity == "critical" for alert in alerts),
            score_disclaimer="Heurística operacional da janela completa mais recente; não estima probabilidade de churn. Receita em prioridade é exposição observada, não perda prevista.",
            accounts=accounts, alerts=alerts,
        )

    def simulate_commercial_tiers(
        self, req: CommercialSimulationRequest
    ) -> CommercialSimulationResponse:
        """
        Simulador Comercial de Retenção (Delta Benefícios):
        compara a tabela atual (faixa cheia / cliff em 5.000 vidas) com uma tabela
        escalonada progressiva por fatias, gerando curva completa e argumentos de CS.
        """
        rule = self.ledger.get_rule(req.cliente)
        reference_period = max(
            (note.competencia for note in self.ledger.notas if note.cliente == req.cliente),
            default=None,
        )
        if reference_period is None:
            raise ValueError(f"Não há competência de referência para {req.cliente}.")
        reference_calc = self.engine.calculate(req.cliente, reference_period, SimulationPolicy())
        real_reference_lives = int(reference_calc.billable_quantity)

        # Converte ProgressiveTierInput para TierRule
        prog_tiers: list[TierRule] = []
        prev_max = 0
        for item in req.progressive_tiers:
            prog_tiers.append(
                TierRule(
                    min_lives=prev_max + 1,
                    max_lives=item.up_to,
                    unit_price=f"{item.unit_price:.2f}",
                )
            )
            if item.up_to is not None:
                prev_max = item.up_to

        boundaries = [tier.max_lives for tier in rule.tiers if tier.max_lives]
        if not boundaries:
            raise ValueError(f"O contrato {rule.contract_id} não define fronteira de faixa para o simulador.")
        boundary = min(boundaries, key=lambda item: abs(real_reference_lives - item))
        cliff_at_boundary, _, _ = price_tiered_cliff(boundary, rule.tiers)
        cliff_after_boundary, _, _ = price_tiered_cliff(boundary + 1, rule.tiers)
        cliff_jump = q2(cliff_at_boundary - cliff_after_boundary)

        # Ponto simulado pelo usuário
        cur_cliff_tot, cur_cliff_unit, _ = price_tiered_cliff(req.simulated_lives, rule.tiers)
        prog_tot, prog_unit, prog_breakdown = price_tiered_progressive(req.simulated_lives, prog_tiers)
        monthly_delta = q2(prog_tot - cur_cliff_tot)

        # Curva adaptada à fronteira mais próxima e aos volumes real/simulado.
        low, high = max(1, boundary - 1000), boundary + 1000
        step = max(1, round((high - low) / 30))
        sample_points = set(range(low, high + 1, step))
        sample_points.update({boundary, boundary + 1, real_reference_lives, req.simulated_lives})
        sample_points.update(v for v in (boundary - 100, boundary - 50, boundary - 10,
                                         boundary + 10, boundary + 50, boundary + 100) if v >= 1)
        sample_points = sorted(sample_points)
        curve: list[CurvePoint] = []
        for lv in sample_points:
            ct, cu, _ = price_tiered_cliff(lv, rule.tiers)
            pt, pu, _ = price_tiered_progressive(lv, prog_tiers)
            curve.append(
                CurvePoint(
                    lives=lv,
                    cliff_total=float(ct),
                    cliff_unit=float(cu),
                    progressive_total=float(pt),
                    progressive_unit=float(pu),
                    difference=float(q2(pt - ct)),
                )
            )

        distance = real_reference_lives - boundary
        talking_points = [
            (
                f"No contrato atual, a fronteira mais próxima é {boundary} vidas: "
                f"{boundary} vidas custam {fmt_brl(cliff_at_boundary)} e {boundary + 1} custam {fmt_brl(cliff_after_boundary)}. "
                f"A diferença calculada é {fmt_brl(cliff_jump)}; validar interpretação contratual antes de negociar."
            ),
            (
                f"Para {req.simulated_lives:,} vidas simuladas, a tabela progressiva resulta em {fmt_brl(prog_tot)} "
                f"({fmt_brl(prog_unit)}/vida efetivo) vs. {fmt_brl(cur_cliff_tot)} no modelo atual "
                f"(diferença de {fmt_brl(monthly_delta)}/mês), eliminando 100% o efeito degrau."
            ).replace(",", "."),
            (
                "Ponto de discussão para CS + Comercial: apresentar cenários de receita e margem e confirmar com o cliente "
                "qual formato de cobrança é aceitável. A simulação não prevê churn nem confirma propensão à expansão."
            ),
        ]

        return CommercialSimulationResponse(
            cliente=req.cliente,
            reference_period=reference_period,
            current_real_lives_reference=real_reference_lives,
            boundary_lives=boundary,
            distance_to_cliff=distance,
            simulated_lives=req.simulated_lives,
            cliff_at_boundary_total=float(cliff_at_boundary),
            cliff_after_boundary_total=float(cliff_after_boundary),
            cliff_jump_amount=float(cliff_jump),
            current_cliff_total=float(cur_cliff_tot),
            current_cliff_effective_unit=float(cur_cliff_unit),
            proposed_progressive_total=float(prog_tot),
            proposed_progressive_effective_unit=float(prog_unit),
            monthly_delta_for_client=float(monthly_delta),
            progressive_breakdown=prog_breakdown,
            curve=curve,
            cs_talking_points=talking_points,
        )
