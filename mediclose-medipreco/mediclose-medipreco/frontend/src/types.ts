export interface TierRule {
  min_lives: number;
  max_lives: number | null;
  unit_price: string;
}

export interface ContractAmbiguity {
  code: string;
  title: string;
  description: string;
  recommended_policy: string;
}

export interface ContractRuleSpec {
  contract_id: string;
  version: number;
  cliente: string;
  signed_date: string;
  pdf_filename: string;
  clause_ref: string;
  clause_summary: string;
  billing_unit: 'vidas' | 'titulares';
  counting_method: 'snapshot_day' | 'active_any_day' | 'monthly_peak' | 'pro_rata_day';
  pricing_model: 'flat' | 'by_plan' | 'tiered_cliff' | 'tiered_progressive';
  unit_price: string | null;
  plan_prices: Record<string, string>;
  tiers: TierRule[];
  payment_timing: 'postpaid' | 'prepaid_with_trueup';
  invoice_splitting: 'single_invoice' | 'consolidated_matriz' | 'proportional_per_cnpj';
  billing_cnpj: string | null;
  cnpjs: string[];
  cutoff_day: number;
  minimum_lives: number | null;
  sla_business_days: number | null;
  pro_rata_denominator: 'actual_month_days' | 'commercial_30';
  pro_rata_exit_inclusive: boolean;
  prepaid_trueup_metric: 'snapshot_day_26' | 'daily_average' | 'active_any_day';
  apportionment_basis: 'person_days' | 'peak_day' | 'last_day';
  emission_rule: string;
  ambiguities: ContractAmbiguity[];
}

export interface SimulationPolicy {
  date_clock: 'data_informada' | 'data_processamento';
  exclude_operational_reversals: boolean;
  deduplicate_across_cnpjs: boolean;
  prepaid_trueup_metric?: 'snapshot_day_26' | 'daily_average' | 'active_any_day' | null;
  pro_rata_denominator?: 'actual_month_days' | 'commercial_30' | null;
  pro_rata_exit_inclusive?: boolean | null;
  apportionment_basis?: 'person_days' | 'peak_day' | 'last_day' | null;
  override_pricing_model?: 'tiered_cliff' | 'tiered_progressive' | null;
  include_prepaid_trueup: boolean;
}

export interface DailyPoint {
  date: string;
  active_vidas: number;
  active_titulares: number;
  active_dependentes: number;
  active_vinculos: number;
  entries: number;
  exits: number;
  plan_changes: number;
  by_plan: Record<string, number>;
  by_cnpj: Record<string, number>;
}

export interface InvoiceLineItem {
  tomador: string;
  cnpj_tomador: string;
  item: string;
  base_calculo: string;
  quantidade: number;
  valor_unitario: number;
  valor_item: number;
  tipo_linha: string;
  observacao: string;
}

export interface FormulaStep {
  step: number;
  label: string;
  value: string;
  detail: string;
}

export interface BillingCalculationResult {
  cliente: string;
  contract_id: string;
  competencia: string;
  clause_ref: string;
  clock_used: string;
  counting_method: string;
  billing_unit: string;
  pricing_model: string;
  billable_quantity: number;
  raw_quantity: number;
  total_amount: number;
  effective_unit_price: number;
  invoices: InvoiceLineItem[];
  formula_trace: FormulaStep[];
  daily_series: DailyPoint[];
  peak_date: string | null;
  minimum_applied: boolean;
  reversals_excluded_count: number;
  reversals_avoided_amount: number;
  duplicate_links_prevented: number;
  duplicate_avoided_amount: number;
  trueup_amount: number;
  policy_notes: string[];
}

export interface AuditGuardrail {
  code: string;
  severity: 'critical' | 'warning' | 'info';
  cliente: string;
  competencia: string;
  title: string;
  detail: string;
  financial_impact: number;
  pillar_cs: string;
}

export interface ReconciliationClientRow {
  cliente: string;
  contract_id: string;
  competencia: string;
  billed_quantity: number;
  billed_amount: number;
  billed_notas: string[];
  snapshot_verified_quantity: number;
  human_spreadsheet_error: boolean;
  human_error_amount: number;
  engine_quantity: number;
  engine_amount: number;
  delta_amount: number;
  delta_classification: string;
  root_cause: string;
  calculation: BillingCalculationResult;
  guardrails: AuditGuardrail[];
}

export interface PortfolioReconciliationResponse {
  competencia: string;
  policy: SimulationPolicy;
  total_billed: number;
  total_engine: number;
  net_delta: number;
  total_overbilled_detected: number;
  total_revenue_leakage_detected: number;
  total_reversals_avoided: number;
  total_duplicates_avoided: number;
  human_errors_count: number;
  rows: ReconciliationClientRow[];
  guardrails: AuditGuardrail[];
}

export interface DateDiffPerson {
  pessoa_id: string;
  tipo: string;
  plano: string;
  cnpj: string;
  razao_social: string;
  direction: 'saiu' | 'entrou' | 'trocou_plano';
  data_informada: string;
  data_processamento: string;
  origem: string;
  occurred_before_cutoff: boolean;
  unit_price: number;
  monetary_impact: number;
}

