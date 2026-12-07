from types import SimpleNamespace

from app.core.cs_alerts import detect_interventions
from app.schemas.models import ContractRuleSpec, TierRule


def _synthetic_rule(name: str) -> ContractRuleSpec:
    return ContractRuleSpec(
        contract_id=f"TEST-{name}", cliente=name, signed_date="2026-01-01",
        pdf_filename="synthetic.pdf", clause_ref="Cláusula 1", clause_summary="Regra sintética",
        billing_unit="titulares", counting_method="active_any_day", pricing_model="tiered_cliff",
        tiers=[TierRule(min_lives=1, max_lives=100, unit_price="10.00"),
               TierRule(min_lives=101, max_lives=None, unit_price="9.00")],
        payment_timing="prepaid_with_trueup", invoice_splitting="proportional_per_cnpj",
        minimum_lives=80, sla_business_days=5,
    )


def _detect(name: str):
    row = SimpleNamespace(
        competencia="2026-10", human_spreadsheet_error=True, human_error_amount=250.0,
        billed_quantity=120, snapshot_verified_quantity=95,
        root_cause="Quantidade faturada diverge da regra.", delta_amount=-250.0,
        calculation=SimpleNamespace(billable_quantity=98, raw_quantity=70, total_amount=980.0, minimum_applied=True,
            duplicate_links_prevented=4, duplicate_avoided_amount=36.0,
            reversals_avoided_amount=54.0, counting_method="active_any_day"),
    )
    return detect_interventions(
        cliente=name, rule=_synthetic_rule(name), rows=[row], trend_pct=-20.0,
        start_quantity=120, end_quantity=96, median_lag_days=12,
        sla_compliance_pct=30.0, sla_breaches=7, total_events=10,
        reversals=[SimpleNamespace(people_count=6)], revenue_share_pct=42.0,
        revenue_reference=42000.0, plan_changes=12, period_label="2026-08 a 2026-10",
    )


def test_equivalent_synthetic_accounts_get_same_data_driven_alerts():
    first = _detect("Cliente Exemplo A")
    second = _detect("Empresa Sintética B")
    codes_a = {alert.id.split(":", 1)[1] for alert in first}
    codes_b = {alert.id.split(":", 1)[1] for alert in second}
    assert codes_a == codes_b
    assert {
        "base-contraction", "billing-unit-mismatch", "price-threshold", "sla-breach",
        "operational-reversal", "cross-cnpj-duplicate", "plan-mix-change",
        "contract-complexity", "revenue-concentration",
    }.issubset(codes_a)
    assert all(alert.hypothesis is None or "não " in alert.hypothesis for alert in first)
    assert next(a for a in first if a.id.endswith("billing-unit-mismatch")).approval_required == ["Financeiro"]
    assert next(a for a in first if a.id.endswith("price-threshold")).approval_required == ["Comercial", "Financeiro"]
