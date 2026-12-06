"""Adaptadores LLM com metadados de uso e fallback determinístico."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Optional

import httpx

from app.config import (
    GEMINI_API_KEY, GEMINI_MODEL, LLM_INPUT_USD_PER_1M, LLM_OUTPUT_USD_PER_1M,
    OPENAI_API_KEY, OPENAI_MODEL,
)


@dataclass(frozen=True)
class LlmCall:
    text: Optional[str]
    provider_model: str
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    estimated_cost_usd: Optional[float] = None


def _cost(input_tokens: Optional[int], output_tokens: Optional[int]) -> Optional[float]:
    if input_tokens is None or output_tokens is None or not LLM_INPUT_USD_PER_1M or not LLM_OUTPUT_USD_PER_1M:
        return None
    try:
        total = (Decimal(input_tokens) * Decimal(LLM_INPUT_USD_PER_1M) +
                 Decimal(output_tokens) * Decimal(LLM_OUTPUT_USD_PER_1M)) / Decimal(1_000_000)
    except (InvalidOperation, ValueError):
        return None
    return float(total.quantize(Decimal("0.00000001")))


def generate_text_with_llm_observed(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
    timeout_s: float = 20.0,
) -> LlmCall:
    if GEMINI_API_KEY:
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}")
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": 1200},
        }
        try:
            with httpx.Client(timeout=timeout_s) as client:
                response = client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                usage = data.get("usageMetadata", {})
                input_tokens = usage.get("promptTokenCount")
                output_tokens = usage.get("candidatesTokenCount")
                return LlmCall(text, f"gemini/{GEMINI_MODEL}", input_tokens, output_tokens,
                               _cost(input_tokens, output_tokens))
        except Exception:
            pass

    if OPENAI_API_KEY:
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"}
        payload = {
            "model": OPENAI_MODEL, "temperature": temperature,
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
        }
        try:
            with httpx.Client(timeout=timeout_s) as client:
                response = client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
                text = data["choices"][0]["message"]["content"].strip()
                usage = data.get("usage", {})
                input_tokens = usage.get("prompt_tokens")
                output_tokens = usage.get("completion_tokens")
                return LlmCall(text, f"openai/{OPENAI_MODEL}", input_tokens, output_tokens,
                               _cost(input_tokens, output_tokens))
        except Exception:
            pass
    return LlmCall(None, "offline_deterministic")


def generate_text_with_llm(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
    timeout_s: float = 20.0,
) -> tuple[Optional[str], str]:
    """API de compatibilidade para módulos sem telemetria estruturada."""
    result = generate_text_with_llm_observed(system_prompt, user_prompt, temperature, timeout_s)
    provider = f"llm:{result.provider_model}" if result.text else "offline_deterministic"
    return result.text, provider
