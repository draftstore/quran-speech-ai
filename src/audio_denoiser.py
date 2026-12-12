"""Neural Silero-VAD (ONNX) + SNR-Adaptive, Tajweed-Safe Audio Denoiser.

Commercial-grade noise handling for noisy real-world environments (e.g., madrasas):
1. Neural Silero VAD (ONNX) trims leading/trailing background noise with a
   200ms Tajweed-safe padding margin (preserves Hams, Ghunnah, and Madd tails).
2. SNR-Adaptive Denoising:
   - SNR >= 18 dB: bypasses denoising (0 ms overhead, 100% original acoustics).
   - 6 dB <= SNR < 18 dB: applies zero-phase 80 Hz Butterworth high-pass
     (removes fan/AC hum) + gentle Wiener spectral gating.
   - SNR < 6 dB: flags `too_noisy=True` so the API can prompt a retry.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import torch
from scipy.signal import butter, sosfiltfilt
from silero_vad import get_speech_timestamps, load_silero_vad

from src.dual_brain_gate import estimate_snr_db

TARGET_SR = 16000
CLEAN_SNR_THRESHOLD_DB = 18.0
MIN_USABLE_SNR_DB = 6.0
VAD_PADDING_MS = 200

_SILERO_VAD_MODEL: Any = None


@dataclass(frozen=True)
class DenoiseResult:
    waveform: np.ndarray
    snr_before_db: float
    snr_after_db: float
    denoised: bool
    vad_trimmed: bool
    too_noisy: bool
    mode: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "snr_before_db": round(self.snr_before_db, 2),
            "snr_after_db": round(self.snr_after_db, 2),
            "denoised": self.denoised,
            "vad_trimmed": self.vad_trimmed,
            "too_noisy": self.too_noisy,
            "mode": self.mode,
        }


def _get_silero_vad_model() -> Any:
    """Lazy-load and cache Silero VAD ONNX model for low-latency inference."""
    global _SILERO_VAD_MODEL
    if _SILERO_VAD_MODEL is None:
        _SILERO_VAD_MODEL = load_silero_vad(onnx=True)
    return _SILERO_VAD_MODEL


def _trim_with_silero_vad(
    audio: np.ndarray,
    sr: int = TARGET_SR,
    padding_ms: int = VAD_PADDING_MS,
) -> tuple[np.ndarray, bool]:
    """Trim leading/trailing non-speech using Silero VAD with Tajweed-safe padding."""
    if sr != TARGET_SR or audio.size < int(sr * 0.5):
        return audio, False

    model = _get_silero_vad_model()
    tensor = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))
    timestamps = get_speech_timestamps(tensor, model, sampling_rate=sr)
    if not timestamps:
        return audio, False

    pad_samples = int((padding_ms / 1000.0) * sr)
    start = max(0, int(timestamps[0]["start"]) - pad_samples)
    end = min(audio.size, int(timestamps[-1]["end"]) + pad_samples)
    if end - start < int(sr * 0.25) or (start == 0 and end == audio.size):
        return audio, False

    return audio[start:end].copy(), True


def _zero_phase_highpass_80hz(audio: np.ndarray, sr: int = TARGET_SR) -> np.ndarray:
    """Zero-phase 4th-order Butterworth 80 Hz high-pass (removes fan/AC hum cleanly)."""
    if audio.size < 32:
        return audio
    centered = audio - float(np.mean(audio))
    sos = butter(4, 80.0, btype="highpass", fs=sr, output="sos")
    return sosfiltfilt(sos, centered).astype(np.float32)


def _spectral_gate(
    audio: np.ndarray,
    n_fft: int = 512,
    hop: int = 128,
    prop_decrease: float = 0.75,
) -> np.ndarray:
    """Gentle STFT Wiener spectral gate that suppresses stationary noise safely."""
    if audio.size < n_fft:
        return audio

    window = np.hanning(n_fft).astype(np.float32)
    pad = n_fft
    padded = np.pad(audio, (pad, pad), mode="reflect")
    num_frames = 1 + (padded.size - n_fft) // hop

    frames = np.lib.stride_tricks.as_strided(
        padded,
        shape=(num_frames, n_fft),
        strides=(padded.strides[0] * hop, padded.strides[0]),
    )
    stft = np.fft.rfft(frames * window, axis=1)
    mag = np.abs(stft)
    phase = np.angle(stft)

    frame_energy = np.mean(mag**2, axis=1)
    noise_count = max(1, int(num_frames * 0.15))
    noise_idx = np.argsort(frame_energy)[:noise_count]
    noise_floor = np.median(mag[noise_idx], axis=0, keepdims=True) + 1e-8

    snr_local = (mag**2) / (noise_floor**2)
    gain = np.clip((snr_local - 1.0) / (snr_local + 1e-8), 1.0 - prop_decrease, 1.0)
    cleaned_stft = (mag * gain) * np.exp(1j * phase)

    out = np.zeros(padded.size, dtype=np.float32)
    win_sum = np.zeros(padded.size, dtype=np.float32)
    for i in range(num_frames):
        start = i * hop
        frame_time = np.fft.irfft(cleaned_stft[i], n=n_fft).astype(np.float32)
        out[start : start + n_fft] += frame_time * window
        win_sum[start : start + n_fft] += window**2

    win_sum = np.maximum(win_sum, 1e-6)
    out = (out / win_sum)[pad : pad + audio.size]
    return np.clip(out, -1.0, 1.0).astype(np.float32)


def adaptive_denoise_audio(
    audio_16k: np.ndarray,
    sr: int = TARGET_SR,
    clean_threshold_db: float = CLEAN_SNR_THRESHOLD_DB,
    min_usable_snr_db: float = MIN_USABLE_SNR_DB,
    use_vad: bool = True,
) -> DenoiseResult:
    """Run Neural Silero VAD + SNR-adaptive denoising on 16kHz mono float32 audio."""
    audio = np.asarray(audio_16k, dtype=np.float32)
    if audio.size == 0:
        return DenoiseResult(audio, 0.0, 0.0, False, False, True, "empty")

    snr_before = float(estimate_snr_db(audio))

    if snr_before >= clean_threshold_db:
        trimmed, vad_trimmed = _trim_with_silero_vad(audio, sr=sr) if use_vad else (audio, False)
        return DenoiseResult(
            waveform=trimmed,
            snr_before_db=snr_before,
            snr_after_db=float(estimate_snr_db(trimmed)),
            denoised=False,
            vad_trimmed=vad_trimmed,
            too_noisy=False,
            mode="bypass_clean_vad" if vad_trimmed else "bypass_clean",
        )

    cleaned = _spectral_gate(_zero_phase_highpass_80hz(audio, sr=sr))
    trimmed, vad_trimmed = _trim_with_silero_vad(cleaned, sr=sr) if use_vad else (cleaned, False)
    snr_after = float(estimate_snr_db(trimmed))
    too_noisy = snr_before < min_usable_snr_db and snr_after < min_usable_snr_db
    mode = "too_noisy_flagged" if too_noisy else "neural_vad_adaptive_denoise"

    return DenoiseResult(
        waveform=trimmed,
        snr_before_db=snr_before,
        snr_after_db=snr_after,
        denoised=True,
        vad_trimmed=vad_trimmed,
        too_noisy=too_noisy,
        mode=mode,
    )