export interface DateDiffResult {
  cliente: string;
  contract_id: string;
  clause_ref: string;
  date_a: string;
  clock_a: string;
  date_b: string;
  clock_b: string;
  count_a: number;
  count_b: number;
  net_diff: number;
  count_a_by_plan: Record<string, number>;
  count_b_by_plan: Record<string, number>;
  total_exits: number;
  total_entries: number;
  exits_before_or_on_date_a: number;
  exits_after_date_a: number;
  monetary_impact_total: number;
  monetary_impact_before_cutoff: number;
  monetary_impact_after_cutoff: number;
  people: DateDiffPerson[];
  summary_text: string;
}

export interface CsHealthSubscore {
  name: string;
  score: number;
  max_score: number;
  detail: string;
}

export interface CsAlert {
  id: string;
  cliente: string;
  pillar: 'Retenção' | 'Atendimento' | 'Onboarding' | 'Expansão' | 'Auditoria';
  severity: 'critical' | 'warning' | 'opportunity';
  title: string;
  metric_highlight: string;
  evidence: string;
  recommended_action: string;
  action_rationale: string;
  financial_at_stake: number;
  evidence_type: 'verified_fact' | 'hypothesis' | 'recommendation';
  hypothesis: string | null;
  owner: string;
  status: 'open' | 'in_progress' | 'waiting_approval' | 'done';
  approval_required: string[];
  success_metric: string;
}

export interface CsAccountHealth {
  cliente: string;
  contract_id: string;
  segment: string;
  active_lives_current: number;
  active_titulares_current: number;
  lives_change_pct_period: number;
  monthly_revenue_reference: number;
  revenue_share_pct: number;
  upload_channel: string;
  median_lag_days: number;
  sla_compliance_pct: number | null;
  health_score: number;
  status: 'Crítico' | 'Atenção' | 'Saudável' | 'Expansão';
  subscores: CsHealthSubscore[];
  headline: string;
  primary_action: string;
  alerts_count: number;
}

export interface InterventionPlan {
  cliente: string;
  reference_period: string;
  mode: string;
  steps: CsAlert[];
  discovery: { id: string; evidence_id: string; question: string }[];
  approval_required: boolean;
  latency_ms: number;
  provider: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  estimated_cost_usd: number | null;
}

export interface CsDashboardResponse {
  reference_date: string;
  reference_period: string;
  total_clients: number;
  total_cnpjs: number;
  total_active_lives: number;
  monthly_revenue_reference: number;
  priority_revenue_exposure: number;
  priority_revenue_pct: number;
  overbilling_detected_period: number;
  underbilling_potential_period: number;
  reversal_and_duplicate_exposure_period: number;
  critical_alerts_count: number;
  score_disclaimer: string;
  accounts: CsAccountHealth[];
  alerts: CsAlert[];
}

export interface ProgressiveTierInput {
  up_to: number | null;
  unit_price: number;
}

export interface CurvePoint {
  lives: number;
  cliff_total: number;
  cliff_unit: number;
  progressive_total: number;
  progressive_unit: number;
  difference: number;
}

export interface CommercialSimulationResponse {
  cliente: string;
  reference_period: string;
  current_real_lives_reference: number;
  boundary_lives: number;
  distance_to_cliff: number;
  simulated_lives: number;
  cliff_at_boundary_total: number;
  cliff_after_boundary_total: number;
  cliff_jump_amount: number;
  current_cliff_total: number;
  current_cliff_effective_unit: number;
  proposed_progressive_total: number;
  proposed_progressive_effective_unit: number;
  monthly_delta_for_client: number;
  progressive_breakdown: Array<{
    faixa: string;
    vidas: number;
    valor_unitario: number;
    subtotal: number;
  }>;
  curve: CurvePoint[];
  cs_talking_points: string[];
}

export interface RhResponderResponse {
  cliente: string;
  question: string;
  channel: string;
  generated_by: string;
  diff: DateDiffResult;
  subject: string;
  draft_message: string;
  internal_cs_guidance: string;
  clause_cited: string;
  validation_status: 'deterministic' | 'llm_validated' | 'llm_rejected_fallback';
  llm_model_attempted: string | null;
  latency_ms: number;
  input_tokens: number | null;
  output_tokens: number | null;
  estimated_cost_usd: number | null;
  human_approval_required: boolean;
  ai_interpretation: string | null;
  evidence_refs: string[];
}

export interface ContractPdfMeta {
  cliente: string;
  contract_id: string;
  filename: string;
  exists: boolean;
  clause_ref: string;
}

export interface ContractExtractionResponse {
  filename: string;
  generated_by: string;
  raw_text_excerpt: string;
  remuneration_clause_text: string;
  extracted_rule: ContractRuleSpec;
  detected_ambiguities: ContractAmbiguity[];
  human_review_checklist: string[];
}
