from __future__ import annotations

from pathlib import Path
import numpy as np
import pytest
import soundfile as sf

from src.audio_preflight import AudioPreflightError, inspect_and_load_audio


def test_inspect_valid_wav_audio(tmp_path: Path) -> None:
    wav_path = tmp_path / "sample_recitation.wav"
    sr = 16000
    t = np.linspace(0.0, 1.0, sr, endpoint=False, dtype=np.float32)
    tone = 0.25 * np.sin(2.0 * np.pi * 220.0 * t).astype(np.float32)
    sf.write(str(wav_path), tone, sr)

    result = inspect_and_load_audio(wav_path, target_sr=16000)
    assert result.sample_rate == 16000
    assert result.loader_used == "librosa_sndfile"
    assert 0.95 <= result.duration_sec <= 1.05
    assert result.rms > 0.1
    assert result.clipping_ratio == 0.0
    assert result.warnings == ()


def test_reject_corrupt_non_audio_file(tmp_path: Path) -> None:
    bad_path = tmp_path / "corrupt_payload.mp3"
    bad_path.write_bytes(b"<html><body>404 Not Found</body></html>" * 10)

    with pytest.raises(AudioPreflightError):
        inspect_and_load_audio(bad_path, target_sr=16000)


def test_reject_tiny_file(tmp_path: Path) -> None:
    tiny_path = tmp_path / "tiny.mp3"
    tiny_path.write_bytes(b"ID3")

    with pytest.raises(AudioPreflightError):
        inspect_and_load_audio(tiny_path, target_sr=16000)


def test_warn_on_silent_audio(tmp_path: Path) -> None:
    silent_path = tmp_path / "silent.wav"
    sr = 16000
    zeros = np.zeros(sr, dtype=np.float32)
    sf.write(str(silent_path), zeros, sr)

    result = inspect_and_load_audio(silent_path, target_sr=16000)
    assert any(w.startswith("LOW_ENERGY_SILENCE") for w in result.warnings)
