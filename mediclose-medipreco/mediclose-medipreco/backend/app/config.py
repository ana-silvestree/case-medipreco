"""Configurações centrais do MediClose."""
from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

# Raiz do projeto: .../mediclose-medipreco
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = Path(os.getenv("MEDICLOSE_DB_PATH", str(DATA_DIR / "base.sqlite")))
if not DB_PATH.is_absolute():
    DB_PATH = PROJECT_ROOT / DB_PATH

RULES_PATH = DATA_DIR / "contract_rules.json"
CONTRACTS_DIR = DATA_DIR / "contratos"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
LLM_INPUT_USD_PER_1M = os.getenv("MEDICLOSE_LLM_INPUT_USD_PER_1M", "").strip()
LLM_OUTPUT_USD_PER_1M = os.getenv("MEDICLOSE_LLM_OUTPUT_USD_PER_1M", "").strip()


def active_llm_provider() -> str:
    if GEMINI_API_KEY:
        return f"gemini ({GEMINI_MODEL})"
    if OPENAI_API_KEY:
        return f"openai ({OPENAI_MODEL})"
    return "offline_deterministic"
