import React, { useEffect, useState } from 'react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { api, formatBRL, formatInt } from '../api';
import type { CommercialSimulationResponse, ProgressiveTierInput } from '../types';

const DEFAULT_TIERS: ProgressiveTierInput[] = [
  { up_to: 3000, unit_price: 9.8 },
  { up_to: 5000, unit_price: 9.0 },
  { up_to: 10000, unit_price: 8.5 },
  { up_to: null, unit_price: 8.0 },
];

export const CommercialSimulatorPage: React.FC = () => {
  const [simulatedLives, setSimulatedLives] = useState(5000);
  const [tiers, setTiers] = useState<ProgressiveTierInput[]>(DEFAULT_TIERS);
  const [sim, setSim] = useState<CommercialSimulationResponse | null>(null);
  const [showTiers, setShowTiers] = useState(false);

  useEffect(() => {
    let alive = true;
    api
      .simulateCommercialTiers({
        cliente: 'Delta Benefícios',
        simulated_lives: simulatedLives,
        progressive_tiers: tiers,
      })
      .then((res) => {
        if (alive) setSim(res);
      });
    return () => {
      alive = false;
    };
  }, [simulatedLives, tiers]);

  const updateTierPrice = (idx: number, val: string) => {
    const num = parseFloat(val);
    if (Number.isNaN(num) || num < 0) return;
    setTiers((prev) => prev.map((t, i) => (i === idx ? { ...t, unit_price: num } : t)));
  };

  return (
    <div className="space-y-6">
      {/* Banner executivo elegante da Medipreço (alto impacto, zero blá-blá-blá) */}
      <section className="overflow-hidden rounded-2xl bg-ink-950 p-6 text-white shadow-elevated sm:p-8">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-xl">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-brand-500">
              {sim ? `${sim.cliente} · ${formatInt(sim.current_real_lives_reference)} vidas · ${sim.reference_period}` : 'Carregando dados contratuais'}
            </span>
            <h1 className="mt-3 text-2xl font-extrabold sm:text-3xl">
              Efeito tarifário próximo de {formatInt(sim?.boundary_lives ?? 5000)} vidas
            </h1>
            <p className="mt-2 text-sm leading-relaxed text-slate-300">
              {sim ? `A fronteira mais próxima está a ${formatInt(Math.abs(sim.distance_to_cliff))} vidas da posição de referência. ` : ''}
              Compare o valor nos dois lados e valide receita, margem e cláusula antes de preparar uma alternativa comercial.
            </p>
          </div>

          <div className="grid shrink-0 grid-cols-2 gap-3 sm:gap-4">
            <div className="rounded-xl bg-white/5 px-5 py-4 ring-1 ring-white/10">
              <div className="text-xs text-slate-400">{formatInt((sim?.boundary_lives ?? 5000) + 1)} vidas</div>
              <div className="mt-1 font-mono text-xl font-bold tabular-nums text-white">{formatBRL(sim?.cliff_after_boundary_total ?? 0)}</div>
            </div>
            <div className="rounded-xl bg-rose-500/15 px-5 py-4 ring-1 ring-rose-400/30">
              <div className="text-xs text-rose-200">{formatInt(sim?.boundary_lives ?? 5000)} vidas</div>
              <div className="mt-1 font-mono text-xl font-bold tabular-nums text-rose-300">{formatBRL(sim?.cliff_at_boundary_total ?? 0)}</div>
            </div>
          </div>
        </div>
      </section>

      {/* Calculadora Interativa */}
      <section className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-card sm:p-8">
        {/* Slider + valor grande + presets */}
        <div className="flex flex-col gap-5 border-b border-slate-100 pb-6">
          <div className="flex flex-wrap items-baseline justify-between gap-4">
            <label htmlFor="sim-slider" className="text-sm font-bold uppercase tracking-wide text-slate-500">
              Volume simulado
            </label>
            <div className="font-display text-4xl font-extrabold tabular-nums text-ink-950">
              {formatInt(simulatedLives)}{' '}
              <span className="text-lg font-medium text-slate-500">vidas</span>
            </div>
          </div>

          <input
            id="sim-slider"
            type="range"
            min={Math.max(1, Math.min(sim?.curve[0]?.lives ?? 4000, simulatedLives))}
            max={Math.max(sim?.curve[sim.curve.length - 1]?.lives ?? 10500, simulatedLives)}
            step={1}
            value={simulatedLives}
            onChange={(e) => setSimulatedLives(Number(e.target.value))}
            className="medi-slider w-full"
          />

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              {[
                { label: `${formatInt(Math.max(1, (sim?.boundary_lives ?? 5000) - 50))} (abaixo)`, val: Math.max(1, (sim?.boundary_lives ?? 5000) - 50) },
                { label: `${formatInt(sim?.boundary_lives ?? 5000)} (limite)`, val: sim?.boundary_lives ?? 5000 },
                { label: `${formatInt((sim?.boundary_lives ?? 5000) + 1)} (acima)`, val: (sim?.boundary_lives ?? 5000) + 1 },
                { label: `${formatInt(sim?.current_real_lives_reference ?? simulatedLives)} (referência)`, val: sim?.current_real_lives_reference ?? simulatedLives },
                { label: `${formatInt((sim?.boundary_lives ?? 5000) + 500)} (cenário)`, val: (sim?.boundary_lives ?? 5000) + 500 },
              ].map((p) => (
                <button
                  key={p.val}
                  type="button"
                  onClick={() => setSimulatedLives(p.val)}
                  aria-pressed={simulatedLives === p.val}
                  className={`min-h-[36px] rounded-full px-3.5 text-xs font-semibold transition ${
                    simulatedLives === p.val
                      ? 'bg-ink-950 text-white'
                      : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => setShowTiers((v) => !v)}
              aria-expanded={showTiers}
              className="inline-flex min-h-[36px] items-center gap-1 rounded-full px-3 text-xs font-semibold text-brand-700 hover:bg-brand-50"
            >
              Ajustar fatias
              {showTiers ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
          </div>

          {showTiers && sim && (
            <div className="grid grid-cols-1 gap-3 rounded-xl bg-slate-50 p-4 sm:grid-cols-2 lg:grid-cols-4">
              {tiers.map((t, idx) => {
                const start = idx === 0 ? 1 : (tiers[idx - 1].up_to || 0) + 1;
                const end = t.up_to ? formatInt(t.up_to) : '∞';
                return (
                  <div key={idx} className="rounded-xl border border-slate-200 bg-white p-3">
                    <label htmlFor={`tier-${idx}`} className="block text-xs font-semibold text-slate-500">
                      {formatInt(start)} a {end} vidas
                    </label>
                    <div className="mt-1.5 flex items-center gap-1">
                      <span className="text-sm text-slate-500">R$</span>
                      <input
                        id={`tier-${idx}`}
                        type="number"
                        step="0.10"
                        value={t.unit_price}
                        onChange={(e) => updateTierPrice(idx, e.target.value)}
                        className="w-full font-mono text-base font-bold text-ink-950 focus:outline-none"
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* 2 Cards Comparativos Limpos */}
        {sim && (
          <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 p-5">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <span className="h-2 w-2 rounded-full bg-rose-500" aria-hidden="true" />
                Contrato atual (degrau)
              </div>
              <div className="mt-2 font-display text-3xl font-extrabold tabular-nums text-ink-950">
                {formatBRL(sim.current_cliff_total)}
              </div>
              <div className="mt-1 text-sm text-slate-600">
                {formatBRL(sim.current_cliff_effective_unit)} por vida
              </div>
            </div>

            <div className="rounded-2xl border border-brand-500/40 bg-brand-50/40 p-5">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-brand-700">
                <span className="h-2 w-2 rounded-full bg-brand-500" aria-hidden="true" />
                Proposta progressiva
              </div>
              <div className="mt-2 font-display text-3xl font-extrabold tabular-nums text-brand-700">
                {formatBRL(sim.proposed_progressive_total)}
              </div>
              <div className="mt-1 text-sm text-slate-700">
                {formatBRL(sim.proposed_progressive_effective_unit)} efetivo · sem salto
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 p-5">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Diferença mensal
              </div>
              <div
                className={`mt-2 font-display text-3xl font-extrabold tabular-nums ${
                  sim.monthly_delta_for_client <= 0 ? 'text-emerald-700' : 'text-ink-950'
                }`}
              >
                {sim.monthly_delta_for_client > 0 ? '+' : ''}
                {formatBRL(sim.monthly_delta_for_client)}
              </div>
              <div className="mt-1 text-sm text-slate-600">
                {sim.monthly_delta_for_client <= 0
                  ? 'Redução mensal no cenário simulado'
                  : 'Previsibilidade na renovação'}
              </div>
            </div>
          </div>
        )}

        {/* Gráfico limpo largura total */}
        {sim && (
          <div className="mt-8 h-80 w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <LineChart data={sim.curve} margin={{ top: 18, right: 20, left: 6, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#F1F5F9" />
                <XAxis
                  dataKey="lives"
                  type="number"
                  domain={[sim.curve[0]?.lives ?? 4000, sim.curve[sim.curve.length - 1]?.lives ?? 10500]}
                  tickFormatter={(v: number) => `${(v / 1000).toFixed(1)}k`}
                  tick={{ fontSize: 12, fill: '#64748B' }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  tickFormatter={(v: number) => `R$ ${(v / 1000).toFixed(0)}k`}
                  tick={{ fontSize: 12, fill: '#64748B' }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  formatter={(val: number, name: string) => [formatBRL(val), name]}
                  labelFormatter={(v: number) => `${formatInt(v)} vidas`}
                  contentStyle={{ borderRadius: 12, borderColor: '#E2E8F0', fontSize: 13 }}
                />
                <Legend wrapperStyle={{ fontSize: 13, paddingTop: 10 }} />
                <ReferenceLine
                  x={simulatedLives}
                  stroke="#071A26"
                  strokeDasharray="3 3"
                  label={{ value: formatInt(simulatedLives), position: 'top', fontSize: 12, fill: '#071A26' }}
                />
                <Line
                  type="linear"
                  dataKey="cliff_total"
                  name="Atual (faixa cheia)"
                  stroke="#E11D48"
                  strokeWidth={2.2}
                  strokeDasharray="6 4"
                  dot={false}
                  isAnimationActive={false}
                />
                <Line
                  type="monotone"
                  dataKey="progressive_total"
                  name="Proposta progressiva"
                  stroke="#00A88F"
                  strokeWidth={3}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>
    </div>
  );
};
