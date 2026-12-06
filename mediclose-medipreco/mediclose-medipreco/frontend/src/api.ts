import type {
  BillingCalculationResult,
  CommercialSimulationResponse,
  ContractExtractionResponse,
  ContractPdfMeta,
  ContractRuleSpec,
  CsDashboardResponse,
  InterventionPlan,
  PortfolioReconciliationResponse,
  ProgressiveTierInput,
  RhResponderResponse,
  SimulationPolicy,
} from './types';

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(options?.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Erro ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const formatBRL = (value: number): string =>
  new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(value);

export const formatInt = (value: number): string =>
  new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 2 }).format(value);

export const api = {
  health: () =>
    request<{
      status: string;
      service: string;
      llm_provider: string;
      clients_loaded: number;
      events_loaded: number;
      invoices_loaded: number;
    }>('/api/health'),

  csDashboard: () => request<CsDashboardResponse>('/api/cs/dashboard'),

  interventionPlan: (cliente: string, useLlm: boolean) =>
    request<InterventionPlan>(`/api/cs/intervention-plan/${encodeURIComponent(cliente)}?use_llm=${useLlm}`, { method: 'POST' }),

  listContracts: () => request<ContractRuleSpec[]>('/api/contracts'),

  listContractPdfs: () => request<ContractPdfMeta[]>('/api/contracts/pdfs'),

  extractKitContract: (filename: string, useLlm = true) =>
    request<ContractExtractionResponse>(
      `/api/contracts/extract-kit/${encodeURIComponent(filename)}?use_llm=${useLlm}`,
      { method: 'POST' },
    ),

  extractUploadedContract: async (file: File, useLlm = true): Promise<ContractExtractionResponse> => {
    const fd = new FormData();
    fd.append('file', file);
    const res = await fetch(`/api/contracts/extract-upload?use_llm=${useLlm}`, {
      method: 'POST',
      body: fd,
    });
    if (!res.ok) throw new Error(await res.text());
    return res.json() as Promise<ContractExtractionResponse>;
  },

  reconcileMonth: (competencia: string, policy: SimulationPolicy) =>
    request<PortfolioReconciliationResponse>(`/api/reconciliation/${competencia}`, {
      method: 'POST',
      body: JSON.stringify(policy),
    }),

  calculateClient: (cliente: string, competencia: string, policy: SimulationPolicy) =>
    request<BillingCalculationResult>(
      `/api/clients/${encodeURIComponent(cliente)}/calculate/${competencia}`,
      {
        method: 'POST',
        body: JSON.stringify(policy),
      },
    ),

  respondToRh: (payload: {
    cliente: string;
    question: string;
    date_a: string;
    clock_a: 'data_processamento' | 'data_informada';
    date_b: string;
    clock_b: 'data_processamento' | 'data_informada';
    channel: 'email' | 'whatsapp';
    use_llm: boolean;
  }) =>
    request<RhResponderResponse>('/api/cs/rh-responder', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  exportDiffCsvUrl: (
    cliente: string,
    date_a: string,
    clock_a: string,
    date_b: string,
    clock_b: string,
  ) => {
    const q = new URLSearchParams({ date_a, clock_a, date_b, clock_b });
    return `/api/clients/${encodeURIComponent(cliente)}/diff/export-csv?${q.toString()}`;
  },

  simulateCommercialTiers: (payload: {
    cliente: string;
    simulated_lives: number;
    progressive_tiers: ProgressiveTierInput[];
  }) =>
    request<CommercialSimulationResponse>('/api/commercial/simulate-tiers', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
