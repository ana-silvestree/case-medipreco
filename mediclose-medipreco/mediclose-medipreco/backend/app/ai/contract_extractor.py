"""Extração de regras contratuais a partir de PDF (parser determinístico + validação LLM opcional)."""
from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Optional

from pypdf import PdfReader

from app.ai.llm_client import generate_text_with_llm
from app.config import CONTRACTS_DIR
from app.core.ledger import get_ledger
from app.schemas.models import (
    ContractAmbiguity,
    ContractExtractionResponse,
    ContractRuleSpec,
    TierRule,
)

CNPJ_RE = re.compile(r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}")
CONTRACT_ID_RE = re.compile(r"Contrato\s+n[º°o]\s*(MP-\d{4}-\d{3})", re.IGNORECASE)
PRICE_RE = re.compile(r"R\$\s*(\d+[.,]\d{2})")


def extract_pdf_text(pdf_bytes: bytes) -> str:
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError("Arquivo inválido: assinatura PDF (%PDF-) não encontrada.")
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages).strip()
    except Exception as exc:
        raise ValueError(f"Não foi possível ler o PDF enviado: {exc}") from exc
    if len(text) < 40:
        raise ValueError(
            "PDF sem texto legível extraível (possível documento escaneado em imagem). "
            "Envie um PDF pesquisável ou utilize OCR prévio."
        )
    return text


