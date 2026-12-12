"""CI latency gate tests for QuranAI API preflight & health endpoints."""

from __future__ import annotations

from scripts.benchmark_api_latency import run_latency_gate


def test_api_preflight_and_health_latency_gates_pass() -> None:
    report = run_latency_gate(iterations=10, warmup=2, output_path=None)
    assert report["all_gates_passed"] is True
    assert report["gates"]["audio_preflight_16k_mono"]["passed"] is True
    assert report["gates"]["api_health_endpoint"]["passed"] is True
