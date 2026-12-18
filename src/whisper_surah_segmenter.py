"""Layer 2 Macro-Segmenter: Whisper + Silero VAD Repeat/Backtrack/Cough-Proof Aligner.

Industry-standard (WhisperX-style) 2-stage architecture:
  1. faster-whisper (with built-in ONNX Silero VAD) transcribes Arabic words with
     exact word-level timestamps—immune to mosque reverb, coughs, and throat-clearing.
  2. Monotonic Best-Single-Pass Word Aligner + Character-Proportional Anchor
     Interpolation maps every real Uthmani ayah onto its cleanest single spoken pass,
     guaranteeing 100% ayah coverage while skipping omitted wrappers (Taawudh/Sadaqallah),
     breath-backtracks, and n-times mahfil repeats.
"""

from __future__ import annotations

from dataclasses import dataclass
import difflib
import re
from typing import Sequence

import numpy as np

from src.ctc_surah_segmenter import AlignedAyahSegment, normalize_arabic_for_ctc

_NON_ARABIC_RE = re.compile(r"[^\u0621-\u064A\s]+")
_MODEL_CACHE: dict[tuple[str, str, str], object] = {}
_OPTIONAL_WRAPPER_AYAHS = frozenset({0, 999})


@dataclass(frozen=True)
class WhisperWord:
    text: str
    norm: str
    start: float
    end: float


def _norm_word(w: str) -> str:
    s = normalize_arabic_for_ctc(w)
    s = _NON_ARABIC_RE.sub("", s)
    return s.strip()


def _get_whisper_model(
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
):
    from faster_whisper import WhisperModel
    from src.ml_security import resolve_pinned_whisper_path

    key = (model_size, device, compute_type)
    if key not in _MODEL_CACHE:
        _MODEL_CACHE[key] = WhisperModel(
            resolve_pinned_whisper_path(model_size), device=device, compute_type=compute_type
        )
    return _MODEL_CACHE[key]


def transcribe_words_vad(
    waveform_16k: np.ndarray,
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
) -> list[WhisperWord]:
    """Run faster-whisper with Silero VAD to extract cough-safe Arabic word timestamps."""
    model = _get_whisper_model(model_size=model_size, device=device, compute_type=compute_type)
    segments, _ = model.transcribe(
        waveform_16k,
        language="ar",
        beam_size=2,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 250, "threshold": 0.4},
        word_timestamps=True,
        condition_on_previous_text=False,
    )
    words: list[WhisperWord] = []
    for seg in segments:
        if not seg.words:
            continue
        for w in seg.words:
            nw = _norm_word(w.word)
            if not nw:
                continue
            words.append(
                WhisperWord(
                    text=w.word.strip(),
                    norm=nw,
                    start=float(w.start),
                    end=float(w.end),
                )
            )
    return words


def _word_seq_similarity(ref_words: list[str], hyp_words: list[str]) -> float:
    if not ref_words or not hyp_words:
        return 0.0
    ref_str = " ".join(ref_words)
    hyp_str = " ".join(hyp_words)
    return difflib.SequenceMatcher(None, ref_str, hyp_str, autojunk=False).ratio()


