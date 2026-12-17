from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

from scripts.ingest_and_eval_tier1 import (
    MODEL_ID,
    detect_surah_from_audio,
    detect_surah_from_filename,
    make_ascii_slug,
)

AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def next_speaker_num(existing_ids: set[str]) -> int:
    nums = []
    for sid in existing_ids:
        m = re.match(r"^spk(\d+)$", sid.strip().lower())
        if m:
            nums.append(int(m.group(1)))
    return max(nums, default=0) + 1


def _load_acoustic_detector(root: Path) -> tuple[Any, Any, Any, str]:
    import torch
    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

    from src.tajweed_grammar_mapper import parse_uthmani_verses

    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(MODEL_ID)
    model = Wav2Vec2ForCTC.from_pretrained(MODEL_ID).to(device).eval()
    verses = parse_uthmani_verses(
        root / "data" / "reference" / "quran-uthmani.txt", juz30_only=True
    )
    return verses, model, processor, device


def ingest_tier2_inbox(
    inbox_dir: Path = Path("data/tier2_learner/inbox"),
    tier2_dir: Path = Path("data/tier2_learner"),
    surah_override: int | None = None,
    speaker_id: str | None = None,
    scope: str = "full_surah",
    include_bismillah: bool = False,
    limit: int = 0,
) -> dict[str, int]:
    inbox_dir.mkdir(parents=True, exist_ok=True)
    audio_dir = tier2_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = tier2_dir / "tier2_manifest.json"
    csv_path = tier2_dir / "ground_truth.csv"

    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {"dataset": "tier2_learner", "files": []}

    existing_hashes = {
        str(e.get("sha256", "")).lower() for e in manifest.get("files", []) if e.get("sha256")
    }
    existing_speakers = {str(e.get("speaker_id", "")) for e in manifest.get("files", [])}
    existing_samples = {str(e.get("sample_id", "")) for e in manifest.get("files", [])}

    csv_rows: list[dict[str, str]] = []
    fieldnames = [
        "sample_id",
        "speaker_id",
        "filename",
        "surah",
        "scope",
        "ayah",
        "include_bismillah",
        "error_ayahs",
        "notes",
    ]
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            csv_rows = list(reader)
            if reader.fieldnames:
                fieldnames = list(reader.fieldnames)

    inbox_files = sorted(
        p for p in inbox_dir.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS
    )
    if limit > 0:
        inbox_files = inbox_files[:limit]

    if not inbox_files:
        print(f"[INFO] No audio files found in {inbox_dir}. Drop .mp3/.m4a/.wav files there.")
        return {"added": 0, "skipped_dup": 0}

    added = 0
    skipped_dup = 0
    spk_counter = next_speaker_num(existing_speakers)
    acoustic_ctx: tuple[Any, Any, Any, str] | None = None

    for idx, src in enumerate(inbox_files, start=1):
        print(f"[{idx}/{len(inbox_files)}] Processing: {src.name}", flush=True)
        file_hash = sha256_file(src)
        if file_hash in existing_hashes:
            print(f"  -> [SKIP-DUP] {src.name} (already registered via SHA-256)", flush=True)
            skipped_dup += 1
            continue

        surah = surah_override or detect_surah_from_filename(src.name)
        detect_src = "manual/filename"
        if surah is None:
            import numpy as np

            from src.audio_preflight import inspect_and_load_audio

            if acoustic_ctx is None:
                acoustic_ctx = _load_acoustic_detector(Path(".").resolve())
            verses, model, processor, device = acoustic_ctx
            lr = inspect_and_load_audio(src, target_sr=16000)
            wav_full = np.asarray(lr.waveform, dtype=np.float32)
            surah = detect_surah_from_audio(wav_full, verses, model, processor, device)
            detect_src = "acoustic-AI"

        spk = speaker_id if speaker_id else f"spk{spk_counter:02d}"
        if not speaker_id:
            spk_counter += 1

        slug = make_ascii_slug(src.stem)
        base_sample = f"{spk}_s{surah:03d}_{'full' if scope == 'full_surah' else 'ayah'}"
        sample_id = base_sample
        suffix_idx = 2
        while sample_id in existing_samples:
            sample_id = f"{base_sample}_{suffix_idx}"
            suffix_idx += 1

        surah_dir = audio_dir / f"s{surah:03d}"
        surah_dir.mkdir(parents=True, exist_ok=True)
        dest_name = f"s{surah:03d}/{sample_id}_{slug}{src.suffix.lower()}"
        dest_path = audio_dir / dest_name
        shutil.move(str(src), str(dest_path))

        size_bytes = dest_path.stat().st_size
        manifest.setdefault("files", []).append(
            {
                "sample_id": sample_id,
                "speaker_id": spk,
                "filename": dest_name,
                "size_bytes": size_bytes,
                "sha256": file_hash,
            }
        )
        csv_rows.append(
            {
                "sample_id": sample_id,
                "speaker_id": spk,
                "filename": dest_name,
                "surah": str(surah),
                "scope": scope,
                "ayah": "0",
                "include_bismillah": "true" if include_bismillah else "false",
                "error_ayahs": "PENDING_LABEL",
                "notes": f"Ingested ({detect_src}) from {src.name}; awaiting teacher labels",
            }
        )
        existing_hashes.add(file_hash)
        existing_samples.add(sample_id)
        added += 1

        # Crash-safe immediate save after each file (just like Tier-1)
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        with csv_path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(csv_rows)

        print(
            f"  -> Detected Surah {surah} ({detect_src}) | Moved -> audio/{dest_name}",
            flush=True,
        )

    print(
        f"\n=== TIER-2 INGEST SUMMARY ===\n"
        f"  Added       : {added}\n"
        f"  Skipped Dup : {skipped_dup}\n"
        f"  Total Files : {len(manifest.get('files', []))}\n"
        f"  Next Step   : Label 'PENDING_LABEL' rows in {csv_path}, then run sync_hf.ps1 -Tier tier2_learner -Upload"
    )
    return {"added": added, "skipped_dup": skipped_dup}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Zero-Touch Tier-2 Auto-Detect, Rename, Dedup & Manifest Ingestion"
    )
    parser.add_argument("--inbox", type=Path, default=Path("data/tier2_learner/inbox"))
    parser.add_argument("--tier2-dir", type=Path, default=Path("data/tier2_learner"))
    parser.add_argument(
        "--surah",
        type=int,
        default=None,
        help="Optional override Surah number; auto-detected (filename + acoustic-AI) if omitted",
    )
    parser.add_argument("--speaker-id", type=str, default=None)
    parser.add_argument("--scope", choices=["full_surah", "single_ayah"], default="full_surah")
    parser.add_argument("--include-bismillah", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    ingest_tier2_inbox(
        inbox_dir=args.inbox,
        tier2_dir=args.tier2_dir,
        surah_override=args.surah,
        speaker_id=args.speaker_id,
        scope=args.scope,
        include_bismillah=args.include_bismillah,
        limit=args.limit,
    )


if __name__ == "__main__":
    main()
