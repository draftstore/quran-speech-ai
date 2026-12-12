"""Unit tests for Neural Silero-VAD + SNR-adaptive Tajweed-safe denoiser."""

from __future__ import annotations

import numpy as np

from src.audio_denoiser import TARGET_SR, adaptive_denoise_audio


def _make_speech_like_signal(duration_sec: float = 2.0, sr: int = TARGET_SR) -> np.ndarray:
    t = np.linspace(0.0, duration_sec, int(sr * duration_sec), endpoint=False, dtype=np.float32)
    envelope = np.where((t > 0.3) & (t < 1.7), 1.0, 0.0).astype(np.float32)
    voice = 0.25 * (np.sin(2 * np.pi * 220 * t) + 0.5 * np.sin(2 * np.pi * 440 * t))
    return (voice * envelope).astype(np.float32)


def test_clean_audio_bypasses_denoiser() -> None:
    clean = _make_speech_like_signal()
    res = adaptive_denoise_audio(clean, use_vad=True)
    assert res.denoised is False
    assert res.too_noisy is False
    assert res.mode.startswith("bypass_clean")
    assert res.waveform.dtype == np.float32


def test_noisy_madrasa_audio_improves_snr() -> None:
    rng = np.random.default_rng(42)
    clean = _make_speech_like_signal()
    t = np.linspace(0.0, 2.0, clean.size, endpoint=False, dtype=np.float32)
    noise = 0.03 * np.sin(2 * np.pi * 50 * t) + rng.normal(0.0, 0.035, size=clean.size)
    noisy = np.clip(clean + noise.astype(np.float32), -1.0, 1.0)

    res = adaptive_denoise_audio(noisy, use_vad=True)
    assert res.denoised is True
    assert res.snr_after_db > res.snr_before_db
    assert res.waveform.dtype == np.float32


def test_extreme_noise_is_flagged() -> None:
    rng = np.random.default_rng(7)
    pure_noise = rng.normal(0.0, 0.2, size=TARGET_SR * 2).astype(np.float32)
    res = adaptive_denoise_audio(pure_noise, use_vad=True)
    assert res.too_noisy is True
    assert res.mode == "too_noisy_flagged"
