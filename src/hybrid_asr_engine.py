"""Commercial-grade Cascading Hybrid ASR Engine for QuranAI.

Architecture:
  Tier 1 (Fast Path): GroqCloud whisper-large-v3 (~300ms, handles ~86% of recitations)
  Tier 2 (Specialist Fallback): tarteel-ai/whisper-base-ar-quran (triggered ONLY on Tier-1 failure)
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

from src.recitation_evaluator import EvaluationResult, RecitationEvaluator

SPECIAL_TOKEN_RE = re.compile(r"<\|[^|]+\|>")


@dataclass
class HybridEvaluationOutput:
    result: EvaluationResult
    engine_used: str  # "groq_tier1" | "tarteel_tier2_fallback"
    tier1_ms: float
    tier2_ms: float
    transcript_used: str
    tier3_ms: float = 0.0


class TarteelQuranFallback:
    """Lazy-loaded Quran-specialized Whisper model for Tier-2 verification."""

    def __init__(self, model_id: str = "tarteel-ai/whisper-base-ar-quran", num_threads: int = 4) -> None:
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


class CommercialHybridEvaluator:
    """Production orchestrator combining Tier-1 Cloud ASR + Tier-2 Quran Specialist ASR."""

    def __init__(
        self,
        evaluator: Optional[RecitationEvaluator] = None,
        fallback_transcriber: Optional[Callable[[Any, int], str]] = None,
        tier3_aligner: Optional[Any] = None,
        enable_tier3_ctc: bool = True,
    ) -> None:
        self.evaluator = evaluator or RecitationEvaluator()
        self._tarteel = TarteelQuranFallback() if fallback_transcriber is None else None
        self._fallback_fn = fallback_transcriber
        self._tier3_aligner = tier3_aligner
        self._enable_tier3_ctc = enable_tier3_ctc

    def _get_tier3_aligner(self) -> Any:
        if self._tier3_aligner is None:
            from src.pronunciation_aligner import ArabicPronunciationAligner
            self._tier3_aligner = ArabicPronunciationAligner(lazy=True)
        return self._tier3_aligner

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

        if res1.passed or audio_16k is None:
            return HybridEvaluationOutput(
                result=res1,
                engine_used="groq_tier1",
                tier1_ms=tier1_ms,
                tier2_ms=0.0,
                transcript_used=str(tier1_gate_res.get("arabic_text") or tier1_gate_res.get("transcript") or tier1_gate_res.get("text") or ""),
            )

        # Fast Short-Circuit: skip heavy Tier-2/Tier-3 when audio is too short, too noisy, or Tier-1 score is near zero
        t1_text = str(tier1_gate_res.get("arabic_text") or tier1_gate_res.get("transcript") or tier1_gate_res.get("text") or "").strip()
        snr_val = tier1_gate_res.get("snr_db")
        low_snr = isinstance(snr_val, (int, float)) and float(snr_val) < 4.0
        too_short = len(audio_16k) < int(0.45 * 16000)
        hopeless_t1 = _extract_score(res1) < 15.0 and not t1_text

        if too_short or low_snr or hopeless_t1:
            return HybridEvaluationOutput(
                result=res1,
                engine_used="groq_tier1",
                tier1_ms=tier1_ms,
                tier2_ms=0.0,
                transcript_used=t1_text,
            )

        # Tier-2 Specialist Fallback
        t1 = time.perf_counter()
        transcribe_fn = self._fallback_fn or self._tarteel.transcribe_audio_array
        t2_text = transcribe_fn(audio_16k, sr)
        tier2_ms = round((time.perf_counter() - t1) * 1000.0, 2)

        if not t2_text:
            return HybridEvaluationOutput(
                result=res1,
                engine_used="groq_tier1",
                tier1_ms=tier1_ms,
                tier2_ms=tier2_ms,
                transcript_used=str(tier1_gate_res.get("arabic_text") or tier1_gate_res.get("transcript") or tier1_gate_res.get("text") or ""),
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
        best_text = t2_text if best_res is res2 else str(tier1_gate_res.get("arabic_text") or tier1_gate_res.get("transcript") or tier1_gate_res.get("text") or "")

        if best_res.passed:
            return HybridEvaluationOutput(
                result=best_res,
                engine_used=best_engine,
                tier1_ms=tier1_ms,
                tier2_ms=tier2_ms,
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
                return HybridEvaluationOutput(
                    result=best_res,
                    engine_used="ctc_tier3_acoustic",
                    tier1_ms=tier1_ms,
                    tier2_ms=tier2_ms,
                    tier3_ms=tier3_ms,
                    transcript_used=best_text,
                )

        return HybridEvaluationOutput(
            result=best_res,
            engine_used=best_engine,
            tier1_ms=tier1_ms,
            tier2_ms=tier2_ms,
            tier3_ms=tier3_ms,
            transcript_used=best_text,
        )
