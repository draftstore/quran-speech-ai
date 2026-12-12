"""Real P50/P95/P99 Latency Gate for QuranAI Live Demo API & Audio Preflight.

Measures actual decode + preflight latency on real 16kHz WAV audio bytes and
health endpoint latency, enforces SLA thresholds, and writes auditable telemetry.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

from api.ai_bridge import _decode_audio_to_16k_mono, health_check

DEFAULT_OUTPUT = Path("data/benchmarks/api_latency_gate.json")
PREFLIGHT_P95_SLA_MS = 100.0
HEALTH_P95_SLA_MS = 15.0


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 3)


def _summarize(values: list[float]) -> dict[str, float]:
    return {
        "min_ms": round(min(values), 3),
        "avg_ms": round(sum(values) / len(values), 3),
        "p50_ms": _percentile(values, 50),
        "p95_ms": _percentile(values, 95),
        "p99_ms": _percentile(values, 99),
    }


def _make_sample_wav_bytes(duration_sec: float = 2.0, sr: int = 16000) -> bytes:
    t = np.linspace(0.0, duration_sec, int(sr * duration_sec), endpoint=False, dtype=np.float32)
    wave = 0.2 * np.sin(2.0 * np.pi * 220.0 * t)
    buf = io.BytesIO()
    sf.write(buf, wave, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def run_latency_gate(
    iterations: int = 30,
    warmup: int = 3,
    output_path: Path | None = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    """Execute real preflight & health latency measurements and evaluate SLA gates."""
    wav_bytes = _make_sample_wav_bytes(duration_sec=2.0)

    for _ in range(warmup):
        _decode_audio_to_16k_mono(wav_bytes, filename="warmup.wav")
        health_check()

    preflight_ms: list[float] = []
    health_ms: list[float] = []

    for _ in range(iterations):
        t0 = time.perf_counter()
        _decode_audio_to_16k_mono(wav_bytes, filename="bench.wav")
        preflight_ms.append((time.perf_counter() - t0) * 1000.0)

        t1 = time.perf_counter()
        health_check()
        health_ms.append((time.perf_counter() - t1) * 1000.0)

    preflight_stats = _summarize(preflight_ms)
    health_stats = _summarize(health_ms)

    preflight_passed = preflight_stats["p95_ms"] <= PREFLIGHT_P95_SLA_MS
    health_passed = health_stats["p95_ms"] <= HEALTH_P95_SLA_MS

    report: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "iterations": iterations,
        "sample_audio_sec": 2.0,
        "gates": {
            "audio_preflight_16k_mono": {
                "sla_p95_ms": PREFLIGHT_P95_SLA_MS,
                "metrics": preflight_stats,
                "passed": preflight_passed,
            },
            "api_health_endpoint": {
                "sla_p95_ms": HEALTH_P95_SLA_MS,
                "metrics": health_stats,
                "passed": health_passed,
            },
        },
        "all_gates_passed": preflight_passed and health_passed,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run QuranAI API P50/P95 Latency Gate")
    parser.add_argument("--iterations", type=int, default=30)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = run_latency_gate(iterations=args.iterations, output_path=args.output)
    print(json.dumps(report, indent=2))
    if not report["all_gates_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
