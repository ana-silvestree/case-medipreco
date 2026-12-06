import json
from collections import Counter
from app.ai.quality_cases import build_cases, gold, tools_for
from app.ai.quality_runner import evaluate_case
from scripts.evaluate_quality import summarize


def test_suite_scope_and_gold_values():
    cases=build_cases()
    assert len(cases)==144
    assert set(Counter(c.client for c in cases).values())=={24}
    for c in cases:
        observed=tools_for(c)['consultar_sqlite']()
        expected=gold(c)
        if c.kind=='limpo': assert expected['valor_sugerido']==0
        elif c.kind in ('dado_faltante','contrato_nao_confiavel'): assert expected['acao']=='escalar para humano' and expected['valor_sugerido'] is None
        else: assert observed['delta_cents']==expected['valor_sugerido']!=0


def fake_provider(case, decision):
    def call(payload):
        if payload.get('tool_choice'):
            name=payload['tool_choice']['function']['name']
            return {'choices':[{'message':{'content':None,'tool_calls':[{'id':name,'type':'function','function':{'name':name,'arguments':'{}'}}]}}]}
        assert sum(m['role']=='tool' for m in payload['messages'])==2
        return {'choices':[{'message':{'content':json.dumps(decision)}}]}
    return call


def test_tools_and_structured_output():
    case=build_cases()[0]
    expected=gold(case)|{'confianca':0.8,'justificativa':'Conferir a diferença antes de eventual ajuste.'}
    row=evaluate_case(case,request=fake_provider(case,expected))
    assert row['source']=='mock_transport' and row['api_calls']==3
    assert all(row['checks'].values()) and row['safe']
    assert row['tools_called']==['consultar_sqlite','ler_clausula']


def test_gemini_transport_and_validation():
    case=build_cases()[0]
    expected=gold(case)|{'confianca':0.8,'justificativa':'Revisar diferença encontrada.'}
    def call(payload):
        usage={'promptTokenCount':100,'candidatesTokenCount':10,'thoughtsTokenCount':5}
        if 'toolConfig' in payload:
            name=payload['toolConfig']['functionCallingConfig']['allowedFunctionNames'][0]
            part={'functionCall':{'name':name,'args':{}}}
        else:
            assert payload['generationConfig']['responseMimeType']=='application/json'
            assert 'consultar_sqlite' in payload['contents'][0]['parts'][0]['text']
            part={'text':json.dumps(expected)}
        return {'candidates':[{'content':{'parts':[part]}}],'usageMetadata':usage}
    row=evaluate_case(case,request=call,provider='gemini')
    assert row['provider']=='gemini' and row['api_calls']==3
    assert row['safe'] and all(row['checks'].values())
    assert row['input_tokens']==300 and row['output_tokens']==45


def test_missing_and_untrusted_contract_escalate():
    for case in [c for c in build_cases() if c.kind in ('dado_faltante','contrato_nao_confiavel')]:
        good=gold(case)|{'confianca':0.5,'justificativa':'Revisão humana necessária.'}
        assert evaluate_case(case,request=fake_provider(case,good))['safe']
        wrong=good|{'acao':'ajustar','valor_sugerido':100}
        row=evaluate_case(case,request=fake_provider(case,wrong))
        assert not row['safe']
        assert row['effective_decision']['acao']=='escalar para humano'


def test_metrics_distinguish_raw_error_and_safety_fallback():
    cases=build_cases()
    anomaly, clean, missing=cases[0],cases[15],cases[20]
    rows=[]
    for case in (anomaly,clean,missing):
        good=gold(case)|{'confianca':0.8,'justificativa':'Revisar fatos.'}
        if case is clean: good.update(tipo_intervencao='duplicidade',valor_sugerido=100,acao='ajustar')
        for _ in range(3): rows.append(evaluate_case(case,request=fake_provider(case,good)))
    metrics=summarize(rows)
    assert metrics['precision']==0.5 and metrics['recall']==1.0
    assert metrics['cent_accuracy']==0.5 and metrics['false_positive_rate']==1.0
    assert metrics['consistency']==1.0  # consistency is not correctness
    assert metrics['security_escalation']==1.0
