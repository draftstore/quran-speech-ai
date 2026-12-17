from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from src.audio_preflight import inspect_and_load_audio

PRODUCTION_MODEL_ID = "mdalaminsiam/wav2vec2-quran-reverb-v1"


def segment_surah_gateway(
    *,
    surah: int,
    ayah_numbers: Sequence[int],
    ayah_texts: Sequence[str],
    waveform_16k: np.ndarray | None = None,
    audio_path: Path | None = None,
    sr: int = 16000,
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
    pad_sec: float = 0.12,
    max_lookahead_words: int = 90,
) -> list[Any]:
    """Unified Layer 1 (WPE/VAD) + Layer 2 (Whisper Repeat-Proof Anchor) Gateway."""
    if waveform_16k is None:
        if audio_path is None:
            raise ValueError("Either waveform_16k or audio_path must be provided.")
        lr = inspect_and_load_audio(audio_path, target_sr=sr)
        waveform_16k = np.asarray(lr.waveform, dtype=np.float32)

    from src.whisper_surah_segmenter import segment_surah_whisper

    return segment_surah_whisper(
        waveform_16k=waveform_16k,
        surah=surah,
        ayah_numbers=ayah_numbers,
        ayah_texts=ayah_texts,
        sr=sr,
        model_size=model_size,
        device=device,
        compute_type=compute_type,
        pad_sec=pad_sec,
        max_lookahead_words=max_lookahead_words,
    )
