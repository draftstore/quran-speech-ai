from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from src.audio_denoiser import adaptive_denoise_audio
from src.audio_preflight import AudioPreflightError, inspect_and_load_audio
from src.data_flywheel import (
    RecitationTelemetryEvent,
    RecitationTier,
    hash_user_id,
    persist_telemetry_event,
    route_recitation_tier,
)
from src.tajweed_grammar_mapper import TajweedSegmentRule, classify_word_rules

ISTILA_LETTERS = set("خصضغطقظ")
RA_CHAR = "ر"
LAM_CHAR = "ل"
FATHA_DAMMA = set("\u064e\u064f")
KASRA = "\u0650"


@dataclass(frozen=True)
class GateEvaluationResult:
    passed_preflight: bool
    assigned_tier: RecitationTier
    overall_score: float
    grammar_rules: list[dict[str, Any]]
    preflight_metrics: dict[str, Any]
    denoise_applied: bool
    telemetry_path: str | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["assigned_tier"] = self.assigned_tier.value
        return payload


def extract_tafkheem_tarqeeq_rules(
    surah: int,
    ayah: int,
    words: list[str],
) -> list[TajweedSegmentRule]:
    """Extract Tafkheem/Tarqeeq (Ra, Lam in Allah) and Isti'la rules."""
    rules: list[TajweedSegmentRule] = []
    for idx, word in enumerate(words):
        prev_word = words[idx - 1] if idx > 0 else ""

        # 1. Isti'la (Heavy letters: خص ضغط قظ)
        heavy_found = sorted({ch for ch in word if ch in ISTILA_LETTERS})
        if heavy_found:
            rules.append(
                TajweedSegmentRule(
                    surah=surah,
                    ayah=ayah,
                    word_index=idx,
                    word_uthmani=word,
                    rule_id="ISTILA_HEAVY",
                    rule_name="Isti'la (Heavy Elevation)",
                    timing_basis="acoustic_f2_formant",
                    expected_ratio_range=(1.0, 1.0),
                    morph_tags=[],
                    notes=f"Heavy articulation required on: {''.join(heavy_found)}",
                )
            )

        # 2. Lam in Allah (Tafkheem after Fatha/Damma, Tarqeeq after Kasra)
        if "اللَّ" in word or "ٱللَّ" in word or word.endswith("لَّهِ") or word.endswith("لَّهُ"):
            is_tarqeeq = KASRA in prev_word[-2:] if prev_word else False
            rules.append(
                TajweedSegmentRule(
                    surah=surah,
                    ayah=ayah,
                    word_index=idx,
                    word_uthmani=word,
                    rule_id="TARQEEQ_LAM_ALLAH" if is_tarqeeq else "TAFKHEEM_LAM_ALLAH",
                    rule_name="Tarqeeq Lam (Allah)" if is_tarqeeq else "Tafkheem Lam (Allah)",
                    timing_basis="acoustic_f2_formant",
                    expected_ratio_range=(1.0, 1.0),
                    morph_tags=[],
                    notes="Lam of Majesty governed by preceding vowel.",
                )
            )

        # 3. Ra Tafkheem / Tarqeeq (basic vowel-driven rule)
        ra_pos = word.find(RA_CHAR)
        if ra_pos != -1:
            next_char = word[ra_pos + 1] if ra_pos + 1 < len(word) else ""
            if next_char == KASRA:
                rules.append(
                    TajweedSegmentRule(
                        surah=surah,
                        ayah=ayah,
                        word_index=idx,
                        word_uthmani=word,
                        rule_id="TARQEEQ_RA",
                        rule_name="Tarqeeq Ra (Light)",
                        timing_basis="acoustic_f2_formant",
                        expected_ratio_range=(1.0, 1.0),
                        morph_tags=[],
                        notes="Ra with Kasra pronounced light.",
                    )
                )
            elif next_char in FATHA_DAMMA:
                rules.append(
                    TajweedSegmentRule(
                        surah=surah,
                        ayah=ayah,
                        word_index=idx,
                        word_uthmani=word,
                        rule_id="TAFKHEEM_RA",
                        rule_name="Tafkheem Ra (Heavy)",
                        timing_basis="acoustic_f2_formant",
                        expected_ratio_range=(1.0, 1.0),
                        morph_tags=[],
                        notes="Ra with Fatha/Damma pronounced heavy.",
                    )
                )

    return rules


