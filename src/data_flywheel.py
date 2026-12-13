from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
from pathlib import Path
from typing import Any


class RecitationTier(str, Enum):
    TIER1_CANDIDATE = "tier1_gold_candidate"
    TIER2_LEARNER = "tier2_real_learner"
    TIER3_NEGATIVE = "tier3_negative_control"
    ACTIVE_LEARNING = "active_learning_review"


@dataclass(frozen=True)
class RecitationTelemetryEvent:
    session_id: str
    user_hash: str
    surah: int
    ayah: int
    audio_uri: str
    overall_score: float
    assigned_tier: RecitationTier
    rule_evaluations: list[dict[str, Any]]
    preflight_metrics: dict[str, Any]
    model_version: str
    consent_for_training: bool = True
    timestamp_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_jsonl(self) -> str:
        payload = asdict(self)
        payload["assigned_tier"] = self.assigned_tier.value
        return json.dumps(payload, ensure_ascii=False)


def hash_user_id(raw_user_id: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{raw_user_id}".encode("utf-8")).hexdigest()


def route_recitation_tier(overall_score: float, preflight_passed: bool) -> RecitationTier:
    """Industry-standard automated Data Flywheel triage router."""
    if not preflight_passed or overall_score < 35.0:
        return RecitationTier.TIER3_NEGATIVE
    if overall_score >= 92.0:
        return RecitationTier.TIER1_CANDIDATE
    if overall_score >= 55.0:
        return RecitationTier.TIER2_LEARNER
    return RecitationTier.ACTIVE_LEARNING


def persist_telemetry_event(event: RecitationTelemetryEvent, lake_root: Path) -> Path:
    """Partitioned JSONL writer (local staging / S3-compatible layout)."""
    date_part = event.timestamp_utc[:10]
    out_dir = (
        lake_root
        / f"tier={event.assigned_tier.value}"
        / f"surah={event.surah:03d}"
        / f"date={date_part}"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "telemetry.jsonl"
    with out_file.open("a", encoding="utf-8") as fh:
        fh.write(event.to_jsonl() + "\n")
    return out_file
