import React, { useEffect, useState } from 'react';
import { Type } from 'lucide-react';
import { api } from './api';
import type { ContractRuleSpec, CsDashboardResponse } from './types';
import { CsDashboardPage } from './pages/CsDashboardPage';
import { ClientDossierPage } from './pages/ClientDossierPage';
import { CommercialSimulatorPage } from './pages/CommercialSimulatorPage';
import { ClosingAndContractsPage } from './pages/ClosingAndContractsPage';
import { EvidencePage } from './pages/EvidencePage';

type TabId = 'carteira' | 'rh' | 'simulador' | 'fechamento' | 'quality' | 'productivity';

const TABS: Array<{ id: TabId; label: string }> = [
  { id: 'carteira', label: 'Carteira' },
  { id: 'rh', label: 'Responder RH' },
  { id: 'simulador', label: 'Simulador Delta' },
  { id: 'fechamento', label: 'Fechamento & PDFs' },
  { id: 'quality', label: 'Qualidade do copiloto' },
  { id: 'productivity', label: 'Ganho de produtividade' },
];

/** Marca geométrica inspirada no emblema da Medipreço (cruz clínica dentro de anel) */
const MediCloseMark: React.FC = () => (
  <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden="true">
    <rect width="32" height="32" rx="9" fill="#071A26" />
    <circle cx="16" cy="16" r="9.5" stroke="#00A88F" strokeWidth="1.75" />
    <path
      d="M16 11V21M11 16H21"
      stroke="#FFFFFF"
      strokeWidth="2.4"
      strokeLinecap="round"
    />
  </svg>
);

export function App() {
  const [tab, setTab] = useState<TabId>('carteira');
  const [closingSubTab, setClosingSubTab] = useState<'auditoria' | 'pdfs'>('auditoria');
  const [dashboard, setDashboard] = useState<CsDashboardResponse | null>(null);
  const [contracts, setContracts] = useState<ContractRuleSpec[]>([]);
  const [selectedClient, setSelectedClient] = useState<string>('Aurora Logística');
  const [autoRh, setAutoRh] = useState<boolean>(false);
  const [largeText, setLargeText] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle('text-large', largeText);
  }, [largeText]);

  useEffect(() => {
    Promise.all([api.csDashboard(), api.listContracts()])
      .then(([d, c]) => {
        setDashboard(d);
        setContracts(c);
      })
      .catch((err) => setError(`Não foi possível conectar ao servidor local: ${String(err)}`));
  }, []);

  const openClientDossier = (cliente: string, openRh = false) => {
    setSelectedClient(cliente);
    setAutoRh(openRh);
    setTab('rh');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const openClosing = (sub: 'auditoria' | 'pdfs' = 'auditoria') => {
    setClosingSubTab(sub);
    setTab('fechamento');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="min-h-screen bg-[#FAFAFA] text-slate-900">
      <a
        href="#conteudo-principal"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-ink-950 focus:px-4 py-2 text-sm font-semibold text-white"
      >
        Ir para o conteúdo principal
      </a>

      {/* Topbar minimalista e elegante estilo Stripe / Linear */}
      <header className="no-print sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1220px] flex-wrap items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
          {/* Marca */}
          <button
            type="button"
            onClick={() => setTab('carteira')}
            className="flex items-center gap-2.5 text-left"
          >
            <MediCloseMark />
            <div className="leading-none">
              <span className="font-display text-[17px] font-extrabold tracking-tight text-ink-950">
                mediclose
              </span>
              <span className="ml-2 hidden rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold text-slate-600 sm:inline-block">
                Medipreço
              </span>
            </div>
          </button>

          {/* Segmented Navigation — 4 áreas práticas */}
          <nav
            aria-label="Navegação principal"
            className="flex flex-wrap items-center gap-1 rounded-full border border-slate-200/90 bg-slate-100/80 p-1"
          >
            {TABS.map((t) => {
              const active = tab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => {
                    setAutoRh(false);
                    setTab(t.id);
                  }}
                  aria-current={active ? 'page' : undefined}
                  className={`min-h-[38px] rounded-full px-4 py-1.5 text-sm font-semibold transition ${
                    active
                      ? 'bg-ink-950 text-white shadow-sm'
                      : 'text-slate-600 hover:text-ink-950'
                  }`}
                >
                  {t.label}
                </button>
              );
            })}
          </nav>

          {/* Acessibilidade discreta + indicador ao vivo */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setLargeText((v) => !v)}
              aria-pressed={largeText}
              title="Alternar tamanho do texto (acessibilidade)"
              className={`inline-flex min-h-[38px] items-center gap-1.5 rounded-full border px-3 text-xs font-semibold transition ${
                largeText
                  ? 'border-brand-600 bg-brand-50 text-brand-700'
                  : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:text-ink-950'
              }`}
            >
              <Type className="h-3.5 w-3.5" aria-hidden="true" />
              {largeText ? 'A−' : 'A+'}
            </button>
          </div>
        </div>
      </header>

      {/* Conteúdo principal */}
      <main id="conteudo-principal" className="mx-auto max-w-[1220px] px-5 py-8 sm:px-8 sm:py-10">
        {error && (
          <div role="alert" className="mb-8 rounded-2xl border border-rose-200 bg-white p-5 text-sm text-rose-700 shadow-card">
            <strong>Sem conexão com o servidor local:</strong> {error}
          </div>
        )}

        {!dashboard && !error && (
          <div className="py-24 text-center text-sm font-medium text-slate-500">
            Carregando base auditada da Medipreço…
          </div>
        )}

        {dashboard && tab === 'carteira' && (
          <CsDashboardPage
            data={dashboard}
            onOpenClientDossier={openClientDossier}
            onOpenCommercialSimulator={() => setTab('simulador')}
            onOpenClosingAudit={() => openClosing('auditoria')}
          />
        )}

        {contracts.length > 0 && tab === 'rh' && (
          <ClientDossierPage
            contracts={contracts}
            initialClient={selectedClient}
            autoRunRhResponder={autoRh}
          />
        )}

        {tab === 'simulador' && <CommercialSimulatorPage />}
        {(tab === 'quality' || tab === 'productivity') && <EvidencePage kind={tab} />}

        {tab === 'fechamento' && (
          <ClosingAndContractsPage
            initialSubTab={closingSubTab}
            onOpenClient={(cli) => openClientDossier(cli, false)}
          />
        )}
      </main>
    </div>
  );
}

export default App;
