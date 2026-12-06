import React, { useEffect, useState } from 'react';
import {
  ChevronDown,
  ChevronUp,
  FileText,
  Upload,
} from 'lucide-react';
import { api, formatBRL, formatInt } from '../api';
import type {
  ContractExtractionResponse,
  ContractPdfMeta,
  PortfolioReconciliationResponse,
  SimulationPolicy,
} from '../types';
import {
  formatCompetenciaShort,
  labelBillingUnit,
  labelCountingMethod,
  labelInvoiceSplitting,
  labelPaymentTiming,
  labelPricingModel,
} from '../utils/labels';

interface Props {
  initialSubTab?: 'auditoria' | 'pdfs';
  onOpenClient: (cliente: string) => void;
}

/** Switch elegante estilo iOS */
const ToggleSwitch: React.FC<{
  checked: boolean;
  onChange: (next: boolean) => void;
  label: string;
}> = ({ checked, onChange, label }) => (
  <button
    type="button"
    role="switch"
    aria-checked={checked}
    onClick={() => onChange(!checked)}
    className="inline-flex min-h-[38px] items-center gap-2.5 rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-ink-950 transition hover:border-slate-300"
  >
    <span
      className={`relative inline-flex h-5 w-9 shrink-0 rounded-full transition-colors ${
        checked ? 'bg-brand-500' : 'bg-slate-300'
      }`}
      aria-hidden="true"
    >
      <span
        className={`inline-block h-4 w-4 translate-y-0.5 rounded-full bg-white shadow transition-transform ${
          checked ? 'translate-x-4' : 'translate-x-0.5'
        }`}
      />
    </span>
    <span>{label}</span>
  </button>
);

