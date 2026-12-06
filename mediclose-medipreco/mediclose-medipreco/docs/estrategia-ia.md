# IA como instrumento de decisão operacional de Customer Success

## Decisão de produto

O gargalo não termina ao calcular uma fatura: um CSM precisa interpretar múltiplos sinais, decidir o que tratar primeiro, reunir as informações faltantes e envolver as áreas certas. O copiloto organiza essas intervenções em um plano de trabalho por conta. O ganho a validar é tempo até um plano utilizável, qualidade da priorização e redução de retornos por informações faltantes.

O motor determinístico e os detectores continuam responsáveis pelos fatos, valores, regras e ações permitidas. O LLM recebe somente evidências agregadas do caso e escolhe uma ordem e perguntas de descoberta de um catálogo. Não pode criar cobrança, aprovar crédito, inferir churn, apagar alertas ou editar dados. O modelo não é necessário para calcular, e o modo offline continua funcional. O plano é uma recomendação, não uma execução persistida.

## Demonstração

1. Na tela principal, selecionar Aurora e preparar o plano offline. Identificar contestação, retração e aprovação Financeira. As perguntas ajudam a coletar o critério do RH antes de tratar a conta.
2. Selecionar Delta: o plano deve organizar a mudança de faixa e a concentração, propondo coletar margem, volume e alternativas antes de negociar.
3. Ativar IA (apenas com provedor configurado e autorizado). Comparar a ordem e as perguntas produzidas para as mesmas evidências. Explique que o valor incremental precisa ser medido, não presumido.
4. Mostrar fallback se a geração for indisponível ou inválida. Nenhum fato ou ação financeira é perdido.

## Avaliação e critérios de aceitação

Execute `python scripts/evaluate_llm.py` em `backend/`, com chave autorizada. A saída inclui pares de planos determinístico/assistido e interpretação interna RH para avaliação humana. Antes de usar contratos ou tickets reais, validar autorização, minimização e política do provedor; esta avaliação destina-se exclusivamente ao kit fictício.

Avaliar os seis clientes: cobertura das evidências e ausência de fatos/ações novos (obrigatórios); sequência de severidade e resolução antes de expansão (obrigatórios); relevância das perguntas e esforço de revisão (rubrica de 1–5 por dois revisores). Registrar latência, tokens e custo quando disponíveis. Comparar plano manual, determinístico e assistido em ordem alternada para reduzir viés. Cronometrar trabalho ativo até plano aprovado; registrar necessidade de correções e distinguir tempo de processamento de trabalho humano. Só manter o LLM em produção se superar o baseline de qualidade ou esforço com custo aceitável.

Os testes simulados exercitam omissão/duplicação de evidências, identificadores inexistentes, campos adicionais, prioridade inválida e seleção válida. A referência financeira é preservada por construção, não por promessa do prompt. Chamadas reais e tempo humano ainda não estão comprovados. Não alegar ROI incremental da IA até medir esse efeito.
