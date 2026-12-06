"""Multi-threaded Golden Dataset downloader & duration calibrator for Surah 1 + Juz 30 (4 Qaris)."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.quran_data_loader import (
    QARI_REGISTRY,
    QuranRuleRepository,
    get_qari_url,
)  # noqa: E402

DATASET_ROOT = ROOT / "data" / "datasets" / "juz30_audio"
MANIFEST_PATH = DATASET_ROOT / "manifest.json"
JUZ30_RULES_PATH = ROOT / "data" / "juz30_rules.json"


def _probe_duration_sec(audio_path: Path) -> Optional[float]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        out = subprocess.check_output(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=10,
        ).strip()
        return round(float(out), 3) if out else None
    except Exception:
        return None


def _download_one(task: Tuple[str, int, int]) -> Dict[str, Any]:
    qari_id, surah_id, ayah_id = task
    out_dir = DATASET_ROOT / qari_id / f"{surah_id:03d}"
    out_dir.mkdir(parents=True, exist_ok=True)
    mp3_path = out_dir / f"{surah_id:03d}{ayah_id:03d}.mp3"
    url = get_qari_url(surah_id, ayah_id, qari_id)

    status = "cached"
    if not mp3_path.exists() or mp3_path.stat().st_size < 1000:
        last_err: Optional[Exception] = None
        for attempt in range(1, 4):
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "QuranAI-DatasetBuilder/1.0"}
                )
                with urllib.request.urlopen(req, timeout=25) as resp:
                    payload = resp.read()
                if len(payload) < 1000:
                    raise RuntimeError(
                        f"Audio payload too small ({len(payload)} bytes)"
                    )
                mp3_path.write_bytes(payload)
                status = "downloaded"
                break
            except Exception as exc:
                last_err = exc
                time.sleep(0.7 * attempt)
        else:
            return {
                "qari_id": qari_id,
                "surah_id": surah_id,
                "ayah_id": ayah_id,
                "status": "failed",
                "error": str(last_err),
            }

    return {
        "qari_id": qari_id,
        "surah_id": surah_id,
        "ayah_id": ayah_id,
        "status": status,
        "path": str(mp3_path.relative_to(ROOT)).replace("\\", "/"),
        "bytes": mp3_path.stat().st_size,
        "duration_sec": _probe_duration_sec(mp3_path),
    }


def _calibrate_juz30_rules(records: List[Dict[str, Any]]) -> int:
    if not JUZ30_RULES_PATH.exists():
        return 0
    durations_by_ayah: Dict[Tuple[int, int], List[float]] = {}
    for rec in records:
        dur = rec.get("duration_sec")
        if isinstance(dur, (int, float)) and dur > 0:
            key = (int(rec["surah_id"]), int(rec["ayah_id"]))
            durations_by_ayah.setdefault(key, []).append(float(dur))

    raw = json.loads(JUZ30_RULES_PATH.read_text(encoding="utf-8"))
    updated = 0
    for s_key, ayahs in raw.get("surahs", {}).items():
        sid = int(s_key)
        for rule in ayahs:
            aid = int(rule["ayah"])
            durs = durations_by_ayah.get((sid, aid))
            if not durs:
                continue
            fastest = min(durs)
            # Allow 28% margin faster than the fastest Qari (Sudais), floor at 1.0s
            rule["min_duration_sec"] = round(max(1.0, fastest * 0.72), 2)
            rule["qari_durations_sec"] = {
                "min": round(min(durs), 2),
                "max": round(max(durs), 2),
            }
            updated += 1

    raw["calibrated_at"] = datetime.now(timezone.utc).isoformat()
    JUZ30_RULES_PATH.write_text(
        json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return updated


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download 4-Qari Golden Audio Dataset for Surah 1 + Juz 30"
    )
    parser.add_argument(
        "--qaris",
        default="husary,alafasy,sudais,dosari",
        help="Comma-separated Qari IDs (default: husary,alafasy,sudais,dosari)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help="Concurrent download threads (default: 8)",
    )
    parser.add_argument(
        "--calibrate",
        action="store_true",
        help="Calibrate min_duration_sec in data/juz30_rules.json from real Qari audio durations",
    )
    args = parser.parse_args()

    qari_ids = [q.strip().lower() for q in args.qaris.split(",") if q.strip()]
    for q in qari_ids:
        if q not in QARI_REGISTRY:
            raise SystemExit(
                f"Invalid qari '{q}'. Valid: {', '.join(QARI_REGISTRY.keys())}"
            )

    repo = QuranRuleRepository()
    tasks: List[Tuple[str, int, int]] = []
    for surah_meta in repo.list_surahs():
        sid = int(surah_meta["surah_id"])
        rules = repo.get_surah_rules(sid) or []
        for rule in rules:
            aid = int(rule["ayah"])
            for qid in qari_ids:
                tasks.append((qid, sid, aid))

    print(
        f"==> Preparing Golden Dataset: {len(tasks)} audio clips across {len(qari_ids)} Qaris..."
    )
    records: List[Dict[str, Any]] = []
    failed = 0
    done = 0

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(_download_one, t) for t in tasks]
        for fut in as_completed(futures):
            rec = fut.result()
            records.append(rec)
            done += 1
            if rec["status"] == "failed":
                failed += 1
            if done % 100 == 0 or done == len(tasks):
                print(f"  Progress: {done}/{len(tasks)} (failed: {failed})")

    records.sort(key=lambda r: (r["qari_id"], r["surah_id"], r["ayah_id"]))
    manifest = {
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "qaris": qari_ids,
        "total_clips": len(records),
        "failed_clips": failed,
        "clips": records,
    }
    DATASET_ROOT.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[DONE] Manifest saved to {MANIFEST_PATH} (failed: {failed})")

    if args.calibrate:
        count = _calibrate_juz30_rules(records)
        print(
            f"[CALIBRATED] Updated min_duration_sec for {count} Juz 30 ayahs from real Qari durations."
        )


if __name__ == "__main__":
    main()