export const ClosingAndContractsPage: React.FC<Props> = ({
  initialSubTab = 'auditoria',
  onOpenClient,
}) => {
  const [subTab, setSubTab] = useState<'auditoria' | 'pdfs'>(initialSubTab);

  // Estado Auditoria Mensal
  const [competencia, setCompetencia] = useState('2026-10');
  const [policy, setPolicy] = useState<SimulationPolicy>({
    date_clock: 'data_informada',
    exclude_operational_reversals: true,
    deduplicate_across_cnpjs: true,
    include_prepaid_trueup: true,
  });
  const [audit, setAudit] = useState<PortfolioReconciliationResponse | null>(null);
  const [expandedRow, setExpandedRow] = useState<string | null>(null);

  // Estado Leitor de PDFs
  const [pdfs, setPdfs] = useState<ContractPdfMeta[]>([]);
  const [selectedPdf, setSelectedPdf] = useState<string>('');
  const [extracted, setExtracted] = useState<ContractExtractionResponse | null>(null);
  const [loadingPdf, setLoadingPdf] = useState(false);
  const [checked, setChecked] = useState<Record<number, boolean>>({});
  const [showRaw, setShowRaw] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);

  useEffect(() => {
    setSubTab(initialSubTab);
  }, [initialSubTab]);

  useEffect(() => {
    let alive = true;
    api.reconcileMonth(competencia, policy).then((res) => {
      if (alive) setAudit(res);
    });
    return () => {
      alive = false;
    };
  }, [competencia, policy]);

  useEffect(() => {
    if (subTab === 'pdfs' && pdfs.length === 0) {
      api.listContractPdfs().then((list) => {
        setPdfs(list);
        if (list.length > 0) extractKit(list[0].filename);
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [subTab]);

  const extractKit = async (filename: string) => {
    setSelectedPdf(filename);
    setLoadingPdf(true);
    setPdfError(null);
    setChecked({});
    try {
      const res = await api.extractKitContract(filename, true);
      setExtracted(res);
    } catch (e) {
      setPdfError(String(e));
    } finally {
      setLoadingPdf(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setSelectedPdf(file.name);
    setLoadingPdf(true);
    setPdfError(null);
    setChecked({});
    try {
      const res = await api.extractUploadedContract(file, true);
      setExtracted(res);
    } catch (err) {
      setPdfError(String(err));
    } finally {
      setLoadingPdf(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Cabeçalho com sub-abas limpas */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <h1 className="text-3xl font-extrabold text-ink-950">
          {subTab === 'auditoria' ? 'Fechamento do Mês' : 'Contratos em PDF'}
        </h1>

        <div className="inline-flex rounded-full border border-slate-200 bg-white p-1 shadow-card" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={subTab === 'auditoria'}
            onClick={() => setSubTab('auditoria')}
            className={`min-h-[38px] rounded-full px-4 text-sm font-semibold transition ${
              subTab === 'auditoria' ? 'bg-ink-950 text-white' : 'text-slate-600 hover:text-ink-950'
            }`}
          >
            Auditoria Mensal
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={subTab === 'pdfs'}
            onClick={() => setSubTab('pdfs')}
            className={`min-h-[38px] rounded-full px-4 text-sm font-semibold transition ${
              subTab === 'pdfs' ? 'bg-ink-950 text-white' : 'text-slate-600 hover:text-ink-950'
            }`}
          >
            Leitor de PDFs (6)
          </button>
        </div>
      </div>

      {/* SUB-ABA 1: AUDITORIA MENSAL */}
      {subTab === 'auditoria' && (
        <div className="space-y-6">
          {/* Barra compacta de competência + switches iOS */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200/90 bg-white p-4 shadow-card">
            <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Competência">
              {['2026-08', '2026-09', '2026-10', '2026-11'].map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setCompetencia(m)}
                  aria-pressed={competencia === m}
                  className={`min-h-[36px] rounded-full px-3.5 text-xs font-semibold transition ${
                    competencia === m
                      ? 'bg-ink-950 text-white'
                      : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                  }`}
                >
                  {formatCompetenciaShort(m)}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <ToggleSwitch
                checked={policy.exclude_operational_reversals}
                onChange={(v) => setPolicy({ ...policy, exclude_operational_reversals: v })}
                label="Isolar estornos"
              />
              <ToggleSwitch
                checked={policy.deduplicate_across_cnpjs}
                onChange={(v) => setPolicy({ ...policy, deduplicate_across_cnpjs: v })}
                label="Deduplicar CNPJs"
              />
              <ToggleSwitch
                checked={policy.include_prepaid_trueup}
                onChange={(v) => setPolicy({ ...policy, include_prepaid_trueup: v })}
                label="Compensação pré-paga"
              />
              <select
                aria-label="Relógio de apuração"
                value={policy.date_clock}
                onChange={(e) =>
                  setPolicy({ ...policy, date_clock: e.target.value as 'data_informada' | 'data_processamento' })
                }
                className="min-h-[38px] rounded-full border border-slate-200 bg-slate-50 px-3.5 text-xs font-semibold text-ink-950"
              >
                <option value="data_informada">Data real (RH)</option>
                <option value="data_processamento">Data recebimento</option>
              </select>
            </div>
          </div>

          {/* Totais + Tabela limpa */}
          {audit && (
            <section className="overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-card">
              <div className="grid grid-cols-1 divide-y divide-slate-100 border-b border-slate-100 sm:grid-cols-3 sm:divide-x sm:divide-y-0">
                <div className="px-6 py-4">
                  <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Faturado hoje</div>
                  <div className="mt-1 font-display text-2xl font-extrabold tabular-nums text-ink-950">
                    {formatBRL(audit.total_billed)}
                  </div>
                </div>
                <div className="px-6 py-4">
                  <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Auditado pelo motor</div>
                  <div className="mt-1 font-display text-2xl font-extrabold tabular-nums text-brand-700">
                    {formatBRL(audit.total_engine)}
                  </div>
                </div>
                <div className="px-6 py-4">
                  <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Erros bloqueados</div>
                  <div className="mt-1 font-display text-2xl font-extrabold tabular-nums text-ink-950">
                    {formatBRL(audit.total_reversals_avoided + audit.total_duplicates_avoided)}
                  </div>
                </div>
              </div>

              <div className="divide-y divide-slate-100">
                {audit.rows.map((row) => {
                  const isOpen = expandedRow === row.cliente;
                  return (
                    <div key={row.cliente} className="transition hover:bg-slate-50/60">
                      <div
                        className="flex cursor-pointer flex-col gap-3 px-6 py-4 lg:flex-row lg:items-center lg:justify-between"
                        onClick={() => setExpandedRow(isOpen ? null : row.cliente)}
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-[15px] font-bold text-ink-950">{row.cliente}</span>
                            {row.human_spreadsheet_error && (
                              <span className="rounded-full bg-rose-100 px-2.5 py-0.5 text-xs font-bold text-rose-800">
                                Erro de planilha
                              </span>
                            )}
                            {row.calculation.reversals_excluded_count > 0 && (
                              <span className="rounded-full bg-brand-50 px-2.5 py-0.5 text-xs font-bold text-brand-700">
                                −{row.calculation.reversals_excluded_count} estorno
                              </span>
                            )}
                            {row.calculation.minimum_applied && (
                              <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-bold text-amber-900">
                                Mínimo 500
                              </span>
                            )}
                          </div>
                          <p className="mt-0.5 text-sm text-slate-600">{row.root_cause}</p>
                        </div>

                        <div className="flex flex-wrap items-center gap-6">
                          <div className="text-right">
                            <div className="text-[11px] text-slate-500">Faturado</div>
                            <div className="font-mono text-sm font-semibold tabular-nums text-slate-700">
                              {formatBRL(row.billed_amount)}
                            </div>
                          </div>
                          <div className="text-right">
                            <div className="text-[11px] text-slate-500">Auditado</div>
                            <div className="font-mono text-sm font-bold tabular-nums text-ink-950">
                              {formatBRL(row.engine_amount)}
                            </div>
                          </div>
                          <div className="min-w-[100px] text-right">
                            <span
                              className={`inline-block rounded-full px-2.5 py-1 font-mono text-xs font-bold tabular-nums ${
                                Math.abs(row.delta_amount) < 0.05
                                  ? 'bg-emerald-50 text-emerald-700'
                                  : row.delta_amount < 0
                                    ? 'bg-rose-50 text-rose-700'
                                    : 'bg-sky-50 text-sky-800'
                              }`}
                            >
                              {row.delta_amount > 0 ? '+' : ''}
                              {formatBRL(row.delta_amount)}
                            </span>
                          </div>
                          <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                            <button
                              type="button"
                              onClick={() => onOpenClient(row.cliente)}
                              className="rounded-full bg-slate-100 px-3 py-1.5 text-xs font-semibold text-ink-950 hover:bg-slate-200"
                            >
                              Dossiê
                            </button>
                            <button
                              type="button"
                              onClick={() => setExpandedRow(isOpen ? null : row.cliente)}
                              aria-expanded={isOpen}
                              aria-label={`Expandir detalhes de ${row.cliente}`}
                              className="inline-flex h-8 w-8 items-center justify-center rounded-full text-slate-500 hover:bg-slate-100"
                            >
                              {isOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                            </button>
                          </div>
                        </div>
                      </div>

                      {isOpen && (
                        <div className="grid grid-cols-1 gap-4 border-t border-slate-100 bg-slate-50/70 px-6 py-4 lg:grid-cols-2">
                          <div className="space-y-2">
                            <div className="text-xs font-bold uppercase tracking-wide text-slate-500">
                              Fórmula ({row.calculation.clause_ref})
                            </div>
                            {row.calculation.formula_trace.map((st) => (
                              <div key={st.step} className="rounded-xl border border-slate-200/80 bg-white p-3 text-xs">
                                <div className="flex justify-between font-bold text-ink-950">
                                  <span>{st.step}. {st.label}</span>
                                  <span className="font-mono text-brand-700">{st.value}</span>
                                </div>
                                <p className="mt-0.5 text-slate-600">{st.detail}</p>
                              </div>
                            ))}
                          </div>
                          <div className="space-y-2">
                            <div className="text-xs font-bold uppercase tracking-wide text-slate-500">
                              Notas geradas
                            </div>
                            {row.calculation.invoices.map((inv, idx) => (
                              <div
                                key={idx}
                                className="flex items-center justify-between rounded-xl border border-slate-200/80 bg-white px-4 py-3 text-sm"
                              >
                                <div>
                                  <div className="font-bold text-ink-950">{inv.tomador}</div>
                                  <div className="text-xs text-slate-500">
                                    {inv.item} · {formatInt(inv.quantidade)} × {formatBRL(inv.valor_unitario)}
                                  </div>
                                </div>
                                <span className="font-mono font-bold tabular-nums text-ink-950">
                                  {formatBRL(inv.valor_item)}
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </section>
          )}
        </div>
      )}

      {/* SUB-ABA 2: LEITOR DE CONTRATOS PDF */}
      {subTab === 'pdfs' && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2">
              {pdfs.map((p) => {
                const active = selectedPdf === p.filename;
                return (
                  <button
                    key={p.filename}
                    type="button"
                    onClick={() => extractKit(p.filename)}
                    aria-pressed={active}
                    className={`inline-flex min-h-[40px] items-center gap-2 rounded-full px-4 text-sm font-semibold transition ${
                      active
                        ? 'bg-ink-950 text-white shadow-sm'
                        : 'border border-slate-200 bg-white text-slate-700 hover:border-slate-300'
                    }`}
                  >
                    <FileText className="h-4 w-4" aria-hidden="true" />
                    {p.cliente}
                  </button>
                );
              })}
            </div>

            <label className="inline-flex min-h-[40px] cursor-pointer items-center gap-2 rounded-full bg-brand-600 px-4 text-sm font-semibold text-white hover:bg-brand-700">
              <Upload className="h-4 w-4" aria-hidden="true" />
              Enviar PDF
              <input type="file" accept=".pdf" onChange={handleUpload} className="sr-only" />
            </label>
          </div>

          {pdfError && (
            <div role="alert" className="rounded-xl border border-rose-200 bg-white p-4 text-sm text-rose-700">
              {pdfError}
            </div>
          )}

          {loadingPdf && (
            <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
              Extraindo regras do contrato PDF…
            </div>
          )}

          {extracted && !loadingPdf && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              {/* Esquerda: Resumo Limpo das 6 Dimensões */}
              <section className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-card lg:col-span-7">
                <div className="flex items-center justify-between border-b border-slate-100 pb-4">
                  <div>
                    <h2 className="text-lg font-bold text-ink-950">{extracted.extracted_rule.cliente}</h2>
                    <p className="text-xs text-slate-500">
                      {extracted.extracted_rule.contract_id} · {extracted.extracted_rule.clause_ref}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowRaw((v) => !v)}
                    className="text-xs font-semibold text-brand-700 hover:underline"
                  >
                    {showRaw ? 'Ocultar texto/JSON' : 'Ver texto & JSON'}
                  </button>
                </div>

                <dl className="divide-y divide-slate-100 text-sm">
                  {[
                    ['Base cobrada', labelBillingUnit(extracted.extracted_rule.billing_unit)],
                    ['Regra do mês', labelCountingMethod(extracted.extracted_rule.counting_method)],
                    ['Estrutura de preço', labelPricingModel(extracted.extracted_rule.pricing_model)],
                    ['Quando paga', labelPaymentTiming(extracted.extracted_rule.payment_timing)],
                    ['Notas fiscais', labelInvoiceSplitting(extracted.extracted_rule.invoice_splitting)],
                    [
                      'Mínimo & prazo',
                      `${extracted.extracted_rule.minimum_lives ? `Mínimo ${extracted.extracted_rule.minimum_lives} vidas` : 'Sem mínimo'} · ${
                        extracted.extracted_rule.sla_business_days
                          ? `Prazo ${extracted.extracted_rule.sla_business_days} dias úteis`
                          : 'Sem prazo contratual'
                      }`,
                    ],
                  ].map(([k, v]) => (
                    <div key={k} className="flex flex-col gap-0.5 py-3 sm:flex-row sm:justify-between sm:gap-4">
                      <dt className="text-slate-500">{k}</dt>
                      <dd className="font-semibold text-ink-950 sm:text-right">{v}</dd>
                    </div>
                  ))}
                </dl>

                {showRaw && (
                  <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
                    <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-3.5 font-sans text-xs text-slate-700">
                      {extracted.remuneration_clause_text}
                    </pre>
                    <pre className="max-h-48 overflow-auto rounded-xl bg-ink-950 p-3.5 font-mono text-[11px] text-brand-100">
                      {JSON.stringify(extracted.extracted_rule, null, 2)}
                    </pre>
                  </div>
                )}
              </section>

              {/* Direita: Pontos de atenção + Checklist */}
              <section className="space-y-4 lg:col-span-5">
                <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-card">
                  <h3 className="text-sm font-bold text-ink-950">
                    Ambiguidades detectadas ({extracted.detected_ambiguities.length})
                  </h3>
                  <div className="mt-3 space-y-3">
                    {extracted.detected_ambiguities.map((amb) => (
                      <div key={amb.code} className="rounded-xl bg-amber-50/70 p-3.5 text-sm">
                        <div className="font-bold text-ink-950">{amb.title}</div>
                        <p className="mt-1 text-xs leading-relaxed text-slate-700">{amb.recommended_policy}</p>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-card">
                  <h3 className="text-sm font-bold text-ink-950">Validação humana pré-ativação</h3>
                  <div className="mt-3 space-y-2">
                    {extracted.human_review_checklist.map((item, idx) => (
                      <label
                        key={idx}
                        className="flex cursor-pointer items-start gap-2.5 rounded-xl bg-slate-50 p-3 text-xs hover:bg-slate-100"
                      >
                        <input
                          type="checkbox"
                          checked={Boolean(checked[idx])}
                          onChange={(e) => setChecked({ ...checked, [idx]: e.target.checked })}
                          className="mt-0.5 h-4 w-4 shrink-0 accent-brand-600"
                        />
                        <span className={checked[idx] ? 'text-slate-400 line-through' : 'text-slate-700'}>
                          {item}
                        </span>
                      </label>
                    ))}
                  </div>
                </div>
              </section>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
