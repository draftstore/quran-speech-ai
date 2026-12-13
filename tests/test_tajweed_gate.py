from __future__ import annotations

import json
from pathlib import Path

from src.data_flywheel import RecitationTier, route_recitation_tier
from src.tajweed_gate import (
    extract_tafkheem_tarqeeq_rules,
    run_tajweed_quality_gate,
)


def test_tafkheem_tarqeeq_and_istila_extraction() -> None:
    words = ["بِسْمِ", "ٱللَّهِ", "ٱلرَّحْمَـٰنِ", "ٱلرَّحِيمِ", "صِرَٰطَ"]
    rules = extract_tafkheem_tarqeeq_rules(surah=1, ayah=1, words=words)
    rule_ids = {r.rule_id for r in rules}

    assert "TARQEEQ_LAM_ALLAH" in rule_ids
    assert "TAFKHEEM_RA" in rule_ids
    assert "ISTILA_HEAVY" in rule_ids


def test_flywheel_tier_routing() -> None:
    assert route_recitation_tier(94.5, preflight_passed=True) == RecitationTier.TIER1_CANDIDATE
    assert route_recitation_tier(74.38, preflight_passed=True) == RecitationTier.TIER2_LEARNER
    assert route_recitation_tier(11.4, preflight_passed=True) == RecitationTier.TIER3_NEGATIVE
    assert route_recitation_tier(99.0, preflight_passed=False) == RecitationTier.TIER3_NEGATIVE


def test_corrupt_audio_fails_preflight_gracefully(tmp_path: Path) -> None:
    bad_file = tmp_path / "corrupt.mp3"
    bad_file.write_bytes(b"not-a-valid-audio-header")

    result = run_tajweed_quality_gate(
        audio_path=bad_file,
        surah=1,
        ayah=1,
        uthmani_text="بِسْمِ ٱللَّهِ ٱلرَّحْمَـٰنِ ٱلرَّحِيمِ",
        phonetic_score=95.0,
        session_id="sess_corrupt_01",
        raw_user_id="user_01",
        lake_root=tmp_path / "lake",
    )

    assert result.passed_preflight is False
    assert result.assigned_tier == RecitationTier.TIER3_NEGATIVE
    assert result.error is not None
    assert len(result.grammar_rules) > 0


def test_valid_audio_persists_partitioned_telemetry(tmp_path: Path) -> None:
    sample_audio = Path(r"D:\QuranAI\audio_cache\qari\fatiha_ayah_1.mp3")
    if not sample_audio.exists():
        return

    lake_dir = tmp_path / "lake"
    result = run_tajweed_quality_gate(
        audio_path=sample_audio,
        surah=1,
        ayah=1,
        uthmani_text="بِسْمِ ٱللَّهِ ٱلرَّحْمَـٰنِ ٱلرَّحِيمِ",
        phonetic_score=93.3,
        session_id="sess_qari_01",
        raw_user_id="qari_husary",
        lake_root=lake_dir,
        enable_denoise=False,
    )

    assert result.passed_preflight is True
    assert result.assigned_tier == RecitationTier.TIER1_CANDIDATE
    assert result.telemetry_path is not None

    saved_file = Path(result.telemetry_path)
    assert saved_file.exists()
    record = json.loads(saved_file.read_text(encoding="utf-8").splitlines()[0])
    assert record["assigned_tier"] == "tier1_gold_candidate"
    assert record["overall_score"] == 93.3
