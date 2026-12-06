/** Traduções 100% em português claro para eliminar jargões técnicos da interface. */

const MONTHS_PT: Record<string, string> = {
  '01': 'Janeiro',
  '02': 'Fevereiro',
  '03': 'Março',
  '04': 'Abril',
  '05': 'Maio',
  '06': 'Junho',
  '07': 'Julho',
  '08': 'Agosto',
  '09': 'Setembro',
  '10': 'Outubro',
  '11': 'Novembro',
  '12': 'Dezembro',
};

export function formatCompetenciaPt(ym: string): string {
  const [y, m] = ym.split('-');
  if (!y || !m || !MONTHS_PT[m]) return ym;
  return `${MONTHS_PT[m]} de ${y}`;
}

export function formatCompetenciaShort(ym: string): string {
  const [y, m] = ym.split('-');
  if (!y || !m || !MONTHS_PT[m]) return ym;
  return `${MONTHS_PT[m].slice(0, 3)}/${y.slice(2)}`;
}

export function formatDatePt(iso: string): string {
  if (!iso) return '—';
  const datePart = iso.slice(0, 10);
  const parts = datePart.split('-');
  if (parts.length !== 3) return iso;
  const formatted = `${parts[2]}/${parts[1]}/${parts[0]}`;
  if (iso.length > 10) {
    return `${formatted} às ${iso.slice(11, 16)}`;
  }
  return formatted;
}

export function labelUploadChannel(channel: string): string {
  const map: Record<string, string> = {
    portal_rh: 'Portal Medipreço',
    carga_rh: 'Planilha enviada pelo RH',
    suporte_medipreco: 'Ajuste pelo Suporte',
  };
  return map[channel] || channel;
}

export function labelBillingUnit(unit: string): string {
  return unit === 'titulares' ? 'Somente titulares (dependentes gratuitos)' : 'Todas as vidas (titulares e dependentes)';
}

export function labelCountingMethod(method: string): string {
  const map: Record<string, string> = {
    snapshot_day: 'Posição na data de corte (dia 26)',
    active_any_day: 'Ativa por ao menos 1 dia no mês',
    monthly_peak: 'Pico máximo de vidas no mês',
    pro_rata_day: 'Proporcional aos dias ativos (pró-rata)',
  };
  return map[method] || method;
}

export function labelPricingModel(model: string): string {
  const map: Record<string, string> = {
    flat: 'Valor fixo único',
    by_plan: 'Valores diferentes por plano (Base / Plus)',
    tiered_cliff: 'Tabela escalonada por faixa cheia',
    tiered_progressive: 'Tabela escalonada progressiva (por fatias)',
  };
  return map[model] || model;
}

export function labelPaymentTiming(timing: string): string {
  return timing === 'prepaid_with_trueup'
    ? 'Pré-pago com compensação no mês seguinte'
    : 'Pós-pago (cobrança após o mês encerrado)';
}

export function labelInvoiceSplitting(split: string): string {
  const map: Record<string, string> = {
    single_invoice: 'Uma única nota fiscal',
    consolidated_matriz: 'Uma única nota contra a matriz (inclui filial)',
    proportional_per_cnpj: 'Rateio proporcional com nota própria por empresa',
  };
  return map[split] || split;
}

export function labelClock(clock: string): string {
  return clock === 'data_informada'
    ? 'Data real informada pelo RH'
    : 'Data em que a Medipreço recebeu o aviso';
}

export function labelProvider(provider: string): string {
  if (provider.includes('gemini')) return 'Gemini conectado';
  if (provider.includes('openai')) return 'OpenAI conectada';
  return 'Modo local (sem custo de API)';
}