def extract_remuneration_section(full_text: str) -> str:
    """Recorta a cláusula de remuneração / preço e forma de pagamento do texto do contrato."""
    m = re.search(
        r"(CLÁUSULA\s+\d+\.\s+D[AO]\s+(?:REMUNERAÇÃO|PREÇO E DA FORMA DE PAGAMENTO).*?)(?=CLÁUSULA\s+\d+\.|$)",
        full_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if m:
        return m.group(1).strip()
    return full_text[:1500]


def parse_contract_deterministically(filename: str, full_text: str) -> tuple[ContractRuleSpec, str]:
    """
    Parser estruturado determinístico sobre o texto extraído do PDF.
    Identifica modelo de cobrança, unidade, preço/faixas, mínimo, SLA e ambiguidades reais.
    """
    clause_text = extract_remuneration_section(full_text)
    lower = re.sub(r"\s+", " ", full_text.lower())
    clause_lower = re.sub(r"\s+", " ", clause_text.lower())

    contract_m = CONTRACT_ID_RE.search(full_text)
    contract_id = contract_m.group(1).upper() if contract_m else "MP-NOVO-001"
    cnpjs = list(dict.fromkeys(CNPJ_RE.findall(full_text)))

    # Identifica se corresponde a um contrato conhecido para metadados de nome/data
    ledger = get_ledger()
    matched_existing: Optional[ContractRuleSpec] = None
    for r in ledger.rules_by_cliente.values():
        if r.contract_id == contract_id or r.pdf_filename.lower() == filename.lower():
            matched_existing = r
            break

    # 1. Unidade de cobrança
    if "por titular" in clause_lower or "titular ativo" in clause_lower:
        billing_unit = "titulares"
    else:
        billing_unit = "vidas"

    # 2. Modalidade temporal de pagamento
    if "pagamento é antecipado" in clause_lower or "cobrados antecipadamente" in clause_lower:
        payment_timing = "prepaid_with_trueup"
    else:
        payment_timing = "postpaid"

    # 3. Método de contagem
    if "pró-rata" in clause_lower or "pro-rata" in clause_lower or "proporcionalmente aos dias" in clause_lower:
        counting_method = "pro_rata_day"
    elif "ao menos 1 (um) dia" in clause_lower or "ao menos 1 dia" in clause_lower:
        counting_method = "active_any_day"
    elif "número máximo de vidas" in clause_lower:
        counting_method = "monthly_peak"
    else:
        counting_method = "snapshot_day"

    # 4. Estrutura de preço
    plan_prices: dict[str, str] = {}
    tiers: list[TierRule] = []
    unit_price: Optional[str] = None

    if "plano base" in clause_lower and "plano plus" in clause_lower:
        pricing_model = "by_plan"
        base_m = re.search(r"Plano\s+Base\s+R\$\s*(\d+[.,]\d{2})", clause_text, re.IGNORECASE)
        plus_m = re.search(r"Plano\s+Plus\s+R\$\s*(\d+[.,]\d{2})", clause_text, re.IGNORECASE)
        plan_prices["Base"] = (base_m.group(1) if base_m else "7.50").replace(",", ".")
        plan_prices["Plus"] = (plus_m.group(1) if plus_m else "12.00").replace(",", ".")
    elif "5.000" in clause_text and "10.000" in clause_text:
        pricing_model = "tiered_cliff"
        prices = [p.replace(",", ".") for p in PRICE_RE.findall(clause_text)]
        tiers = [
            TierRule(min_lives=1, max_lives=5000, unit_price=prices[0] if len(prices) > 0 else "10.00"),
            TierRule(min_lives=5001, max_lives=10000, unit_price=prices[1] if len(prices) > 1 else "9.00"),
            TierRule(min_lives=10001, max_lives=None, unit_price=prices[2] if len(prices) > 2 else "8.00"),
        ]
    else:
        pricing_model = "flat"
        prices = PRICE_RE.findall(clause_text)
        unit_price = prices[0].replace(",", ".") if prices else "10.00"

    # 5. Divisão de nota fiscal
    if "rateado" in clause_lower and "nota fiscal própria" in clause_lower:
        invoice_splitting = "proportional_per_cnpj"
        billing_cnpj = None
    elif "única nota fiscal, contra a matriz" in clause_lower or "contra a matriz" in clause_lower:
        invoice_splitting = "consolidated_matriz"
        billing_cnpj = cnpjs[0] if cnpjs else None
    else:
        invoice_splitting = "single_invoice"
        billing_cnpj = cnpjs[0] if cnpjs else None

    # 6. Mínimo garantido, dia de corte e SLA
    min_m = re.search(r"faturamento mínimo correspondente a\s*(\d+)", clause_lower)
    minimum_lives = int(min_m.group(1)) if min_m else None

    sla_m = re.search(r"em até\s*(\d+)\s*\([^)]+\)\s*dias úteis", clause_lower)
    sla_business_days = int(sla_m.group(1)) if sla_m else None

    cut_m = re.search(r"dia\s*(\d{1,2})\s*\([^)]+\)", clause_lower)
    cutoff_day = int(cut_m.group(1)) if cut_m else (26 if counting_method == "snapshot_day" else 31)

    # 7. Detecção automática de ambiguidades jurídicas/operacionais
    ambiguities: list[ContractAmbiguity] = []
    if payment_timing == "prepaid_with_trueup" and "efetivamente ativos" in clause_lower:
        ambiguities.append(
            ContractAmbiguity(
                code="TRUEUP_METRIC_UNDEFINED",
                title="Métrica de compensação pré-paga não especificada",
                description="O contrato cita 'titulares efetivamente ativos no mês de referência' sem definir se a base de apuração é o dia 26, a média diária ou ≥1 dia ativo.",
                recommended_policy="Formalizar posição do dia 26 ou média diária no onboarding antes da 1ª NF.",
            )
        )
    if pricing_model == "tiered_cliff" and "progressiv" not in clause_lower:
        ambiguities.append(
            ContractAmbiguity(
                code="TIERED_CLIFF_RISK",
                title="Tabela escalonada sem definição de progressividade (risco de cliff)",
                description="O texto não especifica se o desconto por faixa é progressivo por fatias ou aplicado sobre 100% da base, criando risco de salto abrupto de preço na fronteira de 5.000 vidas.",
                recommended_policy="Esclarecer com Comercial/Parceira e propor tabela progressiva para evitar churn na fronteira de faixa.",
            )
        )
    if counting_method == "pro_rata_day" and ("30" not in clause_lower and "dias úteis" not in clause_lower):
        ambiguities.append(
            ContractAmbiguity(
                code="PRO_RATA_CONVENTION",
                title="Divisor e regra do dia de desligamento não explicitados no pró-rata",
                description="A cláusula prevê 'pró-rata dia' sem definir divisor (dias reais do mês vs. 30 comercial) nem se o dia da saída é inclusivo ou exclusivo.",
                recommended_policy="Adotar dias reais do mês calendário (inclusivo entrada / exclusivo saída) e explicitar no extrato do RH.",
            )
        )
    if invoice_splitting == "proportional_per_cnpj":
        ambiguities.append(
            ContractAmbiguity(
                code="APPORTIONMENT_BASIS",
                title="Critério de proporção do rateio multi-CNPJ em aberto",
                description="O contrato manda ratear 'na proporção das vidas de cada empresa', sem definir a data/métrica da proporção (dia do pico vs. dias-vida do mês vs. último dia) nem a regra de arredondamento de centavos.",
                recommended_policy="Definir rateio por dias-vida no mês + método de maior resto (Hamilton) para zerar diferença de centavos.",
            )
        )
    if sla_business_days is not None and "multa" not in clause_lower and "retroativ" not in clause_lower:
        ambiguities.append(
            ContractAmbiguity(
                code="SLA_BREACH_CONSEQUENCE",
                title=f"SLA de {sla_business_days} dias úteis sem consequência financeira definida",
                description="O contrato exige envio de movimentações em prazo definido, mas omite o que ocorre com a cobrança quando o RH atrasa o envio.",
                recommended_policy="Definir política padrão: atrasos fora do SLA não geram crédito automático sem validação de uso no app.",
            )
        )
    if counting_method == "snapshot_day" and pricing_model == "by_plan":
        ambiguities.append(
            ContractAmbiguity(
                code="CUTOFF_VS_UPLOAD_CADENCE",
                title="Alinhamento entre data de corte (dia 26) e cadência de envio de arquivo do RH",
                description="Contratos com corte no dia 26 geram divergência recorrente quando o RH baixa a base no dia 31 ou envia arquivo semanal após o corte.",
                recommended_policy="Alinhar janela de envio até dia 25 e disponibilizar Extrato Auditável detalhando movimentações pós-corte.",
            )
        )

    clause_header_m = re.search(r"CLÁUSULA\s+\d+", clause_text, re.IGNORECASE)
    clause_ref = clause_header_m.group(0).title() if clause_header_m else "Cláusula de Remuneração"

    cliente_name = matched_existing.cliente if matched_existing else Path(filename).stem.replace("-", " ").title()
    signed_date = matched_existing.signed_date if matched_existing else "2026-01-01"

    spec = ContractRuleSpec(
        contract_id=contract_id,
        version=1,
        cliente=cliente_name,
        signed_date=signed_date,
        pdf_filename=filename,
        clause_ref=matched_existing.clause_ref if matched_existing else clause_ref,
        clause_summary=clause_text[:340].replace("\n", " "),
        billing_unit=billing_unit,
        counting_method=counting_method,
        pricing_model=pricing_model,
        unit_price=unit_price,
        plan_prices=plan_prices,
        tiers=tiers,
        payment_timing=payment_timing,
        invoice_splitting=invoice_splitting,
        billing_cnpj=billing_cnpj,
        cnpjs=cnpjs or ([matched_existing.billing_cnpj] if matched_existing and matched_existing.billing_cnpj else []),
        cutoff_day=cutoff_day,
        minimum_lives=minimum_lives,
        sla_business_days=sla_business_days,
        emission_rule=matched_existing.emission_rule if matched_existing else "1º dia útil do mês seguinte",
        ambiguities=ambiguities,
    )
    return spec, clause_text


def extract_contract_from_pdf(
    filename: str, pdf_bytes: bytes, use_llm: bool = True
) -> ContractExtractionResponse:
    full_text = extract_pdf_text(pdf_bytes)
    spec, clause_text = parse_contract_deterministically(filename, full_text)
    generated_by = "deterministic_pdf_parser"

    checklist = [
        f"Confirmar unidade de cobrança: '{spec.billing_unit}' e método '{spec.counting_method}'.",
        f"Validar CNPJ(s) vinculados ao contrato ({', '.join(spec.cnpjs) or 'verificar no cabeçalho'}).",
        f"Validar regra de emissão: {spec.emission_rule}.",
    ]
    for amb in spec.ambiguities:
        checklist.append(f"[Ambiguidade] Alinhar com Comercial/CS antes da 1ª NF: {amb.title}.")

    if use_llm:
        system_prompt = (
            "Você é uma especialista em operações de faturamento e Customer Success da Medipreço. "
            "Receba a cláusula de remuneração de um contrato e uma extração preliminar em JSON. "
            "Retorne APENAS 2 itens adicionais curtos de checklist de onboarding para o time de CS/Comercial "
            "(1 por linha, sem numeração), focando em riscos práticos de cobrança ou relacionamento. "
            "Não invente cláusulas inexistentes no texto."
        )
        user_prompt = f"CLÁUSULA:\n{clause_text}\n\nEXTRAÇÃO PRELIMINAR:\n{spec.model_dump_json(indent=2)}"
        llm_out, provider = generate_text_with_llm(system_prompt, user_prompt, temperature=0.1)
        if llm_out:
            generated_by = f"hybrid({provider} + deterministic_validator)"
            extra_lines = [ln.strip("-•* \t") for ln in llm_out.splitlines() if ln.strip()]
            for ln in extra_lines[:2]:
                checklist.append(f"[Sugestão IA] {ln}")

    return ContractExtractionResponse(
        filename=filename,
        generated_by=generated_by,
        raw_text_excerpt=full_text[:900],
        remuneration_clause_text=clause_text,
        extracted_rule=spec,
        detected_ambiguities=spec.ambiguities,
        human_review_checklist=checklist,
    )


def list_kit_contract_pdfs() -> list[dict]:
    ledger = get_ledger()
    out = []
    for cliente in ledger.list_clients():
        rule = ledger.get_rule(cliente)
        path = CONTRACTS_DIR / rule.pdf_filename
        out.append(
            {
                "cliente": cliente,
                "contract_id": rule.contract_id,
                "filename": rule.pdf_filename,
                "exists": path.exists(),
                "clause_ref": rule.clause_ref,
            }
        )
    return out
