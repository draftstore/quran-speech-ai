from __future__ import annotations

import difflib
import re
from typing import Any

import numpy as np

_WHISPER_CACHE: dict[tuple[str, str, str], Any] = {}

_BISMILLAH_NORM = (
    "\u0628\u0633\u0645\u0627\u0644\u0644\u0647"
    "\u0627\u0644\u0631\u062d\u0645\u0646\u0627\u0644\u0631\u062d\u064a\u0645"
)
_TAAWUDH_NORM = (
    "\u0627\u0639\u0648\u0630\u0628\u0627\u0644\u0644\u0647"
    "\u0645\u0646\u0627\u0644\u0634\u064a\u0637\u0627\u0646"
    "\u0627\u0644\u0631\u062c\u064a\u0645"
)


def get_whisper_model(device: str = "cpu", model_size: str = "small"):
    """Load Faster-Whisper once per process (Singleton cache)."""
    w_device = "cuda" if device == "cuda" else "cpu"
    w_compute = "float16" if device == "cuda" else "int8"
    key = (model_size, w_device, w_compute)
    if key not in _WHISPER_CACHE:
        from faster_whisper import WhisperModel
        from src.ml_security import resolve_pinned_whisper_path

        _WHISPER_CACHE[key] = WhisperModel(
            resolve_pinned_whisper_path(model_size), device=w_device, compute_type=w_compute
        )
    return _WHISPER_CACHE[key]


def strip_arabic_diacritics(text: str) -> str:
    return re.sub(r"[\u064B-\u065F\u0670\u06D6-\u06ED\s]+", "", text)


def norm_arabic_text(text: str) -> str:
    """Pure-ASCII Unicode Arabic normalizer for Whisper <-> Uthmani matching."""
    t = strip_arabic_diacritics(text)
    t = t.translate(
        str.maketrans(
            {
                "\u0671": "\u0627",
                "\u0623": "\u0627",
                "\u0625": "\u0627",
                "\u0622": "\u0627",
                "\u0649": "\u064a",
                "\u0629": "\u0647",
                "\u0640": "",
            }
        )
    )
    return re.sub(r"[^\u0621-\u064a]+", "", t)


def _char_ngrams(s: str, n: int = 3) -> set[str]:
    if len(s) < n:
        return {s} if s else set()
    return {s[i : i + n] for i in range(len(s) - n + 1)}


def local_alignment_score(ref: str, hyp: str) -> float:
    """Bidirectional equal-window local alignment + 3-gram Dice."""
    if not ref or not hyp:
        return 0.0

    win = min(55, len(ref), len(hyp))
    if win < 10:
        r_ng = _char_ngrams(ref, 3)
        h_ng = _char_ngrams(hyp, 3)
        return (2.0 * len(r_ng & h_ng)) / max(1, len(r_ng) + len(h_ng))

    hyp_step = max(8, win // 3)
    hyp_windows = [
        (hyp[h : h + win], _char_ngrams(hyp[h : h + win], 3))
        for h in range(0, max(1, len(hyp) - win + 1), hyp_step)
    ]

    ref_step = max(8, win // 4)
    best_score = 0.0
    for r_start in range(0, max(1, len(ref) - win + 1), ref_step):
        ref_chunk = ref[r_start : r_start + win]
        r_ng = _char_ngrams(ref_chunk, 3)
        for hyp_chunk, h_ng in hyp_windows:
            dice = (2.0 * len(r_ng & h_ng)) / max(1, len(r_ng) + len(h_ng))
            if dice < 0.15 and best_score > 0.30:
                continue
            seq = difflib.SequenceMatcher(None, ref_chunk, hyp_chunk).ratio()
            sc = 0.45 * dice + 0.55 * seq
            if sc > best_score:
                best_score = sc
    return best_score


def transcribe_arabic_clip(wav_16k: np.ndarray, device: str = "cpu", max_sec: int = 45) -> str:
    w_model = get_whisper_model(device)
    clip = wav_16k[: 16000 * max_sec]
    segments, _ = w_model.transcribe(clip, language="ar", beam_size=3, vad_filter=True)
    hyp = norm_arabic_text(" ".join(seg.text for seg in segments))
    return hyp.replace(_TAAWUDH_NORM, "").replace(_BISMILLAH_NORM, "")


def detect_surah_from_audio(
    wav_16k: np.ndarray,
    verses: dict[tuple[int, int], str],
    device: str = "cpu",
    min_confidence: float = 0.55,
    min_margin: float = 0.10,
) -> tuple[int, str]:
    """Returns (best_surah, normalized_hyp_text)."""
    hyp = transcribe_arabic_clip(wav_16k, device=device, max_sec=45)
    if not hyp:
        raise ValueError("Empty Whisper Arabic transcript after stripping Bismillah.")

    scores: list[tuple[float, int]] = []
    for s in range(1, 115):
        ayah_range = (2, 3, 4, 5, 6, 7) if s == 1 else (1, 2, 3, 4, 5, 6, 7, 8)
        opening = " ".join(verses[(s, a)] for a in ayah_range if (s, a) in verses)
        ref = norm_arabic_text(opening).replace(_BISMILLAH_NORM, "")
        if not ref:
            continue
        scores.append((local_alignment_score(ref, hyp), s))

    scores.sort(reverse=True)
    best_score, best_surah = scores[0]
    second_score, second_surah = scores[1] if len(scores) > 1 else (0.0, -1)
    margin = best_score - second_score

    print(
        f"  -> Acoustic ID (Whisper-AR): Surah {best_surah} (conf={best_score:.3f}, "
        f"2nd=Surah {second_surah} @{second_score:.3f}, margin={margin:.3f})",
        flush=True,
    )
    if best_score < min_confidence or margin < min_margin:
        raise ValueError(
            f"Low acoustic confidence/margin (conf={best_score:.3f} < {min_confidence} "
            f"or margin={margin:.3f} < {min_margin}). Pass --surah manually."
        )
    return best_surah, hyp


def detect_ayah_range(
    hyp_norm: str,
    surah: int,
    verses: dict[tuple[int, int], str],
    min_ayah_score: float = 0.42,
) -> tuple[int, int]:
    """
    For Tier-2 partial recitations: finds which ayahs of `surah` are actually present
    in the learner's clip so we don't penalize unrecited ayahs.
    """
    ayah_nums = sorted(k[1] for k in verses if k[0] == surah)
    matched: list[int] = []
    for a in ayah_nums:
        if surah == 1 and a == 1:
            continue
        ref_a = norm_arabic_text(verses[(surah, a)]).replace(_BISMILLAH_NORM, "")
        if not ref_a:
            continue
        sc = local_alignment_score(ref_a, hyp_norm)
        if sc >= min_ayah_score:
            matched.append(a)

    if not matched:
        return ayah_nums[0], ayah_nums[-1]
    return min(matched), max(matched)
