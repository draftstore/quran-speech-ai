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


def _viterbi_align_tokens(
    log_probs: np.ndarray, token_ids: list[int], blank_id: int = 0
) -> list[int]:
    t_steps, _ = log_probs.shape
    n_tok = len(token_ids)
    if n_tok == 0 or t_steps == 0:
        return []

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

    state = s_len - 1 if dp[t_steps - 1, s_len - 1] >= dp[t_steps - 1, s_len - 2] else s_len - 2
    path = [0] * t_steps
    for t in range(t_steps - 1, -1, -1):
        path[t] = state
        state = int(back[t, state])

    token_frames: list[int] = []
    for k in range(n_tok):
        target_state = 2 * k + 1
        frames = [t for t, st in enumerate(path) if st == target_state]
        if frames:
            token_frames.append(frames[0])
        else:
            token_frames.append(token_frames[-1] if token_frames else 0)
    return token_frames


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
    pad_sec: float = 0.22,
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

    if include_bismillah is None:
        include_bismillah = surah not in (1, 9) and int(ayah_numbers[0]) == 1

    vocab = processor.tokenizer.get_vocab()
    blank_id = int(getattr(processor.tokenizer, "pad_token_id", 0) or 0)
    space_id = vocab.get("|", vocab.get(" ", None))

    def _encode(text: str) -> list[int]:
        norm = normalize_arabic_for_ctc(text)
        ids: list[int] = []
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

    all_tokens: list[int] = []
    ayah_token_spans: list[tuple[int, int]] = []

    if include_bismillah:
        bism_ids = _encode(BISMILLAH_NORM)
        if bism_ids:
            all_tokens.extend(bism_ids)
            if space_id is not None:
                all_tokens.append(int(space_id))

    for text in ayah_texts:
        start_idx = len(all_tokens)
        ids = _encode(text)
        all_tokens.extend(ids)
        end_idx = max(start_idx, len(all_tokens) - 1)
        ayah_token_spans.append((start_idx, end_idx))
        if space_id is not None:
            all_tokens.append(int(space_id))

    token_frames = _viterbi_align_tokens(log_probs, all_tokens, blank_id=blank_id)
    sec_per_frame = total_sec / float(t_steps)
    n_ayahs = len(ayah_numbers)

    raw_starts = [token_frames[s_i] * sec_per_frame for (s_i, _) in ayah_token_spans]
    raw_ends = [
        min(total_sec, (token_frames[e_i] + 1) * sec_per_frame) for (_, e_i) in ayah_token_spans
    ]

    segments: list[AlignedAyahSegment] = []
    for idx, ayah_num in enumerate(ayah_numbers):
        if idx == 0:
            s_sec = max(0.0, raw_starts[0] - 0.35) if ayah_token_spans[0][0] > 0 else 0.0
        else:
            s_sec = 0.5 * (raw_ends[idx - 1] + raw_starts[idx])

        if idx > 0:
            s_sec = max(0.0, s_sec - 0.14)

        if idx + 1 < n_ayahs:
            e_sec = 0.5 * (raw_ends[idx] + raw_starts[idx + 1]) + pad_sec
        else:
            e_sec = total_sec

        min_dur = min(0.85, total_sec) if n_ayahs > 1 else total_sec
        s_sec = max(0.0, min(s_sec, max(0.0, total_sec - min_dur)))
        e_sec = min(total_sec, max(s_sec + min_dur, e_sec))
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
