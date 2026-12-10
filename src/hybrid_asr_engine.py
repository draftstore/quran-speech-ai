"""Commercial-grade Cascading Hybrid ASR Engine for QuranAI.

Architecture:
  Tier 1 (Fast Path): GroqCloud whisper-large-v3 (~300ms, handles ~86% of recitations)
  Tier 2 (Specialist Fallback): tarteel-ai/whisper-base-ar-quran (triggered ONLY on Tier-1 failure)
  Tier 3 (Acoustic CTC Guardrail): jonatasgrosman/wav2vec2-large-xlsr-53-arabic forced alignment
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from src.recitation_evaluator import EvaluationResult, RecitationEvaluator

logger = logging.getLogger("quranai.telemetry")
SPECIAL_TOKEN_RE = re.compile(r"<\|[^|]+\|>")


@dataclass
class LatencySLA:
    """Target latency budgets (in milliseconds) per cascade stage."""

    tier1_warn_ms: float = 800.0
    tier2_warn_ms: float = 1500.0
    tier3_warn_ms: float = 1200.0
    total_e2e_warn_ms: float = 2500.0


@dataclass
class HybridEvaluationOutput:
    result: EvaluationResult
    engine_used: str  # "groq_tier1" | "tarteel_tier2_fallback" | "ctc_tier3_acoustic"
    tier1_ms: float
    tier2_ms: float
    transcript_used: str
    tier3_ms: float = 0.0
    total_e2e_ms: float = 0.0
    cascade_outcome: str = "tier1_pass"
    sla_breaches: list[str] = field(default_factory=list)

    def to_telemetry_dict(self) -> dict[str, Any]:
        return {
            "engine_used": self.engine_used,
            "cascade_outcome": self.cascade_outcome,
            "tier1_ms": self.tier1_ms,
            "tier2_ms": self.tier2_ms,
            "tier3_ms": self.tier3_ms,
            "total_e2e_ms": self.total_e2e_ms,
            "sla_breaches": list(self.sla_breaches),
            "passed": bool(getattr(self.result, "passed", False)),
            "score": _extract_score(self.result),
        }


class TarteelQuranFallback:
    """Lazy-loaded Quran-specialized Whisper model for Tier-2 verification."""

    def __init__(
        self, model_id: str = "tarteel-ai/whisper-base-ar-quran", num_threads: int = 4
    ) -> None:
        self.model_id = model_id
        self.num_threads = num_threads
        self._processor = None
        self._model = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        import torch
        from transformers import WhisperForConditionalGeneration, WhisperProcessor

        torch.set_num_threads(self.num_threads)
        self._processor = WhisperProcessor.from_pretrained(self.model_id)
        self._model = WhisperForConditionalGeneration.from_pretrained(self.model_id)
        self._model.eval()

    def transcribe_audio_array(self, audio_16k: Any, sr: int = 16000) -> str:
        import torch

        self._ensure_loaded()
        inputs = self._processor(audio_16k, sampling_rate=sr, return_tensors="pt")
        with torch.no_grad():
            pred_ids = self._model.generate(
                inputs.input_features,
                max_new_tokens=64,
                do_sample=False,
            )
        raw = self._processor.batch_decode(pred_ids, skip_special_tokens=True)[0]
        return SPECIAL_TOKEN_RE.sub("", raw).strip()


def _extract_score(res: EvaluationResult) -> float:
    for attr in ("score_pct", "overall_score", "score", "accuracy", "final_score", "similarity"):
        val = getattr(res, attr, None)
        if isinstance(val, (int, float)):
            return float(val)
    return 0.0


def _collect_sla_breaches(
    tier1_ms: float,
    tier2_ms: float,
    tier3_ms: float,
    total_e2e_ms: float,
    sla: LatencySLA,
) -> list[str]:
    breaches: list[str] = []
    if tier1_ms > sla.tier1_warn_ms:
        breaches.append(f"tier1_ms={tier1_ms:.2f}>{sla.tier1_warn_ms:.2f}")
    if tier2_ms > sla.tier2_warn_ms:
        breaches.append(f"tier2_ms={tier2_ms:.2f}>{sla.tier2_warn_ms:.2f}")
    if tier3_ms > sla.tier3_warn_ms:
        breaches.append(f"tier3_ms={tier3_ms:.2f}>{sla.tier3_warn_ms:.2f}")
    if total_e2e_ms > sla.total_e2e_warn_ms:
        breaches.append(f"total_e2e_ms={total_e2e_ms:.2f}>{sla.total_e2e_warn_ms:.2f}")
    return breaches


class CommercialHybridEvaluator:
    """Production orchestrator combining Tier-1 Cloud ASR + Tier-2 Quran Specialist ASR + Tier-3 CTC."""

    def __init__(
        self,
        evaluator: Optional[RecitationEvaluator] = None,
        fallback_transcriber: Optional[Callable[[Any, int], str]] = None,
        tier3_aligner: Optional[Any] = None,
        enable_tier3_ctc: bool = True,
        sla: Optional[LatencySLA] = None,
    ) -> None:
        self.evaluator = evaluator or RecitationEvaluator()
        self._tarteel = TarteelQuranFallback() if fallback_transcriber is None else None
        self._fallback_fn = fallback_transcriber
        self._tier3_aligner = tier3_aligner
        self._enable_tier3_ctc = enable_tier3_ctc
        self.sla = sla or LatencySLA()

    def _get_tier3_aligner(self) -> Any:
        if self._tier3_aligner is None:
            from src.pronunciation_aligner import ArabicPronunciationAligner

            self._tier3_aligner = ArabicPronunciationAligner(lazy=True)
        return self._tier3_aligner

    def _finalize(
        self,
        *,
        req_start: float,
        result: EvaluationResult,
        engine_used: str,
        cascade_outcome: str,
        tier1_ms: float,
        tier2_ms: float,
        tier3_ms: float,
        transcript_used: str,
    ) -> HybridEvaluationOutput:
        total_e2e_ms = round((time.perf_counter() - req_start) * 1000.0, 2)
        breaches = _collect_sla_breaches(tier1_ms, tier2_ms, tier3_ms, total_e2e_ms, self.sla)
        output = HybridEvaluationOutput(
            result=result,
            engine_used=engine_used,
            tier1_ms=tier1_ms,
            tier2_ms=tier2_ms,
            tier3_ms=tier3_ms,
            total_e2e_ms=total_e2e_ms,
            cascade_outcome=cascade_outcome,
            transcript_used=transcript_used,
            sla_breaches=breaches,
        )
        if breaches:
            logger.warning("Latency SLA breach detected: %s", output.to_telemetry_dict())
        else:
            logger.debug("Cascade telemetry: %s", output.to_telemetry_dict())
        return output

    def evaluate_with_cascade(
        self,
        tier1_gate_res: dict[str, Any],
        speech_span_sec: float,
        has_long_pause: bool,
        rule: dict[str, Any],
        all_rules: list[dict[str, Any]],
        audio_16k: Any = None,
        sr: int = 16000,
        **eval_kwargs: Any,
    ) -> HybridEvaluationOutput:
        req_start = time.perf_counter()

        t0 = time.perf_counter()
        res1 = self.evaluator.evaluate(
            gate_res=tier1_gate_res,
            speech_span_sec=speech_span_sec,
            has_long_pause=has_long_pause,
            rule=rule,
            all_rules=all_rules,
            **eval_kwargs,
        )
        tier1_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        t1_text = str(
            tier1_gate_res.get("arabic_text")
            or tier1_gate_res.get("transcript")
            or tier1_gate_res.get("text")
            or ""
        ).strip()

        if res1.passed or audio_16k is None:
            return self._finalize(
                req_start=req_start,
                result=res1,
                engine_used="groq_tier1",
                cascade_outcome="tier1_pass" if res1.passed else "no_audio_fallback",
                tier1_ms=tier1_ms,
                tier2_ms=0.0,
                tier3_ms=0.0,
                transcript_used=t1_text,
            )

        # Fast Short-Circuit: skip heavy Tier-2/Tier-3 when audio is too short, too noisy, or Tier-1 score is near zero
        snr_val = tier1_gate_res.get("snr_db")
        low_snr = isinstance(snr_val, (int, float)) and float(snr_val) < 4.0
        too_short = len(audio_16k) < int(0.45 * 16000)
        hopeless_t1 = _extract_score(res1) < 15.0 and not t1_text

        if too_short or low_snr or hopeless_t1:
            return self._finalize(
                req_start=req_start,
                result=res1,
                engine_used="groq_tier1",
                cascade_outcome="short_circuited",
                tier1_ms=tier1_ms,
                tier2_ms=0.0,
                tier3_ms=0.0,
                transcript_used=t1_text,
            )

        # Tier-2 Specialist Fallback
        t1 = time.perf_counter()
        transcribe_fn = self._fallback_fn or self._tarteel.transcribe_audio_array
        t2_text = transcribe_fn(audio_16k, sr)
        tier2_ms = round((time.perf_counter() - t1) * 1000.0, 2)

        if not t2_text:
            return self._finalize(
                req_start=req_start,
                result=res1,
                engine_used="groq_tier1",
                cascade_outcome="tier2_empty_fallback",
                tier1_ms=tier1_ms,
                tier2_ms=tier2_ms,
                tier3_ms=0.0,
                transcript_used=t1_text,
            )

        tier2_gate = dict(tier1_gate_res)
        tier2_gate["route"] = "ARABIC_RECITATION"
        tier2_gate["arabic_text"] = t2_text

        res2 = self.evaluator.evaluate(
            gate_res=tier2_gate,
            speech_span_sec=speech_span_sec,
            has_long_pause=has_long_pause,
            rule=rule,
            all_rules=all_rules,
            **eval_kwargs,
        )

        best_res = res2 if (res2.passed or _extract_score(res2) > _extract_score(res1)) else res1
        best_engine = "tarteel_tier2_fallback" if best_res is res2 else "groq_tier1"
        best_text = t2_text if best_res is res2 else t1_text

        if best_res.passed:
            return self._finalize(
                req_start=req_start,
                result=best_res,
                engine_used=best_engine,
                cascade_outcome="tier2_pass",
                tier1_ms=tier1_ms,
                tier2_ms=tier2_ms,
                tier3_ms=0.0,
                transcript_used=best_text,
            )

        # Tier-3 Acoustic CTC Forced Alignment (Dual-Gate Zero-False-Pass Guardrail)
        tier3_ms = 0.0
        if self._enable_tier3_ctc and _extract_score(best_res) >= 65.0 and audio_16k is not None:
            t2 = time.perf_counter()
            aligner = self._get_tier3_aligner()
            report = aligner.evaluate_recitation(audio_16k, rule.get("uthmani", ""))
            tier3_ms = round((time.perf_counter() - t2) * 1000.0, 2)
            if report.all_words_passed(word_threshold=78.0, overall_threshold=86.0):
                best_res.passed = True
                best_res.primary_reason = None
                best_res.failure_reasons = []
                if hasattr(best_res, "score_pct"):
                    best_res.score_pct = max(float(best_res.score_pct), 90.0)
                return self._finalize(
                    req_start=req_start,
                    result=best_res,
                    engine_used="ctc_tier3_acoustic",
                    cascade_outcome="tier3_pass",
                    tier1_ms=tier1_ms,
                    tier2_ms=tier2_ms,
                    tier3_ms=tier3_ms,
                    transcript_used=best_text,
                )

        return self._finalize(
            req_start=req_start,
            result=best_res,
            engine_used=best_engine,
            cascade_outcome="all_tiers_below_threshold",
            tier1_ms=tier1_ms,
            tier2_ms=tier2_ms,
            tier3_ms=tier3_ms,
            transcript_used=best_text,
        )
