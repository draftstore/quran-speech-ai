from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

# Pinned SHA-256 of the authentic Uthmani Quran reference text
PINNED_WAV2VEC2_MODEL_ID = "mdalaminsiam/wav2vec2-quran-reverb-v1"
PINNED_WAV2VEC2_REVISION = "fcab08b034d320bb62448592db81155267938f74"

PINNED_WHISPER_REPO_ID = "Systran/faster-whisper-small"
PINNED_WHISPER_REVISION = "536b0662742c02347bc0e980a01041f333bce120"

PINNED_UTHMANI_SHA256 = "6933e133dd56db778c801bf738848454e43648105a151e8d84d86a7cae39ec5f"

# Generous ceiling: allows full Surah Al-Baqarah (~90 mins), blocks zip-bomb/DoS files
MAX_AUDIO_BYTES = 250 * 1024 * 1024  # 250 MB
MAX_AUDIO_DURATION_SEC = 5400.0  # 90 minutes

# Valid audio file magic-byte signatures (prevents disguised executable/script uploads)
_AUDIO_SIGNATURES = (
    b"ID3",  # MP3 with ID3 tag
    b"\xff\xfb",  # MP3 frame sync
    b"\xff\xf3",  # MP3 frame sync
    b"\xff\xf2",  # MP3 frame sync
    b"RIFF",  # WAV
    b"fLaC",  # FLAC
    b"OggS",  # OGG
)


class SecurityViolationError(ValueError):
    """Raised when an audio file, reference text, or model fails security validation."""


def verify_quran_reference_integrity(
    uthmani_path: Path, expected_sha256: str = PINNED_UTHMANI_SHA256
) -> None:
    """Ensures the Uthmani Quran text has not been modified or corrupted."""
    if not uthmani_path.exists():
        raise SecurityViolationError(f"Quran reference file missing: {uthmani_path}")
    actual = hashlib.sha256(uthmani_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if actual != expected_sha256:
        raise SecurityViolationError(
            f"CRITICAL: Quran reference integrity mismatch! Expected {expected_sha256[:12]}..., got {actual[:12]}..."
        )


def validate_audio_file(
    path: Path,
    max_bytes: int = MAX_AUDIO_BYTES,
) -> None:
    """Zero-trust preflight check: size limit + magic-byte verification."""
    if not path.exists() or not path.is_file():
        raise SecurityViolationError(f"Audio file not found: {path}")

    size = path.stat().st_size
    if size == 0:
        raise SecurityViolationError("Uploaded audio file is empty (0 bytes).")
    if size > max_bytes:
        raise SecurityViolationError(
            f"Audio file too large ({size / (1024 * 1024):.1f} MB). Max allowed: {max_bytes / (1024 * 1024):.0f} MB."
        )

    with path.open("rb") as f:
        header = f.read(16)

    is_mp4_m4a = len(header) >= 8 and header[4:8] == b"ftyp"
    is_known_audio = any(header.startswith(sig) for sig in _AUDIO_SIGNATURES) or is_mp4_m4a
    if not is_known_audio:
        raise SecurityViolationError(
            "Invalid or disguised file format: magic-byte header is not a supported audio format."
        )


def validate_audio_duration(
    num_samples: int,
    sample_rate: int = 16000,
    max_duration_sec: float = MAX_AUDIO_DURATION_SEC,
) -> float:
    """Validates decoded waveform duration to prevent memory/compute DoS."""
    duration_sec = num_samples / float(sample_rate)
    if duration_sec < 1.0:
        raise SecurityViolationError("Audio too short (< 1.0s) to contain valid Quran recitation.")
    if duration_sec > max_duration_sec:
        raise SecurityViolationError(
            f"Audio duration ({duration_sec:.1f}s) exceeds safety ceiling ({max_duration_sec:.0f}s)."
        )
    return duration_sec


def sanitize_public_response(raw_result: dict[str, Any]) -> dict[str, Any]:
    """Strips internal raw logits/probabilities to prevent model extraction via API."""
    allowed_keys = {
        "surah",
        "ayah_range",
        "score_pct",
        "red_errors",
        "yellow_tips",
        "checked_phonemes",
        "model_pred",
        "errors",
        "top_flags",
    }
    return {k: v for k, v in raw_result.items() if k in allowed_keys}


def resolve_pinned_whisper_path(model_size: str = "small") -> str:
    """Returns a local snapshot path pinned to the verified Whisper commit SHA."""
    if model_size != "small":
        return model_size
    from huggingface_hub import snapshot_download

    return snapshot_download(
        repo_id=PINNED_WHISPER_REPO_ID,
        revision=PINNED_WHISPER_REVISION,
    )
