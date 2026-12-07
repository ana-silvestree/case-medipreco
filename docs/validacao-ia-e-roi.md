# Validação técnica, impacto operacional e viabilidade econômica

Esta revisão distingue observações do kit fictício, resultados medidos localmente e cenários de planejamento. Nenhuma projeção é resultado observado na Medipreço.

## Achados e medições do kit

- **Aurora:** a posição em 26/10 às 23:59:59 é 737 e a posição em 31/10 é 718; o ledger aponta 19 saídas, impacto equivalente de R$ 183,00 (R$ 160,50 em 16 saídas com data informada até o corte e R$ 22,50 em 3 posteriores). Isso explica a divergência reproduzida, mas não determina elegibilidade de crédito nem confirma churn.
- **Delta:** representa 64,7% da receita da competência de referência (Out/26) calculada pelo dashboard revisado. A posição de 5.048 está próxima do limite tarifário; a receita exposta não é perda prevista. Reversões são excluídas pelo motor.
- **Bravo:** R$ 2.505 de cobrança a maior observado em NF-01187 por divergência entre unidade faturada e titulares contratuais. Valor identificado não equivale a crédito aprovado ou liquidado.
- **Estrela:** 135 de 176 eventos (76,7%) fora do SLA no intervalo histórico definido no teste; queda para 478 aciona o mínimo de 500. O período do score mais recente é Ago–Out e pode mostrar outra taxa.
- **Cedro:** na competência de outubro, 113 vínculos foram deduplicados no cálculo. Isso mede prevenção potencial no cenário do motor, não caixa economizado.
- **Faro:** regra de pró-rata é sinalizada para revisão quando a reconciliação encontra diferença; validar parâmetros contratuais antes de qualquer ajuste.

## Health Score: método e resultados

Janela dinâmica: três competências completas mais recentes com toda a carteira, ou competências disponíveis se não houver três completas. Neste kit, **2026-08 a 2026-10**, comparando posição em 01/08 e 31/10 pela `data_informada`; eventos de SLA ficam limitados à mesma janela.

| Dimensão | Peso | Regras de pontuação (pontos restantes no subscore) | Justificativa |
|---|---:|---|---|
| Tendência da base | 35 | retração ≤−15%: 8; ≤−5%: 18; crescimento ≥10%: 35; demais: 28 | sinal operacional para investigar, não probabilidade de churn |
| Operação/SLA | 25 | cumprimento <50%: 8; cumprimento <80% ou mediana ≥10 dias: 14; mediana ≥3 dias: 19; demais: 25 | mede atraso e aderência de processo |
| Divergência de faturamento | 25 | erro de unidade, 2+ competências materiais ou cobrança a maior >R$1.000: 8; cobrança a maior >R$100: 15; outra diferença >R$5: 19; nenhuma material: 25 | frequência e magnitude observadas |
| Complexidade/exposição | 15 | até 8 pontos de penalidade por dimensões não padrão; mais 7 se até 2% de um degrau de preço | orienta revisão e exposição à regra |

Os resultados após corrigir as datas e a janela:

| Cliente | Variação da base | Score / 100 | Status |
|---|---:|---:|---|
| Aurora Logística | −19,2% | 49 | Crítico |
| Bravo Tecnologia | +10,2% | 81 | Expansão |
| Delta Benefícios | −3,5% | 56 | Atenção |
| Estrela Indústria | −6,5% | 46 | Crítico |
| Faro Serviços | −0,8% | 86 | Saudável |
| Grupo Cedro | −5,0% | 58 | Atenção |

É heurística de priorização para seis contas e limiares de negócio explícitos. Não é modelo preditivo calibrado, nem estima chance de cancelamento.

## Alertas e copiloto

Os detectores usam exclusivamente variação, conciliações, unidade, faixa contratual, SLA, reversões, deduplicações, alterações de plano, complexidade e participação de receita; nomes de cliente não escolhem as regras. Testes usam dois clientes sintéticos com nomes distintos e condições idênticas. Cada alerta apresenta evidência, impacto observado/exposição/prevenção/oportunidade, recomendação, justificativa, responsável, aprovação e métrica.

O LLM fornece apenas nota interpretativa interna sem números. IDs de evidência são limitados ao conjunto calculado pelo motor, completude é checada e a interpretação é descartada se trouxer valor/data/decisão financeira ou evidência incompatível. Mensagem para RH, posições, impactos e cláusula continuam campos determinísticos. O modo determinístico nunca promete crédito; eventual ajuste fica condicionado a regra, uso e aprovação Financeira.

## Benchmark reproduzível (processamento, não trabalho humano)

Executado localmente, ledger/cache aquecidos, 30 repetições pelo script `backend/scripts/benchmark_cs.py --runs 30` (a partir de `backend/`):

| Operação | Mediana | P95 |
|---|---:|---:|
| Diff de datas no ledger (Aurora) | 0,682 ms | 1,006 ms |
| Diff + rascunho determinístico | 0,743 ms | 0,922 ms |

Entradas conferidas pelo script: 737, 718, 19. Isso mede tempo de CPU/API em memória/cache local. **Não mede** o tempo de leitura, validação e resolução por uma pessoa. Não há estudo cronometrado do processo manual; comparar tempos humanos requer observar operadores em um protocolo acordado, sem confundir espera do cliente com trabalho ativo.

## Avaliação de IA

Foram executados testes simulados do schema, rejeição de interpretação com números e referência de evidência não suportada, fallback e revisão humana obrigatória. O script `backend/scripts/evaluate_llm.py` está preparado para seis contas e um caso de informação insuficiente, comparando modo determinístico e assistido, emitindo latência, modelo, tokens e custo estimado para pontuação humana.

