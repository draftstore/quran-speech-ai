from __future__ import annotations

import csv
import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from src.ingestion.models import slugify

PASS_THRESHOLD = 70.0

CSV_HEADERS = [
    "timestamp",
    "qari_slot",
    "mode",
    "sample_label",
    "cohort_id",
    "user_id",
    "surah",
    "ayah",
    "tier1_score",
    "verdict",
    "pace",
    "t_short_sec",
    "latency_ms",
]


@dataclass(frozen=True)
class LocalReciterProfile:
    qari_slot: str
    reciter_id: str
    reciter_name: str
    reciter_slug: str
    cohort_id: str
    user_id: str
    sample_label: str
    folder: Path
    surah_files: dict[int, Path]


def _extract_surah_num(filename: str) -> int | None:
    match = re.match(r"^(\d{1,3})[_-]", filename)
    if not match:
        return None
    num = int(match.group(1))
    return num if 1 <= num <= 114 else None


def discover_local_reciters(
    reciters_root: Path,
    max_slots: int = 4,
) -> list[LocalReciterProfile]:
    """Scan local reciter folders and map them to Qari 1..N with clean cohort/user IDs."""
    if not reciters_root.exists():
        raise FileNotFoundError(f"Reciters directory not found: {reciters_root}")

    profiles: list[LocalReciterProfile] = []
    subdirs = sorted(p for p in reciters_root.iterdir() if p.is_dir())

    for idx, folder in enumerate(subdirs[:max_slots], start=1):
        manifest_path = folder / "manifest.json"
        reciter_id = folder.name.split("_", 1)[0]
        reciter_name = folder.name
        reciter_slug = slugify(folder.name)

        if manifest_path.exists():
            try:
                m = json.loads(manifest_path.read_text(encoding="utf-8"))
                reciter_id = str(m.get("reciter_id", reciter_id))
                reciter_name = str(m.get("reciter_name", reciter_name))
                reciter_slug = str(m.get("reciter_slug", slugify(reciter_name)))
            except Exception:
                pass

        surah_files: dict[int, Path] = {}
        for audio_file in sorted(folder.glob("*.mp3")):
            s_num = _extract_surah_num(audio_file.name)
            if s_num is not None:
                surah_files[s_num] = audio_file

        if not surah_files:
            continue

        padded_id = reciter_id.zfill(3) if reciter_id.isdigit() else slugify(reciter_id)
        profiles.append(
            LocalReciterProfile(
                qari_slot=f"Qari {idx}",
                reciter_id=reciter_id,
                reciter_name=reciter_name,
                reciter_slug=reciter_slug,
                cohort_id=f"tier1_ref_{reciter_slug}",
                user_id=f"tier1_qari_{padded_id}_{reciter_slug}",
                sample_label=f"Reference Qari {reciter_name} Benchmark",
                folder=folder,
                surah_files=surah_files,
            )
        )

    return profiles


def _load_checkpoint(path: Path) -> set[str]:
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return set(data.get("completed_keys", []))
    except Exception:
        return set()


