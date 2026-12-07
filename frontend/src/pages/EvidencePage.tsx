import React, { useEffect, useState } from 'react';

type Report = { status: string; reason?: string; model?: string; total_cases?: number; planned_attempts?: number; performed_attempts?: number; api_calls?: number; metrics: Record<string, number | null> | null; errors: {case_id:string; repetition:number; kind:string; failed_fields:string[]; error:string|null}[] };
const metrics: [string,string][] = [['precision','Precisão'],['recall','Recall'],['cent_accuracy','Valor ao centavo'],['clause_accuracy','Cláusula correta'],['false_positive_rate','Falso positivo'],['consistency','Consistência'],['security_escalation','Escalonamento seguro'],['type_accuracy','Tipo correto'],['mean_latency_ms','Latência média (ms)'],['mean_cost_usd','Custo médio (US$)'],['failed_attempts','Falhas de execução']];
type Row = { name:string; manual:string; assisted:string; manualCorrect:string; assistedCorrect:string; measured:boolean };
const initial: Row[] = ['Aurora — contestação','Bravo — unidade','Delta — faixa','Estrela — SLA','Faro — pró-rata','Cedro — rateio'].map(name=>({name,manual:'45',assisted:'5',manualCorrect:'',assistedCorrect:'',measured:false}));
const numeric = (s:string) => s.trim()!=='' && Number.isFinite(Number(s)) && Number(s)>=0;