**Execução real desta revisão:** 0 chamadas. As variáveis GEMINI_API_KEY e OPENAI_API_KEY não estavam configuradas. Portanto, fidelidade, exatidão, completude, clareza, recomendações, latência externa e taxa de fallback do provedor não foram medidas. A rubrica humana no script fica nula até revisão; nenhum resultado é inventado. Para custo, configure preços por milhão de tokens `MEDICLOSE_LLM_INPUT_USD_PER_1M` e `MEDICLOSE_LLM_OUTPUT_USD_PER_1M`; sem preços e tokens reportados, custo fica nulo.

## Viabilidade direta e operacional

Não há dados de produção de custo, tempo, volume de atendimento, caixa recuperado ou margem. Assim, cenários abaixo são entradas ilustrativas e ajustáveis, não previsão.

Premissas financeiras demonstrativas para uma referência de 200 contas: implantação R$18.000 (estimativa antiga, ainda sem cotação); operação total entre R$1.000–1.500/mês (a cotar, incluindo infraestrutura, manutenção, LLM e revisão humana; no caso base, R$250/mês dos R$1.000 são 40 revisões de 5 minutos a R$75/h); recuperação líquida de subfaturamento e redução de despesa = R$0 até validação financeira. Não monetizar cobrança indevida prevenida como receita. Não somar exposição de retenção a caixa recuperado.

| Cenário condicional | Benefício direto validado necessário/inserido por mês | Custo mensal | Benefício líquido mensal | ROI financeiro em 12 meses | Payback |
|---|---:|---:|---:|---:|---|
| Pessimista, estado atual sem benefício medido | R$0 | R$1.500 | −R$1.500 | −100% | não ocorre |
| Base, no ponto de equilíbrio de 12 meses | R$2.500 | R$1.000 | R$1.500 | 0% | 12 meses |
| Otimista, se benefício líquido for confirmado | R$5.000 | R$1.000 | R$4.000 | +100% | 4,5 meses |

Fórmulas: capacidade monetária direta = redução de despesa comprovada + subfaturamento validado e recebido; ganho líquido = benefício direto − custo recorrente; ROI 12 meses = `(12×benefício − implantação − 12×recorrente)/(implantação + 12×recorrente)`; payback = `implantação/(benefício − recorrente)` se denominador positivo. Para justificar implantação em 12 meses, benefício direto mensal deve ser ≥ recorrente + implantação/12: R$2.500 no cenário base. Esses R$2.500 precisam ser medidos em dinheiro no piloto; alerta ou correção proposta não conta.

Sensibilidade com implantação R$18.000 e custo recorrente R$1.000: benefício direto de R$1.000/mês cobre só a operação e não paga implantação; R$1.750/mês paga em 24 meses; R$2.500/mês paga em 12; R$4.000/mês paga em 6; R$5.000/mês paga em 4,5. Benefício direto deve vir do caixa/folha, não de “receita em risco”.

### Capacidade e escala de Customer Success

Modelo de atendimento apenas para entender escala, com premissas ajustáveis: 20% dos clientes abrem 1 contestação/mês; trabalho atual 45 min/ticket; revisão assistida 5 min/ticket; 120 h/mês por FTE de CS disponíveis para tickets; custo carregado ilustrativo R$75/h. São premissas, não dados do kit nem tempo medido. Cada resposta mantém revisão humana.

| Carteira | Tickets/mês projetados | FTE em tickets atuais | FTE em revisão assistida | Horas no processo atual | Revisão humana assistida | Capacidade liberada | Valor-hora liberado (R$/mês) | Custo de revisão (R$/mês) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 30 | 6 | 0,04 | 0,004 | 4,5 | 0,5 h | 4 h | 300 | 37,50 |
| 200 | 40 | 0,25 | 0,028 | 30 | 3,3 h | 26,7 h | 2.000 | 250 |
| 1.000 | 200 | 1,25 | 0,139 | 150 | 16,7 h | 133,3 h | 10.000 | 1.250 |

Capacidade liberada × R$75/h (respectivamente R$300, R$2.000 e R$10.000/mês) é valor econômico de capacidade, **não economia de caixa**. Não inclui reuniões, onboarding, disputas complexas, revisão jurídica, integrações, retrabalho, férias ou limites de carteira por CSM. É cenário de capacidade para tickets, não prova de crescimento sem contratação.

Com a mesma taxa-hora, custo de tempo por contestação é R$56,25 no processo de 45 min e R$6,25 para revisão assistida de 5 min. Essa diferença representa capacidade por atendimento, não economia automática de folha.

Consumo LLM por hipótese: 1.200 tokens/ticket (800 entrada + 400 saída, ainda não medido). Total projetado: 7.200 / 48.000 / 240.000 tokens ao mês. Custo = `tickets × (800×preço entrada + 400×preço saída)/1.000.000 × câmbio`. Sem tarifa vigente e uso real, custo não foi projetado em reais. Gargalos remanescentes: revisão humana, contratos ambíguos, CRM/ERP, dados de uso, exceções fiscais e capacidade de relacionamento proativo.

## Plano do piloto

Shadow mode por pelo menos três fechamentos; Financeiro rotula cada diferença e valor liquidado; CS registra tempo ativo, tempo total, resultado e reincidência; revisão dupla de amostra de LLM; custo e tokens por chamada; avaliar GRR/NRR só com definição e série suficiente. Expandir somente se não houver erro financeiro crítico, evidências rastreáveis, melhora de tempo confirmada e ponto de equilíbrio aprovado.
