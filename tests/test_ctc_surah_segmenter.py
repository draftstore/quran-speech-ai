"""Unit tests for CTC Forced-Alignment Surah Segmenter."""

from __future__ import annotations

import numpy as np

from src.ctc_surah_segmenter import (
    _viterbi_align_tokens,
    normalize_arabic_for_ctc,
)


def test_normalize_arabic_for_ctc_strips_diacritics_and_normalizes_alef() -> None:
    raw = "?????? ??????? ???????????? ??????????"
    norm = normalize_arabic_for_ctc(raw)
    assert "?" not in norm
    assert "?" not in norm
    assert norm.startswith("??? ????")


def test_viterbi_align_tokens_finds_monotonic_boundaries() -> None:
    # 12 frames, 4 vocab tokens (0=blank, 1=a, 2=b, 3=c)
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
