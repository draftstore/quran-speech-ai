"""Unit tests for CTC Forced-Alignment Surah Segmenter."""

from __future__ import annotations

import numpy as np

from src.ctc_surah_segmenter import (
    _viterbi_align_tokens,
    normalize_arabic_for_ctc,
)


def test_normalize_arabic_for_ctc_strips_diacritics_and_normalizes_alef() -> None:
    # Bismillah with kasra (\u0650) and Alef Wasla (\u0671)
    raw = "\u0628\u0650\u0633\u0652\u0645\u0650 \u0671\u0644\u0644\u0651\u064e\u0647\u0650"
    norm = normalize_arabic_for_ctc(raw)
    assert "\u0650" not in norm
    assert "\u0671" not in norm
    assert norm == "\u0628\u0633\u0645 \u0627\u0644\u0644\u0647"


def test_viterbi_align_tokens_finds_monotonic_boundaries() -> None:
    lp = np.full((12, 4), -5.0, dtype=np.float32)
    lp[0:2, 0] = -0.1
    lp[2:4, 1] = -0.1
    lp[4:6, 0] = -0.1
    lp[6:8, 2] = -0.1
    lp[8:10, 0] = -0.1
    lp[10:12, 3] = -0.1

    frames = _viterbi_align_tokens(lp, [1, 2, 3], blank_id=0)
    assert len(frames) == 3
    assert frames[0] < frames[1] < frames[2]
    assert frames[0] in (2, 3)
    assert frames[1] in (6, 7)
    assert frames[2] in (10, 11)
