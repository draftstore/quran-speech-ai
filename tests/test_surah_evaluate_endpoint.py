from __future__ import annotations

from pathlib import Path
import numpy as np
from fastapi.testclient import TestClient
import pytest

from src import api_server
from src.audio_preflight import AudioLoadResult


class _DummyPipeline:
    def evaluate_aligned_recitation(
        self, aligned_words: list[dict], short_vowel_durations_sec: list[float]
    ) -> dict:
        return {
            "overall_score": 92.5,
            "rule_evaluations": [{"rule": "mad_tabii", "passed": True}],
        }


def test_evaluate_surah_segmented_endpoint(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    sr = 16000
    samples = np.full(sr * 2, 0.02, dtype=np.float32)

    def _fake_load(_path: Path, target_sr: int = 16000) -> AudioLoadResult:
        rms = float(np.sqrt(np.mean(samples * samples)))
        return AudioLoadResult(
            waveform=samples,
            sample_rate=target_sr,
            loader_used="test_stub",
            duration_sec=2.0,
            rms=rms,
            clipping_ratio=0.0,
            warnings=(),
        )

    def _fake_eval(
        waveform_16k: np.ndarray,
        sr: int,
        surah: int,
        ayah: int,
        verse_text: str,
        word_rules: dict[int, str] | None = None,
    ) -> dict:
        return {
            "surah": surah,
            "ayah": ayah,
            "ayah_text_uthmani": verse_text,
            "overall_score": 90.0 + ayah,
            "rule_evaluations": [],
        }

    monkeypatch.setattr("src.surah_segmenter.inspect_and_load_audio", _fake_load)
    monkeypatch.setattr(api_server, "_evaluate_waveform_on_ayah", _fake_eval)
    monkeypatch.setitem(
        api_server._STATE,
        "verses",
        {
            (114, 1): "قُلْ أَعُوذُ بِرَبِّ النَّاسِ",
            (114, 2): "مَلِكِ النَّاسِ",
        },
    )
    monkeypatch.setitem(api_server._STATE, "pipeline", _DummyPipeline())

    audio_bytes = b"RIFF0000WAVEfmt "
    client = TestClient(api_server.app)
    resp = client.post(
        "/v1/evaluate/surah",
        data={
            "surah": "114",
            "start_ayah": "1",
            "end_ayah": "2",
            "user_id": "bench_user",
            "consent_for_training": "false",
        },
        files={"audio": ("surah_114.wav", audio_bytes, "audio/wav")},
    )

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["surah"] == 114
    assert payload["ayah_count"] == 2
    assert len(payload["results"]) == 2
    assert payload["results"][0]["ayah"] == 1
    assert payload["results"][1]["ayah"] == 2
    assert "start_sec" in payload["results"][0]
    assert "end_sec" in payload["results"][0]
    assert payload["results"][0]["end_sec"] <= payload["results"][1]["end_sec"]
