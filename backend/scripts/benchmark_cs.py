"""Benchmark reproduzível de latência de processamento (não mede tempo humano).

Uso: python scripts/benchmark_cs.py --runs 30
Executar a partir de backend/. O modo de resposta é determinístico/offline.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.routes import get_client_date_diff, respond_to_rh
from app.schemas.models import RhResponderRequest


def measure(callable_, runs: int) -> dict[str, float]:
    values = []
    for _ in range(runs):
        started = time.perf_counter()
        callable_()
        values.append((time.perf_counter() - started) * 1000)
    ordered = sorted(values)
    return {
        "runs": runs,
        "median_ms": round(statistics.median(values), 3),
        "p95_ms": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))], 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=30)
    args = parser.parse_args()
    if args.runs < 2:
        parser.error("--runs deve ser pelo menos 2")
    client = "Aurora Logística"
    date_a, date_b = "2026-10-26 09:00:00", "2026-10-31 23:59:59"
    diff = lambda: get_client_date_diff(client, date_a, "data_processamento", date_b, "data_processamento")
    draft = lambda: respond_to_rh(RhResponderRequest(
        cliente=client, date_a=date_a, clock_a="data_processamento",
        date_b=date_b, clock_b="data_processamento", use_llm=False,
    ))
    diff()  # aquece caches
    draft()
    output = {
        "environment": "local Python process; warm in-process ledger/cache",
        "workflow": "Aurora cutoff comparison; offline deterministic draft",
        "facts": {"count_at_cutoff": 737, "count_at_query": 718, "exits": 19},
        "processing_latency_only": {
            "ledger_diff": measure(diff, args.runs),
            "diff_plus_deterministic_draft": measure(draft, args.runs),
        },
        "human_time_comparison": "not measured; requires timed operator study",
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
