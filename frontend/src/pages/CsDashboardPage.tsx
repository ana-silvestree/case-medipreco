import React, { useMemo, useState } from 'react';
import {
  ArrowUpRight,
  ChevronDown,
  ChevronUp,
  MessageSquare,
  SlidersHorizontal,
} from 'lucide-react';
import type { CsAccountHealth, CsAlert, CsDashboardResponse, InterventionPlan } from '../types';
import { api, formatBRL, formatInt } from '../api';
import { formatDatePt } from '../utils/labels';

interface Props {
  data: CsDashboardResponse;
  onOpenClientDossier: (cliente: string, openRhResponder?: boolean) => void;
  onOpenCommercialSimulator: () => void;
  onOpenClosingAudit: () => void;
}

/** Anel minimalista SVG de Health Score (0-100) */
const HealthRing: React.FC<{ score: number; status: CsAccountHealth['status'] }> = ({
  score,
  status,
}) => {
  const r = 17;
  const circ = 2 * Math.PI * r;
  const offset = circ - (score / 100) * circ;
  const stroke =
    status === 'Crítico'
      ? '#E11D48'
      : status === 'Atenção'
        ? '#D97706'
        : '#00A88F';

  return (
    <div className="relative flex h-11 w-11 shrink-0 items-center justify-center" aria-label={`Nota ${score} de 100`}>
      <svg className="-rotate-90" width="44" height="44" viewBox="0 0 44 44" aria-hidden="true">
        <circle cx="22" cy="22" r={r} fill="none" stroke="#E2E8F0" strokeWidth="3.5" />
        <circle
          cx="22"
          cy="22"
          r={r}
          fill="none"
          stroke={stroke}
          strokeWidth="3.5"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={offset}
        />
      </svg>
      <span className="absolute font-mono text-xs font-bold tabular-nums text-ink-950">{score}</span>
    </div>
  );
};

const dotColor: Record<CsAccountHealth['status'], string> = {
  Crítico: 'bg-rose-500',
  Atenção: 'bg-amber-500',
  Saudável: 'bg-emerald-500',
  Expansão: 'bg-brand-500',
};

