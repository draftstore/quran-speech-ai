from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.dynamic_ratio_evaluator import ObservedSegment, evaluate_recitation_session


@dataclass(frozen=True)
class AlignedWordInput:
    """Output contract expected from any ASR / Forced Aligner (MFA, wav2vec2, Kaggle T4)."""

    surah: int
    ayah: int
    word_index: int
    observed_duration_sec: float
    makhraj_confidence: float = 1.0
    rule_id: str | None = None


class Juz30CoachingPipeline:
    """
    Production-grade, O(1) indexed Quran recitation coaching engine.
    Bridges deterministic Uthmani grammar rules, Hujur calibration overrides,
    and dynamic t_short ratio evaluation.
    """

    def __init__(
        self,
        grammar_map_path: Path,
        calibration_path: Path | None = None,
    ) -> None:
        self.grammar_map_path = grammar_map_path
        self.calibration_path = calibration_path
        self._rule_index: dict[tuple[int, int, int], list[dict[str, Any]]] = defaultdict(list)
        self._calibration_overrides: dict[str, tuple[float, float]] = {}

        self._load_grammar_index()
        if calibration_path and calibration_path.exists():
            self._load_calibration(calibration_path)

    def _load_grammar_index(self) -> None:
        if not self.grammar_map_path.exists():
            raise FileNotFoundError(f"Grammar map not found: {self.grammar_map_path}")
        payload = json.loads(self.grammar_map_path.read_text(encoding="utf-8-sig"))
        for rule in payload.get("rules", []):
            key = (int(rule["surah"]), int(rule["ayah"]), int(rule["word_index"]))
            self._rule_index[key].append(rule)

    def _load_calibration(self, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        raw_overrides = data.get("rule_ratio_overrides", {})
        for rule_id, bounds in raw_overrides.items():
            if isinstance(bounds, list) and len(bounds) == 2:
                self._calibration_overrides[str(rule_id)] = (float(bounds[0]), float(bounds[1]))

    def get_word_rules(self, surah: int, ayah: int, word_index: int) -> list[dict[str, Any]]:
        """O(1) lookup for all Tajweed rules on a specific Juz 30 word."""
        return self._rule_index.get((surah, ayah, word_index), [])

    def evaluate_aligned_recitation(
        self,
        aligned_words: list[AlignedWordInput],
        short_vowel_durations_sec: list[float],
    ) -> dict[str, Any]:
        observed_segments: list[ObservedSegment] = []

        for item in aligned_words:
            candidates = self.get_word_rules(item.surah, item.ayah, item.word_index)
            if not candidates:
                continue

            if item.rule_id:
                matched = [r for r in candidates if r["rule_id"] == item.rule_id]
                target_rule = matched[0] if matched else candidates[0]
            else:
                non_base = [r for r in candidates if r["rule_id"] != "HARAKAAT_BASE"]
                target_rule = non_base[0] if non_base else candidates[0]

            low, high = target_rule["expected_ratio_range"]
            observed_segments.append(
                ObservedSegment(
                    surah=item.surah,
                    ayah=item.ayah,
                    word_index=item.word_index,
                    rule_id=target_rule["rule_id"],
                    observed_duration_sec=item.observed_duration_sec,
                    expected_ratio_range=(float(low), float(high)),
                    makhraj_confidence=item.makhraj_confidence,
                    word_uthmani=str(target_rule.get("word_uthmani", "")),
                )
            )

        session = evaluate_recitation_session(
            segments=observed_segments,
            short_vowel_durations_sec=short_vowel_durations_sec,
            calibration_overrides=self._calibration_overrides,
        )

        rule_scores: dict[str, list[float]] = defaultdict(list)
        for seg in session["segments"]:
            rule_scores[seg["rule_id"]].append(float(seg["overall_score"]))

        weakest_rules = sorted(
            (
                {
                    "rule_id": rid,
                    "avg_score": round(sum(scores) / len(scores), 1),
                    "occurrences": len(scores),
                }
                for rid, scores in rule_scores.items()
            ),
            key=lambda x: x["avg_score"],
        )

        session["calibration_active"] = bool(self._calibration_overrides)
        session["coaching_priority"] = weakest_rules[:3]
        return session
