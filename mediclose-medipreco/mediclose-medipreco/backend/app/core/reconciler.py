"""Conciliação retroativa completa: Foto Atual (notas_emitidas) vs Motor Determinístico."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Optional

from app.core.billing_engine import DeterministicBillingEngine, q2
from app.core.guardrails import evaluate_guardrails
from app.core.ledger import EventLedger, get_ledger
from app.schemas.models import (
    AuditGuardrail,
    PortfolioReconciliationResponse,
    ReconciliationClientRow,
    SimulationPolicy,
)


class PortfolioReconciler:
    def __init__(
        self,
        ledger: Optional[EventLedger] = None,
        engine: Optional[DeterministicBillingEngine] = None,
    ) -> None:
        self.ledger = ledger or get_ledger()
        self.engine = engine or DeterministicBillingEngine(self.ledger)

    def _verify_snapshot_human_error(
        self, cliente: str, competencia: str
    ) -> tuple[float, bool, float, list[str], float, float]:
        """
        Reproduz a exata foto (data_processamento <= contagem_em) usada pelo financeiro
        para diferenciar erro humano de planilha de erro estrutural de regra contratual.
        """
        rule = self.ledger.get_rule(cliente)
        notas_cli = [
            n for n in self.ledger.notas if n.cliente == cliente and n.competencia == competencia
        ]
        if not notas_cli:
            return 0.0, False, 0.0, [], 0.0, 0.0

        nota_ids = sorted({n.nota_id for n in notas_cli})
        billed_qty = sum(n.quantidade for n in notas_cli)
        billed_amount = float(q2(sum(Decimal(str(n.valor_item)) for n in notas_cli)))

        # Usa o contagem_em da nota para reconstruir exatamente o que existia naquele segundo
        contagem_em = notas_cli[0].contagem_em
        snap = self.ledger.snapshot_links(
            cliente, contagem_em, clock="data_processamento", exclude_reversals=False
        )
        if rule.billing_unit == "titulares":
            verified_qty = len({ev.pessoa_id for ev in snap.values() if ev.pessoa_tipo == "titular"})
        else:
            verified_qty = len({ev.pessoa_id for ev in snap.values()})

        human_error = int(billed_qty) != int(verified_qty)
        unit = Decimal(rule.unit_price or str(notas_cli[0].valor_unitario))
        human_error_amount = float(q2(Decimal(billed_qty - verified_qty) * unit)) if human_error else 0.0

        return float(verified_qty), human_error, human_error_amount, nota_ids, float(billed_qty), billed_amount

    def reconcile_month(
        self,
        competencia: str,
        policy: Optional[SimulationPolicy] = None,
    ) -> PortfolioReconciliationResponse:
        policy = policy or SimulationPolicy()
        rows: list[ReconciliationClientRow] = []
        all_guardrails: list[AuditGuardrail] = []

        # Clientes que possuem nota nesta competência (em 2026-11 apenas Bravo é pré-paga)
        clients_in_month = sorted(
            {n.cliente for n in self.ledger.notas if n.competencia == competencia}
        )
        if not clients_in_month:
            clients_in_month = self.ledger.list_clients()

        for cliente in clients_in_month:
            rule = self.ledger.get_rule(cliente)
            calc = self.engine.calculate(cliente, competencia, policy=policy)
            (
                verified_snap_qty,
                human_error,
                human_error_amount,
                nota_ids,
                billed_qty,
                billed_amount,
            ) = self._verify_snapshot_human_error(cliente, competencia)

            delta_amount = float(q2(Decimal(str(calc.total_amount)) - Decimal(str(billed_amount))))

            if human_error:
                classification = "overbilled" if human_error_amount > 0 else "underbilled"
                root_cause = (
                    f"Erro manual na planilha ({nota_ids[0]}): cobradas {int(billed_qty)} vidas em vez de "
                    f"{int(verified_snap_qty)} {rule.billing_unit} (+R$ {human_error_amount:,.2f} indevidos) + ausência de compensação pré-paga."
                ).replace(",", "X").replace(".", ",").replace("X", ".")
            elif abs(delta_amount) < 0.05:
                classification = "ok"
                root_cause = "Faturamento aderente à regra contratual na competência."
            elif delta_amount < 0:
                classification = "overbilled"
                root_cause = self._describe_root_cause(rule.cliente, competencia, calc, delta_amount)
            else:
                classification = "underbilled"
                root_cause = self._describe_root_cause(rule.cliente, competencia, calc, delta_amount)

            g_list = evaluate_guardrails(
                ledger=self.ledger,
                rule=rule,
                competencia=competencia,
                calc=calc,
                policy=policy,
                billed_qty=billed_qty,
                billed_amount=billed_amount,
                human_error=human_error,
                human_error_amount=human_error_amount,
            )
            all_guardrails.extend(g_list)

            rows.append(
                ReconciliationClientRow(
                    cliente=cliente,
                    contract_id=rule.contract_id,
                    competencia=competencia,
                    billed_quantity=billed_qty,
                    billed_amount=billed_amount,
                    billed_notas=nota_ids,
                    snapshot_verified_quantity=verified_snap_qty,
                    human_spreadsheet_error=human_error,
                    human_error_amount=human_error_amount,
                    engine_quantity=calc.billable_quantity,
                    engine_amount=calc.total_amount,
                    delta_amount=delta_amount,
                    delta_classification=classification,
                    root_cause=root_cause,
                    calculation=calc,
                    guardrails=g_list,
                )
            )

        total_billed = float(q2(sum(Decimal(str(r.billed_amount)) for r in rows)))
        total_engine = float(q2(sum(Decimal(str(r.engine_amount)) for r in rows)))
        net_delta = float(q2(Decimal(str(total_engine)) - Decimal(str(total_billed))))
        overbilled = float(
            q2(sum(Decimal(str(abs(r.delta_amount))) for r in rows if r.delta_amount < 0))
        )
        leakage = float(
            q2(sum(Decimal(str(r.delta_amount)) for r in rows if r.delta_amount > 0))
        )
        rev_avoided = float(
            q2(sum(Decimal(str(r.calculation.reversals_avoided_amount)) for r in rows))
        )
        dup_avoided = float(
            q2(sum(Decimal(str(r.calculation.duplicate_avoided_amount)) for r in rows))
        )
        human_errors_count = sum(1 for r in rows if r.human_spreadsheet_error)

        return PortfolioReconciliationResponse(
            competencia=competencia,
            policy=policy,
            total_billed=total_billed,
            total_engine=total_engine,
            net_delta=net_delta,
            total_overbilled_detected=overbilled,
            total_revenue_leakage_detected=leakage,
            total_reversals_avoided=rev_avoided,
            total_duplicates_avoided=dup_avoided,
            human_errors_count=human_errors_count,
            rows=rows,
            guardrails=all_guardrails,
        )

    def reconcile_quarter(
        self, policy: Optional[SimulationPolicy] = None
    ) -> dict:
        """Consolida as três competências mais recentes com notas para toda a carteira.

        Se não houver três competências completas, usa as competências disponíveis
        mais recentes. Assim a janela acompanha os dados, sem datas do case no código.
        """
        policy = policy or SimulationPolicy()
        all_clients = set(self.ledger.list_clients())
        months_by_client: dict[str, set[str]] = {}
        for nota in self.ledger.notas:
            months_by_client.setdefault(nota.competencia, set()).add(nota.cliente)
        complete_months = sorted(
            month for month, clients in months_by_client.items() if clients >= all_clients
        )
        months = complete_months[-3:]
        if not months:
            months = sorted(months_by_client)[-3:]
        if not months:
            raise ValueError("Não há competências com notas para reconciliar.")
        monthly = [self.reconcile_month(m, policy=policy) for m in months]
        return {
            "competencias": months,
            "total_billed": round(sum(m.total_billed for m in monthly), 2),
            "total_engine": round(sum(m.total_engine for m in monthly), 2),
            "net_delta": round(sum(m.net_delta for m in monthly), 2),
            "total_overbilled_detected": round(sum(m.total_overbilled_detected for m in monthly), 2),
            "total_revenue_leakage_detected": round(sum(m.total_revenue_leakage_detected for m in monthly), 2),
            "total_reversals_avoided": round(sum(m.total_reversals_avoided for m in monthly), 2),
            "total_duplicates_avoided": round(sum(m.total_duplicates_avoided for m in monthly), 2),
            "human_errors_count": sum(m.human_errors_count for m in monthly),
            "monthly": monthly,
        }

    @staticmethod
    def _describe_root_cause(
        cliente: str, competencia: str, calc, delta_amount: float
    ) -> str:
        if calc.counting_method == "active_any_day":
            if delta_amount < 0:
                return (
                    "Foto do dia 25/26 caiu abaixo de 5.000 vidas (R$ 10/vida); pela Cláusula 7.2 (≥1 dia ativo), "
                    f"foram {int(calc.billable_quantity)} vidas na faixa de R$ 9/vida."
                )
            return (
                f"Cláusula 7.2 (≥1 dia ativo no mês) apura {int(calc.billable_quantity)} vidas únicas, acima da foto pontual do dia 26."
            )
        if calc.counting_method == "monthly_peak":
            return (
                f"Cláusula 6.2 (pico do mês em {calc.peak_date}) apura {int(calc.billable_quantity)} vidas únicas, "
                "recuperando receita perdida pela foto do dia 26."
            )
        if calc.counting_method == "pro_rata_day":
            return (
                "Foto inteira do dia 26 ignorou a Cláusula 4.2 (pró-rata dia sobre admissões e desligamentos intra-mês)."
            )
        if calc.minimum_applied:
            return (
                f"Desligamentos retroativos derrubaram a base real para {int(calc.raw_quantity)} vidas em 26/10, "
                f"acionando o mínimo garantido de {int(calc.billable_quantity)} vidas."
            )
        if calc.trueup_amount != 0:
            val_fmt = f"{calc.trueup_amount:+,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            return (
                f"Aplicação da Cláusula 4.4 (compensação pré-paga de R$ {val_fmt} omitida no processo atual)."
            )
        return (
            "Diferença temporal entre data_informada (desligamentos/admissões reais) e data_processamento da carga semanal/mensal."
        )
