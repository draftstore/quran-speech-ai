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
    min_bound_sec: float,
    max_bound_sec: float,
    search_window_sec: float = 0.35,
) -> float:
    if samples.size == 0 or sr <= 0:
        return round(min(max(target_sec, min_bound_sec), max_bound_sec), 4)
    total_sec = samples.size / sr
    clamped = min(max(target_sec, min_bound_sec), min(max_bound_sec, total_sec))
    half_win = int(search_window_sec * sr)
    center = int(clamped * sr)
    lo = max(int(min_bound_sec * sr), center - half_win)
    hi = min(min(samples.size, int(max_bound_sec * sr)), center + half_win)
    if hi - lo < int(0.02 * sr):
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

    snapped = min(max(best_pos / sr, min_bound_sec), min(max_bound_sec, total_sec))
    return round(snapped, 4)


def slice_surah_audio_by_ayahs(
    audio_path: str | Path,
    surah: int,
    ayah_texts: dict[int, str],
    sample_rate: int = 16000,
) -> list[AyahAudioSegment]:
    """Decode a full-surah audio file once and segment it into ordered per-ayah slices."""
    if not ayah_texts:
        raise ValueError("ayah_texts must not be empty.")

    ordered_ayahs = sorted(ayah_texts.keys())
    n_ayahs = len(ordered_ayahs)
    load_res = inspect_and_load_audio(Path(audio_path), target_sr=sample_rate)
    samples = np.asarray(load_res.waveform, dtype=np.float32)
    sr = int(load_res.sample_rate or sample_rate)
    total_duration = float(samples.size / sr) if sr > 0 and samples.size > 0 else 0.0

    weights = [max(1, len((ayah_texts[a] or "").strip())) for a in ordered_ayahs]
    total_weight = float(sum(weights))

    min_step = min(0.04, total_duration / max(n_ayahs * 2, 1)) if total_duration > 0 else 0.0
    boundaries: list[float] = [0.0]
    cum_weight = 0.0
    for idx, w in enumerate(weights):
        if idx == n_ayahs - 1:
            boundaries.append(round(total_duration, 4))
            break
        cum_weight += float(w)
        ideal_end = total_duration * (cum_weight / total_weight)
        remaining_ayahs = n_ayahs - (idx + 1)
        min_allowed = min(total_duration, boundaries[-1] + min_step)
        max_allowed = max(min_allowed, total_duration - remaining_ayahs * min_step)
        snapped = _snap_to_silence(samples, sr, ideal_end, min_allowed, max_allowed)
        boundaries.append(max(min_allowed, min(snapped, max_allowed)))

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
