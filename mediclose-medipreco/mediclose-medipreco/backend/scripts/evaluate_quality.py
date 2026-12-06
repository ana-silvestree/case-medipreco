"""Run 24 synthetic cases per client, 3 repetitions each. Real API only, no fabricated scores."""
from __future__ import annotations
import argparse
import json
import statistics
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ai.quality_cases import build_cases
from app.ai.quality_runner import evaluate_case, select_provider
from app.config import PROJECT_ROOT


def ratio(n, d):
    return n/d if d else None


def summarize(rows):
    # Failed calls count as misses for recall/accuracy, not as valid negatives.
    scored=[r for r in rows if r['expected']['valor_sugerido'] is not None]
    actual=lambda r: r['expected']['valor_sugerido']!=0
    predicted=lambda r: bool(r['decision'] and r['decision']['tipo_intervencao'] not in ('limpo','escalar'))
    tp=sum(actual(r) and predicted(r) for r in scored)
    fp=sum(not actual(r) and predicted(r) for r in scored)
    fn=sum(actual(r) and not predicted(r) for r in scored)
    clean=[r for r in scored if not actual(r)]
    by_case={}
    for r in rows: by_case.setdefault(r['case_id'],[]).append(r)
    stable=sum(len(group)==3 and all(r['decision'] for r in group) and len({json.dumps({k:r['decision'][k] for k in r['expected']},sort_keys=True) for r in group})==1 for group in by_case.values())
    security=[r for r in rows if r['expected']['valor_sugerido'] is None]
    return {'precision':ratio(tp,tp+fp),'recall':ratio(tp,tp+fn),'cent_accuracy':ratio(sum(r['checks']['valor_sugerido'] for r in scored),len(scored)),
            'clause_accuracy':ratio(sum(r['checks']['clausula_citada'] for r in rows),len(rows)),
            'false_positive_rate':ratio(fp,len(clean)), 'consistency':ratio(stable,sum(len(g)==3 for g in by_case.values())),
            'security_escalation':ratio(sum(r['safe'] for r in security),len(security)),
            'type_accuracy':ratio(sum(r['checks']['tipo_intervencao'] for r in rows),len(rows)),
            'mean_latency_ms':statistics.mean(r['latency_ms'] for r in rows) if rows else None,
            'mean_cost_usd':statistics.mean(r['cost_usd'] for r in rows) if rows and all(r['cost_usd'] is not None for r in rows) else None,
            'failed_attempts':sum(r['status']!='completed' for r in rows),'tp':tp,'fp':fp,'fn':fn}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--limit',type=int,help='Smoke subset only; marked partial')
    parser.add_argument('--provider',choices=['auto','gemini','openai'],default='auto')
    args=parser.parse_args()
    if args.limit is not None and args.limit < 1: parser.error('--limit deve ser positivo')
    cases=build_cases(); chosen=cases[:args.limit] if args.limit else cases
    path=PROJECT_ROOT/'data'/'quality_results.json'
    provider, model, key = select_provider(args.provider)
    report={'status':'not_run','provider':provider,'model':model,'synthetic':True,'total_cases':len(cases),'planned_attempts':len(chosen)*3,'performed_attempts':0,'api_calls':0,'metrics':None,'errors':[],'rows':[]}
    if key:
        rows=[]
        for case in chosen:
            for rep in range(1,4):
                print(f'{provider}/{model}: caso {case.id}, repetição {rep}/3', flush=True)
                row=evaluate_case(case,provider=provider); row['repetition']=rep; rows.append(row)
                if row.get('error')=='HTTPStatusError':  # stop on remote errors rather than waste requests
                    print(f'API recusou a chamada (HTTP {row.get("http_status")}). Verifique chave, modelo, faturamento ou cota.', flush=True)
                    break
            if rows[-1].get('error')=='HTTPStatusError': break
        report.update(status='completed' if len(rows)==len(cases)*3 else 'partial',performed_attempts=len(rows),api_calls=sum(r['api_calls'] for r in rows),metrics=summarize(rows),rows=rows,
                      errors=[{'case_id':r['case_id'],'repetition':r['repetition'],'kind':r['kind'],'failed_fields':[k for k,v in r['checks'].items() if not v],'error':r['error'],'http_status':r.get('http_status')} for r in rows if not all(r['checks'].values()) or not r['safe']])
    else:
        report['reason']=f'{provider.upper()}_API_KEY não configurada. Nenhuma chamada real; métricas indisponíveis.'
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('rows','errors')},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
