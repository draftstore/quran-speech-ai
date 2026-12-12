"""Controlled Tajweed perturbation engine for Learner-tier (55-75%) validation."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import is_dataclass, replace
from typing import Any

_TIMING_SENSITIVE_RULES = {
    "MADD_TABII",
    "MADD_MUTTASIL_MUNFASIL",
    "MADD_LAZIM_ARID",
    "GHUNNAH_SHADDAH",
    "IDGHAM_GHUNNAH",
    "IKHFA",
    "IQLAB",
}


def simulate_learner_errors(
    aligned_words: list[Any],
    word_rules: dict[tuple[int, int, int], str] | None = None,
    madd_compression_factor: float = 0.35,
    makhraj_error_stride: int = 5,
    makhraj_error_confidence: float = 0.25,
) -> list[Any]:
    """Apply realistic intermediate-learner Tajweed and Makhraj errors.

    Supports frozen/mutable ``AlignedWordInput`` dataclasses and dict records
    without mutating the input list. Compresses elongation on timing-sensitive
    Tajweed words (rushed Madd/Ghunnah/Ikhfa) and lowers ``makhraj_confidence``
    on periodic words to simulate learner Makhraj slips.
    """
    perturbed: list[Any] = []
    rules_lookup = word_rules or {}

    for idx, word in enumerate(aligned_words):
        if isinstance(word, dict):
            new_word = deepcopy(word)
            surah = int(new_word.get("surah", 0))
            ayah = int(new_word.get("ayah", 0))
            word_index = int(new_word.get("word_index", idx))
            rule_name = rules_lookup.get(
                (surah, ayah, word_index),
                str(new_word.get("rule_id") or new_word.get("tajweed_rule") or ""),
            )
            dur_key = (
                "observed_duration_sec" if "observed_duration_sec" in new_word else "duration_sec"
            )
            if rule_name in _TIMING_SENSITIVE_RULES and dur_key in new_word:
                new_word[dur_key] = round(
                    max(0.04, float(new_word[dur_key]) * madd_compression_factor), 4
                )
            if makhraj_error_stride > 0 and (idx + 1) % makhraj_error_stride == 0:
                new_word["makhraj_confidence"] = makhraj_error_confidence
            perturbed.append(new_word)
        elif is_dataclass(word) and not isinstance(word, type):
            surah = int(getattr(word, "surah", 0))
            ayah = int(getattr(word, "ayah", 0))
            word_index = int(getattr(word, "word_index", idx))
            rule_name = rules_lookup.get(
                (surah, ayah, word_index),
                str(getattr(word, "rule_id", None) or ""),
            )
            updates: dict[str, Any] = {}
            if rule_name in _TIMING_SENSITIVE_RULES and hasattr(word, "observed_duration_sec"):
                updates["observed_duration_sec"] = round(
                    max(0.04, float(word.observed_duration_sec) * madd_compression_factor),
                    4,
                )
            if (
                makhraj_error_stride > 0
                and (idx + 1) % makhraj_error_stride == 0
                and hasattr(word, "makhraj_confidence")
            ):
                updates["makhraj_confidence"] = makhraj_error_confidence
            perturbed.append(replace(word, **updates) if updates else word)
        else:
            new_word = deepcopy(word)
            surah = int(getattr(new_word, "surah", 0))
            ayah = int(getattr(new_word, "ayah", 0))
            word_index = int(getattr(new_word, "word_index", idx))
            rule_name = rules_lookup.get(
                (surah, ayah, word_index),
                str(getattr(new_word, "rule_id", None) or ""),
            )
            if rule_name in _TIMING_SENSITIVE_RULES and hasattr(new_word, "observed_duration_sec"):
                new_word.observed_duration_sec = round(
                    max(
                        0.04,
                        float(new_word.observed_duration_sec) * madd_compression_factor,
                    ),
                    4,
                )
            if (
                makhraj_error_stride > 0
                and (idx + 1) % makhraj_error_stride == 0
                and hasattr(new_word, "makhraj_confidence")
            ):
                new_word.makhraj_confidence = makhraj_error_confidence
            perturbed.append(new_word)

    return perturbed
