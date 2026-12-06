import json
from types import SimpleNamespace
import pytest
from app.ai import intervention_planner as planner
from app.api.routes import get_cs_dashboard, intervention_plan


def test_every_account_plan_preserves_evidence():
    dashboard = get_cs_dashboard()
    for account in dashboard.accounts:
        plan = intervention_plan(account.cliente, False)
        expected = [a for a in dashboard.alerts if a.cliente == account.cliente]
        assert sorted(a.id for a in plan.steps) == sorted(a.id for a in expected)
        assert plan.approval_required
        assert all(q.evidence_id in {a.id for a in plan.steps} for q in plan.discovery)
        assert len({q.question for q in plan.discovery}) == len(plan.discovery)


@pytest.mark.parametrize('invalid', ['missing', 'unknown', 'extra', 'duplicate', 'severity'])
def test_invalid_model_selection_falls_back(monkeypatch, invalid):
    dashboard = get_cs_dashboard()
    client = 'Aurora Logística'
    baseline = planner.build_intervention_plan(client, dashboard.reference_period, dashboard.alerts, False)
    def fake(system, prompt, **kwargs):
        data = json.loads(prompt)
        ids = [e['id'] for e in data['evidence']]
        payload = {'ordered_ids': ids, 'discovery_ids': [data['questions'][0]['id']]}
        if invalid == 'missing': payload['ordered_ids'] = ids[:-1]
        if invalid == 'unknown': payload['discovery_ids'] = ['not-a-question']
        if invalid == 'extra': payload['credit'] = 100
        if invalid == 'duplicate': payload['ordered_ids'] = ids + ids[:1]
        if invalid == 'severity': payload['ordered_ids'] = ids[::-1]
        return SimpleNamespace(text=json.dumps(payload), provider_model='mock', input_tokens=12, output_tokens=5, estimated_cost_usd=None)
    monkeypatch.setattr(planner, 'generate_text_with_llm_observed', fake)
    result = planner.build_intervention_plan(client, dashboard.reference_period, dashboard.alerts, True)
    assert result.mode == 'llm_rejected_fallback'
    assert result.steps == baseline.steps


def test_valid_model_choice_is_grounded(monkeypatch):
    dashboard = get_cs_dashboard()
    def fake(system, prompt, **kwargs):
        data = json.loads(prompt)
        return SimpleNamespace(text=json.dumps({'ordered_ids': [e['id'] for e in data['evidence']], 'discovery_ids': [data['questions'][-1]['id']]}), provider_model='mock', input_tokens=12, output_tokens=5, estimated_cost_usd=None)
    monkeypatch.setattr(planner, 'generate_text_with_llm_observed', fake)
    result = planner.build_intervention_plan('Delta Benefícios', dashboard.reference_period, dashboard.alerts, True)
    assert result.mode == 'llm_validated'
    assert len(result.discovery) == 1
    assert result.input_tokens == 12
    assert result.approval_required
