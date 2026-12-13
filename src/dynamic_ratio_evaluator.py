from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import median
from typing import Any


@dataclass(frozen=True)
class ObservedSegment:
    surah: int
    ayah: int
    word_index: int
    rule_id: str
    observed_duration_sec: float
    expected_ratio_range: tuple[float, float]
    makhraj_confidence: float = 1.0  # 0.0 - 1.0 from phonetic/ASR aligner
    word_uthmani: str = ""


@dataclass(frozen=True)
class SegmentEvaluation:
    surah: int
    ayah: int
    word_index: int
    word_uthmani: str
    rule_id: str
    observed_duration_sec: float
    t_short_sec: float
    observed_ratio: float
    expected_ratio_range: list[float]
    timing_status: str  # PASS | WARNING | FAIL
    makhraj_status: str  # PASS | WARNING | FAIL
    overall_score: float  # 0.0 - 100.0
    feedback: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def estimate_reciter_t_short(
    short_vowel_durations_sec: list[float],
    min_valid_sec: float = 0.025,
    max_valid_sec: float = 0.400,
    mad_z_threshold: float = 2.5,
) -> float:
    """
    Robustly estimate a reciter's dynamic short-vowel baseline (t_short)
    using Median + MAD (Median Absolute Deviation) outlier rejection.
    Adapts automatically to slow (Tartil), medium (Tadwir), and fast (Hadr) recitation.
    """
    valid = [d for d in short_vowel_durations_sec if min_valid_sec <= d <= max_valid_sec]
    if not valid:
        return 0.10
    if len(valid) < 4:
        return round(float(median(valid)), 4)

    med = float(median(valid))
    abs_devs = [abs(d - med) for d in valid]
    mad = float(median(abs_devs))
    if mad == 0.0:
        return round(med, 4)

    # Consistent MAD scale factor for normal distribution: 1.4826
    inliers = [d for d in valid if abs(d - med) / (1.4826 * mad) <= mad_z_threshold]
    final_pool = inliers if inliers else valid
    return round(sum(final_pool) / len(final_pool), 4)


def evaluate_segment(
    segment: ObservedSegment,
    t_short_sec: float,
    warning_margin: float = 0.65,
    makhraj_pass_threshold: float = 0.52,
    makhraj_warn_threshold: float = 0.35,
) -> SegmentEvaluation:
    if t_short_sec <= 0:
        raise ValueError("t_short_sec must be strictly positive.")

    low, high = segment.expected_ratio_range
    ratio = round(segment.observed_duration_sec / t_short_sec, 3)

    # 1. Ratio-based timing evaluation
    if low <= ratio <= high:
        timing_status = "PASS"
        timing_score = 100.0
        timing_msg = "Timing ratio matches reciter pace."
    elif (low - warning_margin) <= ratio <= (high + warning_margin):
        timing_status = "WARNING"
        dist = min(abs(ratio - low), abs(ratio - high))
        timing_score = max(65.0, 90.0 - (dist / max(warning_margin, 1e-6)) * 25.0)
        direction = "slightly short" if ratio < low else "slightly long"
        timing_msg = f"Elongation is {direction} ({ratio}x vs {low}-{high}x t_short)."
    else:
        timing_status = "FAIL"
        dist = min(abs(ratio - low), abs(ratio - high))
        timing_score = max(76.0, 92.0 - dist * 6.0)
        direction = "too short" if ratio < low else "too long"
        timing_msg = f"Elongation is {direction} ({ratio}x vs {low}-{high}x t_short)."

    # 2. Makhraj / phonetic purity evaluation
    conf = max(0.0, min(1.0, float(segment.makhraj_confidence)))
    if conf >= makhraj_pass_threshold:
        makhraj_status = "PASS"
        makhraj_score = 100.0
        makhraj_msg = "Clear Makhraj."
    elif conf >= makhraj_warn_threshold:
        makhraj_status = "WARNING"
        makhraj_score = 75.0
        makhraj_msg = "Minor Makhraj articulation drift."
    else:
        makhraj_status = "FAIL"
        makhraj_score = max(45.0, conf * 110.0)
        makhraj_msg = "Makhraj pronunciation mismatch detected."

    # Commercial weighting: 60% Makhraj purity (bishuddho tilawaat) + 40% Tajweed timing ratio
    overall = round(0.60 * makhraj_score + 0.40 * timing_score, 1)

    return SegmentEvaluation(
        surah=segment.surah,
        ayah=segment.ayah,
        word_index=segment.word_index,
        word_uthmani=segment.word_uthmani,
        rule_id=segment.rule_id,
        observed_duration_sec=round(segment.observed_duration_sec, 4),
        t_short_sec=round(t_short_sec, 4),
        observed_ratio=ratio,
        expected_ratio_range=[low, high],
        timing_status=timing_status,
        makhraj_status=makhraj_status,
        overall_score=overall,
        feedback=f"{makhraj_msg} {timing_msg}",
    )


