import React, { useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Download,
  Mail,
  MessageCircle,
  Printer,
  RefreshCw,
} from 'lucide-react';
import { api, formatBRL, formatInt } from '../api';
import type {
  BillingCalculationResult,
  ContractRuleSpec,
  RhResponderResponse,
  SimulationPolicy,
} from '../types';
import { formatCompetenciaPt, formatDatePt } from '../utils/labels';

interface Props {
  contracts: ContractRuleSpec[];
  initialClient: string;
  autoRunRhResponder?: boolean;
}

const PRESETS = [
  {
    id: 'aurora',
    label: 'Aurora · 737 vs 718',
    cliente: 'Aurora Logística',
    competencia: '2026-10',
    question:
      'Baixei a nossa base no dia 31 e deu 718 vidas. Vocês cobraram 737. Quero entender essa diferença antes de pagar.',
    dateA: '2026-10-26 09:00:00',
    clockA: 'data_processamento' as const,
    dateB: '2026-10-31 23:59:59',
    clockB: 'data_processamento' as const,
  },
  {
    id: 'estrela',
    label: 'Estrela · 510 vs 478',
    cliente: 'Estrela Indústria',
    competencia: '2026-10',
    question:
      'Enviamos os desligamentos de outubro em 05/11. Por que a nota veio com 510 vidas em vez da nossa base real do dia 26?',
    dateA: '2026-10-26 09:00:00',
    clockA: 'data_processamento' as const,
    dateB: '2026-10-26',
    clockB: 'data_informada' as const,
  },
  {
    id: 'cedro',
    label: 'Grupo Cedro · Transferências',
    cliente: 'Grupo Cedro',
    competencia: '2026-10',
    question:
      'Transferimos 126 pessoas entre empresas do grupo em outubro. Por que os valores por CNPJ mudaram?',
    dateA: '2026-10-02',
    clockA: 'data_informada' as const,
    dateB: '2026-10-26',
    clockB: 'data_informada' as const,
  },
];