def _save_checkpoint(path: Path, completed: set[str]) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(
            {
                "updated_at_utc": datetime.now(timezone.utc).isoformat(),
                "completed_count": len(completed),
                "completed_keys": sorted(completed),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    tmp.replace(path)


def _append_csv_rows(csv_path: Path, rows: list[dict[str, Any]]) -> None:
    write_header = not csv_path.exists() or csv_path.stat().st_size == 0
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


def _log_dead_letter(path: Path, record: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _evaluate_with_retry(
    api_base: str,
    profile: LocalReciterProfile,
    surah: int,
    audio_path: Path,
    consent_for_training: bool,
    max_retries: int = 3,
    timeout_sec: int = 300,
) -> tuple[dict[str, Any], int]:
    endpoint = f"{api_base.rstrip('/')}/v1/evaluate/surah"
    last_err: Exception | None = None

    for attempt in range(1, max_retries + 1):
        t0 = time.perf_counter()
        try:
            with audio_path.open("rb") as af:
                resp = requests.post(
                    endpoint,
                    data={
                        "surah": str(surah),
                        "start_ayah": "1",
                        "user_id": profile.user_id,
                        "consent_for_training": "true" if consent_for_training else "false",
                    },
                    files={"audio": (audio_path.name, af, "audio/mpeg")},
                    timeout=timeout_sec,
                )
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            if resp.status_code == 200:
                return resp.json(), elapsed_ms
            last_err = RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
        except Exception as exc:
            last_err = exc

        if attempt < max_retries:
            backoff = 2.0 * (2 ** (attempt - 1))
            time.sleep(backoff)

    raise RuntimeError(f"Failed after {max_retries} attempts: {last_err}")


def run_surah_first_schedule(
    reciters_root: Path,
    output_dir: Path,
    api_base: str = "http://127.0.0.1:8000",
    start_surah: int = 78,
    end_surah: int = 114,
    max_slots: int = 4,
    consent_for_training: bool = False,
    reset_checkpoint: bool = False,
    max_retries: int = 3,
) -> dict[str, Any]:
    """
    Execute Surah-first -> Qari 1..4 evaluation schedule with checkpoint/resume
    and dead-letter fallback so overnight runs never crash.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = output_dir / "checkpoint.json"
    master_csv = output_dir / "quranai_tier1_scheduled_audit.csv"
    dead_letter_path = output_dir / "failed_jobs.jsonl"

    if reset_checkpoint:
        checkpoint_path.unlink(missing_ok=True)

    completed = _load_checkpoint(checkpoint_path)
    profiles = discover_local_reciters(reciters_root, max_slots=max_slots)
    if not profiles:
        raise RuntimeError(f"No reciter folders with MP3 files found in {reciters_root}")

    stats = {"completed_jobs": 0, "skipped_jobs": 0, "failed_jobs": 0, "ayah_rows_written": 0}

    for surah in range(start_surah, end_surah + 1):
        for profile in profiles:
            audio_path = profile.surah_files.get(surah)
            if audio_path is None:
                continue

            job_key = f"s{surah:03d}|{profile.qari_slot}|{profile.reciter_id}"
            if job_key in completed:
                stats["skipped_jobs"] += 1
                continue

            print(
                f"[Surah {surah:03d}] {profile.qari_slot} | {profile.reciter_name} "
                f"({profile.cohort_id}) -> evaluating..."
            )
            try:
                payload, total_ms = _evaluate_with_retry(
                    api_base=api_base,
                    profile=profile,
                    surah=surah,
                    audio_path=audio_path,
                    consent_for_training=consent_for_training,
                    max_retries=max_retries,
                )
                results = payload.get("results", [])
                per_ayah_ms = max(1, total_ms // max(len(results), 1))
                now_iso = datetime.now(timezone.utc).isoformat()

                rows: list[dict[str, Any]] = []
                for item in results:
                    score = float(
                        item.get(
                            "session_score",
                            item.get(
                                "overall_score",
                                item.get("score", payload.get("average_score", 0.0)),
                            ),
                        )
                    )
                    rows.append(
                        {
                            "timestamp": now_iso,
                            "qari_slot": profile.qari_slot,
                            "mode": "surah_range",
                            "sample_label": profile.sample_label,
                            "cohort_id": profile.cohort_id,
                            "user_id": profile.user_id,
                            "surah": surah,
                            "ayah": item.get("ayah", 0),
                            "tier1_score": round(score, 2),
                            "verdict": "PASSED" if score >= PASS_THRESHOLD else "NEEDS_REVIEW",
                            "pace": item.get("recitation_pace", "UNKNOWN"),
                            "t_short_sec": item.get("estimated_t_short_sec", ""),
                            "latency_ms": per_ayah_ms,
                        }
                    )

                if rows:
                    _append_csv_rows(master_csv, rows)
                    stats["ayah_rows_written"] += len(rows)

                completed.add(job_key)
                _save_checkpoint(checkpoint_path, completed)
                stats["completed_jobs"] += 1
                print(
                    f"    OK -> avg={payload.get('average_score', 0)}% | "
                    f"ayahs={len(rows)} | {total_ms}ms"
                )
            except Exception as exc:
                stats["failed_jobs"] += 1
                _log_dead_letter(
                    dead_letter_path,
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "job_key": job_key,
                        "surah": surah,
                        "qari_slot": profile.qari_slot,
                        "cohort_id": profile.cohort_id,
                        "user_id": profile.user_id,
                        "audio_file": str(audio_path),
                        "error": str(exc),
                    },
                )
                print(f"    FALLBACK LOGGED -> {exc}")

    return stats
