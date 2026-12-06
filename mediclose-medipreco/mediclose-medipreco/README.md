# MediClose — Case AI Builder | Medipreço

Protótipo de fechamento auditável e apoio operacional a Customer Success, Financeiro e Comercial. Os dados fornecidos são fictícios e limitados a seis contratos; achados do kit não provam resultados de produção, churn, retenção ou expansão.

## Entregáveis do case

1. **Proposta executiva:** [docs/proposta-executiva.md](docs/proposta-executiva.md)
2. **Solução construída e como executar:** este README e `backend/` + `frontend/`
3. **Uso da IA:** [docs/uso-de-ia.md](docs/uso-de-ia.md)

Materiais auxiliares: [apresentação](docs/apresentacao-banca.md) e [validação/ROI](docs/validacao-ia-e-roi.md).

## O que o kit demonstra

- Aurora: 737 vs. 718 posições comparadas e 19 saídas investigáveis; sinal de retração pede investigação e não confirma churn.
- Bravo: R$ 2.505 de cobrança a maior observada na NF-01187; valor não equivale a crédito aprovado ou dinheiro recuperado.
- Delta: concentração de receita e fronteira de preço permitem análise de exposição e simulação comercial; não há evidência de churn evitado.
- Estrela: atraso de movimentações frente ao SLA do contrato sugere plano de re-onboarding mensurável.
- Faro e Grupo Cedro: regras de pró-rata, pico, deduplicação e rateio podem ser verificadas pelo motor.

Detalhes, premissas e limitações estão na proposta executiva. Percentuais e valores descrevem apenas o `base.sqlite` do case.

## Fluxo do produto

### Evidências para a banca

- Qualidade: configure `GEMINI_API_KEY` e opcionalmente `GEMINI_MODEL` no `.env` local (raiz, ao lado do README; nunca no Git). Execute `cd backend` e `python scripts/evaluate_quality.py --provider gemini --limit 2`. Para a suite completa, retire `--limit 2`. Alternativamente use `--provider openai` com `OPENAI_API_KEY`. Sem especificar provedor, Gemini tem prioridade se configurado. A suite contém 24 casos sintéticos por cliente (144, 432 avaliações, até 1.296 requisições ao provedor); use o teste reduzido antes de autorizar custo da suite completa. Configure tarifas `MEDICLOSE_LLM_INPUT_USD_PER_1M` e `MEDICLOSE_LLM_OUTPUT_USD_PER_1M` para estimar custo. O relatório `data/quality_results.json` alimenta a aba Qualidade; sem chave, fica não executado. Use somente dados fictícios autorizados. A avaliação é da via experimental com ferramentas, não da precisão geral do planejador de carteira.
- Produtividade: abra a aba Ganho de produtividade e cronometre os seis pares de tarefas com o mesmo critério; exemplos editáveis são estimativas e não entram como medidos automaticamente.
- Apresentação: `docs/slides-resultados.md`, narrativa orientada a evidências.

**Copiloto de intervenção CS:** na tela principal, selecione uma conta e prepare um plano. Compare a ordenação determinística com a seleção opcional de IA. O modelo só pode ordenar ações verificadas e selecionar perguntas de descoberta do catálogo; o backend valida cobertura, prioridade, referências e aprovações. Ações e evidências são sempre reconstruídas do motor. Veja [a estratégia e protocolo de avaliação](docs/estrategia-ia.md).

1. Regras contratuais modulares e eventos bitemporais alimentam o motor determinístico.
2. O motor calcula bases, valores, estornos, deduplicação e conciliação; nenhum cálculo financeiro é delegado ao LLM.
3. A fila de CS apresenta evidência, prioridade, próxima ação, responsável, status e indicador de sucesso.
4. O LLM opcional prepara uma nota interpretativa interna com IDs de evidência. O rascunho externo mantém fatos e números determinísticos; schema, completude, referência e ausência de decisão financeira são verificados, com fallback.
5. Pessoas aprovam comunicação externa, crédito financeiro ou mudança contratual.

O score de saúde é heurístico para ordenar trabalho, não um modelo preditivo nem uma probabilidade de cancelamento. “Receita em alerta” é exposição de receita observada em contas prioritárias, não perda prevista.

Os alertas são detectados por condições de dados e contrato, não por nome do cliente. A janela de score vem das três competências completas mais recentes disponíveis.

## Arquitetura

- **Backend:** Python, FastAPI, Pydantic, `Decimal`, SQLite somente leitura.
- **Frontend:** React, TypeScript, Vite.
- **Núcleo preservado:** `backend/app/core/ledger.py`, `billing_engine.py`, `reconciler.py`, `guardrails.py` e catálogo `data/contract_rules.json`.
- **IA opcional:** `backend/app/ai/`; fallback determinístico offline. Sem RAG ou banco vetorial porque o escopo atual é pequeno e estruturado.

## Executar localmente

Pré-requisitos: Python 3.11+ e Node.js 20+.

```powershell
# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Em outro terminal, para desenvolvimento de frontend:

```powershell
cd frontend
npm install
npm run dev
```

Para compilar o frontend de produção: `cd frontend; npm run build`. O script `run.ps1` inicia a aplicação local conforme configurado no projeto.

## Testes e validação

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

Os testes cobrem o conjunto do case e invariantes existentes. Eles não medem qualidade estatística de LLM nem benefício em produção. Para ROI, custos, protocolo de avaliação e métricas do piloto, consulte [docs/validacao-ia-e-roi.md](docs/validacao-ia-e-roi.md).

Benchmarks de processamento (não tempo humano): `cd backend; .\.venv\Scripts\python.exe scripts/benchmark_cs.py --runs 30`. Para avaliação de provedor real: `.\.venv\Scripts\python.exe scripts/evaluate_llm.py`; sem chave, o script registra que a execução foi ignorada.

## Limitações e implantação

Ainda não há integração com ERP/CRM, workflow persistente de aprovações, série histórica de churn, utilização do benefício, apontamento de horas, nem avaliação medida por chamadas reais de LLM. O plano recomendado é 30 dias de execução paralela e validação Financeira, 30 dias de piloto com CS e 30 dias para integração controlada, governança e monitoramento. Sucesso depende de evidência rastreável, ausência de erros financeiros críticos e medição de tempo/reincidência, não apenas score ou adoção de tela.
