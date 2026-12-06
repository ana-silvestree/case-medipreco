# Proposta executiva — MediClose para Customer Success

**Entregável 1 do case Medipreço.** Esta proposta usa uma base de demonstração fictícia. Não afirma resultado real de cliente nem economia/retensão medida.

## Problema e evidências

No processo de fechamento, contratos diferentes e movimentações que chegam em tempos distintos geram conferência, retrabalho e atrito. A solução precisa ajudar a equipe a responder e intervir com evidência antes de automatizar transações.

| Conta do kit | Evidência reproduzível | Intervenção de CS/Financeiro | Medida futura |
|---|---|---|---|
| Aurora | 737 vs. 718; 19 saídas no intervalo; impacto equivalente R$183 | Dossiê, explicação ao RH, validar eventual ajuste com Financeiro | tempo de resolução, reincidência |
| Delta | próxima ao degrau tarifário; alta concentração de receita no período | cenário conjunto CS/Comercial e validação de margem | cenários aceitos, margem e resposta do cliente |
| Bravo | R$2.505 de divergência de unidade na NF-01187 | reconciliar nota e aprovar eventual correção antes do contato | diferença aprovada e liquidada, reincidência |
| Estrela | atrasos frente ao SLA e piso mínimo acionado | re-onboarding do RH, plano de cadência e confirmação de regra | % no SLA, atrasos e retrabalho |
| Grupo Cedro | transferências entre CNPJs e deduplicação no cálculo | validar identidade, rateio e extrato consolidado | duplicidades detectadas e disputas |
| Faro | divergência que envolve regra de pró-rata | revisar parâmetros e conciliação com Financeiro | pré-faturas corretas e taxa de contestação |

## Priorização e solução

1. **Resolver a contestação Aurora** com uma comparação repetível, mensagem revisável e rastreio do desfecho.
2. **Preparar decisão Delta** com cenários tarifários, sem presumir churn, margem ou resultado de negociação.
3. **Aplicar detector generalizado** aos demais contratos para unidade, SLA, mudanças de plano, reversões, duplicidade, complexidade e divergência.

O fluxo é contrato → ledger bitemporal → motor `Decimal` → detector baseado em condição → intervenção com evidência → aprovação → indicador. Código determinístico permanece fonte dos valores. O LLM é opcional e fornece apenas uma nota interpretativa interna, validada por schema e lista de evidências. Nenhum envio, crédito ou alteração contratual é automático.

## Mensuração de valor

| Processo | Atual (a medir no piloto) | Com MediClose | Indicador |
|---|---|---|---|
| Fechamento mensal | planilha/conferência manual | conciliação e guardrails determinísticos | horas ativas, tempo de fechamento, divergências pré-NF |
| Contestação | busca de eventos e contrato | dossiê com fatos e resposta revisável | mediana de resolução, reincidência, custo por atendimento |
| Análise contratual | leitura e transcrição manual | parser/checklist e validação humana | tempo por onboarding e erros antes de primeira cobrança |
| Divergências | descoberta após contestação | detector na prévia | diferenças detectadas antes de emitir, valores validados/liquidados separados |
| Relacionamento | priorização manual | fila ordenada por sinais observados | intervenção concluída, resposta do RH; GRR/NRR com dados suficientes |

Horas liberadas aumentam capacidade; só viram economia de caixa se reduzirem gasto ou evitarem contratação comprovadamente. DSO, GRR/NRR e retenção exigem dados integrados e série histórica. Resultados de latência do script são tempo de processamento, não tempo de atendimento humano.

## Viabilidade e escala

Sem dados reais de custos, volume, tempo e margem, o caso não demonstra payback. A planilha de premissas apresenta cenários e ponto de equilíbrio: no cenário base ilustrativo com R$18 mil de implantação e R$1 mil/mês de recorrência, R$2,5 mil/mês de benefício direto validado são necessários para payback em 12 meses. Capacidade, receita em exposição e cobrança evitada ficam fora desse benefício até conversão comprovada em dinheiro.

Para dimensionar atendimento, a análise apresenta 30/200/1.000 clientes usando explicitamente hipótese de 20% de contatos mensais e 45→5 minutos por contato. Esse cenário estima capacidade disponível, não prova que a carteira cresce sem contratação. Revisão humana, integrações, exceções e gestão proativa continuam demandando equipe.

## Implantação 30/60/90

- **Dias 1–30:** rodar em paralelo; Financeiro assina regras, divergências e unidade de cálculo; shadow mode sem emitir.
- **Dias 31–60:** piloto CS com Aurora-like e outras condições; medir baseline e acompanhar toda intervenção; revisar rascunhos e ajustes.
- **Dias 61–90:** integrar CRM/ERP em modo controlado, monitorar tokens/custo/fallback e revisar contratos; decidir escala quando critérios de qualidade e ponto de equilíbrio forem aprovados.

Critérios de sucesso: nenhuma divergência financeira crítica sem bloqueio; fatos rastreáveis; redução medida do tempo ativo de resolução; alta de detecção antes da NF; aprovações auditáveis; benefício líquido demonstrável. Para detalhes de cálculo, limitações e benchmark, veja [validação e ROI](validacao-ia-e-roi.md).
