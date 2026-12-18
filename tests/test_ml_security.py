from pathlib import Path
import pytest
import re
from src.ml_security import (
    PINNED_WAV2VEC2_REVISION,
    PINNED_WHISPER_REVISION,
    SecurityViolationError,
    sanitize_public_response,
    validate_audio_duration,
    validate_audio_file,
    verify_quran_reference_integrity,
)


def test_quran_reference_integrity_passes():
    uthmani = Path("data/reference/quran-uthmani.txt")
    if uthmani.exists():
        verify_quran_reference_integrity(uthmani)


def test_quran_reference_tampering_blocked(tmp_path: Path):
    fake_quran = tmp_path / "tampered.txt"
    fake_quran.write_text("tampered text", encoding="utf-8")
    with pytest.raises(SecurityViolationError, match="integrity mismatch"):
        verify_quran_reference_integrity(fake_quran)


def test_disguised_executable_as_mp3_blocked(tmp_path: Path):
    fake_mp3 = tmp_path / "malware.mp3"
    fake_mp3.write_bytes(b"MZ\x90\x00this is a fake exe disguised as mp3")
    with pytest.raises(SecurityViolationError, match="magic-byte"):
        validate_audio_file(fake_mp3)


def test_empty_audio_blocked(tmp_path: Path):
    empty = tmp_path / "empty.mp3"
    empty.write_bytes(b"")
    with pytest.raises(SecurityViolationError, match="empty"):
        validate_audio_file(empty)


def test_valid_mp3_header_passes(tmp_path: Path):
    valid = tmp_path / "ok.mp3"
    valid.write_bytes(b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 64)
    validate_audio_file(valid)


def test_duration_ceiling_and_minimum():
    assert validate_audio_duration(16000 * 120, sample_rate=16000) == 120.0
    with pytest.raises(SecurityViolationError, match="too short"):
        validate_audio_duration(8000, sample_rate=16000)
    with pytest.raises(SecurityViolationError, match="exceeds safety ceiling"):
        validate_audio_duration(16000 * 6000, sample_rate=16000)


def test_sanitize_public_response_strips_raw_logits():
    raw = {
        "surah": 1,
        "score_pct": 98.5,
        "raw_logits": [[0.1, 0.9]],
        "log_probs": [-0.2, -1.5],
    }
    clean = sanitize_public_response(raw)
    assert "surah" in clean and "score_pct" in clean
    assert "raw_logits" not in clean and "log_probs" not in clean


def test_pinned_wav2vec2_revision_is_valid_sha():
    assert re.fullmatch(r"[0-9a-f]{40}", PINNED_WAV2VEC2_REVISION) is not None


def test_pinned_whisper_revision_is_valid_sha():
    assert re.fullmatch(r"[0-9a-f]{40}", PINNED_WHISPER_REVISION) is not None
