from __future__ import annotations

import sys
import types
from pathlib import Path

import numpy as np
import pytest

from src import acoustic_gateway


def test_production_model_id_matches_reverb_v1() -> None:
    assert acoustic_gateway.PRODUCTION_MODEL_ID == "mdalaminsiam/wav2vec2-quran-reverb-v1"


def test_segment_surah_gateway_requires_waveform_or_path() -> None:
    with pytest.raises(ValueError, match="Either waveform_16k or audio_path"):
        acoustic_gateway.segment_surah_gateway(
            surah=78,
            ayah_numbers=[1],
            ayah_texts=["عَمَّ يَتَسَاءَلُونَ"],
        )


def test_segment_surah_gateway_forwards_waveform_directly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_segment(**kwargs: object) -> list[str]:
        captured.update(kwargs)
        return ["ok"]

    fake_mod = types.ModuleType("src.whisper_surah_segmenter")
    fake_mod.segment_surah_whisper = fake_segment  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "src.whisper_surah_segmenter", fake_mod)

    wav = np.zeros(1600, dtype=np.float32)
    out = acoustic_gateway.segment_surah_gateway(
        surah=78,
        ayah_numbers=[1, 2],
        ayah_texts=["a1", "a2"],
        waveform_16k=wav,
        sr=16000,
        device="cpu",
        compute_type="int8",
        pad_sec=0.15,
        max_lookahead_words=75,
    )
    assert out == ["ok"]
    assert captured["waveform_16k"] is wav
    assert captured["surah"] == 78
    assert captured["ayah_numbers"] == [1, 2]
    assert captured["pad_sec"] == 0.15
    assert captured["max_lookahead_words"] == 75


def test_segment_surah_gateway_loads_audio_path_when_waveform_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded_wav = np.ones(800, dtype=np.float32)
    seen_paths: list[Path] = []
    captured: dict[str, object] = {}

    def fake_loader(path: Path, target_sr: int = 16000) -> object:
        seen_paths.append(path)
        assert target_sr == 16000
        return types.SimpleNamespace(waveform=loaded_wav)

    def fake_segment(**kwargs: object) -> list[str]:
        captured.update(kwargs)
        return ["loaded"]

    monkeypatch.setattr(acoustic_gateway, "inspect_and_load_audio", fake_loader)
    fake_mod = types.ModuleType("src.whisper_surah_segmenter")
    fake_mod.segment_surah_whisper = fake_segment  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "src.whisper_surah_segmenter", fake_mod)

    sample = Path("dummy.m4a")
    out = acoustic_gateway.segment_surah_gateway(
        surah=78,
        ayah_numbers=[1],
        ayah_texts=["a1"],
        audio_path=sample,
    )
    assert out == ["loaded"]
    assert seen_paths == [sample]
    assert np.array_equal(captured["waveform_16k"], loaded_wav)  # type: ignore[arg-type]
