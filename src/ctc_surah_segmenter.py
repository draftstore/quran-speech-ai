"""CTC Forced-Alignment Surah Segmenter with automatic Bismillah trimming."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Sequence

import numpy as np

BISMILLAH_NORM = "\u0628\u0633\u0645 \u0627\u0644\u0644\u0647 \u0627\u0644\u0631\u062d\u0645\u0646 \u0627\u0644\u0631\u062d\u064a\u0645"
_ARABIC_DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")


@dataclass
class AlignedAyahSegment:
    surah: int
    ayah: int
    start_sec: float
    end_sec: float
    audio_16k: np.ndarray
    method: str = "ctc_forced_alignment"

    @property
    def duration_sec(self) -> float:
        return round(max(0.0, self.end_sec - self.start_sec), 4)


def normalize_arabic_for_ctc(text: str) -> str:
    cleaned = _ARABIC_DIACRITICS_RE.sub("", text or "")
    cleaned = (
        cleaned.replace("\u0671", "\u0627")
        .replace("\u0623", "\u0627")
        .replace("\u0625", "\u0627")
        .replace("\u0622", "\u0627")
        .replace("\u0649", "\u064a")
        .replace("\u0629", "\u0647")
    )
    return " ".join(cleaned.split())


def _viterbi_align_with_score(
    log_probs: np.ndarray, token_ids: list[int], blank_id: int = 0
) -> tuple[list[tuple[int, int]], float]:
    t_steps, _ = log_probs.shape
    n_tok = len(token_ids)
    if n_tok == 0 or t_steps == 0:
        return [], -1e9

    ext = [blank_id]
    for tid in token_ids:
        ext.append(tid)
        ext.append(blank_id)
    s_len = len(ext)

    neg_inf = -1e9
    dp = np.full((t_steps, s_len), neg_inf, dtype=np.float32)
    back = np.zeros((t_steps, s_len), dtype=np.int32)

    dp[0, 0] = log_probs[0, ext[0]]
    if s_len > 1:
        dp[0, 1] = log_probs[0, ext[1]]

    for t in range(1, t_steps):
        emit = log_probs[t, ext]
        best_prev = dp[t - 1].copy()
        best_idx = np.arange(s_len, dtype=np.int32)

        prev_1 = np.empty(s_len, dtype=np.float32)
        prev_1[0] = neg_inf
        prev_1[1:] = dp[t - 1, :-1]
        mask_1 = prev_1 > best_prev
        best_prev[mask_1] = prev_1[mask_1]
        best_idx[mask_1] = np.arange(s_len, dtype=np.int32)[mask_1] - 1

        if s_len > 2:
            prev_2 = np.full(s_len, neg_inf, dtype=np.float32)
            for s in range(2, s_len):
                if ext[s] != blank_id and ext[s] != ext[s - 2]:
                    prev_2[s] = dp[t - 1, s - 2]
            mask_2 = prev_2 > best_prev
            best_prev[mask_2] = prev_2[mask_2]
            best_idx[mask_2] = np.arange(s_len, dtype=np.int32)[mask_2] - 2

        dp[t] = best_prev + emit
        back[t] = best_idx

    if dp[t_steps - 1, s_len - 1] >= dp[t_steps - 1, s_len - 2]:
        state = s_len - 1
        best_score = float(dp[t_steps - 1, s_len - 1])
    else:
        state = s_len - 2
        best_score = float(dp[t_steps - 1, s_len - 2])

    path = [0] * t_steps
    for t in range(t_steps - 1, -1, -1):
        path[t] = state
        state = int(back[t, state])

    token_spans: list[tuple[int, int]] = []
    for k in range(n_tok):
        target_state = 2 * k + 1
        frames = [t for t, st in enumerate(path) if st == target_state]
        if frames:
            token_spans.append((frames[0], frames[-1]))
        else:
            prev_end = token_spans[-1][1] if token_spans else 0
            token_spans.append((prev_end, prev_end))
    return token_spans, best_score


def _viterbi_align_tokens(
    log_probs: np.ndarray, token_ids: list[int], blank_id: int = 0
) -> list[int]:
    spans, _ = _viterbi_align_with_score(log_probs, token_ids, blank_id=blank_id)
    return [s for (s, _) in spans]


def _compute_log_probs_chunked(
    waveform_16k: np.ndarray,
    model: Any,
    processor: Any,
    sr: int = 16000,
    chunk_sec: float = 30.0,
) -> np.ndarray:
    import torch

    device = next(model.parameters()).device
    chunk_samples = int(chunk_sec * sr)
    chunks: list[np.ndarray] = []

    for start in range(0, len(waveform_16k), chunk_samples):
        piece = waveform_16k[start : start + chunk_samples]
        if len(piece) < int(0.1 * sr):
            continue
        inputs = processor(piece, sampling_rate=sr, return_tensors="pt", padding=False)
        input_values = inputs.input_values.to(device)
        with torch.inference_mode():
            if device.type == "cuda":
                with torch.autocast("cuda", dtype=torch.float16):
                    logits = model(input_values).logits
            else:
                logits = model(input_values).logits
            lp = torch.log_softmax(logits.float(), dim=-1)[0].cpu().numpy()
        chunks.append(lp)

    if not chunks:
        return np.zeros((0, 1), dtype=np.float32)
    return np.concatenate(chunks, axis=0)


def segment_surah_ctc(
    waveform_16k: np.ndarray,
    surah: int,
    ayah_numbers: Sequence[int],
    ayah_texts: Sequence[str],
    model: Any,
    processor: Any,
    sr: int = 16000,
    include_bismillah: bool | None = None,
    pad_sec: float = 0.08,
) -> list[AlignedAyahSegment]:
    if len(ayah_numbers) != len(ayah_texts) or not ayah_numbers:
        raise ValueError("ayah_numbers and ayah_texts must be non-empty and equal length.")

    total_sec = len(waveform_16k) / float(sr)
    if len(ayah_numbers) == 1 and not include_bismillah:
        return [
            AlignedAyahSegment(
                surah=surah,
                ayah=int(ayah_numbers[0]),
                start_sec=0.0,
                end_sec=total_sec,
                audio_16k=waveform_16k,
            )
        ]

    vocab = processor.tokenizer.get_vocab()
    blank_id = int(getattr(processor.tokenizer, "pad_token_id", 0) or 0)
    space_id = vocab.get("|", vocab.get(" ", None))

    from src.ctc_forced_aligner import uthmani_word_to_phonemes

    is_phonetic_vocab = "\u0627" not in vocab and "a" in vocab
    bismillah_uthmani = (
        "\u0628\u0650\u0633\u0652\u0645\u0650 "
        "\u0671\u0644\u0644\u0651\u064e\u0647\u0650 "
        "\u0671\u0644\u0631\u0651\u064e\u062d\u0652\u0645\u064e\u0670\u0646\u0650 "
        "\u0671\u0644\u0631\u0651\u064e\u062d\u0650\u064a\u0645\u0650"
    )

    def _encode(text: str) -> list[int]:
        if is_phonetic_vocab:
            src_txt = bismillah_uthmani if text == BISMILLAH_NORM else text
            words = [w for w in (src_txt or "").split() if w.strip()]
            ids: list[int] = []
            for w_i, w in enumerate(words):
                phs = uthmani_word_to_phonemes(
                    w, vocab, is_first_word=(w_i == 0), is_waqf_word=(w_i == len(words) - 1)
                )
                for ph in phs:
                    if ph in vocab:
                        ids.append(int(vocab[ph]))
                if space_id is not None and w_i + 1 < len(words):
                    ids.append(int(space_id))
            return ids

        norm = normalize_arabic_for_ctc(text)
        ids = []
        for ch in norm:
            if ch == " ":
                if space_id is not None:
                    ids.append(int(space_id))
            elif ch in vocab:
                ids.append(int(vocab[ch]))
        return ids

    log_probs = _compute_log_probs_chunked(waveform_16k, model, processor, sr=sr)
    t_steps = log_probs.shape[0]
    if t_steps == 0:
        raise RuntimeError("Empty CTC emissions for surah audio.")

    def _build_tokens(with_bism: bool) -> tuple[list[int], list[tuple[int, int]]]:
        toks: list[int] = []
        spans: list[tuple[int, int]] = []
        if with_bism:
            bism_ids = _encode(BISMILLAH_NORM)
            if bism_ids:
                toks.extend(bism_ids)
                if space_id is not None:
                    toks.append(int(space_id))
        for text in ayah_texts:
            s_i = len(toks)
            toks.extend(_encode(text))
            e_i = max(s_i, len(toks) - 1)
            spans.append((s_i, e_i))
            if space_id is not None:
                toks.append(int(space_id))
        return toks, spans

    if include_bismillah is None and surah not in (1, 9) and int(ayah_numbers[0]) == 1:
        toks_no, spans_no = _build_tokens(False)
        frames_no, score_no = _viterbi_align_with_score(log_probs, toks_no, blank_id=blank_id)
        toks_yes, spans_yes = _build_tokens(True)
        frames_yes, score_yes = _viterbi_align_with_score(log_probs, toks_yes, blank_id=blank_id)
        if score_yes > score_no:
            token_spans, ayah_token_spans = frames_yes, spans_yes
        else:
            token_spans, ayah_token_spans = frames_no, spans_no
    else:
        toks, ayah_token_spans = _build_tokens(bool(include_bismillah))
        token_spans, _ = _viterbi_align_with_score(log_probs, toks, blank_id=blank_id)

    sec_per_frame = total_sec / float(t_steps)
    n_ayahs = len(ayah_numbers)
    starts = [token_spans[s_i][0] * sec_per_frame for (s_i, _) in ayah_token_spans]
    ends = [(token_spans[e_i][1] + 1) * sec_per_frame for (_, e_i) in ayah_token_spans]

    segments: list[AlignedAyahSegment] = []
    for idx, ayah_num in enumerate(ayah_numbers):
        if idx == 0:
            s_sec = max(0.0, starts[0] - 0.35) if ayah_token_spans[0][0] > 0 else 0.0
        else:
            s_sec = 0.5 * (ends[idx - 1] + starts[idx])

        if idx + 1 < n_ayahs:
            e_sec = 0.5 * (ends[idx] + starts[idx + 1]) + pad_sec
        else:
            e_sec = total_sec

        s_sec = max(0.0, min(s_sec, total_sec - 0.1))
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
                method="ctc_forced_alignment",
            )
        )
    return segments
