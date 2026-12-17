from __future__ import annotations

import csv
import json
from pathlib import Path

from scripts.ingest_tier2 import ingest_tier2_inbox


def test_ingest_tier2_inbox_adds_and_deduplicates_by_sha256(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    tier2 = tmp_path / "tier2"
    inbox.mkdir()

    sample_bytes = b"fake-mp3-audio-payload-for-student-01"
    (inbox / "student_surah_79.mp3").write_bytes(sample_bytes)

    res1 = ingest_tier2_inbox(inbox_dir=inbox, tier2_dir=tier2, default_surah=78)
    assert res1 == {"added": 1, "skipped_dup": 0}

    manifest = json.loads((tier2 / "tier2_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["files"]) == 1
    assert manifest["files"][0]["sample_id"] == "spk01_s079_full"
    assert (tier2 / "audio" / "spk01_s079_full.mp3").exists()

    with (tier2 / "ground_truth.csv").open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 1
    assert rows[0]["error_ayahs"] == "PENDING_LABEL"
    assert rows[0]["surah"] == "79"

    # Re-drop exact duplicate bytes under a different filename -> must skip
    (inbox / "duplicate_copy.mp3").write_bytes(sample_bytes)
    res2 = ingest_tier2_inbox(inbox_dir=inbox, tier2_dir=tier2, default_surah=78)
    assert res2 == {"added": 0, "skipped_dup": 1}
