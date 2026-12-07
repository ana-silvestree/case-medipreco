# Uso da IA no desenvolvimento e na solução MediClose

**Entregável 3 do case.** O histórico literal completo das conversas não está armazenado no repositório. Este relato usa os artefatos verificáveis e as instruções fornecidas no case; não inventa prompts, respostas de modelos ou medições de autoria.

## Como conduzi o escopo

As decisões explícitas fornecidas para este trabalho foram preservar o motor determinístico, nunca delegar cálculo financeiro a um LLM, priorizar intervenções de CS sobre o dashboard, exigir aprovação humana e não adicionar RAG/banco vetorial sem justificativa de negócio. Essas orientações estão refletidas em `billing_engine.py`, `ledger.py`, `contract_rules.json`, nas rotas de aprovação/revisão e no fallback do copiloto.

Em vez de tratar a IA como autora da solução inteira, a arquitetura separa três problemas: (1) reconciliar fatos financeiros por código; (2) detectar condições operacionais por regra testável; (3) sintetizar contexto apenas quando um modelo tiver valor. Os PDFs curtos e seis regras conhecidas são processados por parser determinístico com checklist; o LLM não altera o contrato ativo.

## Investigação e hipóteses verificáveis

O protótipo usa consultas no SQLite, ledger bitemporal, seis PDFs e conciliação das notas. As hipóteses de produto testadas no kit foram:

- Aurora: se a diferença de posições deriva de movimentos recebidos após o corte, o ledger deve apontar os eventos e valores exatos para uma explicação assistida. O teste confirma 737, 718, 19 saídas e os impactos temporais; a retração segue como sinal a investigar.
- Delta: se a cobrança tem degrau tarifário, a simulação permite quantificar a exposição e preparar análise CS/Comercial. Isso não confirma cancelamento ou margem ótima.
- Bravo: se unidade faturada diverge da unidade contratual, o guardrail deve expor a quantidade e a diferença para revisão financeira.
- Estrela: se o atraso excede SLA e o mínimo contratual é acionado, a fila sugere re-onboarding e validação financeira.
- Faro/Cedro: diferentes métodos (pró-rata, pico, deduplicação e rateio) exigem parâmetros contratuais explícitos e trilha de auditoria.

## Erro de implementação encontrado e correção

Na revisão final foi identificado que `ref_months` era obtido das chaves de um mapa indexado por nomes de clientes, e depois interpretado como competência. Também havia uma janela fixa de meses e referências como “Outubro” no schema do score. A correção deriva três competências completas do conjunto de notas, encontra início/fim por calendário, limita snapshots e SLA ao período e calcula percentuais com a unidade contratual. Testes de regressão agora fixam os seis resultados da janela 2026-08 a 2026-10.

## Como a IA é usada no produto

O LLM não redige nem decide valores externos. Ele retorna uma nota interpretativa interna estruturada (`interpretation`, `evidence_ids`, `uncertainty_flags`), sem números, datas ou decisões financeiras. O backend exige JSON válido, referências suportadas e completas, e rejeita conteúdo numérico ou recomendação de crédito; em falha, usa modo determinístico. O rascunho externo e `DateDiffResult` mantêm fatos associados a seus campos, por exemplo posição no corte, posição consultada, saídas anteriores ao corte e valor equivalente. Toda mensagem permanece sujeita à revisão do CS; crédito exige Financeiro.

Telemetria guarda modelo, latência, validação, tokens informados pela API e custo estimado quando as tarifas por milhão estiverem configuradas. Sem tokens ou preços configurados, o custo é nulo. Nomes de beneficiários e IDs individuais não são usados no contexto de interpretação.

## Avaliação e limitações do histórico

O teste simulado cobre schema, rejeição de números, referência incompatível, completude e fallback. A suíte `backend/scripts/evaluate_llm.py` compara modo offline e chamadas assistidas para os seis clientes e um caso de informação insuficiente, produzindo os campos para avaliação humana. Nesta revisão não havia chave Gemini/OpenAI, então foram feitas **zero chamadas reais**. Nenhum score qualitativo, custo ou taxa de fallback de modelo é alegado.

Os testes determinísticos provaram regras na fixture do case, não generalização estatística. As contas sintéticas testam que nomes diferentes com condições equivalentes geram os mesmos tipos de alertas. Ainda é necessário testar novos contratos e dados de produção, avaliar interpretação semanticamente por revisores e validar redução de esforço humano.
