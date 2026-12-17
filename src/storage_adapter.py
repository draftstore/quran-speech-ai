from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any

from src.data_flywheel import (
    RecitationTelemetryEvent,
    RecitationTier,
    hash_user_id,
    persist_telemetry_event,
    route_recitation_tier,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CaptureResult:
    stored: bool
    reason: str
    audio_uri: str | None = None
    telemetry_path: str | None = None
    assigned_tier: str | None = None
    deduplicated: bool = False


def compute_audio_sha256(audio_bytes: bytes) -> str:
    return hashlib.sha256(audio_bytes).hexdigest()


def should_sample_low_quality(audio_hash: str, sample_rate_percent: int = 5) -> bool:
    """Deterministic stateless sampling (default 5%) for spam/junk audio."""
    bucket = int(audio_hash[:8], 16) % 100
    return bucket < sample_rate_percent


def compress_to_opus(audio_bytes: bytes, input_suffix: str = ".mp3") -> tuple[bytes, str]:
    """Compress raw audio to 24kbps mono Opus via ffmpeg (~10x smaller). Falls back safely."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=input_suffix) as src_tmp:
        src_tmp.write(audio_bytes)
        src_path = Path(src_tmp.name)

    dst_path = src_path.with_suffix(".opus")
    try:
        cmd = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(src_path),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "libopus",
            "-b:a",
            "24k",
            str(dst_path),
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=15, check=False)
        if res.returncode == 0 and dst_path.exists() and dst_path.stat().st_size > 0:
            return dst_path.read_bytes(), ".opus"
    except Exception as exc:  # noqa: BLE001
        logger.warning("Opus compression skipped (fallback to raw): %s", exc)
    finally:
        src_path.unlink(missing_ok=True)
        dst_path.unlink(missing_ok=True)

    return audio_bytes, input_suffix


def _save_audio_bytes(
    audio_bytes: bytes,
    rel_key: str,
    lake_root: Path,
    backend: str,
) -> tuple[str, bool]:
    """Persist audio to local lake or Cloudflare R2/S3 (AES-256). Returns (uri, deduplicated)."""
    if backend == "r2":
        import boto3

        bucket = os.environ["R2_BUCKET_NAME"]
        client = boto3.client(
            "s3",
            endpoint_url=os.environ["R2_ENDPOINT_URL"],
            aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        )
        client.put_object(
            Bucket=bucket,
            Key=rel_key,
            Body=audio_bytes,
            ServerSideEncryption="AES256",
        )
        return f"s3://{bucket}/{rel_key}", False

    out_path = lake_root / rel_key
    if out_path.exists():
        return str(out_path), True

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(audio_bytes)
    return str(out_path), False


def capture_recitation_async(
    audio_bytes: bytes,
    input_suffix: str,
    surah: int,
    ayah: int,
    overall_score: float,
    rule_evaluations: list[dict[str, Any]],
    session_id: str,
    raw_user_id: str = "anonymous",
    consent_for_training: bool = True,
    lake_root: Path | None = None,
    storage_backend: str | None = None,
    enable_opus: bool = True,
) -> CaptureResult:
    """Background Data Flywheel task: Compress -> Deduplicate -> Sample -> Persist."""
    try:
        if not consent_for_training:
            return CaptureResult(stored=False, reason="no_user_consent")

        root = lake_root or Path(os.getenv("DATA_LAKE_ROOT", "data_lake"))
        backend = (storage_backend or os.getenv("STORAGE_BACKEND", "local")).lower()
        salt = os.getenv("USER_HASH_SALT", "quran-ai-prod-v1")

        audio_hash = compute_audio_sha256(audio_bytes)
        assigned_tier = route_recitation_tier(overall_score=overall_score, preflight_passed=True)

        # Anti-abuse: sample only 5% of junk/very-low-score audio
        if assigned_tier == RecitationTier.TIER3_NEGATIVE and overall_score < 15.0:
            if not should_sample_low_quality(audio_hash, sample_rate_percent=5):
                return CaptureResult(
                    stored=False,
                    reason="smart_sampled_out",
                    assigned_tier=assigned_tier.value,
                )

        payload_bytes, ext = (
            compress_to_opus(audio_bytes, input_suffix=input_suffix)
            if enable_opus
            else (audio_bytes, input_suffix)
        )

        # Content-addressed key prevents duplicate audio storage from spam retries
        rel_key = (
            f"audio/tier={assigned_tier.value}/surah={surah:03d}/"
            f"ayah={ayah:03d}/{audio_hash[:16]}{ext}"
        )
        audio_uri, deduplicated = _save_audio_bytes(
            audio_bytes=payload_bytes,
            rel_key=rel_key,
            lake_root=root,
            backend=backend,
        )

        event = RecitationTelemetryEvent(
            session_id=session_id,
            user_hash=hash_user_id(raw_user_id, salt=salt),
            surah=surah,
            ayah=ayah,
            audio_uri=audio_uri,
            overall_score=overall_score,
            assigned_tier=assigned_tier,
            rule_evaluations=rule_evaluations,
            preflight_metrics={
                "audio_sha256": audio_hash,
                "stored_bytes": len(payload_bytes),
                "compressed_ext": ext,
                "deduplicated": deduplicated,
            },
            model_version="mdalaminsiam/wav2vec2-quran-reverb-v1",
            consent_for_training=consent_for_training,
        )
        saved_telemetry = persist_telemetry_event(event, lake_root=root)

        return CaptureResult(
            stored=True,
            reason="persisted",
            audio_uri=audio_uri,
            telemetry_path=str(saved_telemetry),
            assigned_tier=assigned_tier.value,
            deduplicated=deduplicated,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Async flywheel capture failed safely: %s", exc)
        return CaptureResult(stored=False, reason=f"error:{exc}")


def get_telemetry_summary(lake_root: Path | None = None, recent_limit: int = 10) -> dict[str, Any]:
    """Aggregate live dashboard stats from partitioned JSONL telemetry."""
    root = lake_root or Path(os.getenv("DATA_LAKE_ROOT", "data_lake"))
    tier_counts: Counter[str] = Counter()
    total_sessions = 0
    recent_events: list[dict[str, Any]] = []

    if root.exists():
        for jsonl_file in sorted(root.rglob("telemetry.jsonl")):
            for line in jsonl_file.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                record = json.loads(line)
                total_sessions += 1
                tier_counts[record.get("assigned_tier", "unknown")] += 1
                recent_events.append(
                    {
                        "session_id": record.get("session_id"),
                        "surah": record.get("surah"),
                        "ayah": record.get("ayah"),
                        "overall_score": record.get("overall_score"),
                        "assigned_tier": record.get("assigned_tier"),
                        "timestamp_utc": record.get("timestamp_utc"),
                    }
                )

    recent_events.sort(key=lambda item: item.get("timestamp_utc") or "", reverse=True)
    return {
        "lake_root": str(root),
        "storage_backend": os.getenv("STORAGE_BACKEND", "local"),
        "total_sessions": total_sessions,
        "tier_counts": dict(tier_counts),
        "recent_sessions": recent_events[:recent_limit],
    }
