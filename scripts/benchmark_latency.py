"""Latency & Telemetry Benchmark for QuranAI Cascading Hybrid ASR Engine."""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from typing import Any

from src.hybrid_asr_engine import CommercialHybridEvaluator


class _StubResult:
    def __init__(self, passed: bool, score_pct: float) -> None:
        self.passed = passed
        self.score_pct = score_pct
        self.primary_reason = None if passed else "low_score"
        self.failure_reasons = [] if passed else ["low_score"]


class _StubEvaluator:
    def __init__(self, delay_sec: float = 0.002) -> None:
        self.delay_sec = delay_sec

    def evaluate(self, gate_res: dict[str, Any], **_: Any) -> _StubResult:
        if self.delay_sec > 0:
            time.sleep(self.delay_sec)
        text = str(gate_res.get("arabic_text") or "")
        if "PASS" in text:
            return _StubResult(True, 95.0)
        if "TIER2" in text:
            return _StubResult(False, 72.0)
        return _StubResult(False, 40.0)


class _StubReport:
    def all_words_passed(
        self, word_threshold: float = 78.0, overall_threshold: float = 86.0
    ) -> bool:
        return True


class _StubAligner:
    def evaluate_recitation(self, audio_16k: Any, uthmani: str) -> _StubReport:
        time.sleep(0.003)
        return _StubReport()


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def _summarize(values: list[float]) -> dict[str, float]:
    if not values:
        return {"min_ms": 0.0, "avg_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0}
    return {
        "min_ms": round(min(values), 2),
        "avg_ms": round(sum(values) / len(values), 2),
        "p50_ms": _percentile(values, 50),
        "p95_ms": _percentile(values, 95),
        "p99_ms": _percentile(values, 99),
    }


def run_benchmark(iterations: int = 30, warmup: int = 3) -> dict[str, Any]:
    engine = CommercialHybridEvaluator(
        evaluator=_StubEvaluator(delay_sec=0.002),
        fallback_transcriber=lambda _a, _sr: (time.sleep(0.004), "TIER2_SAMPLE")[1],
        tier3_aligner=_StubAligner(),
        enable_tier3_ctc=True,
    )
    rule = {"uthmani": "?????? ??????? ???????????? ??????????"}
    audio = [0.01] * 24000  # 1.5s at 16kHz
    scenarios = [
        ("tier1_pass", {"route": "ARABIC_RECITATION", "arabic_text": "PASS", "snr_db": 22.0}),
        (
            "tier2_to_tier3_pass",
            {"route": "ARABIC_RECITATION", "arabic_text": "TIER2", "snr_db": 18.0},
        ),
    ]

    for _ in range(warmup):
        for _, gate in scenarios:
            engine.evaluate_with_cascade(gate, 1.5, False, rule, [rule], audio_16k=audio, sr=16000)

    records: list[dict[str, Any]] = []
    for _ in range(iterations):
        for name, gate in scenarios:
            out = engine.evaluate_with_cascade(
                gate, 1.5, False, rule, [rule], audio_16k=audio, sr=16000
            )
            row = out.to_telemetry_dict()
            row["scenario"] = name
            records.append(row)

    summary = {
        "tier1_ms": _summarize([r["tier1_ms"] for r in records]),
        "tier2_ms": _summarize([r["tier2_ms"] for r in records if r["tier2_ms"] > 0]),
        "tier3_ms": _summarize([r["tier3_ms"] for r in records if r["tier3_ms"] > 0]),
        "total_e2e_ms": _summarize([r["total_e2e_ms"] for r in records]),
        "samples": len(records),
    }

    out_path = Path("artifacts/latency_report.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"summary": summary, "records": records}, indent=2), encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark QuranAI per-tier latency.")
    parser.add_argument("--iterations", type=int, default=30)
    args = parser.parse_args()
    summary = run_benchmark(iterations=args.iterations)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
