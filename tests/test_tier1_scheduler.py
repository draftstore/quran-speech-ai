from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ingestion import scheduler


def test_discover_and_surah_first_order_with_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    rec_root = tmp_path / "reciters"
    for rid, name in [("4", "Abu Bakr al-Shatri"), ("160", "Sa`ud ash-Shuraym")]:
        d = rec_root / f"{rid.zfill(3)}_{name.lower().replace(' ', '-')}"
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(
            json.dumps({"reciter_id": rid, "reciter_name": name}),
            encoding="utf-8",
        )
        (d / "078_an-naba.mp3").write_bytes(b"ID3" + b"0" * 2048)
        (d / "079_an-naziat.mp3").write_bytes(b"ID3" + b"0" * 2048)

    call_order: list[tuple[int, str, str, str]] = []

    def _fake_eval(
        api_base: str,
        profile: scheduler.LocalReciterProfile,
        surah: int,
        audio_path: Path,
        consent_for_training: bool,
        max_retries: int = 3,
        timeout_sec: int = 300,
    ) -> tuple[dict, int]:
        call_order.append((surah, profile.qari_slot, profile.cohort_id, profile.user_id))
        if surah == 79 and profile.qari_slot == "Qari 1":
            raise RuntimeError("Simulated transient server failure")
        return (
            {
                "average_score": 88.5,
                "results": [
                    {
                        "ayah": 1,
                        "session_score": 88.5,
                        "recitation_pace": "SLOW_TARTIL",
                        "estimated_t_short_sec": 0.14,
                    }
                ],
            },
            120,
        )

    monkeypatch.setattr(scheduler, "_evaluate_with_retry", _fake_eval)

    out_dir = tmp_path / "reports"
    stats = scheduler.run_surah_first_schedule(
        reciters_root=rec_root,
        output_dir=out_dir,
        start_surah=78,
        end_surah=79,
    )

    # Surah 78 runs Qari 1 then Qari 2, before Surah 79 runs Qari 1 then Qari 2
    assert [(s, q) for s, q, _, _ in call_order] == [
        (78, "Qari 1"),
        (78, "Qari 2"),
        (79, "Qari 1"),
        (79, "Qari 2"),
    ]
    assert call_order[0][2].startswith("tier1_ref_")
    assert call_order[0][3].startswith("tier1_qari_")
    assert stats["completed_jobs"] == 3
    assert stats["failed_jobs"] == 1
    assert (out_dir / "failed_jobs.jsonl").exists()
    assert (out_dir / "quranai_tier1_scheduled_audit.csv").exists()

    # Re-running resumes and skips the 3 already-completed jobs
    stats2 = scheduler.run_surah_first_schedule(
        reciters_root=rec_root,
        output_dir=out_dir,
        start_surah=78,
        end_surah=79,
    )
    assert stats2["skipped_jobs"] == 3
