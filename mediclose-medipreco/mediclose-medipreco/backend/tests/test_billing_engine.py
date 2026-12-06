"""Suíte de testes determinísticos cobrindo 100% dos 6 clientes, anomalias e rotas da API."""
from __future__ import annotations

from decimal import Decimal
import pytest

from app.api import routes
from app.core.billing_engine import DeterministicBillingEngine, hamilton_apportion
from app.core.cs_health import CustomerSuccessEngine
from app.core.ledger import get_ledger
from app.core.reconciler import PortfolioReconciler
from app.schemas.models import CommercialSimulationRequest, RhResponderRequest, SimulationPolicy


def test_ledger_loads_exact_kit_counts():
    ledger = get_ledger()
    assert len(ledger.rules_by_cliente) == 6
    assert len(ledger.empresas_by_cnpj) == 9
    assert ledger.total_pessoas == 10276
    assert ledger.active_lives_today == 7793
    assert len(ledger.notas) == 28


def test_aurora_explains_737_vs_718_exact_19_lives():
    """Reproduz exatamente a contestação do RH no enunciado: 737 cobradas vs 718 baixadas em 31/10."""
    ledger = get_ledger()
    diff = ledger.diff_between_dates(
        cliente="Aurora Logística",
        date_a="2026-10-26 09:00:00",
        clock_a="data_processamento",
        date_b="2026-10-31 23:59:59",
        clock_b="data_processamento",
    )
    assert diff.count_a == 737
    assert diff.count_b == 718
    assert diff.net_diff == -19
    assert diff.total_exits == 19
    assert diff.total_entries == 0
    assert diff.exits_before_or_on_date_a == 16
    assert diff.exits_after_date_a == 3
    assert diff.monetary_impact_before_cutoff == pytest.approx(160.50, abs=0.01)
    assert diff.monetary_impact_after_cutoff == pytest.approx(22.50, abs=0.01)
    assert diff.monetary_impact_total == pytest.approx(183.00, abs=0.01)


def test_bravo_detects_nf01187_human_error_2505_and_trueup():
    """Bravo NF-01187 (2026-09) cobrou 499 vidas em vez de 332 titulares (+R$ 2.505,00 às 09:00)."""
    reconciler = PortfolioReconciler()
    sep = reconciler.reconcile_month("2026-09", SimulationPolicy(date_clock="data_processamento"))
    bravo = next(r for r in sep.rows if r.cliente == "Bravo Tecnologia")
    assert bravo.human_spreadsheet_error is True
    assert bravo.billed_quantity == 499
    assert bravo.snapshot_verified_quantity == 332
    assert bravo.human_error_amount == pytest.approx(2505.00, abs=0.01)

    # Fechamento ao final do dia 26/08 (23:59:59): 333 titulares (1 entrou após as 09:00) × R$ 15 = R$ 4.995,00
    engine = DeterministicBillingEngine()
    calc_no_tu = engine.calculate(
        "Bravo Tecnologia",
        "2026-09",
        SimulationPolicy(date_clock="data_processamento", include_prepaid_trueup=False),
    )
    assert calc_no_tu.billable_quantity == 333
    assert calc_no_tu.total_amount == pytest.approx(4995.00, abs=0.01)


def test_delta_isolates_600_reversal_and_keeps_9_brl_tier():
    """Delta Benefícios: estorno de 600 vidas (07/10 -> 09/10) isolado + Cláusula 7.2 (>=1 dia) mantém faixa R$ 9."""
    engine = DeterministicBillingEngine()
    calc_clean = engine.calculate(
        "Delta Benefícios",
        "2026-10",
        SimulationPolicy(date_clock="data_informada", exclude_operational_reversals=True),
    )
    assert calc_clean.reversals_excluded_count == 600
    assert calc_clean.reversals_avoided_amount == pytest.approx(5400.00, abs=0.01)
    assert calc_clean.billable_quantity == 5048
    assert calc_clean.effective_unit_price == pytest.approx(9.00, abs=0.01)
    assert calc_clean.total_amount == pytest.approx(45432.00, abs=0.01)

    # Se desligar a trava de estorno, o valor explode em +R$ 5.400
    calc_dirty = engine.calculate(
        "Delta Benefícios",
        "2026-10",
        SimulationPolicy(date_clock="data_informada", exclude_operational_reversals=False),
    )
    assert calc_dirty.billable_quantity == 5648
    assert calc_dirty.total_amount == pytest.approx(50832.00, abs=0.01)


