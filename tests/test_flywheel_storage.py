from __future__ import annotations

from pathlib import Path

from src.storage_adapter import (
    capture_recitation_async,
    get_telemetry_summary,
)


def test_capture_deduplicates_identical_audio(tmp_path: Path) -> None:
    audio_bytes = b"RIFF-fake-wav-content-for-dedup-test"

    first = capture_recitation_async(
        audio_bytes=audio_bytes,
        input_suffix=".wav",
        surah=112,
        ayah=1,
        overall_score=94.0,
        rule_evaluations=[],
        session_id="sess_1",
        raw_user_id="user_a",
        lake_root=tmp_path,
        storage_backend="local",
        enable_opus=False,
    )
    second = capture_recitation_async(
        audio_bytes=audio_bytes,
        input_suffix=".wav",
        surah=112,
        ayah=1,
        overall_score=94.0,
        rule_evaluations=[],
        session_id="sess_2",
        raw_user_id="user_a",
        lake_root=tmp_path,
        storage_backend="local",
        enable_opus=False,
    )

    assert first.stored is True
    assert first.deduplicated is False
    assert second.stored is True
    assert second.deduplicated is True

    summary = get_telemetry_summary(lake_root=tmp_path)
    assert summary["total_sessions"] == 2
    assert summary["tier_counts"]["tier1_gold_candidate"] == 2


def test_capture_respects_no_consent(tmp_path: Path) -> None:
    result = capture_recitation_async(
        audio_bytes=b"sample-audio",
        input_suffix=".wav",
        surah=112,
        ayah=1,
        overall_score=80.0,
        rule_evaluations=[],
        session_id="sess_no_consent",
        consent_for_training=False,
        lake_root=tmp_path,
        storage_backend="local",
        enable_opus=False,
    )

    assert result.stored is False
    assert result.reason == "no_user_consent"