export const CsDashboardPage: React.FC<Props> = ({
  data,
  onOpenClientDossier,
  onOpenCommercialSimulator,
  onOpenClosingAudit,
}) => {
  const [pillar, setPillar] = useState<string>('Todos');
  const [expanded, setExpanded] = useState<string | null>(null);
  const [planClient, setPlanClient] = useState(data.accounts[0]?.cliente || '');
  const [plan, setPlan] = useState<InterventionPlan | null>(null);
  const [planning, setPlanning] = useState(false);
  const [planError, setPlanError] = useState('');
  const [useAi, setUseAi] = useState(false);

  const generatePlan = async () => {
    setPlanning(true); setPlanError(''); setPlan(null);
    try { setPlan(await api.interventionPlan(planClient, useAi)); }
    catch { setPlanError('Não foi possível preparar o plano. Tente novamente.'); }
    finally { setPlanning(false); }
  };

  const alerts = useMemo(
    () => (pillar === 'Todos' ? data.alerts : data.alerts.filter((a) => a.pillar === pillar)),
    [data.alerts, pillar],
  );

  const handleAlertClick = (alert: CsAlert) => {
    if (alert.id.endsWith('price-threshold')) {
      onOpenCommercialSimulator();
    } else if (alert.id.endsWith('cutoff-reconciliation')) {
      onOpenClientDossier(alert.cliente, true);
    } else {
      onOpenClientDossier(alert.cliente, false);
    }
  };

  return (
    <div className="space-y-8">
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card" aria-label="Copiloto de intervenção">
        <h2 className="text-lg font-bold text-ink-950">Copiloto de intervenção CS</h2>
        <p className="mt-1 text-sm text-slate-600">Organize ações e perguntas de descoberta com base nas evidências do motor. Nenhuma decisão financeira é executada.</p>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <select aria-label="Cliente para planejamento" value={planClient} disabled={planning} onChange={e => { setPlanClient(e.target.value); setPlan(null); }} className="rounded-lg border border-slate-300 p-2">
            {data.accounts.map(a => <option key={a.cliente}>{a.cliente}</option>)}
          </select>
          <label className="text-sm"><input type="checkbox" checked={useAi} disabled={planning} onChange={e => setUseAi(e.target.checked)} /> Usar IA para priorizar e selecionar perguntas</label>
          <button type="button" disabled={planning || !planClient} onClick={generatePlan} className="rounded-lg bg-ink-950 px-4 py-2 text-white disabled:opacity-50">{planning ? 'Preparando…' : 'Preparar plano'}</button>
        </div>
        {planError && <p role="alert" className="mt-2 text-sm text-rose-700">{planError}</p>}
        {plan && <div className="mt-4 space-y-3" aria-live="polite">
          <p className="text-sm font-semibold">{plan.cliente} · {plan.reference_period} · {plan.mode === 'llm_validated' ? 'Priorização assistida por IA' : 'Plano determinístico'}</p>
          {plan.mode.startsWith('llm_rejected') || plan.mode === 'provider_unavailable' ? <p className="text-xs text-amber-800">IA indisponível ou saída rejeitada; plano de contingência apresentado.</p> : null}
          {plan.steps.length === 0 && <p className="text-sm">Nenhuma intervenção acima dos limiares observada.</p>}
          <ol className="list-decimal space-y-2 pl-5 text-sm">
            {plan.steps.map((a, i) => <li key={`${a.id}-${i}`}><strong>{a.title}</strong><p>{a.recommended_action}</p><p className="text-xs text-slate-600">Evidência: {a.evidence}</p><p className="text-xs">Responsável: {a.owner} · Aprovação: {a.approval_required.join(', ') || 'Revisão do CS'} · Medir: {a.success_metric}</p></li>)}
          </ol>
          <h3 className="font-semibold">Perguntas para qualificar a intervenção</h3>
          <ul className="list-disc pl-5 text-sm">{plan.discovery.map(q => <li key={q.id}>{q.question}</li>)}</ul>
          <p className="text-xs text-slate-500">Plano interno sujeito à revisão humana. Processamento: {plan.latency_ms} ms; custo informado: {plan.estimated_cost_usd == null ? 'não medido' : `US$ ${plan.estimated_cost_usd}`}.</p>
        </div>}
      </section>
      {/* Cabeçalho enxuto e direto */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
            <span className="h-2 w-2 rounded-full bg-brand-500" aria-hidden="true" />
            Base auditada até {formatDatePt(data.reference_date)}
          </div>
          <h1 className="mt-1.5 text-3xl font-extrabold text-ink-950">Carteira Medipreço</h1>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => onOpenClientDossier('Aurora Logística', true)}
            className="inline-flex min-h-[42px] items-center gap-2 rounded-full bg-ink-950 px-5 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-ink-800"
          >
            <MessageSquare className="h-4 w-4 text-brand-500" aria-hidden="true" />
            Responder Aurora (737 → 718)
          </button>
          <button
            type="button"
            onClick={onOpenCommercialSimulator}
            className="inline-flex min-h-[42px] items-center gap-2 rounded-full border border-slate-300 bg-white px-5 py-2 text-sm font-semibold text-ink-950 shadow-card transition hover:border-slate-400 hover:bg-slate-50"
          >
            <SlidersHorizontal className="h-4 w-4 text-slate-600" aria-hidden="true" />
            Simular Delta
          </button>
        </div>
      </div>

      {/* Faixa contínua de KPIs estilo Stripe (sem 4 caixas gritantes) */}
      <section
        aria-label="Indicadores principais da carteira"
        className="grid grid-cols-1 divide-y divide-slate-200/80 overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-card sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-4 lg:divide-x"
      >
        <div className="p-6">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Faturamento {data.reference_period}</p>
          <p className="mt-2 font-display text-[28px] font-extrabold tabular-nums text-ink-950">
            {formatBRL(data.monthly_revenue_reference)}
          </p>
          <p className="mt-1 text-sm text-slate-600">
            <strong className="font-semibold text-ink-950">{formatInt(data.total_active_lives)}</strong> vidas ·{' '}
            {data.total_clients} contratos
          </p>
        </div>

        <div className="p-6">
          <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <span className="h-2 w-2 rounded-full bg-rose-500" aria-hidden="true" />
            Receita de referência em prioridade
          </p>
          <p className="mt-2 font-display text-[28px] font-extrabold tabular-nums text-ink-950">
            {formatBRL(data.priority_revenue_exposure)}
          </p>
          <p className="mt-1 text-sm text-slate-600">
            <strong className="font-semibold text-rose-700">{data.priority_revenue_pct}%</strong> da receita observada no período
          </p>
        </div>

        <div className="p-6">
          <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <span className="h-2 w-2 rounded-full bg-amber-500" aria-hidden="true" />
            Cobrança a maior detectada
          </p>
          <p className="mt-2 font-display text-[28px] font-extrabold tabular-nums text-ink-950">
            {formatBRL(data.overbilling_detected_period)}
          </p>
          <p className="mt-1 text-sm text-slate-600">Valor sinalizado na janela analisada</p>
        </div>

        <div className="p-6">
          <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <span className="h-2 w-2 rounded-full bg-brand-500" aria-hidden="true" />
            Estornos e duplicidades detectados
          </p>
          <p className="mt-2 font-display text-[28px] font-extrabold tabular-nums text-brand-700">
            {formatBRL(data.reversal_and_duplicate_exposure_period)}
          </p>
          <p className="mt-1 text-sm text-slate-600">Subfaturamento potencial separado: {formatBRL(data.underbilling_potential_period)} · não é caixa</p>
        </div>
      </section>

      {/* Bento Grid Assimétrico: Tabela de Contas (8 cols) + Inbox de CS (4 cols) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Lista Editorial de Clientes */}
        <section
          aria-labelledby="titulo-contas"
          className="overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-card lg:col-span-8"
        >
          <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
            <h2 id="titulo-contas" className="text-base font-bold text-ink-950">
              Saúde das Contas
            </h2>
            <button
              type="button"
              onClick={onOpenClosingAudit}
              className="inline-flex items-center gap-1 text-sm font-semibold text-brand-700 transition hover:text-ink-950"
            >
              Auditoria completa <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          <div className="divide-y divide-slate-100">
            {data.accounts.map((acc) => {
              const isOpen = expanded === acc.cliente;
              const isDelta = acc.cliente === 'Delta Benefícios';
              const isAurora = acc.cliente === 'Aurora Logística';

              return (
                <div key={acc.cliente} className="transition hover:bg-slate-50/60">
                  <div className="flex flex-col gap-4 px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
                    <div
                      className="flex min-w-0 flex-1 cursor-pointer items-center gap-4"
                      onClick={() => setExpanded(isOpen ? null : acc.cliente)}
                    >
                      <HealthRing score={acc.health_score} status={acc.status} />

                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-[15px] font-bold text-ink-950">{acc.cliente}</span>
                          <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                            <span className={`h-1.5 w-1.5 rounded-full ${dotColor[acc.status]}`} aria-hidden="true" />
                            {acc.status}
                          </span>
                        </div>
                        <p className="mt-0.5 truncate text-sm text-slate-600">{acc.headline}</p>
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-5 sm:justify-end">
                      <div className="text-left sm:text-right">
                        <div className="font-mono text-sm font-semibold tabular-nums text-ink-950">
                          {formatBRL(acc.monthly_revenue_reference)}
                        </div>
                        <div className="text-xs tabular-nums text-slate-500">
                          {formatInt(acc.active_lives_current)} vidas ·{' '}
                          <span
                            className={
                              acc.lives_change_pct_period < -5
                                ? 'font-semibold text-rose-600'
                                : acc.lives_change_pct_period > 5
                                  ? 'font-semibold text-emerald-700'
                                  : ''
                            }
                          >
                            {acc.lives_change_pct_period > 0 ? '+' : ''}
                            {acc.lives_change_pct_period}%
                          </span>
                        </div>
                      </div>

                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() =>
                            isDelta
                              ? onOpenCommercialSimulator()
                              : onOpenClientDossier(acc.cliente, isAurora)
                          }
                          className={`min-h-[38px] min-w-[112px] rounded-full px-3.5 text-center text-xs font-semibold transition ${
                            isAurora || isDelta
                              ? 'bg-brand-50 text-brand-700 hover:bg-brand-100'
                              : 'bg-slate-100 text-slate-700 hover:bg-slate-200 hover:text-ink-950'
                          }`}
                        >
                          {isAurora ? 'Responder RH' : isDelta ? 'Simular' : 'Abrir'}
                        </button>
                        <button
                          type="button"
                          onClick={() => setExpanded(isOpen ? null : acc.cliente)}
                          aria-expanded={isOpen}
                          aria-label={`Ver critérios da nota de ${acc.cliente}`}
                          className="inline-flex h-9 w-9 items-center justify-center rounded-full text-slate-500 hover:bg-slate-100 hover:text-ink-950"
                        >
                          {isOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                        </button>
                      </div>
                    </div>
                  </div>

                  {isOpen && (
                    <div className="grid grid-cols-1 gap-3 border-t border-slate-100 bg-slate-50/70 px-6 py-4 sm:grid-cols-2">
                      {acc.subscores.map((s) => (
                        <div key={s.name} className="rounded-xl border border-slate-200/80 bg-white p-3.5">
                          <div className="flex items-center justify-between text-xs font-bold text-ink-950">
                            <span>{s.name}</span>
                            <span className="font-mono tabular-nums text-brand-700">
                              {s.score}/{s.max_score}
                            </span>
                          </div>
                          <p className="mt-1 text-xs leading-relaxed text-slate-600">{s.detail}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>

        {/* Inbox Acionável de CS */}
        <section
          aria-labelledby="titulo-prioridades"
          className="flex flex-col overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-card lg:col-span-4"
        >
          <div className="border-b border-slate-100 px-5 py-4">
            <h2 id="titulo-prioridades" className="text-base font-bold text-ink-950">
              Fila de intervenções
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">{data.score_disclaimer}</p>
            <div className="mt-3 flex flex-wrap gap-1.5" role="group" aria-label="Filtrar prioridades">
              {['Todos', 'Retenção', 'Atendimento', 'Onboarding', 'Expansão', 'Auditoria'].map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setPillar(p)}
                  aria-pressed={pillar === p}
                  className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                    pillar === p
                      ? 'bg-ink-950 text-white'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                  }`}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>

          <div className="divide-y divide-slate-100 overflow-y-auto">
            {alerts.slice(0, 6).map((alert) => (
              <button
                key={alert.id}
                type="button"
                onClick={() => handleAlertClick(alert)}
                className="group flex w-full flex-col gap-2 px-5 py-4 text-left transition hover:bg-slate-50"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold text-ink-950">
                    <span
                      className={`h-2 w-2 rounded-full ${
                        alert.severity === 'critical'
                          ? 'bg-rose-500'
                          : alert.severity === 'warning'
                            ? 'bg-amber-500'
                            : 'bg-brand-500'
                      }`}
                      aria-hidden="true"
                    />
                    {alert.cliente}
                  </span>
                  <span className="font-mono text-[11px] font-semibold text-slate-500">
                    {alert.pillar}
                  </span>
                </div>
                <p className="text-sm font-medium leading-snug text-slate-800 group-hover:text-ink-950">
                  {alert.title}
                </p>
                <p className="text-xs leading-relaxed text-slate-600">Evidência: {alert.evidence}</p>
                {alert.hypothesis && <p className="text-xs leading-relaxed text-indigo-700">Hipótese a validar: {alert.hypothesis}</p>}
                <span className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700">
                  {alert.metric_highlight}
                  <ArrowUpRight className="h-3.5 w-3.5 transition group-hover:translate-x-0.5" aria-hidden="true" />
                </span>
                <p className="text-xs leading-relaxed text-slate-700"><strong>Próxima ação:</strong> {alert.recommended_action}</p>
                {alert.action_rationale && <p className="text-xs leading-relaxed text-slate-600"><strong>Por quê:</strong> {alert.action_rationale}</p>}
                <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-500">
                  <span>Responsável: {alert.owner}</span>
                  <span>Status: {alert.status === 'open' ? 'Aberta' : alert.status}</span>
                  <span>Prioridade: {alert.severity === 'critical' ? 'Alta' : alert.severity === 'warning' ? 'Média' : 'Oportunidade'}</span>
                </div>
                {alert.approval_required.length > 0 && <p className="text-[11px] text-amber-800">Aprovação necessária: {alert.approval_required.join(', ')}</p>}
                {alert.success_metric && <p className="text-[11px] text-slate-500">Acompanhar: {alert.success_metric}</p>}
              </button>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
};