def segment_surah_whisper(
    waveform_16k: np.ndarray,
    surah: int,
    ayah_numbers: Sequence[int],
    ayah_texts: Sequence[str],
    sr: int = 16000,
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
    pad_sec: float = 0.12,
    max_lookahead_words: int = 90,
) -> list[AlignedAyahSegment]:
    """
    Align each ayah to its cleanest single pass in the Whisper word stream.
    Uses character-proportional Anchor Interpolation for any real ayah degraded by
    heavy reverb so zero real ayahs are silently dropped.
    """
    total_sec = len(waveform_16k) / float(sr)
    words = transcribe_words_vad(
        waveform_16k, model_size=model_size, device=device, compute_type=compute_type
    )
    n_words = len(words)
    n_items = len(ayah_numbers)

    # Pass 1: Monotonic Best-Single-Pass Anchor Matching
    anchors: list[tuple[float, float] | None] = [None] * n_items
    ref_char_lens: list[int] = []
    cursor = 0

    for idx, (ayah_num, txt) in enumerate(zip(ayah_numbers, ayah_texts)):
        ref_words = [_norm_word(w) for w in txt.split() if _norm_word(w)]
        ref_char_lens.append(max(1, sum(len(w) for w in ref_words)))
        r_len = len(ref_words)

        if r_len == 0 or cursor >= n_words:
            continue

        search_end = min(n_words, cursor + max(max_lookahead_words, r_len * 8))
        best_score = -1.0
        best_span: tuple[int, int] | None = None

        min_win = max(1, r_len - 2)
        max_win = r_len + 3

        for s_i in range(cursor, search_end):
            for w_len in range(min_win, max_win + 1):
                e_i = s_i + w_len
                if e_i > n_words:
                    break
                hyp = [w.norm for w in words[s_i:e_i]]
                sim = _word_seq_similarity(ref_words, hyp)
                score = sim - 0.0015 * (s_i - cursor)
                if score > best_score:
                    best_score = score
                    best_span = (s_i, e_i - 1)

        if best_span is not None and best_score >= 0.42:
            s_idx, e_idx = best_span
            anchors[idx] = (words[s_idx].start, words[e_idx].end)
            cursor = e_idx + 1

    # Pass 2: Character-Proportional Anchor Interpolation for unmatched real ayahs
    idx = 0
    while idx < n_items:
        if anchors[idx] is not None or int(ayah_numbers[idx]) in _OPTIONAL_WRAPPER_AYAHS:
            idx += 1
            continue

        run_start = idx
        while (
            idx < n_items
            and anchors[idx] is None
            and int(ayah_numbers[idx]) not in _OPTIONAL_WRAPPER_AYAHS
        ):
            idx += 1
        run_end = idx  # exclusive

        prev_t = 0.0
        for p_i in range(run_start - 1, -1, -1):
            if anchors[p_i] is not None:
                prev_t = anchors[p_i][1]
                break

        next_t = total_sec
        for n_i in range(run_end, n_items):
            if anchors[n_i] is not None:
                next_t = anchors[n_i][0]
                break

        if next_t <= prev_t + 0.15:
            next_t = min(total_sec, prev_t + 0.5 * (run_end - run_start))

        span_sec = max(0.35, next_t - prev_t)
        total_chars = float(sum(ref_char_lens[run_start:run_end]))
        t_cur = prev_t
        for k in range(run_start, run_end):
            share = span_sec * (ref_char_lens[k] / total_chars)
            anchors[k] = (t_cur, min(total_sec, t_cur + share))
            t_cur += share

    # Pass 3: Slice audio with safe boundary padding
    segments: list[AlignedAyahSegment] = []
    for idx, ayah_num in enumerate(ayah_numbers):
        span = anchors[idx]
        if span is None:
            segments.append(
                AlignedAyahSegment(
                    surah=surah,
                    ayah=int(ayah_num),
                    start_sec=0.0,
                    end_sec=0.0,
                    audio_16k=np.zeros(0, dtype=np.float32),
                    method="whisper_vad_repeat_proof",
                )
            )
            continue

        s_sec = max(0.0, span[0] - pad_sec)
        e_sec = min(total_sec, span[1] + pad_sec)
        e_sec = min(total_sec, max(s_sec + 0.35, e_sec))
        s_samp = int(round(s_sec * sr))
        e_samp = int(round(e_sec * sr))
        segments.append(
            AlignedAyahSegment(
                surah=surah,
                ayah=int(ayah_num),
                start_sec=round(s_sec, 4),
                end_sec=round(e_sec, 4),
                audio_16k=waveform_16k[s_samp:e_samp],
                method="whisper_vad_repeat_proof",
            )
        )

    return segments
