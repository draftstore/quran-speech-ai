"""Regression tests for per-tier latency telemetry and SLA reporting."""

from __future__ import annotations

import time

from typing import Any

from src.hybrid_asr_engine import CommercialHybridEvaluator, LatencySLA


class _DummyRes:
    def __init__(self, passed: bool, score_pct: float) -> None:
        self.passed = passed
        self.score_pct = score_pct
        self.primary_reason = None if passed else "mismatch"
        self.failure_reasons = [] if passed else ["mismatch"]


class _DummyEval:
    def evaluate(self, gate_res: dict[str, Any], **_: Any) -> _DummyRes:
        text = str(gate_res.get("arabic_text") or "")
        if text == "GOOD":
            return _DummyRes(True, 96.0)
        if text == "FALLBACK_GOOD":
            return _DummyRes(True, 91.0)
        if text == "CTC_CANDIDATE":
            return _DummyRes(False, 70.0)
        return _DummyRes(False, 20.0)


class _DummyReport:
    def __init__(self, ok: bool) -> None:
        self._ok = ok

    def all_words_passed(
        self, word_threshold: float = 78.0, overall_threshold: float = 86.0
    ) -> bool:
        return self._ok


class _DummyAligner:
    def evaluate_recitation(self, audio_16k: Any, uthmani: str) -> _DummyReport:
        return _DummyReport(True)


def test_tier1_pass_records_telemetry_and_skips_tier2_tier3() -> None:
    engine = CommercialHybridEvaluator(evaluator=_DummyEval(), enable_tier3_ctc=True)
    rule = {"uthmani": "????????? ???????"}
    out = engine.evaluate_with_cascade(
        {"arabic_text": "GOOD", "snr_db": 20.0},
        1.2,
        False,
        rule,
        [rule],
        audio_16k=[0.01] * 20000,
    )
    assert out.result.passed is True
    assert out.engine_used == "groq_tier1"
    assert out.cascade_outcome == "tier1_pass"
    assert out.tier1_ms >= 0.0
    assert out.tier2_ms == 0.0
    assert out.tier3_ms == 0.0
    assert out.total_e2e_ms >= out.tier1_ms


def test_tier2_and_tier3_cascade_records_stage_latencies() -> None:
    engine = CommercialHybridEvaluator(
        evaluator=_DummyEval(),
        fallback_transcriber=lambda _a, _sr: "CTC_CANDIDATE",
        tier3_aligner=_DummyAligner(),
        enable_tier3_ctc=True,
    )
    rule = {"uthmani": "????????? ???????"}
    out = engine.evaluate_with_cascade(
        {"arabic_text": "WEAK", "snr_db": 20.0},
        1.5,
        False,
        rule,
        [rule],
        audio_16k=[0.01] * 24000,
    )
    assert out.result.passed is True
    assert out.engine_used == "ctc_tier3_acoustic"
    assert out.cascade_outcome == "tier3_pass"
    assert out.tier2_ms >= 0.0
    assert out.tier3_ms >= 0.0
    assert out.total_e2e_ms >= (out.tier1_ms + out.tier2_ms + out.tier3_ms)


class _SlowDummyEval(_DummyEval):
    def evaluate(self, *args, **kwargs):
        time.sleep(0.002)
        return super().evaluate(*args, **kwargs)


def test_sla_breach_is_captured_in_telemetry() -> None:
    strict_sla = LatencySLA(tier1_warn_ms=0.5, total_e2e_warn_ms=0.5)
    engine = CommercialHybridEvaluator(evaluator=_SlowDummyEval(), sla=strict_sla)
    rule = {"uthmani": "????????? ???????"}
    out = engine.evaluate_with_cascade(
        {"arabic_text": "GOOD", "snr_db": 20.0},
        1.2,
        False,
        rule,
        [rule],
        audio_16k=[0.01] * 20000,
    )
    telemetry = out.to_telemetry_dict()
    assert len(telemetry["sla_breaches"]) >= 1