def map_ayah_full_grammar(surah: int, ayah: int, uthmani_text: str) -> list[dict[str, Any]]:
    """Combine core Tajweed rules with Tafkheem/Tarqeeq and Isti'la rules."""
    words = [w for w in uthmani_text.strip().split() if w]
    all_rules: list[TajweedSegmentRule] = []
    for idx, word in enumerate(words):
        next_word = words[idx + 1] if idx + 1 < len(words) else None
        all_rules.extend(
            classify_word_rules(
                surah=surah,
                ayah=ayah,
                word_index=idx,
                word_uthmani=word,
                next_word_uthmani=next_word,
            )
        )
    all_rules.extend(extract_tafkheem_tarqeeq_rules(surah=surah, ayah=ayah, words=words))
    return [r.to_dict() for r in all_rules]


def run_tajweed_quality_gate(
    audio_path: Path,
    surah: int,
    ayah: int,
    uthmani_text: str,
    phonetic_score: float,
    session_id: str,
    raw_user_id: str,
    lake_root: Path | None = None,
    salt: str = "quran-ai-prod-v1",
    model_version: str = "mdalaminsiam/wav2vec2-quran-reverb-v1",
    enable_denoise: bool = True,
) -> GateEvaluationResult:
    """Execute the 5-stage Water Filter: Preflight -> Denoise -> Grammar -> Route -> Flywheel."""
    grammar_rules = map_ayah_full_grammar(surah=surah, ayah=ayah, uthmani_text=uthmani_text)

    # Stage 1: Automated Audio Preflight
    try:
        loaded = inspect_and_load_audio(audio_path)
    except AudioPreflightError as exc:
        tier = route_recitation_tier(overall_score=0.0, preflight_passed=False)
        return GateEvaluationResult(
            passed_preflight=False,
            assigned_tier=tier,
            overall_score=0.0,
            grammar_rules=grammar_rules,
            preflight_metrics={"status": "failed", "reason": str(exc)},
            denoise_applied=False,
            error=str(exc),
        )

    # Stage 2: Advanced Noise Reduction
    denoise_applied = False
    if enable_denoise:
        adaptive_denoise_audio(loaded.waveform, sr=loaded.sample_rate)
        denoise_applied = True

    preflight_metrics = {
        **loaded.to_dict(),
        "denoise_applied": denoise_applied,
    }

    # Stage 3 & 4: Automated Data Flywheel Triage
    assigned_tier = route_recitation_tier(overall_score=phonetic_score, preflight_passed=True)

    # Stage 5: Partitioned Telemetry Persistence
    telemetry_path_str: str | None = None
    if lake_root is not None:
        event = RecitationTelemetryEvent(
            session_id=session_id,
            user_hash=hash_user_id(raw_user_id, salt=salt),
            surah=surah,
            ayah=ayah,
            audio_uri=str(audio_path),
            overall_score=phonetic_score,
            assigned_tier=assigned_tier,
            rule_evaluations=grammar_rules,
            preflight_metrics=preflight_metrics,
            model_version=model_version,
        )
        saved_path = persist_telemetry_event(event, lake_root=lake_root)
        telemetry_path_str = str(saved_path)

    return GateEvaluationResult(
        passed_preflight=True,
        assigned_tier=assigned_tier,
        overall_score=phonetic_score,
        grammar_rules=grammar_rules,
        preflight_metrics=preflight_metrics,
        denoise_applied=denoise_applied,
        telemetry_path=telemetry_path_str,
    )
