from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import numpy as np

from src.audio_preflight import inspect_and_load_audio


@dataclass(frozen=True)
class AyahAudioSegment:
    """Represents a time-bounded audio slice corresponding to a single Ayah."""

    surah: int
    ayah: int
    start_sec: float
    end_sec: float
    audio_16k: np.ndarray
    method: str

    @property
    def duration_sec(self) -> float:
        return max(0.0, round(self.end_sec - self.start_sec, 4))


def _snap_to_silence(
    samples: np.ndarray,
    sr: int,
    target_sec: float,
    search_window_sec: float = 0.65,
) -> float:
    """Snap a boundary timestamp toward nearby low-energy frames to avoid clipping words."""
    if samples.size == 0 or sr <= 0:
        return max(0.0, target_sec)
    total_sec = samples.size / sr
    clamped = min(max(0.0, target_sec), total_sec)
    half_win = int(search_window_sec * sr)
    center = int(clamped * sr)
    lo = max(0, center - half_win)
    hi = min(samples.size, center + half_win)
    if hi - lo < int(0.04 * sr):
        return round(clamped, 4)

    frame_len = max(1, int(0.02 * sr))
    best_pos = center
    best_energy = float("inf")
    for idx in range(lo, hi - frame_len + 1, frame_len):
        window = samples[idx : idx + frame_len]
        energy = float(np.mean(window * window))
        if energy < best_energy:
            best_energy = energy
            best_pos = idx + frame_len // 2

    return round(min(max(0.0, best_pos / sr), total_sec), 4)


def slice_surah_audio_by_ayahs(
    audio_path: str | Path,
    surah: int,
    ayah_texts: dict[int, str],
    sample_rate: int = 16000,
) -> list[AyahAudioSegment]:
    """Decode a full-surah audio file once and segment it into per-ayah slices."""
    if not ayah_texts:
        raise ValueError("ayah_texts must not be empty.")

    ordered_ayahs = sorted(ayah_texts.keys())
    load_res = inspect_and_load_audio(Path(audio_path), target_sr=sample_rate)
    samples = np.asarray(load_res.waveform, dtype=np.float32)
    sr = int(load_res.sample_rate or sample_rate)
    total_duration = float(samples.size / sr) if sr > 0 and samples.size > 0 else 0.0

    weights = [max(1, len((ayah_texts[a] or "").strip())) for a in ordered_ayahs]
    total_weight = sum(weights)

    boundaries = [0.0]
    acc_sec = 0.0
    for idx, w in enumerate(weights):
        if idx == len(weights) - 1:
            acc_sec = total_duration
        else:
            raw_end = acc_sec + (total_duration * (w / total_weight))
            acc_sec = _snap_to_silence(samples, sr, raw_end)
            if acc_sec <= boundaries[-1]:
                acc_sec = min(total_duration, round(boundaries[-1] + 0.05, 4))
        boundaries.append(acc_sec)

    segments: list[AyahAudioSegment] = []
    for idx, ayah_num in enumerate(ordered_ayahs):
        start_s = boundaries[idx]
        end_s = boundaries[idx + 1]
        start_idx = max(0, min(samples.size, int(round(start_s * sr))))
        end_idx = max(start_idx, min(samples.size, int(round(end_s * sr))))
        slice_arr = samples[start_idx:end_idx].copy()
        segments.append(
            AyahAudioSegment(
                surah=surah,
                ayah=ayah_num,
                start_sec=start_s,
                end_sec=end_s,
                audio_16k=slice_arr,
                method="proportional_silence_snapped",
            )
        )

    return segments
