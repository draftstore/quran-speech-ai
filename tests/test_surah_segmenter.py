from __future__ import annotations

from pathlib import Path
import numpy as np
import pytest

from src.audio_preflight import AudioLoadResult
from src.surah_segmenter import slice_surah_audio_by_ayahs


def test_slice_surah_audio_by_ayahs_produces_ordered_non_overlapping_slices(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sr = 16000
    duration_sec = 4.0
    samples = np.full(int(sr * duration_sec), 0.05, dtype=np.float32)
    pause_start = int(1.45 * sr)
    pause_end = int(1.60 * sr)
    samples[pause_start:pause_end] = 0.0

    audio_file = tmp_path / "surah_78_sample.wav"
    audio_file.write_bytes(b"RIFF")

    def _fake_load(_path: Path, target_sr: int = 16000) -> AudioLoadResult:
        rms = float(np.sqrt(np.mean(samples * samples)))
        return AudioLoadResult(
            waveform=samples,
            sample_rate=target_sr,
            loader_used="test_stub",
            duration_sec=duration_sec,
            rms=rms,
            clipping_ratio=0.0,
            warnings=(),
        )

    monkeypatch.setattr("src.surah_segmenter.inspect_and_load_audio", _fake_load)

    ayah_texts = {
        1: "عَمَّ يَتَسَآءَلُونَ",
        2: "عَنِ النَّبَإِ الْعَظِيمِ",
        3: "الَّذِي هُمْ فِيهِ مُخْتَلِفُونَ",
    }
    segments = slice_surah_audio_by_ayahs(
        audio_file, surah=78, ayah_texts=ayah_texts, sample_rate=sr
    )

    assert [s.ayah for s in segments] == [1, 2, 3]
    assert segments[0].start_sec == 0.0
    assert segments[-1].end_sec == pytest.approx(duration_sec, abs=1e-3)
    assert segments[0].end_sec == pytest.approx(segments[1].start_sec, abs=1e-4)
    assert segments[1].end_sec == pytest.approx(segments[2].start_sec, abs=1e-4)
    total_sliced_samples = sum(s.audio_16k.size for s in segments)
    assert total_sliced_samples == samples.size


def test_slice_surah_audio_by_ayahs_rejects_empty_ayah_texts(tmp_path: Path) -> None:
    audio_file = tmp_path / "empty.wav"
    audio_file.write_bytes(b"RIFF")
    with pytest.raises(ValueError, match="ayah_texts must not be empty"):
        slice_surah_audio_by_ayahs(audio_file, surah=1, ayah_texts={})
