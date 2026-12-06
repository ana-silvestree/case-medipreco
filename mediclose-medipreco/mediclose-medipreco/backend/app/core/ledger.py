"""Event Ledger bitemporal — reconstrói o 'vídeo' diário a partir de base.sqlite."""
from __future__ import annotations

import calendar
import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Optional

from app.config import DB_PATH, RULES_PATH
from app.schemas.models import (
    ContractRuleSpec,
    DailyPoint,
    DateDiffPerson,
    DateDiffResult,
    IssuedInvoiceItem,
)


@dataclass(frozen=True)
class EventRow:
    evento_id: int
    pessoa_id: str
    cnpj: str
    cliente: str
    razao_social: str
    pessoa_tipo: str  # "titular" | "dependente"
    titular_id: Optional[str]
    tipo_evento: str  # "entrada" | "saida" | "troca_plano"
    plano: str
    data_processamento: str
    proc_date: str
    data_informada: str
    origem: str


@dataclass(frozen=True)
class ReversalInfo:
    cliente: str
    competencia: str
    event_ids: frozenset[int]
    people_count: int
    entrada_date: str
    saida_date: str
    origem_estorno: str


class EventLedger:
    """Camada somente leitura sobre base.sqlite + regras declarativas de contratos."""

    def __init__(self, db_path: Path = DB_PATH, rules_path: Path = RULES_PATH) -> None:
        self.db_path = db_path
        self.rules_path = rules_path
        self.empresas_by_cnpj: dict[str, dict] = {}
        self.cnpjs_by_cliente: dict[str, list[str]] = defaultdict(list)
        self.events_by_cliente: dict[str, list[EventRow]] = defaultdict(list)
        self.notas: list[IssuedInvoiceItem] = []
        self.rules_by_cliente: dict[str, ContractRuleSpec] = {}
        self.reversals_by_cliente: dict[str, list[ReversalInfo]] = defaultdict(list)
        self.reversal_event_ids: set[int] = set()
        self.total_pessoas: int = 0
        self.active_lives_today: int = 0
        self.active_by_cliente_today: dict[str, dict[str, int]] = {}
        self._video_cache: dict[tuple, dict] = {}
        self._snapshot_cache: dict[tuple, dict[tuple[str, str], EventRow]] = {}
        self._load()

    def _load(self) -> None:
        # Carrega regras contratuais declarativas
        raw_rules = json.loads(self.rules_path.read_text(encoding="utf-8"))
        for r in raw_rules:
            spec = ContractRuleSpec.model_validate(r)
            self.rules_by_cliente[spec.cliente] = spec

        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            for row in conn.execute("SELECT cnpj, razao_social, cliente FROM empresas ORDER BY cliente, cnpj"):
                d = dict(row)
                self.empresas_by_cnpj[d["cnpj"]] = d
                self.cnpjs_by_cliente[d["cliente"]].append(d["cnpj"])

            self.total_pessoas = conn.execute("SELECT COUNT(*) FROM pessoas").fetchone()[0]
            self.active_lives_today = conn.execute(
                "SELECT COUNT(DISTINCT pessoa_id) FROM vinculos WHERE ativo = 1"
            ).fetchone()[0]

            for row in conn.execute(
                """
                SELECT emp.cliente,
                       COUNT(DISTINCT v.pessoa_id) AS vidas,
                       COUNT(DISTINCT CASE WHEN p.tipo = 'titular' THEN v.pessoa_id END) AS titulares
                FROM vinculos v
                JOIN empresas emp ON v.cnpj = emp.cnpj
                JOIN pessoas p ON v.pessoa_id = p.pessoa_id
                WHERE v.ativo = 1
                GROUP BY emp.cliente
                """
            ):
                self.active_by_cliente_today[row["cliente"]] = {
                    "vidas": int(row["vidas"]),
                    "titulares": int(row["titulares"]),
                }

            ev_rows = conn.execute(
                """
                SELECT e.evento_id, e.pessoa_id, e.cnpj, emp.cliente, emp.razao_social,
                       p.tipo AS pessoa_tipo, p.titular_id,
                       e.tipo_evento, e.plano, e.data_processamento, e.data_informada, e.origem
                FROM eventos e
                JOIN empresas emp ON e.cnpj = emp.cnpj
                JOIN pessoas p ON e.pessoa_id = p.pessoa_id
                ORDER BY e.data_processamento, e.evento_id
                """
            ).fetchall()

            for r in ev_rows:
                ev = EventRow(
                    evento_id=int(r["evento_id"]),
                    pessoa_id=r["pessoa_id"],
                    cnpj=r["cnpj"],
                    cliente=r["cliente"],
                    razao_social=r["razao_social"],
                    pessoa_tipo=r["pessoa_tipo"],
                    titular_id=r["titular_id"],
                    tipo_evento=r["tipo_evento"],
                    plano=r["plano"],
                    data_processamento=r["data_processamento"],
                    proc_date=r["data_processamento"][:10],
                    data_informada=r["data_informada"],
                    origem=r["origem"],
                )
                self.events_by_cliente[ev.cliente].append(ev)

            for r in conn.execute("SELECT * FROM notas_emitidas ORDER BY competencia, nota_id, item"):
                self.notas.append(
                    IssuedInvoiceItem(
                        nota_id=r["nota_id"],
                        cliente=r["cliente"],
                        tomador=r["tomador"],
                        cnpj_tomador=r["cnpj_tomador"],
                        competencia=r["competencia"],
                        data_emissao=r["data_emissao"],
                        contagem_em=r["contagem_em"],
                        item=r["item"],
                        base_calculo=r["base_calculo"],
                        quantidade=int(r["quantidade"]),
                        valor_unitario=float(r["valor_unitario"]),
                        valor_item=float(r["valor_item"]),
                        observacao=r["observacao"],
                    )
                )
        finally:
            conn.close()

        self._detect_operational_reversals()

    def _detect_operational_reversals(self) -> None:
        """
        Detecta deterministicamente lotes de estorno operacional:
        saídas com origem='suporte_medipreco' que revertem integralmente entradas
        de um lote anterior para pessoas sem outro histórico fora desse par.
        """
        for cliente, events in self.events_by_cliente.items():
            support_exits = [
                e for e in events if e.origem == "suporte_medipreco" and e.tipo_evento == "saida"
            ]
            if not support_exits:
                continue

            by_person: dict[str, list[EventRow]] = defaultdict(list)
            for e in events:
                by_person[e.pessoa_id].append(e)

            # Agrupa estornos por (proc_date_saida, data_informada_saida)
            grouped: dict[tuple[str, str], list[EventRow]] = defaultdict(list)
            for e in support_exits:
                grouped[(e.proc_date, e.data_informada)].append(e)

            for (saida_proc_day, saida_inf_day), exit_batch in grouped.items():
                rev_ids: set[int] = set()
                entrada_dates: set[str] = set()
                rev_people: set[str] = set()
                for ex in exit_batch:
                    p_evs = by_person[ex.pessoa_id]
                    # Pessoa entrou num lote recente na data_informada do estorno e foi revertida pelo suporte
                    matching_entries = [
                        ev
                        for ev in p_evs
                        if ev.tipo_evento == "entrada"
                        and ev.proc_date == saida_inf_day
                        and ev.data_processamento <= ex.data_processamento
                    ]
                    if matching_entries and len(p_evs) == 2:
                        rev_ids.add(ex.evento_id)
                        rev_ids.add(matching_entries[0].evento_id)
                        entrada_dates.add(matching_entries[0].proc_date)
                        rev_people.add(ex.pessoa_id)

                if rev_ids:
                    ent_day = sorted(entrada_dates)[0]
                    info = ReversalInfo(
                        cliente=cliente,
                        competencia=ent_day[:7],
                        event_ids=frozenset(rev_ids),
                        people_count=len(rev_people),
                        entrada_date=ent_day,
                        saida_date=saida_proc_day,
                        origem_estorno="suporte_medipreco",
                    )
                    self.reversals_by_cliente[cliente].append(info)
                    self.reversal_event_ids.update(rev_ids)

    def get_rule(self, cliente: str) -> ContractRuleSpec:
        if cliente not in self.rules_by_cliente:
            raise KeyError(f"Cliente não encontrado nas regras contratuais: {cliente}")
        return self.rules_by_cliente[cliente]

    def list_clients(self) -> list[str]:
        return sorted(self.rules_by_cliente.keys())

    def get_reversals_for_month(self, cliente: str, competencia: str) -> tuple[set[int], int]:
        """Retorna os event_ids de estorno operacional relevantes ao cliente e quantas pessoas pertencem à competência."""
        all_ids: set[int] = set()
        month_people = 0
        for rev in self.reversals_by_cliente.get(cliente, []):
            all_ids.update(rev.event_ids)
            if rev.competencia == competencia:
                month_people += rev.people_count
        return all_ids, month_people

    def snapshot_links(
        self,
        cliente: str,
        cutoff: str,
        clock: str = "data_processamento",
        exclude_reversals: bool = True,
    ) -> dict[tuple[str, str], EventRow]:
        """
        Reconstrói os vínculos ativos (pessoa_id, cnpj) -> último EventRow ativo
        até `cutoff` (YYYY-MM-DD ou YYYY-MM-DD HH:MM:SS).
        """
        cache_key = (cliente, cutoff, clock, exclude_reversals)
        if cache_key in self._snapshot_cache:
            return self._snapshot_cache[cache_key]

        events = self.events_by_cliente.get(cliente, [])
        rev_ids = self.reversal_event_ids if exclude_reversals else set()

        if clock == "data_processamento":
            cutoff_cmp = cutoff if len(cutoff) > 10 else f"{cutoff} 23:59:59"
            filtered = [
                e for e in events if e.evento_id not in rev_ids and e.data_processamento <= cutoff_cmp
            ]
            # Já ordenado por (data_processamento, evento_id)
        else:
            cutoff_day = cutoff[:10]
            filtered = [
                e for e in events if e.evento_id not in rev_ids and e.data_informada <= cutoff_day
            ]
            filtered.sort(key=lambda e: (e.data_informada, e.data_processamento, e.evento_id))

        latest: dict[tuple[str, str], EventRow] = {}
        for e in filtered:
            latest[(e.pessoa_id, e.cnpj)] = e

        result = {k: v for k, v in latest.items() if v.tipo_evento != "saida"}
        self._snapshot_cache[cache_key] = result
        return result

    def build_monthly_video(
        self,
        cliente: str,
        competencia: str,
        clock: str = "data_informada",
        exclude_reversals: bool = True,
        exit_inclusive: bool = False,
    ) -> dict:
        """
        Constrói o 'vídeo' completo dia a dia de uma competência (YYYY-MM).
        Retorna série diária, conjuntos únicos de pessoas ativas >=1 dia,
        person-days por pessoa e por CNPJ, e métricas de sobreposição multi-CNPJ.
        """
        cache_key = (cliente, competencia, clock, exclude_reversals, exit_inclusive)
        if cache_key in self._video_cache:
            return self._video_cache[cache_key]

        year, month = map(int, competencia.split("-"))
        ndays = calendar.monthrange(year, month)[1]
        month_start = f"{competencia}-01"
        month_end = f"{competencia}-{ndays:02d}"

        events = self.events_by_cliente.get(cliente, [])
        rev_ids = self.reversal_event_ids if exclude_reversals else set()

        filtered = [e for e in events if e.evento_id not in rev_ids]
        if clock == "data_processamento":
            # Já está em ordem de data_processamento, evento_id
            pass
        else:
            filtered = sorted(filtered, key=lambda e: (e.data_informada, e.data_processamento, e.evento_id))

        # Agrupa eventos por vínculo (pessoa_id, cnpj)
        by_link: dict[tuple[str, str], list[EventRow]] = defaultdict(list)
        for e in filtered:
            by_link[(e.pessoa_id, e.cnpj)].append(e)

        # Estruturas diárias
        daily_people: list[dict[str, EventRow]] = [{} for _ in range(ndays)]
        daily_titulares: list[set[str]] = [set() for _ in range(ndays)]
        daily_vinculos: list[int] = [0] * ndays
        daily_by_plan: list[dict[str, set[str]]] = [defaultdict(set) for _ in range(ndays)]
        daily_by_cnpj: list[dict[str, set[str]]] = [defaultdict(set) for _ in range(ndays)]
        daily_entries = [0] * ndays
        daily_exits = [0] * ndays
        daily_plan_changes = [0] * ndays

        any_day_vidas: set[str] = set()
        any_day_titulares: set[str] = set()
        person_days_by_cnpj: dict[str, int] = defaultdict(int)
        # Para pró-rata sem dupla contagem multi-CNPJ: cada dia ativo de uma pessoa conta 1
        person_days_unique_vidas = 0
        person_days_unique_titulares = 0

        for (pid, cnpj), evs in by_link.items():
            active = False
            cur_ev: Optional[EventRow] = None
            ev_by_day: dict[int, list[EventRow]] = defaultdict(list)

            for e in evs:
                eff_day = e.proc_date if clock == "data_processamento" else e.data_informada
                if eff_day < month_start:
                    if e.tipo_evento == "saida":
                        active = False
                        cur_ev = e
                    else:
                        active = True
                        cur_ev = e
                elif eff_day <= month_end:
                    d_idx = int(eff_day[8:10]) - 1
                    ev_by_day[d_idx].append(e)
                    if e.tipo_evento == "entrada":
                        daily_entries[d_idx] += 1
                    elif e.tipo_evento == "saida":
                        daily_exits[d_idx] += 1
                    elif e.tipo_evento == "troca_plano":
                        daily_plan_changes[d_idx] += 1

            for d_idx in range(ndays):
                was_active = active
                prev_ev = cur_ev
                exited_today = False

                if d_idx in ev_by_day:
                    for e in ev_by_day[d_idx]:
                        if e.tipo_evento == "saida":
                            active = False
                            cur_ev = e
                            exited_today = True
                        else:
                            active = True
                            cur_ev = e

                is_counted_today = active or (exit_inclusive and was_active and exited_today)
                ref_ev = cur_ev if active else prev_ev

                if is_counted_today and ref_ev is not None:
                    daily_vinculos[d_idx] += 1
                    daily_people[d_idx][pid] = ref_ev
                    if ref_ev.pessoa_tipo == "titular":
                        daily_titulares[d_idx].add(pid)
                        any_day_titulares.add(pid)
                    any_day_vidas.add(pid)
                    daily_by_plan[d_idx][ref_ev.plano].add(pid)
                    daily_by_cnpj[d_idx][cnpj].add(pid)
                    person_days_by_cnpj[cnpj] += 1

        daily_series: list[DailyPoint] = []
        max_overlap_on_any_day = 0
        for d_idx in range(ndays):
            vidas_cnt = len(daily_people[d_idx])
            tits_cnt = len(daily_titulares[d_idx])
            vinc_cnt = daily_vinculos[d_idx]
            person_days_unique_vidas += vidas_cnt
            person_days_unique_titulares += tits_cnt
            overlap = vinc_cnt - vidas_cnt
            if overlap > max_overlap_on_any_day:
                max_overlap_on_any_day = overlap

            daily_series.append(
                DailyPoint(
                    date=f"{competencia}-{d_idx + 1:02d}",
                    active_vidas=vidas_cnt,
                    active_titulares=tits_cnt,
                    active_dependentes=vidas_cnt - tits_cnt,
                    active_vinculos=vinc_cnt,
                    entries=daily_entries[d_idx],
                    exits=daily_exits[d_idx],
                    plan_changes=daily_plan_changes[d_idx],
                    by_plan={p: len(s) for p, s in sorted(daily_by_plan[d_idx].items())},
                    by_cnpj={c: len(s) for c, s in sorted(daily_by_cnpj[d_idx].items())},
                )
            )

        out = {
            "competencia": competencia,
            "ndays": ndays,
            "daily_series": daily_series,
            "any_day_vidas": len(any_day_vidas),
            "any_day_titulares": len(any_day_titulares),
            "person_days_vidas": person_days_unique_vidas,
            "person_days_titulares": person_days_unique_titulares,
            "person_days_by_cnpj": dict(person_days_by_cnpj),
            "max_overlap_links": max_overlap_on_any_day,
        }
        self._video_cache[cache_key] = out
        return out

    def diff_between_dates(
        self,
        cliente: str,
        date_a: str,
        clock_a: str = "data_processamento",
        date_b: str = "2026-10-31 23:59:59",
        clock_b: str = "data_processamento",
        exclude_reversals: bool = True,
    ) -> DateDiffResult:
        """
        Compara exatamente a base ativa entre duas datas/relógios — ex.:
        Aurora Logística em 2026-10-26 09:00:00 (737) vs 2026-10-31 23:59:59 (718) = 19 saídas.
        """
        rule = self.get_rule(cliente)
        links_a = self.snapshot_links(cliente, date_a, clock=clock_a, exclude_reversals=exclude_reversals)
        links_b = self.snapshot_links(cliente, date_b, clock=clock_b, exclude_reversals=exclude_reversals)

        # Deduplica por pessoa_id (se titulares, filtra apenas titulares)
        def to_person_map(links: dict[tuple[str, str], EventRow]) -> dict[str, EventRow]:
            out: dict[str, EventRow] = {}
            for (_, _), ev in links.items():
                if rule.billing_unit == "titulares" and ev.pessoa_tipo != "titular":
                    continue
                out[ev.pessoa_id] = ev
            return out

        map_a = to_person_map(links_a)
        map_b = to_person_map(links_b)

        count_a_by_plan: dict[str, int] = defaultdict(int)
        for ev in map_a.values():
            count_a_by_plan[ev.plano] += 1

        count_b_by_plan: dict[str, int] = defaultdict(int)
        for ev in map_b.values():
            count_b_by_plan[ev.plano] += 1

        # Para encontrar os eventos exatos de saída/entrada entre date_a e date_b
        all_evs = self.events_by_cliente.get(cliente, [])
        rev_ids = self.reversal_event_ids if exclude_reversals else set()
        evs_by_person: dict[str, list[EventRow]] = defaultdict(list)
        for e in all_evs:
            if e.evento_id not in rev_ids:
                evs_by_person[e.pessoa_id].append(e)

        def unit_price_for_plan(plano: str) -> Decimal:
            if rule.pricing_model == "by_plan" and plano in rule.plan_prices:
                return Decimal(rule.plan_prices[plano])
            if rule.unit_price:
                return Decimal(rule.unit_price)
            if rule.tiers:
                return Decimal(rule.tiers[0].unit_price)
            return Decimal("0.00")

        cutoff_day_a = date_a[:10]
        cutoff_b_cmp = date_b if len(date_b) > 10 else f"{date_b} 23:59:59"

        people_diffs: list[DateDiffPerson] = []
        exits_before = 0
        exits_after = 0
        impact_before = Decimal("0.00")
        impact_after = Decimal("0.00")
        impact_total = Decimal("0.00")

        # Quem estava em A mas NÃO está em B -> saiu
        for pid in sorted(set(map_a.keys()) - set(map_b.keys())):
            prev_ev = map_a[pid]
            p_evs = evs_by_person[pid]
            # Busca evento de saída ocorrido até date_b
            exit_candidates = [
                e
                for e in p_evs
                if e.tipo_evento == "saida"
                and (
                    (clock_b == "data_processamento" and e.data_processamento <= cutoff_b_cmp)
                    or (clock_b == "data_informada" and e.data_informada <= date_b[:10])
                )
            ]
            ev = exit_candidates[-1] if exit_candidates else prev_ev
            before_cut = ev.data_informada <= cutoff_day_a
            up = unit_price_for_plan(ev.plano)
            impact_total += up
            if before_cut:
                exits_before += 1
                impact_before += up
            else:
                exits_after += 1
                impact_after += up

            people_diffs.append(
                DateDiffPerson(
                    pessoa_id=pid,
                    tipo=ev.pessoa_tipo,
                    plano=ev.plano,
                    cnpj=ev.cnpj,
                    razao_social=ev.razao_social,
                    direction="saiu",
                    data_informada=ev.data_informada,
                    data_processamento=ev.data_processamento,
                    origem=ev.origem,
                    occurred_before_cutoff=before_cut,
                    unit_price=float(up),
                    monetary_impact=float(up),
                )
            )

        # Quem está em B mas NÃO estava em A -> entrou
        for pid in sorted(set(map_b.keys()) - set(map_a.keys())):
            ev = map_b[pid]
            before_cut = ev.data_informada <= cutoff_day_a
            up = unit_price_for_plan(ev.plano)
            people_diffs.append(
                DateDiffPerson(
                    pessoa_id=pid,
                    tipo=ev.pessoa_tipo,
                    plano=ev.plano,
                    cnpj=ev.cnpj,
                    razao_social=ev.razao_social,
                    direction="entrou",
                    data_informada=ev.data_informada,
                    data_processamento=ev.data_processamento,
                    origem=ev.origem,
                    occurred_before_cutoff=before_cut,
                    unit_price=float(up),
                    monetary_impact=float(-up),
                )
            )

        people_diffs.sort(key=lambda p: (p.direction, p.data_informada, p.data_processamento, p.pessoa_id))

        total_exits = sum(1 for p in people_diffs if p.direction == "saiu")
        total_entries = sum(1 for p in people_diffs if p.direction == "entrou")
        net_diff = len(map_b) - len(map_a)

        summary = (
            f"Comparando {date_a} ({len(map_a)} {rule.billing_unit}) com {date_b} ({len(map_b)} {rule.billing_unit}), "
            f"a diferença líquida é de {net_diff:+d} {rule.billing_unit} ({total_exits} saídas e {total_entries} entradas). "
            f"Das {total_exits} saídas, {exits_before} ocorreram com data informada até {cutoff_day_a} "
            f"(impacto de R$ {impact_before:,.2f}) e {exits_after} ocorreram após {cutoff_day_a} "
            f"(impacto de R$ {impact_after:,.2f})."
        ).replace(",", "X").replace(".", ",").replace("X", ".")

        return DateDiffResult(
            cliente=cliente,
            contract_id=rule.contract_id,
            clause_ref=rule.clause_ref,
            date_a=date_a,
            clock_a=clock_a,
            date_b=date_b,
            clock_b=clock_b,
            count_a=len(map_a),
            count_b=len(map_b),
            net_diff=net_diff,
            count_a_by_plan=dict(sorted(count_a_by_plan.items())),
            count_b_by_plan=dict(sorted(count_b_by_plan.items())),
            total_exits=total_exits,
            total_entries=total_entries,
            exits_before_or_on_date_a=exits_before,
            exits_after_date_a=exits_after,
            monetary_impact_total=float(impact_total),
            monetary_impact_before_cutoff=float(impact_before),
            monetary_impact_after_cutoff=float(impact_after),
            people=people_diffs,
            summary_text=summary,
        )

    def client_lag_stats(self, cliente: str, since: Optional[str] = None, until: Optional[str] = None) -> dict:
        """Calcula estatísticas determinísticas de atraso (lag) e SLA de envio de base."""
        rule = self.get_rule(cliente)
        if since is None:
            client_events = self.events_by_cliente.get(cliente, [])
            since = min((e.proc_date for e in client_events), default="0001-01-01")
        evs = [e for e in self.events_by_cliente.get(cliente, [])
               if e.proc_date >= since and (until is None or e.proc_date <= until)
               and e.evento_id not in self.reversal_event_ids]
        if not evs:
            return {
                "total_events": 0,
                "median_lag_days": 0.0,
                "max_lag_days": 0,
                "upload_channel": "desconhecido",
                "sla_breaches": 0,
                "sla_compliance_pct": None,
            }

        lags_cal: list[int] = []
        lags_bus: list[int] = []
        origins: dict[str, int] = defaultdict(int)
        for e in evs:
            origins[e.origem] += 1
            d_inf = date.fromisoformat(e.data_informada)
            d_proc = date.fromisoformat(e.proc_date)
            lags_cal.append((d_proc - d_inf).days)
            lags_bus.append(self._business_days_between(d_inf, d_proc))

        lags_cal_sorted = sorted(lags_cal)
        mid = len(lags_cal_sorted) // 2
        median_lag = (
            float(lags_cal_sorted[mid])
            if len(lags_cal_sorted) % 2 == 1
            else (lags_cal_sorted[mid - 1] + lags_cal_sorted[mid]) / 2.0
        )

        primary_origin = max(origins.items(), key=lambda kv: kv[1])[0]
        sla_breaches = 0
        sla_compliance = None
        if rule.sla_business_days is not None:
            sla_breaches = sum(1 for b in lags_bus if b > rule.sla_business_days)
            sla_compliance = round((1.0 - sla_breaches / len(lags_bus)) * 100.0, 1)

        return {
            "total_events": len(evs),
            "median_lag_days": round(median_lag, 1),
            "max_lag_days": max(lags_cal),
            "upload_channel": primary_origin,
            "sla_breaches": sla_breaches,
            "sla_compliance_pct": sla_compliance,
        }

    @staticmethod
    def _business_days_between(d1: date, d2: date) -> int:
        if d2 <= d1:
            return 0
        days = 0
        cur = d1
        while cur < d2:
            if cur.weekday() < 5:
                days += 1
            cur += timedelta(days=1)
        return days


@lru_cache(maxsize=1)
def get_ledger() -> EventLedger:
    return EventLedger()
