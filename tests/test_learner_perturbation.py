"""Unit tests for controlled Learner-tier Tajweed perturbation engine."""

from __future__ import annotations

from src.juz30_coaching_pipeline import AlignedWordInput
from src.learner_perturbation import simulate_learner_errors


def test_simulate_learner_errors_on_aligned_word_inputs() -> None:
    sample_words = [
        AlignedWordInput(
            surah=112,
            ayah=1,
            word_index=i,
            observed_duration_sec=0.60,
            makhraj_confidence=1.0,
        )
        for i in range(5)
    ]
    word_rules = {(112, 1, 1): "MADD_TABII", (112, 1, 3): "GHUNNAH_SHADDAH"}

    perturbed = simulate_learner_errors(
        sample_words,
        word_rules=word_rules,
        madd_compression_factor=0.35,
        makhraj_error_stride=5,
        makhraj_error_confidence=0.25,
    )

    assert len(perturbed) == 5
    assert perturbed[1].observed_duration_sec < sample_words[1].observed_duration_sec
    assert perturbed[3].observed_duration_sec < sample_words[3].observed_duration_sec
    assert perturbed[0].observed_duration_sec == 0.60
    assert perturbed[4].makhraj_confidence == 0.25
