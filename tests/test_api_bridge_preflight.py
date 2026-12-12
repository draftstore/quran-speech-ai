"""Unit tests for hardened API audio preflight integration."""

from __future__ import annotations

import io

import numpy as np
import pytest
import soundfile as sf
from fastapi import HTTPException

from api.ai_bridge import _decode_audio_to_16k_mono, health_check


def test_decode_rejects_empty_bytes() -> None:
    with pytest.raises(HTTPException) as exc_info:
        _decode_audio_to_16k_mono(b"", filename="empty.wav")
    assert exc_info.value.status_code == 400


def test_decode_rejects_corrupt_bytes() -> None:
    with pytest.raises(HTTPException) as exc_info:
        _decode_audio_to_16k_mono(b"not-a-valid-audio-stream-12345", filename="corrupt.webm")
    assert exc_info.value.status_code == 400


def test_decode_accepts_valid_wav_16k_mono() -> None:
    sr = 16000
    t = np.linspace(0.0, 0.5, int(sr * 0.5), endpoint=False, dtype=np.float32)
    tone = 0.25 * np.sin(2.0 * np.pi * 440.0 * t)
    buf = io.BytesIO()
    sf.write(buf, tone, sr, format="WAV", subtype="PCM_16")

    waveform = _decode_audio_to_16k_mono(buf.getvalue(), filename="sample.wav")
    assert waveform.dtype == np.float32
    assert waveform.ndim == 1
    assert len(waveform) == int(sr * 0.5)


def test_health_check_returns_ok() -> None:
    resp = health_check()
    assert isinstance(resp, dict)
    assert resp.get("status") in {"ok", "healthy", "degraded"}


def test_decode_rejects_oversized_payload() -> None:
    oversized = b"\x00" * (10 * 1024 * 1024 + 1)
    with pytest.raises(HTTPException) as exc_info:
        _decode_audio_to_16k_mono(oversized, filename="huge.wav")
    assert exc_info.value.status_code == 413
