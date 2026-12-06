# Roteiro de apresentação — MediClose | AI Builder

Narrativa sugerida para 10–12 minutos. O dashboard entra como fila de execução; o foco é como o problema foi investigado, priorizado e medido.

## 1. Qual problema identifiquei? (1 min)

O fechamento mensal mistura seis modelos contratuais, eventos retroativos e conferência manual. O custo aparece como investigação, retrabalho e contestação. A meta é apoiar uma ação rastreável de CS/Financeiro, sem automatizar decisões financeiras.

## 2. O que descobri no kit? (2 min)

Use a fila para ilustrar evidências dinâmicas da janela: Aurora 737 vs. 718 e 19 saídas; Bravo R$2.505 de quantidade faturada divergente; Delta próxima ao degrau de preço e concentrando 64,7% da receita de referência no protótipo revisado; Estrela com atrasos e mínimo; Cedro com deduplicação; Faro com diferença que exige validar regra de pró-rata. Valores são achados/simulações no conjunto fictício, não resultado de produção ou caixa recuperado.

## 3. Por que priorizei essas intervenções? (1 min)

Aurora é o melhor fluxo de eficiência e confiança: investigação clara, RH aguardando explicação, ação pequena e mensurável. Delta combina concentração observada com mudança tarifária: decisão comercial precisa de cenário de receita e margem. As outras contas demonstram por que regra contratual modular é necessária.

## 4. O que construí? (2 min)

Mostrar contrato/eventos → ledger bitemporal → motor determinístico → detectores por condição → fila de intervenção → aprovação → métrica de resultado. O motor continua calculando valores; IA não acessa autoridade para alterar fatos nem envia texto externo.

## 5. Demo principal: Aurora (2 min)

Abrir “cutoff reconciliation”. Mostrar as posições e as 19 saídas; explicar diferença entre data informada e processamento. Mostrar impacto equivalente e IDs de evidência no dossiê. Revisar o rascunho condicional; qualquer eventual ajuste depende da cláusula, histórico de uso e aprovação Financeira. Não afirmar que a empresa vai cancelar.

## 6. Delta: pensamento estratégico (1 min)

Abrir o simulador de faixas. Comparar receita por cenário e dizer que a decisão exige margem, volume esperado e consentimento Comercial/cliente. A concentração aumenta exposição da carteira; não é probabilidade de churn nem retenção evitada.

## 7. Por que usar IA assim? (1 min)

IA resume contexto interno e marca evidências; esquema e validação programática descartam resposta sem referência, incompleta ou com números. Fatos ficam em campos determinísticos e o fallback continua disponível. O prompt não é garantia; revisão humana é parte do fluxo.

## 8. O que o protótipo demonstra e o que ainda precisa medir? (1 min)

Os testes demonstram regras e saídas na fixture. O benchmark de 30 repetições mede latência local do ledger/rascunho, não horas humanas. O ROI direto depende de subfaturamento validado e caixa ou despesa evitada; horas liberadas são capacidade. LLM real não foi chamado nesta revisão porque não havia chave configurada.

## 9. Primeiros 90 dias (1 min)

- **0–30 dias:** shadow mode com fechamento oficial; Financeiro valida divergências, regra e trilha.
- **31–60:** piloto com CS; registrar tempo ativo/total, reincidência, aprovações e satisfação do RH.
- **61–90:** integrar CRM/ERP em modo controlado, reconciliar resultados, observar custo/tokens/fallback e decidir expansão com o ponto de equilíbrio aprovado.

## Entregáveis

1. Proposta executiva: [docs/proposta-executiva.md](proposta-executiva.md)
2. Solução: [README.md](../README.md)
3. Uso de IA: [docs/uso-de-ia.md](uso-de-ia.md)