export const EvidencePage: React.FC<{kind:'quality'|'productivity'}> = ({kind}) => {
  const [report,setReport]=useState<Report|null>(null);
  const [error,setError]=useState('');
  const [rows,setRows]=useState<Row[]>(()=>{try {const saved=localStorage.getItem('mediclose:productivity:v1');return saved?JSON.parse(saved):initial;} catch{return initial;}});
  const [clients,setClients]=useState('200');
  const [frequency,setFrequency]=useState('0.2');
  useEffect(()=>{if(kind==='quality') fetch('/api/cs/quality').then(r=>{if(!r.ok)throw Error();return r.json();}).then(setReport).catch(()=>setError('Não foi possível carregar o relatório.'));},[kind]);
  useEffect(()=>{try{localStorage.setItem('mediclose:productivity:v1',JSON.stringify(rows));}catch{/* sessão ainda funciona */}},[rows]);
  const update=(i:number,patch:Partial<Row>)=>setRows(old=>old.map((r,j)=>j===i?{...r,...patch}:r));
  const summarize=(group:Row[])=>{
    const valid=group.filter(r=>numeric(r.manual)&&numeric(r.assisted));
    if(!valid.length)return null;
    const m=valid.reduce((n,r)=>n+Number(r.manual),0)/valid.length;
    const a=valid.reduce((n,r)=>n+Number(r.assisted),0)/valid.length;
    const hours=numeric(clients)&&numeric(frequency)?Number(clients)*Number(frequency)*(m-a)/60:null;
    const acc=(key:'manualCorrect'|'assistedCorrect')=>{const known=valid.filter(r=>r[key]!=='');return known.length?`${known.filter(r=>r[key]==='sim').length}/${known.length}`:'não registrado';};
    return {n:valid.length,m,a,hours,reduction:m>0?100*(m-a)/m:null,manualAccuracy:acc('manualCorrect'),assistedAccuracy:acc('assistedCorrect')};
  };
  return <section className="rounded-2xl border border-slate-200 bg-white p-6 space-y-5">
    {kind==='quality'?<>
      <h1 className="text-2xl font-bold">Qualidade do copiloto</h1>
      <p className="text-sm text-slate-600">Avaliação em aditivos sintéticos isolados. Mede a via de auditoria com ferramentas, não comprova qualidade de todos os fluxos de produção.</p>
      {error&&<p role="alert">{error}</p>}
      {!report?<p>Carregando…</p>:<>
        <p className="font-semibold">{report.status==='not_run'?'Não executada':report.status==='partial'?'Execução parcial':'Execução concluída'} · {report.performed_attempts??0}/{report.planned_attempts??0} tentativas · {report.model??'modelo não configurado'}</p>
        {report.reason&&<p className="text-amber-800">{report.reason}</p>}
        <div className="grid gap-3 sm:grid-cols-3">{metrics.map(([id,label])=>{const v=report.metrics?.[id];const isRatio=!['mean_latency_ms','mean_cost_usd','failed_attempts'].includes(id);return <div key={id} className="rounded-xl border p-3"><p className="text-sm text-slate-600">{label}</p><strong className="text-xl">{v==null?'Não medido':isRatio?`${(v*100).toFixed(1)}%`:v.toLocaleString('pt-BR',{maximumFractionDigits:8})}</strong></div>})}</div>
        <h2 className="font-bold">Erros por caso</h2>
        {!report.performed_attempts?<p>Sem execução; nenhum erro pode ser avaliado.</p>:!report.errors.length?<p>Nenhum erro registrado nas tentativas realizadas.</p>:<div className="max-h-96 overflow-auto"><table className="w-full text-sm"><thead><tr><th>Caso</th><th>Repetição</th><th>Tipo</th><th>Falhas</th></tr></thead><tbody>{report.errors.map((e,i)=><tr key={i} className="border-t"><td>{e.case_id}</td><td>{e.repetition}</td><td>{e.kind}</td><td>{e.failed_fields.join(', ')} {e.error}</td></tr>)}</tbody></table></div>}
      </>}
    </>:<>
      <h1 className="text-2xl font-bold">Ganho de produtividade</h1>
      <p className="text-sm text-slate-600">Seis casos ilustrativos; 45 e 5 minutos são estimativas editáveis. Marque medido apenas após cronometrar os dois fluxos com o mesmo critério. Amostra pequena, não representativa; acerto não preenchido não é sucesso.</p>
      <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr><th>Caso</th><th>Manual (min)</th><th>Assistido (min)</th><th>Acerto manual</th><th>Acerto assistido</th><th>Medido?</th></tr></thead><tbody>{rows.map((r,i)=><tr key={r.name} className="border-t"><td>{r.name}</td>{(['manual','assisted'] as const).map(k=><td key={k}><input aria-label={`${r.name} ${k}`} type="number" min="0" step="0.1" className="w-20 rounded border p-1" value={r[k]} onChange={e=>update(i,{[k]:e.target.value,measured:false})}/></td>)}{(['manualCorrect','assistedCorrect'] as const).map(k=><td key={k}><select aria-label={`${r.name} ${k}`} className="rounded border p-1" value={r[k]} onChange={e=>update(i,{[k]:e.target.value,measured:false})}><option value="">Não registrado</option><option value="sim">Sim</option><option value="nao">Não</option></select></td>)}<td><label><input type="checkbox" checked={r.measured} disabled={!numeric(r.manual)||!numeric(r.assisted)||!r.manualCorrect||!r.assistedCorrect} onChange={e=>update(i,{measured:e.target.checked})}/> {r.measured?'Medido':'Estimativa'}</label></td></tr>)}</tbody></table></div>
      <div className="flex flex-wrap gap-4"><label>Clientes <input type="number" min="0" value={clients} onChange={e=>setClients(e.target.value)} className="w-24 rounded border p-1"/></label><label>Casos por cliente/mês <input type="number" min="0" step="0.1" value={frequency} onChange={e=>setFrequency(e.target.value)} className="w-24 rounded border p-1"/></label></div>
      {[{label:'Medições registradas',group:rows.filter(r=>r.measured)},{label:'Estimativas ilustrativas',group:rows.filter(r=>!r.measured)}].map(({label,group})=>{const s=summarize(group);return <div key={label} className="rounded border p-4"><h2 className="font-bold">{label}</h2>{s?<p className="mt-2">n={s.n} · média manual {s.m.toFixed(1)} min · assistida {s.a.toFixed(1)} min · redução {s.reduction==null?'n/d':`${s.reduction.toFixed(1)}%`} · extrapolação {s.hours==null?'n/d':`${s.hours.toFixed(1)} h/mês`} · acerto manual {s.manualAccuracy}, assistido {s.assistedAccuracy}.</p>:<p>Sem casos completos.</p>}</div>})}
      <p className="text-xs text-slate-500">Extrapolação = clientes × casos por cliente/mês × diferença média em minutos ÷ 60. Capacidade não equivale a economia de caixa. Dados preenchidos ficam neste navegador.</p>
    </>}
  </section>;
};