def test_estrela_triggers_500_minimum_and_detects_sla_breach():
    """Estrela Indústria: após 43 saídas retroativas em 05/11, base real em 26/10 cai p/ 478 -> aplica mínimo 500."""
    engine = DeterministicBillingEngine()
    calc = engine.calculate("Estrela Indústria", "2026-10", SimulationPolicy(date_clock="data_informada"))
    assert calc.raw_quantity == 478
    assert calc.billable_quantity == 500
    assert calc.minimum_applied is True
    assert calc.total_amount == pytest.approx(4750.00, abs=0.01)

    lag = get_ledger().client_lag_stats("Estrela Indústria", since="2026-06-01")
    assert lag["sla_breaches"] == 135
    assert lag["total_events"] == 176
    assert lag["sla_compliance_pct"] < 25.0


def test_faro_calculates_exact_pro_rata_day():
    """Faro Serviços: aplica pró-rata dia (Cláusula 4.2) exclusivo e inclusivo."""
    engine = DeterministicBillingEngine()
    calc_excl = engine.calculate(
        "Faro Serviços",
        "2026-08",
        SimulationPolicy(date_clock="data_informada", pro_rata_exit_inclusive=False),
    )
    assert calc_excl.total_amount == pytest.approx(2912.87, abs=0.02)

    calc_incl = engine.calculate(
        "Faro Serviços",
        "2026-08",
        SimulationPolicy(date_clock="data_informada", pro_rata_exit_inclusive=True),
    )
    assert calc_incl.total_amount == pytest.approx(2920.32, abs=0.02)


def test_grupo_cedro_deduplicates_126_transfers_and_hamilton_sums_exact_cents():
    """Grupo Cedro: pico real deduplicado = 961 (não 1.074) + soma exata dos centavos nas 3 NFs."""
    engine = DeterministicBillingEngine()
    calc_dedup = engine.calculate(
        "Grupo Cedro",
        "2026-10",
        SimulationPolicy(date_clock="data_processamento", deduplicate_across_cnpjs=True),
    )
    assert calc_dedup.billable_quantity == 961
    assert calc_dedup.total_amount == pytest.approx(7688.00, abs=0.01)
    assert calc_dedup.duplicate_links_prevented == 113
    assert calc_dedup.duplicate_avoided_amount == pytest.approx(904.00, abs=0.01)
    assert len(calc_dedup.invoices) == 3
    assert round(sum(inv.valor_item for inv in calc_dedup.invoices), 2) == calc_dedup.total_amount

    # Sem deduplicação sob data_processamento, vínculos saltam para 1.074!
    calc_no_dedup = engine.calculate(
        "Grupo Cedro",
        "2026-10",
        SimulationPolicy(date_clock="data_processamento", deduplicate_across_cnpjs=False),
    )
    assert calc_no_dedup.billable_quantity == 1074

    # Teste puro do método Hamilton com centavos difíceis
    shares = hamilton_apportion(Decimal("100.00"), {"A": 1, "B": 1, "C": 1})
    assert sum(shares.values()) == Decimal("100.00")


def test_commercial_cliff_simulator_proves_4991_jump():
    cs = CustomerSuccessEngine()
    sim = cs.simulate_commercial_tiers(CommercialSimulationRequest(simulated_lives=5048))
    assert sim.cliff_at_boundary_total == pytest.approx(50000.00, abs=0.01)
    assert sim.cliff_after_boundary_total == pytest.approx(45009.00, abs=0.01)
    assert sim.cliff_jump_amount == pytest.approx(4991.00, abs=0.01)
    assert sim.current_real_lives_reference == 5048
    assert sim.reference_period == "2026-10"
    assert sim.boundary_lives == 5000
    assert sim.distance_to_cliff == 48


def test_all_api_handlers_and_all_6_pdf_extractions():
    h = routes.health_check()
    assert h["status"] == "ok"
    assert h["clients_loaded"] == 6

    dash = routes.get_cs_dashboard()
    assert dash.total_clients == 6
    assert dash.critical_alerts_count >= 3

    rec = routes.reconcile_competencia("2026-10", SimulationPolicy())
    assert len(rec.rows) == 6

    rh = routes.respond_to_rh(RhResponderRequest(use_llm=False))
    assert rh.diff.net_diff == -19
    assert "160,50" in rh.draft_message

    pdfs = routes.list_contract_pdfs()
    assert len(pdfs) == 6
    expected_methods = {
        "aurora-logistica.pdf": "snapshot_day",
        "bravo-tecnologia.pdf": "snapshot_day",
        "delta-beneficios.pdf": "active_any_day",
        "estrela-industria.pdf": "snapshot_day",
        "faro-servicos.pdf": "pro_rata_day",
        "grupo-cedro.pdf": "monthly_peak",
    }
    for item in pdfs:
        ext = routes.extract_kit_contract(item["filename"], use_llm=False)
        assert ext.extracted_rule.contract_id == item["contract_id"]
        assert ext.extracted_rule.counting_method == expected_methods[item["filename"]]
        assert len(ext.detected_ambiguities) >= 1