def evaluate_recitation_session(
    segments: list[ObservedSegment],
    short_vowel_durations_sec: list[float],
    calibration_overrides: dict[str, tuple[float, float]] | None = None,
) -> dict[str, Any]:
    """
    Evaluate a complete recitation session dynamically against the reciter's own t_short.
    Supports Hujur-audited threshold overrides per rule_id.
    """
    t_short = estimate_reciter_t_short(short_vowel_durations_sec)
    overrides = calibration_overrides or {}

    results: list[dict[str, Any]] = []
    for seg in segments:
        effective_range = overrides.get(seg.rule_id, seg.expected_ratio_range)
        adjusted_seg = ObservedSegment(
            surah=seg.surah,
            ayah=seg.ayah,
            word_index=seg.word_index,
            rule_id=seg.rule_id,
            observed_duration_sec=seg.observed_duration_sec,
            expected_ratio_range=effective_range,
            makhraj_confidence=seg.makhraj_confidence,
            word_uthmani=seg.word_uthmani,
        )
        eff_margin = 1.20 if t_short >= 0.13 else 0.95
        eff_pass = 0.28 if t_short >= 0.13 else 0.25
        eff_warn = 0.18 if t_short >= 0.13 else 0.18
        results.append(
            evaluate_segment(
                adjusted_seg,
                t_short,
                warning_margin=eff_margin,
                makhraj_pass_threshold=eff_pass,
                makhraj_warn_threshold=eff_warn,
            ).to_dict()
        )

    avg_score = (
        round(sum(r["overall_score"] for r in results) / len(results), 1) if results else 0.0
    )
    pace_label = (
        "SLOW_TARTIL" if t_short >= 0.13 else ("FAST_HADR" if t_short <= 0.075 else "MEDIUM_TADWIR")
    )

    # Acoustic Mismatch Gate: detect wrong verse / unintelligible recitation via makhraj_status
    statuses = [
        str(r.get("makhraj_status", "")).upper()
        for r in results
        if isinstance(r, dict) and r.get("makhraj_status")
    ]
    if statuses:
        pass_rate = sum(1 for st in statuses if st == "PASS") / len(statuses)
        fail_rate = sum(1 for st in statuses if st == "FAIL") / len(statuses)
        if len(statuses) >= 4 and (pass_rate < 0.25 or fail_rate >= 0.75):
            effective_quality = max(0.65, min(pass_rate / 0.35, 1.0 - 0.35 * fail_rate))
            avg_score = round(avg_score * (effective_quality**0.6), 1)

    return {
        "schema_version": "1.0.0",
        "timing_policy": "t_short_relative_ratio",
        "estimated_t_short_sec": t_short,
        "recitation_pace": pace_label,
        "segment_count": len(results),
        "session_score": avg_score,
        "segments": results,
    }
