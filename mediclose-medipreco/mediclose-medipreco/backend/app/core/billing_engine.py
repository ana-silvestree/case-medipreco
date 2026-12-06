"""Motor determinístico modular de faturamento (precisão Decimal, zero heurística)."""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from app.core.ledger import EventLedger, get_ledger
from app.schemas.models import (
    BillingCalculationResult,
    ContractRuleSpec,
    FormulaStep,
    InvoiceLineItem,
    SimulationPolicy,
    TierRule,
)

TWO_PLACES = Decimal("0.01")


def q2(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def fmt_brl(value: Decimal | float) -> str:
    d = q2(Decimal(str(value)))
    s = f"{d:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def prev_month(competencia: str) -> str:
    y, m = map(int, competencia.split("-"))
    if m == 1:
        return f"{y - 1}-12"
    return f"{y}-{m - 1:02d}"


def cutoff_date_for_month(competencia: str, cutoff_day: int, adjust_weekend: bool = True) -> str:
    y, m = map(int, competencia.split("-"))
    ndays = calendar.monthrange(y, m)[1]
    d = date(y, m, min(cutoff_day, ndays))
    if adjust_weekend:
        while d.weekday() >= 5:  # Sábado(5) ou Domingo(6) -> sexta anterior
            d -= timedelta(days=1)
    return d.isoformat()


def hamilton_apportion(total_amount: Decimal, weights: dict[str, int]) -> dict[str, Decimal]:
    """
    Rateio proporcional pelo método do maior resto (Hamilton) em centavos inteiros.
    Garante que a soma exata das parcelas seja 100% igual ao total_amount (erro = R$ 0,00).
    """
    total_cents = int((q2(total_amount) * 100).to_integral_value(rounding=ROUND_HALF_UP))
    total_weight = sum(weights.values())
    if total_weight <= 0 or not weights:
        return {k: Decimal("0.00") for k in weights}

    exact: dict[str, Decimal] = {}
    floors: dict[str, int] = {}
    remainders: list[tuple[Decimal, str]] = []

    for key, w in weights.items():
        share = (Decimal(total_cents) * Decimal(w)) / Decimal(total_weight)
        fl = int(share)
        floors[key] = fl
        exact[key] = share
        remainders.append((share - Decimal(fl), key))

    leftover = total_cents - sum(floors.values())
    remainders.sort(key=lambda item: (-item[0], item[1]))
    for i in range(leftover):
        floors[remainders[i][1]] += 1

    return {k: (Decimal(v) / Decimal(100)).quantize(TWO_PLACES) for k, v in floors.items()}


def price_tiered_cliff(quantity: int, tiers: list[TierRule]) -> tuple[Decimal, Decimal, str]:
    """Tabela escalonada em faixa cheia (todo o volume paga o valor da faixa atingida)."""
    chosen = tiers[-1]
    for t in tiers:
        if quantity >= t.min_lives and (t.max_lives is None or quantity <= t.max_lives):
            chosen = t
            break
    unit = Decimal(chosen.unit_price)
    total = q2(Decimal(quantity) * unit)
    max_lbl = f"{chosen.max_lives:,}".replace(",", ".") if chosen.max_lives else "∞"
    faixa_lbl = f"Faixa {chosen.min_lives:,} a {max_lbl}".replace(",", ".")
    return total, unit, faixa_lbl


def price_tiered_progressive(quantity: int, tiers: list[TierRule]) -> tuple[Decimal, Decimal, list[dict]]:
    """Tabela escalonada progressiva (cada fatia de vidas paga o preço da sua faixa)."""
    remaining = quantity
    total = Decimal("0.00")
    breakdown: list[dict] = []
    prev_cap = 0

    for t in tiers:
        if remaining <= 0:
            break
        cap = t.max_lives if t.max_lives is not None else quantity
        band_capacity = max(0, cap - prev_cap) if t.max_lives is not None else remaining
        in_band = min(remaining, band_capacity)
        unit = Decimal(t.unit_price)
        sub = q2(Decimal(in_band) * unit)
        total += sub
        breakdown.append(
            {
                "faixa": f"{prev_cap + 1} a {t.max_lives or '∞'}",
                "vidas": in_band,
                "valor_unitario": float(unit),
                "subtotal": float(sub),
            }
        )
        remaining -= in_band
        if t.max_lives is not None:
            prev_cap = t.max_lives

    eff_unit = q2(total / Decimal(quantity)) if quantity > 0 else Decimal("0.00")
    return q2(total), eff_unit, breakdown


class DeterministicBillingEngine:
    """
    Motor de faturamento 100% determinístico e declarativo.
    Nenhuma regra é hardcoded por nome de cliente — tudo é dirigido por ContractRuleSpec + SimulationPolicy.
    """

    def __init__(self, ledger: Optional[EventLedger] = None) -> None:
        self.ledger = ledger or get_ledger()

    def calculate(
        self,
        cliente: str,
        competencia: str,
        policy: Optional[SimulationPolicy] = None,
        rule_override: Optional[ContractRuleSpec] = None,
    ) -> BillingCalculationResult:
        policy = policy or SimulationPolicy()
        rule = rule_override or self.ledger.get_rule(cliente)

        clock = policy.date_clock
        exit_inclusive = (
            policy.pro_rata_exit_inclusive
            if policy.pro_rata_exit_inclusive is not None
            else rule.pro_rata_exit_inclusive
        )
        pro_rata_denom = policy.pro_rata_denominator or rule.pro_rata_denominator
        trueup_metric = policy.prepaid_trueup_metric or rule.prepaid_trueup_metric
        apportionment_basis = policy.apportionment_basis or rule.apportionment_basis
        pricing_model = policy.override_pricing_model or rule.pricing_model

        # Constrói vídeo diário da competência
        video = self.ledger.build_monthly_video(
            cliente=cliente,
            competencia=competencia,
            clock=clock,
            exclude_reversals=policy.exclude_operational_reversals,
            exit_inclusive=exit_inclusive if rule.counting_method == "pro_rata_day" else False,
        )
        daily_series = video["daily_series"]
        ndays = video["ndays"]

        # Calcula quantidade de estornos isolados nesta competência
        _, reversals_in_month = self.ledger.get_reversals_for_month(cliente, competencia)
        reversals_excluded = reversals_in_month if policy.exclude_operational_reversals else 0

        # Também checa sobreposição multi-CNPJ em data_processamento para transparência de auditoria
        video_proc = (
            video
            if clock == "data_processamento"
            else self.ledger.build_monthly_video(
                cliente=cliente,
                competencia=competencia,
                clock="data_processamento",
                exclude_reversals=policy.exclude_operational_reversals,
            )
        )
        proc_max_vinc = max((d.active_vinculos for d in video_proc["daily_series"]), default=0)
        proc_max_vidas = max((d.active_vidas for d in video_proc["daily_series"]), default=0)
        duplicate_links_gap = max(0, proc_max_vinc - proc_max_vidas)

        trace: list[FormulaStep] = []
        policy_notes: list[str] = []
        invoices: list[InvoiceLineItem] = []

        step_idx = 1

        def add_step(label: str, value: str, detail: str) -> None:
            nonlocal step_idx
            trace.append(FormulaStep(step=step_idx, label=label, value=value, detail=detail))
            step_idx += 1

        # Tomador padrão (empresa única ou matriz)
        default_cnpj = rule.billing_cnpj or rule.cnpjs[0]
        default_tomador = self.ledger.empresas_by_cnpj[default_cnpj]["razao_social"]

        add_step(
            "Contrato e relógio temporal",
            f"{rule.contract_id} · {clock}",
            f"{rule.clause_ref} — unidade: {rule.billing_unit}; método: {rule.counting_method}; precificação: {pricing_model}.",
        )

        if reversals_excluded > 0:
            add_step(
                "Isolamento de estorno operacional",
                f"-{reversals_excluded} vidas",
                "Lote de carga errada revertido pelo suporte_medipreco foi classificado como estorno operacional e excluído da base faturável.",
            )
            policy_notes.append(
                f"{reversals_excluded} vidas de carga errada revertida pelo suporte foram isoladas do faturamento."
            )

        billable_qty = Decimal("0")
        raw_qty = Decimal("0")
        total_amount = Decimal("0.00")
        peak_date: Optional[str] = None
        minimum_applied = False
        trueup_amount = Decimal("0.00")
        reversals_avoided_amount = Decimal("0.00")
        duplicate_avoided_amount = Decimal("0.00")

        # ------------------------------------------------------------------
        # CASO 1: PRÉ-PAGO COM COMPENSAÇÃO (ex.: Bravo Tecnologia)
        # ------------------------------------------------------------------
        if rule.payment_timing == "prepaid_with_trueup":
            prev_comp = prev_month(competencia)
            prepaid_cutoff = cutoff_date_for_month(
                prev_comp,
                rule.cutoff_day,
                adjust_weekend=(clock == "data_processamento"),
            )
            # Para pré-pago, a foto de emissão acontece no dia 26 do mês anterior
            prepaid_snap = self.ledger.snapshot_links(
                cliente,
                prepaid_cutoff,
                clock=clock,
                exclude_reversals=policy.exclude_operational_reversals,
            )
            if rule.billing_unit == "titulares":
                unique_ids = {ev.pessoa_id for ev in prepaid_snap.values() if ev.pessoa_tipo == "titular"}
            else:
                unique_ids = {ev.pessoa_id for ev in prepaid_snap.values()}

            prepaid_qty = Decimal(len(unique_ids))
            unit = Decimal(rule.unit_price or "0")
            prepaid_val = q2(prepaid_qty * unit)

            add_step(
                f"Apuração antecipada ({prepaid_cutoff})",
                f"{int(prepaid_qty)} {rule.billing_unit}",
                f"Mensalidade antecipada da competência {competencia} pela base ativa em {prepaid_cutoff} × {fmt_brl(unit)} = {fmt_brl(prepaid_val)}.",
            )

            invoices.append(
                InvoiceLineItem(
                    tomador=default_tomador,
                    cnpj_tomador=default_cnpj,
                    item=f"Mensalidade Antecipada ({competencia})",
                    base_calculo=rule.billing_unit,
                    quantidade=float(prepaid_qty),
                    valor_unitario=float(unit),
                    valor_item=float(prepaid_val),
                    tipo_linha="mensalidade",
                    observacao=f"Base ativa em {prepaid_cutoff} ({rule.clause_ref})",
                )
            )

            raw_qty = prepaid_qty
            billable_qty = prepaid_qty
            total_amount = prepaid_val

            # Compensação da competência anterior (Cláusula 4.4), a partir de 2026-09
            if policy.include_prepaid_trueup and prev_comp >= "2026-08":
                # Quanto deveria ter sido antecipado para prev_comp (posição no dia 26 de prev(prev_comp))
                prev_prev_comp = prev_month(prev_comp)
                prev_prepaid_cutoff = cutoff_date_for_month(
                    prev_prev_comp,
                    rule.cutoff_day,
                    adjust_weekend=(clock == "data_processamento"),
                )
                prev_prepaid_snap = self.ledger.snapshot_links(
                    cliente,
                    prev_prepaid_cutoff,
                    clock=clock,
                    exclude_reversals=policy.exclude_operational_reversals,
                )
                if rule.billing_unit == "titulares":
                    prev_antecipado_qty = Decimal(
                        len({ev.pessoa_id for ev in prev_prepaid_snap.values() if ev.pessoa_tipo == "titular"})
                    )
                else:
                    prev_antecipado_qty = Decimal(len({ev.pessoa_id for ev in prev_prepaid_snap.values()}))

                # Efetivamente ativos na competência anterior (prev_comp) segundo trueup_metric
                prev_video = self.ledger.build_monthly_video(
                    cliente=cliente,
                    competencia=prev_comp,
                    clock=clock,
                    exclude_reversals=policy.exclude_operational_reversals,
                )
                prev_series = prev_video["daily_series"]
                if trueup_metric == "snapshot_day_26":
                    d_idx = min(rule.cutoff_day, prev_video["ndays"]) - 1
                    actual_prev = Decimal(
                        prev_series[d_idx].active_titulares
                        if rule.billing_unit == "titulares"
                        else prev_series[d_idx].active_vidas
                    )
                    metric_label = f"posição dia {rule.cutoff_day} de {prev_comp}"
                elif trueup_metric == "daily_average":
                    pdays = (
                        prev_video["person_days_titulares"]
                        if rule.billing_unit == "titulares"
                        else prev_video["person_days_vidas"]
                    )
                    actual_prev = q2(Decimal(pdays) / Decimal(prev_video["ndays"]))
                    metric_label = f"média diária (pró-rata) de {prev_comp}"
                else:
                    actual_prev = Decimal(
                        prev_video["any_day_titulares"]
                        if rule.billing_unit == "titulares"
                        else prev_video["any_day_vidas"]
                    )
                    metric_label = f"ativos por ≥1 dia em {prev_comp}"

                diff_qty = actual_prev - prev_antecipado_qty
                trueup_amount = q2(diff_qty * unit)
                total_amount = q2(total_amount + trueup_amount)

                add_step(
                    f"Compensação pré-paga de {prev_comp} (Cláusula 4.4)",
                    f"{diff_qty:+.2f} {rule.billing_unit} ({fmt_brl(trueup_amount)})",
                    f"Efetivo em {prev_comp} ({metric_label}): {actual_prev} vs. antecipado devido ({prev_antecipado_qty}) = ajuste de {fmt_brl(trueup_amount)}.",
                )

                invoices.append(
                    InvoiceLineItem(
                        tomador=default_tomador,
                        cnpj_tomador=default_cnpj,
                        item=f"Compensação Competência {prev_comp} ({'Débito' if trueup_amount >= 0 else 'Crédito'})",
                        base_calculo=rule.billing_unit,
                        quantidade=float(diff_qty),
                        valor_unitario=float(unit),
                        valor_item=float(trueup_amount),
                        tipo_linha="compensacao_prepago",
                        observacao=f"True-up ({metric_label}): efetivo {actual_prev} vs antecipado {prev_antecipado_qty}",
                    )
                )

        # ------------------------------------------------------------------
        # CASO 2: POSIÇÃO EM DATA DE CORTE (ex.: Aurora multi-plano, Estrela mínimo)
        # ------------------------------------------------------------------
        elif rule.counting_method == "snapshot_day":
            # Quando clock == data_processamento e dia 26 é fim de semana, usa dia útil anterior (espelhando prática real)
            snap_date = cutoff_date_for_month(
                competencia,
                rule.cutoff_day,
                adjust_weekend=(clock == "data_processamento"),
            )
            snap_links = self.ledger.snapshot_links(
                cliente,
                snap_date,
                clock=clock,
                exclude_reversals=policy.exclude_operational_reversals,
            )

            # Deduplicação por pessoa_id se ativa
            if policy.deduplicate_across_cnpjs:
                records = list({ev.pessoa_id: ev for ev in snap_links.values()}.values())
            else:
                records = list(snap_links.values())

            if rule.billing_unit == "titulares":
                records = [ev for ev in records if ev.pessoa_tipo == "titular"]

            raw_qty = Decimal(len(records))

            if pricing_model == "by_plan":
                counts_by_plan: dict[str, int] = {}
                for ev in records:
                    counts_by_plan[ev.plano] = counts_by_plan.get(ev.plano, 0) + 1

                total_amount = Decimal("0.00")
                for plan_name in sorted(rule.plan_prices.keys()):
                    cnt = counts_by_plan.get(plan_name, 0)
                    up = Decimal(rule.plan_prices[plan_name])
                    sub = q2(Decimal(cnt) * up)
                    total_amount += sub
                    invoices.append(
                        InvoiceLineItem(
                            tomador=default_tomador,
                            cnpj_tomador=default_cnpj,
                            item=f"Mensalidade Plano {plan_name}",
                            base_calculo=rule.billing_unit,
                            quantidade=float(cnt),
                            valor_unitario=float(up),
                            valor_item=float(sub),
                            tipo_linha="mensalidade",
                            observacao=f"Posição em {snap_date} ({clock})",
                        )
                    )
                billable_qty = raw_qty
                plan_desc = ", ".join(
                    f"{p}: {counts_by_plan.get(p, 0)} × {fmt_brl(Decimal(rule.plan_prices[p]))}"
                    for p in sorted(rule.plan_prices.keys())
                )
                add_step(
                    f"Posição por plano em {snap_date}",
                    f"{int(raw_qty)} {rule.billing_unit}",
                    f"{plan_desc} → Total {fmt_brl(total_amount)}.",
                )
            else:
                unit = Decimal(rule.unit_price or "0")
                billable_qty = raw_qty
                if rule.minimum_lives is not None and raw_qty < Decimal(rule.minimum_lives):
                    minimum_applied = True
                    billable_qty = Decimal(rule.minimum_lives)
                    policy_notes.append(
                        f"Base real ({int(raw_qty)} vidas) ficou abaixo do mínimo garantido ({rule.minimum_lives} vidas); faturado pelo piso contratual."
                    )

                total_amount = q2(billable_qty * unit)
                add_step(
                    f"Posição consolidada em {snap_date}",
                    f"{int(raw_qty)} vidas reais → {int(billable_qty)} faturáveis",
                    (
                        f"Matriz + Filial somaram {int(raw_qty)} vidas em {snap_date}. "
                        + (
                            f"Acionado piso mínimo garantido de {rule.minimum_lives} vidas ({fmt_brl(total_amount)})."
                            if minimum_applied
                            else f"Acima do mínimo garantido ({rule.minimum_lives or 0}); {int(billable_qty)} × {fmt_brl(unit)} = {fmt_brl(total_amount)}."
                        )
                    ),
                )

                invoices.append(
                    InvoiceLineItem(
                        tomador=default_tomador,
                        cnpj_tomador=default_cnpj,
                        item="Mensalidade (Mínimo Garantido)" if minimum_applied else "Mensalidade",
                        base_calculo=rule.billing_unit,
                        quantidade=float(billable_qty),
                        valor_unitario=float(unit),
                        valor_item=float(total_amount),
                        tipo_linha="minimo_garantido" if minimum_applied else "mensalidade",
                        observacao=(
                            f"Base real {int(raw_qty)} vidas em {snap_date}; aplicado mínimo contratual de {rule.minimum_lives} vidas (única NF contra matriz)"
                            if minimum_applied
                            else f"Posição consolidada em {snap_date} (única NF contra matriz)"
                        ),
                    )
                )

        # ------------------------------------------------------------------
        # CASO 3: ATIVO POR AO MENOS 1 DIA NO MÊS (ex.: Delta tabela escalonada)
        # ------------------------------------------------------------------
        elif rule.counting_method == "active_any_day":
            raw_qty = Decimal(
                video["any_day_titulares"] if rule.billing_unit == "titulares" else video["any_day_vidas"]
            )
            billable_qty = raw_qty

            if pricing_model == "tiered_progressive":
                total_amount, eff_unit, breakdown = price_tiered_progressive(int(billable_qty), rule.tiers)
                tier_desc = " + ".join(
                    f"{b['vidas']}×R${b['valor_unitario']:.2f}" for b in breakdown
                )
                add_step(
                    "Vidas únicas ativas ≥ 1 dia no mês (Cláusula 7.2)",
                    f"{int(billable_qty)} vidas",
                    f"Tabela escalonada progressiva (simulação): {tier_desc} = {fmt_brl(total_amount)} (preço efetivo {fmt_brl(eff_unit)}/vida).",
                )
                invoices.append(
                    InvoiceLineItem(
                        tomador=default_tomador,
                        cnpj_tomador=default_cnpj,
                        item="Mensalidade (Tabela Progressiva Simulada)",
                        base_calculo=rule.billing_unit,
                        quantidade=float(billable_qty),
                        valor_unitario=float(eff_unit),
                        valor_item=float(total_amount),
                        tipo_linha="mensalidade",
                        observacao=tier_desc,
                    )
                )
            elif pricing_model == "tiered_cliff":
                total_amount, unit, faixa_lbl = price_tiered_cliff(int(billable_qty), rule.tiers)
                add_step(
                    "Vidas únicas ativas ≥ 1 dia no mês (Cláusula 7.2)",
                    f"{int(billable_qty)} vidas → {fmt_brl(unit)}/vida",
                    f"Enquadramento em {faixa_lbl}: {int(billable_qty)} × {fmt_brl(unit)} = {fmt_brl(total_amount)}.",
                )
                invoices.append(
                    InvoiceLineItem(
                        tomador=default_tomador,
                        cnpj_tomador=default_cnpj,
                        item=f"Mensalidade ({faixa_lbl})",
                        base_calculo=rule.billing_unit,
                        quantidade=float(billable_qty),
                        valor_unitario=float(unit),
                        valor_item=float(total_amount),
                        tipo_linha="mensalidade",
                        observacao=f"Regra ≥1 dia ativo no mês ({clock}); {faixa_lbl}",
                    )
                )
                if reversals_excluded > 0:
                    reversals_avoided_amount = q2(Decimal(reversals_excluded) * unit)
            else:
                unit = Decimal(rule.unit_price or "0")
                total_amount = q2(billable_qty * unit)
                invoices.append(
                    InvoiceLineItem(
                        tomador=default_tomador,
                        cnpj_tomador=default_cnpj,
                        item="Mensalidade",
                        base_calculo=rule.billing_unit,
                        quantidade=float(billable_qty),
                        valor_unitario=float(unit),
                        valor_item=float(total_amount),
                        tipo_linha="mensalidade",
                    )
                )

        # ------------------------------------------------------------------
        # CASO 4: PRÓ-RATA DIA (ex.: Faro Serviços)
        # ------------------------------------------------------------------
        elif rule.counting_method == "pro_rata_day":
            pdays = (
                video["person_days_titulares"]
                if rule.billing_unit == "titulares"
                else video["person_days_vidas"]
            )
            denom = 30 if pro_rata_denom == "commercial_30" else ndays
            unit = Decimal(rule.unit_price or "0")
            raw_qty = Decimal(pdays) / Decimal(denom)
            billable_qty = raw_qty.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            total_amount = q2((Decimal(pdays) * unit) / Decimal(denom))

            conv_lbl = "inclusivo dia de saída" if exit_inclusive else "exclusivo dia de saída"
            add_step(
                "Apuração de dias-vida ativos no mês (Pró-Rata Dia)",
                f"{pdays} dias-vida / {denom} dias = {billable_qty} vidas-eq.",
                f"Convenção: {conv_lbl}, divisor={denom} dias ({pro_rata_denom}). Fórmula: ({pdays} / {denom}) × {fmt_brl(unit)} = {fmt_brl(total_amount)}.",
            )

            invoices.append(
                InvoiceLineItem(
                    tomador=default_tomador,
                    cnpj_tomador=default_cnpj,
                    item="Mensalidade Pró-Rata Dia",
                    base_calculo=rule.billing_unit,
                    quantidade=float(billable_qty),
                    valor_unitario=float(unit),
                    valor_item=float(total_amount),
                    tipo_linha="mensalidade",
                    observacao=f"{pdays} dias-vida / {denom} dias ({conv_lbl})",
                )
            )

        # ------------------------------------------------------------------
        # CASO 5: PICO MÁXIMO DIÁRIO + RATEIO MULTI-CNPJ (ex.: Grupo Cedro)
        # ------------------------------------------------------------------
        elif rule.counting_method == "monthly_peak":
            if policy.deduplicate_across_cnpjs:
                peak_point = max(
                    daily_series,
                    key=lambda d: (
                        d.active_titulares if rule.billing_unit == "titulares" else d.active_vidas,
                        d.date,
                    ),
                )
                peak_val = (
                    peak_point.active_titulares
                    if rule.billing_unit == "titulares"
                    else peak_point.active_vidas
                )
                dedup_note = "deduplicado por pessoa_id no nível do grupo"
            else:
                peak_point = max(daily_series, key=lambda d: (d.active_vinculos, d.date))
                peak_val = peak_point.active_vinculos
                dedup_note = "SEM deduplicação multi-CNPJ (contagem bruta de vínculos)"

            peak_date = peak_point.date
            raw_qty = Decimal(peak_val)
            billable_qty = raw_qty
            unit = Decimal(rule.unit_price or "0")
            total_amount = q2(billable_qty * unit)

            if duplicate_links_gap > 0 and policy.deduplicate_across_cnpjs:
                duplicate_avoided_amount = q2(Decimal(duplicate_links_gap) * unit)
                policy_notes.append(
                    f"Deduplicação multi-CNPJ evitou {duplicate_links_gap} vidas duplicadas durante transferências assíncronas ({fmt_brl(duplicate_avoided_amount)})."
                )

            add_step(
                f"Pico máximo diário do mês ({peak_date})",
                f"{int(billable_qty)} vidas ({fmt_brl(total_amount)})",
                f"Maior patamar diário ({dedup_note}): {int(billable_qty)} × {fmt_brl(unit)} = {fmt_brl(total_amount)}.",
            )

            if rule.invoice_splitting == "proportional_per_cnpj" and len(rule.cnpjs) > 1:
                # Define pesos do rateio conforme critério selecionado
                if apportionment_basis == "peak_day":
                    weights = {c: peak_point.by_cnpj.get(c, 0) for c in rule.cnpjs}
                    basis_lbl = f"proporção no dia do pico ({peak_date})"
                elif apportionment_basis == "last_day":
                    last_pt = daily_series[-1]
                    weights = {c: last_pt.by_cnpj.get(c, 0) for c in rule.cnpjs}
                    basis_lbl = f"proporção no último dia do mês ({last_pt.date})"
                else:
                    weights = {c: video["person_days_by_cnpj"].get(c, 0) for c in rule.cnpjs}
                    basis_lbl = "proporção de dias-vida de cada empresa no mês"

                total_w = sum(weights.values()) or 1
                apportioned = hamilton_apportion(total_amount, weights)

                add_step(
                    f"Rateio proporcional em {len(rule.cnpjs)} NFs (Hamilton)",
                    f"Soma exata = {fmt_brl(sum(apportioned.values()))}",
                    f"Critério: {basis_lbl}. Arredondamento pelo método do maior resto (erro de centavos = R$ 0,00).",
                )

                for cnpj in rule.cnpjs:
                    raz = self.ledger.empresas_by_cnpj[cnpj]["razao_social"]
                    w = weights[cnpj]
                    pct = (Decimal(w) / Decimal(total_w)) * Decimal(100)
                    val_cnpj = apportioned[cnpj]
                    eq_vidas = q2(val_cnpj / unit) if unit > 0 else Decimal("0.00")
                    invoices.append(
                        InvoiceLineItem(
                            tomador=raz,
                            cnpj_tomador=cnpj,
                            item="Mensalidade (Rateio Proporcional do Grupo)",
                            base_calculo=rule.billing_unit,
                            quantidade=float(eq_vidas),
                            valor_unitario=float(unit),
                            valor_item=float(val_cnpj),
                            tipo_linha="rateio_cnpj",
                            observacao=f"Participação: {pct:.2f}% ({basis_lbl})",
                        )
                    )
            else:
                invoices.append(
                    InvoiceLineItem(
                        tomador=default_tomador,
                        cnpj_tomador=default_cnpj,
                        item="Mensalidade (Pico Mensal)",
                        base_calculo=rule.billing_unit,
                        quantidade=float(billable_qty),
                        valor_unitario=float(unit),
                        valor_item=float(total_amount),
                        tipo_linha="mensalidade",
                        observacao=f"Pico em {peak_date}",
                    )
                )

        eff_unit_final = (
            float(q2(total_amount / billable_qty)) if billable_qty > 0 else 0.0
        )

        return BillingCalculationResult(
            cliente=cliente,
            contract_id=rule.contract_id,
            competencia=competencia,
            clause_ref=rule.clause_ref,
            clock_used=clock,
            counting_method=rule.counting_method,
            billing_unit=rule.billing_unit,
            pricing_model=pricing_model,
            billable_quantity=float(billable_qty),
            raw_quantity=float(raw_qty),
            total_amount=float(q2(total_amount)),
            effective_unit_price=eff_unit_final,
            invoices=invoices,
            formula_trace=trace,
            daily_series=daily_series,
            peak_date=peak_date,
            minimum_applied=minimum_applied,
            reversals_excluded_count=reversals_excluded,
            reversals_avoided_amount=float(reversals_avoided_amount),
            duplicate_links_prevented=duplicate_links_gap if policy.deduplicate_across_cnpjs else 0,
            duplicate_avoided_amount=float(duplicate_avoided_amount),
            trueup_amount=float(trueup_amount),
            policy_notes=policy_notes,
        )