export const ClientDossierPage: React.FC<Props> = ({
  contracts,
  initialClient,
}) => {
  const initialPreset =
    PRESETS.find((p) => p.cliente === initialClient) || PRESETS[0];

  const [cliente, setCliente] = useState(initialClient || 'Aurora Logística');
  const [competencia, setCompetencia] = useState('2026-10');
  const [policy, setPolicy] = useState<SimulationPolicy>({
    date_clock: 'data_informada',
    exclude_operational_reversals: true,
    deduplicate_across_cnpjs: true,
    include_prepaid_trueup: true,
  });
  const [calc, setCalc] = useState<BillingCalculationResult | null>(null);

  const [question, setQuestion] = useState(initialPreset.question);
  const [dateA, setDateA] = useState(initialPreset.dateA);
  const [clockA, setClockA] = useState<'data_processamento' | 'data_informada'>(initialPreset.clockA);
  const [dateB, setDateB] = useState(initialPreset.dateB);
  const [clockB, setClockB] = useState<'data_processamento' | 'data_informada'>(initialPreset.clockB);
  const [channel, setChannel] = useState<'email' | 'whatsapp'>('email');
  const [rhResult, setRhResult] = useState<RhResponderResponse | null>(null);
  const [editableDraft, setEditableDraft] = useState('');
  const [loadingRh, setLoadingRh] = useState(false);
  const [copied, setCopied] = useState(false);
  const [showPeople, setShowPeople] = useState(false);
  const [showTrace, setShowTrace] = useState(false);

  const activeRule = contracts.find((c) => c.cliente === cliente) || contracts[0];

  const fetchRh = async (opts?: {
    cli?: string;
    q?: string;
    dA?: string;
    cA?: 'data_processamento' | 'data_informada';
    dB?: string;
    cB?: 'data_processamento' | 'data_informada';
    ch?: 'email' | 'whatsapp';
  }) => {
    setLoadingRh(true);
    try {
      const res = await api.respondToRh({
        cliente: opts?.cli ?? cliente,
        question: opts?.q ?? question,
        date_a: opts?.dA ?? dateA,
        clock_a: opts?.cA ?? clockA,
        date_b: opts?.dB ?? dateB,
        clock_b: opts?.cB ?? clockB,
        channel: opts?.ch ?? channel,
        use_llm: true,
      });
      setRhResult(res);
      setEditableDraft(res.draft_message);
    } finally {
      setLoadingRh(false);
    }
  };

  // Carrega automaticamente o cenário pronto ao entrar na tela (zero tela vazia!)
  useEffect(() => {
    const preset = PRESETS.find((p) => p.cliente === initialClient) || PRESETS[0];
    const targetCli = initialClient || 'Aurora Logística';
    setCliente(targetCli);
    if (PRESETS.some((p) => p.cliente === targetCli)) {
      setQuestion(preset.question);
      setDateA(preset.dateA);
      setClockA(preset.clockA);
      setDateB(preset.dateB);
      setClockB(preset.clockB);
      fetchRh({
        cli: targetCli,
        q: preset.question,
        dA: preset.dateA,
        cA: preset.clockA,
        dB: preset.dateB,
        cB: preset.clockB,
      });
    } else {
      const q = `Quero conferir a movimentação da base da ${targetCli} em Outubro de 2026.`;
      setQuestion(q);
      setDateA('2026-10-01');
      setClockA('data_informada');
      setDateB('2026-10-31');
      setClockB('data_informada');
      fetchRh({ cli: targetCli, q, dA: '2026-10-01', cA: 'data_informada', dB: '2026-10-31', cB: 'data_informada' });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialClient]);

  useEffect(() => {
    let alive = true;
    api.calculateClient(cliente, competencia, policy).then((res) => {
      if (alive) setCalc(res);
    });
    return () => {
      alive = false;
    };
  }, [cliente, competencia, policy]);

  const selectPreset = (p: (typeof PRESETS)[number]) => {
    setCliente(p.cliente);
    setCompetencia(p.competencia);
    setQuestion(p.question);
    setDateA(p.dateA);
    setClockA(p.clockA);
    setDateB(p.dateB);
    setClockB(p.clockB);
    setShowPeople(false);
    fetchRh({
      cli: p.cliente,
      q: p.question,
      dA: p.dateA,
      cA: p.clockA,
      dB: p.dateB,
      cB: p.clockB,
    });
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(editableDraft);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-6">
      {/* Barra superior: cenários rápidos + seletor livre */}
      <div className="no-print flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-extrabold text-ink-950">Responder ao RH</h1>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {PRESETS.map((p) => {
              const active = cliente === p.cliente && dateA === p.dateA && dateB === p.dateB;
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => selectPreset(p)}
                  aria-pressed={active}
                  className={`min-h-[38px] rounded-full px-4 py-1.5 text-sm font-semibold transition ${
                    active
                      ? 'bg-ink-950 text-white shadow-sm'
                      : 'border border-slate-300 bg-white text-slate-700 hover:border-slate-400 hover:text-ink-950'
                  }`}
                >
                  {p.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Selecionar cliente"
            value={cliente}
            onChange={(e) => {
              const cli = e.target.value;
              setCliente(cli);
              const found = PRESETS.find((p) => p.cliente === cli);
              if (found) {
                selectPreset(found);
              } else {
                const q = `Conferência da base de ${cli} em Outubro de 2026.`;
                setQuestion(q);
                setDateA('2026-10-01');
                setClockA('data_informada');
                setDateB('2026-10-31');
                setClockB('data_informada');
                fetchRh({ cli, q, dA: '2026-10-01', cA: 'data_informada', dB: '2026-10-31', cB: 'data_informada' });
              }
            }}
            className="min-h-[40px] rounded-full border border-slate-300 bg-white px-4 text-sm font-semibold text-ink-950"
          >
            {contracts.map((c) => (
              <option key={c.cliente} value={c.cliente}>
                {c.cliente}
              </option>
            ))}
          </select>

          <select
            aria-label="Selecionar mês"
            value={competencia}
            onChange={(e) => setCompetencia(e.target.value)}
            className="min-h-[40px] rounded-full border border-slate-300 bg-white px-4 text-sm font-semibold text-ink-950"
          >
            <option value="2026-08">Agosto 2026</option>
            <option value="2026-09">Setembro 2026</option>
            <option value="2026-10">Outubro 2026</option>
            {cliente === 'Bravo Tecnologia' && <option value="2026-11">Novembro 2026</option>}
          </select>
        </div>
      </div>

      {/* Split Editorial 50/50: Extrato tipo Fatura Stripe à esquerda + Mensagem Pronta Editável à direita */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* ESQUERDA: Extrato Auditável */}
        <section
          aria-label="Extrato auditável da diferença"
          className="flex flex-col overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-elevated lg:col-span-6"
        >
          {/* Cabeçalho tipo Fatura Medipreço */}
          <div className="bg-ink-950 px-6 py-5 text-white">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-wider text-brand-500">
                Extrato Auditável
              </span>
              <span className="font-mono text-xs text-slate-300">
                {activeRule?.contract_id} · {activeRule?.clause_ref}
              </span>
            </div>
            <h2 className="mt-1 text-xl font-bold">{cliente}</h2>
            <p className="text-sm text-slate-300">{formatCompetenciaPt(competencia)}</p>
          </div>

          <div className="flex-1 space-y-6 p-6">
            {/* Equação Visual Instantânea */}
            {rhResult && (
              <>
                <div className="grid grid-cols-3 items-center gap-3 rounded-2xl bg-slate-50 p-4 text-center">
                  <div>
                    <div className="text-xs font-medium text-slate-500">
                      Corte ({formatDatePt(rhResult.diff.date_a).slice(0, 5)})
                    </div>
                    <div className="mt-1 font-display text-3xl font-extrabold tabular-nums text-ink-950">
                      {rhResult.diff.count_a}
                    </div>
                  </div>
                  <div className="border-x border-slate-200 px-2">
                    <div className="text-xs font-semibold text-brand-700">Diferença</div>
                    <div className="mt-1 font-display text-2xl font-extrabold tabular-nums text-brand-700">
                      {rhResult.diff.net_diff > 0 ? `+${rhResult.diff.net_diff}` : rhResult.diff.net_diff}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs font-medium text-slate-500">
                      Base RH ({formatDatePt(rhResult.diff.date_b).slice(0, 5)})
                    </div>
                    <div className="mt-1 font-display text-3xl font-extrabold tabular-nums text-ink-950">
                      {rhResult.diff.count_b}
                    </div>
                  </div>
                </div>

                {/* Quebra financeira limpa estilo recibo */}
                <div className="divide-y divide-slate-100 rounded-xl border border-slate-200/80 text-sm">
                  <div className="flex items-center justify-between px-4 py-3">
                    <div>
                      <span className="font-semibold text-ink-950">
                        {rhResult.diff.exits_before_or_on_date_a} saídas até {formatDatePt(rhResult.diff.date_a).slice(0, 5)}
                      </span>
                      <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">
                        crédito sugerido
                      </span>
                    </div>
                    <span className="font-mono font-bold tabular-nums text-ink-950">
                      {formatBRL(rhResult.diff.monetary_impact_before_cutoff)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between px-4 py-3">
                    <span className="text-slate-600">
                      {rhResult.diff.exits_after_date_a} saídas após {formatDatePt(rhResult.diff.date_a).slice(0, 5)}
                    </span>
                    <span className="font-mono font-semibold tabular-nums text-slate-700">
                      {formatBRL(rhResult.diff.monetary_impact_after_cutoff)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between bg-slate-50 px-4 py-3 font-bold">
                    <span className="text-ink-950">Impacto total da diferença</span>
                    <span className="font-mono tabular-nums text-brand-700">
                      {formatBRL(rhResult.diff.monetary_impact_total)}
                    </span>
                  </div>
                </div>
              </>
            )}

            {/* Gráfico Minimalista "Evolução do Mês" */}
            {calc && (
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wide text-slate-500">
                    Evolução diária ({formatCompetenciaPt(competencia)})
                  </span>
                  <span className="font-mono text-xs font-semibold tabular-nums text-ink-950">
                    Auditado: {formatBRL(calc.total_amount)}
                  </span>
                </div>
                <div className="h-48 w-full min-w-0">
                  <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                    <AreaChart data={calc.daily_series} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                      <defs>
                        <linearGradient id="mediArea" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#00A88F" stopOpacity={0.22} />
                          <stop offset="100%" stopColor="#00A88F" stopOpacity={0.0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#F1F5F9" />
                      <XAxis
                        dataKey="date"
                        tickFormatter={(v: string) => v.slice(8, 10)}
                        tick={{ fontSize: 11, fill: '#64748B' }}
                        axisLine={false}
                        tickLine={false}
                        minTickGap={18}
                      />
                      <YAxis
                        domain={[
                          (min: number) => Math.max(0, Math.floor(min - Math.max(10, min * 0.04))),
                          (max: number) => Math.ceil(max + Math.max(10, max * 0.04)),
                        ]}
                        tick={{ fontSize: 11, fill: '#64748B' }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip
                        formatter={(val: number) => [formatInt(val), 'Vidas ativas']}
                        labelFormatter={(lbl: string) => formatDatePt(lbl)}
                        contentStyle={{ borderRadius: 12, borderColor: '#E2E8F0', fontSize: 13 }}
                      />
                      <Area
                        type="monotone"
                        dataKey="active_vidas"
                        stroke="#00A88F"
                        strokeWidth={2.5}
                        fill="url(#mediArea)"
                        isAnimationActive={false}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>

                {/* Simulador contextual discreto para clientes com regra configurável */}
                {activeRule?.counting_method === 'monthly_peak' && (
                  <div className="mt-3 flex items-center justify-between rounded-xl bg-slate-50 px-3.5 py-2 text-xs">
                    <span className="font-semibold text-slate-700">Critério de rateio (3 empresas):</span>
                    <select
                      aria-label="Critério de rateio"
                      value={policy.apportionment_basis || 'person_days'}
                      onChange={(e) =>
                        setPolicy({
                          ...policy,
                          apportionment_basis: e.target.value as 'person_days' | 'peak_day' | 'last_day',
                        })
                      }
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 font-semibold text-ink-950"
                    >
                      <option value="person_days">Dias ativos no mês</option>
                      <option value="peak_day">Dia do pico</option>
                      <option value="last_day">Último dia</option>
                    </select>
                  </div>
                )}

                {activeRule?.payment_timing === 'prepaid_with_trueup' && (
                  <div className="mt-3 flex items-center justify-between rounded-xl bg-slate-50 px-3.5 py-2 text-xs">
                    <span className="font-semibold text-slate-700">Critério de compensação pré-paga:</span>
                    <select
                      aria-label="Critério de compensação"
                      value={policy.prepaid_trueup_metric || 'snapshot_day_26'}
                      onChange={(e) =>
                        setPolicy({
                          ...policy,
                          prepaid_trueup_metric: e.target.value as 'snapshot_day_26' | 'daily_average' | 'active_any_day',
                        })
                      }
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 font-semibold text-ink-950"
                    >
                      <option value="snapshot_day_26">Posição dia 26</option>
                      <option value="daily_average">Média diária</option>
                      <option value="active_any_day">Ativo ≥1 dia</option>
                    </select>
                  </div>
                )}

                {activeRule?.counting_method === 'pro_rata_day' && (
                  <div className="mt-3 flex items-center justify-between rounded-xl bg-slate-50 px-3.5 py-2 text-xs">
                    <span className="font-semibold text-slate-700">Regra do dia de saída (pró-rata):</span>
                    <select
                      aria-label="Regra pró-rata"
                      value={policy.pro_rata_exit_inclusive ? 'inclusive' : 'exclusive'}
                      onChange={(e) =>
                        setPolicy({ ...policy, pro_rata_exit_inclusive: e.target.value === 'inclusive' })
                      }
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 font-semibold text-ink-950"
                    >
                      <option value="exclusive">Não cobra dia da saída</option>
                      <option value="inclusive">Cobra dia da saída</option>
                    </select>
                  </div>
                )}
              </div>
            )}

            {/* Ações do Extrato */}
            <div className="no-print flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
              {rhResult && (
                <a
                  href={api.exportDiffCsvUrl(cliente, dateA, clockA, dateB, clockB)}
                  className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-ink-950 px-4 py-1.5 text-xs font-semibold text-white hover:bg-ink-800"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  Exportar CSV ({rhResult.diff.people.length})
                </a>
              )}
              <button
                type="button"
                onClick={() => window.print()}
                className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full border border-slate-300 bg-white px-4 py-1.5 text-xs font-semibold text-ink-950 hover:bg-slate-50"
              >
                <Printer className="h-3.5 w-3.5" aria-hidden="true" />
                Imprimir PDF
              </button>
              {rhResult && (
                <button
                  type="button"
                  onClick={() => setShowPeople((v) => !v)}
                  aria-expanded={showPeople}
                  className="inline-flex min-h-[40px] items-center gap-1 rounded-full px-3 text-xs font-semibold text-brand-700 hover:bg-brand-50"
                >
                  Ver {rhResult.diff.people.length} pessoas
                  {showPeople ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                </button>
              )}
              {calc && (
                <button
                  type="button"
                  onClick={() => setShowTrace((v) => !v)}
                  aria-expanded={showTrace}
                  className="inline-flex min-h-[40px] items-center gap-1 rounded-full px-3 text-xs font-semibold text-slate-600 hover:bg-slate-100"
                >
                  Fórmula
                  {showTrace ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                </button>
              )}
            </div>
          </div>
        </section>

        {/* DIREITA: Mensagem Pronta Editável (E-mail / WhatsApp) */}
        <section
          aria-label="Mensagem pronta para o RH"
          className="flex flex-col overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-card lg:col-span-6"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-6 py-4">
            <div className="inline-flex rounded-full bg-slate-100 p-1" role="group" aria-label="Canal de envio">
              <button
                type="button"
                onClick={() => {
                  setChannel('email');
                  fetchRh({ ch: 'email' });
                }}
                aria-pressed={channel === 'email'}
                className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-full px-3.5 text-xs font-semibold transition ${
                  channel === 'email' ? 'bg-ink-950 text-white shadow-sm' : 'text-slate-600 hover:text-ink-950'
                }`}
              >
                <Mail className="h-3.5 w-3.5" aria-hidden="true" /> E-mail
              </button>
              <button
                type="button"
                onClick={() => {
                  setChannel('whatsapp');
                  fetchRh({ ch: 'whatsapp' });
                }}
                aria-pressed={channel === 'whatsapp'}
                className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-full px-3.5 text-xs font-semibold transition ${
                  channel === 'whatsapp' ? 'bg-emerald-600 text-white shadow-sm' : 'text-slate-600 hover:text-ink-950'
                }`}
              >
                <MessageCircle className="h-3.5 w-3.5" aria-hidden="true" /> WhatsApp
              </button>
            </div>

            <div className="no-print flex items-center gap-2">
              <button
                type="button"
                onClick={() => fetchRh()}
                disabled={loadingRh}
                title="Atualizar rascunho"
                className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-slate-200 text-slate-600 hover:bg-slate-100"
              >
                <RefreshCw className={`h-4 w-4 ${loadingRh ? 'animate-spin' : ''}`} />
              </button>
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full bg-brand-600 px-4 py-1.5 text-xs font-bold text-white shadow-sm transition hover:bg-brand-700"
              >
                {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? 'Copiado!' : 'Copiar resposta'}
              </button>
            </div>
          </div>

          <div className="flex flex-1 flex-col gap-4 p-6">
            {/* Pergunta do cliente em citação limpa */}
            <div className="rounded-xl bg-slate-50 px-4 py-3">
              <label htmlFor="rh-quote" className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                Mensagem do RH
              </label>
              <textarea
                id="rh-quote"
                rows={2}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                className="mt-1 w-full resize-none bg-transparent text-sm font-medium leading-snug text-ink-950 focus:outline-none"
              />
            </div>

            {channel === 'email' && rhResult && (
              <div className="text-sm text-slate-600">
                <span className="font-semibold text-ink-950">Assunto:</span> {rhResult.subject}
              </div>
            )}

            {/* Editor limpo direto (prático de verdade para CS ajustar e copiar!) */}
            <textarea
              aria-label="Texto da resposta ao RH"
              value={editableDraft}
              onChange={(e) => setEditableDraft(e.target.value)}
              rows={13}
              className={`flex-1 resize-none rounded-2xl border p-4 text-sm leading-relaxed text-slate-800 focus:border-brand-500 focus:outline-none ${
                channel === 'whatsapp'
                  ? 'border-emerald-200 bg-emerald-50/40'
                  : 'border-slate-200 bg-white'
              }`}
            />

            {rhResult && (
              <div className="space-y-2 rounded-xl bg-slate-50 px-4 py-3 text-xs leading-relaxed text-slate-600">
                {rhResult.ai_interpretation && <p><strong className="text-ink-950">Síntese interna da IA:</strong> {rhResult.ai_interpretation}</p>}
                {rhResult.evidence_refs.length > 0 && <p><strong className="text-ink-950">Evidências referenciadas:</strong> {rhResult.evidence_refs.join(', ')}</p>}
                <p><strong className="text-ink-950">Orientação de CS:</strong> {rhResult.internal_cs_guidance}</p>
                <p>Rascunho {rhResult.validation_status === 'llm_validated' ? 'com interpretação assistida' : 'determinístico'} · revisão humana obrigatória{rhResult.llm_model_attempted ? ` · ${rhResult.llm_model_attempted}` : ''}</p>
              </div>
            )}
          </div>
        </section>
      </div>

      {/* Gaveta limpa: Lista Nominal (só aparece quando o usuário pede!) */}
      {showPeople && rhResult && (
        <section className="overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-card">
          <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
            <h3 className="text-sm font-bold text-ink-950">
              Movimentações exatas ({rhResult.diff.people.length})
            </h3>
            <span className="font-mono text-xs font-semibold text-slate-500">
              {formatDatePt(rhResult.diff.date_a).slice(0, 10)} → {formatDatePt(rhResult.diff.date_b).slice(0, 10)}
            </span>
          </div>
          <div className="max-h-72 overflow-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-3">ID</th>
                  <th className="px-4 py-3">Vínculo</th>
                  <th className="px-4 py-3">Plano</th>
                  <th className="px-4 py-3">Desligamento</th>
                  <th className="px-4 py-3">Recebido em</th>
                  <th className="px-4 py-3">Antes do corte?</th>
                  <th className="px-6 py-3 text-right">Valor</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rhResult.diff.people.slice(0, 60).map((p) => (
                  <tr key={`${p.pessoa_id}-${p.data_processamento}`} className="hover:bg-slate-50">
                    <td className="px-6 py-2.5 font-mono text-xs font-semibold text-ink-950">{p.pessoa_id}</td>
                    <td className="px-4 py-2.5 capitalize text-slate-700">{p.tipo}</td>
                    <td className="px-4 py-2.5 text-slate-800">{p.plano}</td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-700">{formatDatePt(p.data_informada)}</td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-500">{formatDatePt(p.data_processamento)}</td>
                    <td className="px-4 py-2.5">
                      {p.occurred_before_cutoff ? (
                        <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900">
                          Sim
                        </span>
                      ) : (
                        <span className="text-xs text-slate-500">Após corte</span>
                      )}
                    </td>
                    <td className="px-6 py-2.5 text-right font-mono font-semibold tabular-nums text-ink-950">
                      {formatBRL(p.unit_price)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Gaveta limpa: Memória de Cálculo */}
      {showTrace && calc && (
        <section className="overflow-hidden rounded-2xl border border-slate-200/90 bg-white p-6 shadow-card">
          <h3 className="text-sm font-bold text-ink-950">Memória de cálculo ({calc.clause_ref})</h3>
          <ol className="mt-4 divide-y divide-slate-100">
            {calc.formula_trace.map((st) => (
              <li key={st.step} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <span className="text-sm font-semibold text-ink-950">
                    {st.step}. {st.label}
                  </span>
                  <p className="text-xs text-slate-600">{st.detail}</p>
                </div>
                <span className="font-mono text-xs font-bold text-brand-700">{st.value}</span>
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
};
