"""Full or partial Multi-Qari Real Audio Benchmark for Surah 1 + Juz 30 with checkpoint/resume."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.ai_bridge import app  # noqa: E402
from src.quran_data_loader import (  # noqa: E402
    JUZ30_CANONICAL_AYAH_COUNTS,
    QARI_REGISTRY,
    QuranRuleRepository,
    get_qari_url,
)

DATASET_ROOT = ROOT / "data" / "datasets" / "juz30_audio"
CACHE_DIR = ROOT / "data" / "audio_cache" / "benchmark"
REPORT_PATH = ROOT / "data" / "benchmark_juz30_report.json"


def _resolve_mp3(surah_id: int, ayah_id: int, qari_id: str) -> Path:
    golden = (
        DATASET_ROOT / qari_id / f"{surah_id:03d}" / f"{surah_id:03d}{ayah_id:03d}.mp3"
    )
    if golden.exists() and golden.stat().st_size > 1000:
        return golden

    out_dir = CACHE_DIR / qari_id
    out_dir.mkdir(parents=True, exist_ok=True)
    mp3_path = out_dir / f"{surah_id:03d}{ayah_id:03d}.mp3"
    if mp3_path.exists() and mp3_path.stat().st_size > 1000:
        return mp3_path

    url = get_qari_url(surah_id, ayah_id, qari_id)
    req = urllib.request.Request(url, headers={"User-Agent": "QuranAI-Benchmark/1.0"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        mp3_path.write_bytes(resp.read())
    return mp3_path


def _to_wav_16k(mp3_path: Path, qari_id: str) -> Path:
    wav_dir = CACHE_DIR / "wav16k" / qari_id
    wav_dir.mkdir(parents=True, exist_ok=True)
    wav_path = wav_dir / f"{mp3_path.stem}.wav"
    if wav_path.exists() and wav_path.stat().st_size > 1000:
        return wav_path
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return mp3_path
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(mp3_path),
            "-ar",
            "16000",
            "-ac",
            "1",
            str(wav_path),
        ],
        check=True,
    )
    return wav_path


def _parse_surahs(raw: str) -> List[int]:
    token = raw.strip().lower()
    if token == "all":
        return [1] + sorted(JUZ30_CANONICAL_AYAH_COUNTS.keys())
    if token == "juz30":
        return sorted(JUZ30_CANONICAL_AYAH_COUNTS.keys())
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


def _save_report(results: List[Dict[str, Any]]) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Real multi-Qari audio benchmark for Surah 1 + Juz 30"
    )
    parser.add_argument(
        "--surahs",
        default="juz30",
        help="'juz30' (all 37 surahs), 'all' (Fatiha + Juz 30), or comma-separated IDs (e.g. 112,108,103)",
    )
    parser.add_argument(
        "--qaris",
        default="husary,alafasy,sudais,dosari",
        help="Comma-separated Qari IDs (default: husary,alafasy,sudais,dosari)",
    )
    parser.add_argument(
        "--max-ayahs", type=int, default=0, help="Max ayahs per surah (0 = ALL ayahs)"
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from existing data/benchmark_juz30_report.json and skip completed clips",
    )
    args = parser.parse_args()

    surah_ids = _parse_surahs(args.surahs)
    qari_ids = [q.strip().lower() for q in args.qaris.split(",") if q.strip()]
    for q in qari_ids:
        if q not in QARI_REGISTRY:
            raise SystemExit(
                f"Invalid qari '{q}'. Valid: {', '.join(QARI_REGISTRY.keys())}"
            )

    results: List[Dict[str, Any]] = []
    done_keys: Set[Tuple[str, int, int]] = set()
    if args.resume and REPORT_PATH.exists():
        results = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        done_keys = {
            (r["qari_id"], int(r["surah_id"]), int(r["ayah_id"])) for r in results
        }
        print(
            f"[RESUME] Loaded {len(done_keys)} already-evaluated clips from {REPORT_PATH}"
        )

    repo = QuranRuleRepository()
    client = TestClient(app)

    print(
        f"{'QARI':<10} {'SURAH:AYAH':<11} {'MIN_DUR':<8} {'STATUS':<8} {'SCORE':<7} {'PASSED':<7}"
    )
    print("-" * 62)

    newly_tested = 0
    try:
        for qari_id in qari_ids:
            for sid in surah_ids:
                rules = repo.get_surah_rules(sid, qari_id=qari_id)
                if not rules:
                    print(f"[SKIP] Surah {sid} not found in repository.")
                    continue
                subset = rules if args.max_ayahs <= 0 else rules[: args.max_ayahs]
                for rule in subset:
                    aid = int(rule["ayah"])
                    if (qari_id, sid, aid) in done_keys:
                        continue

                    mp3 = _resolve_mp3(sid, aid, qari_id)
                    audio_file = _to_wav_16k(mp3, qari_id)
                    mime = "audio/wav" if audio_file.suffix == ".wav" else "audio/mpeg"

                    with audio_file.open("rb") as f:
                        resp = client.post(
                            "/api/v1/evaluate",
                            data={"surah_id": str(sid), "ayah_id": str(aid)},
                            files={"audio": (audio_file.name, f, mime)},
                        )

                    body = (
                        resp.json()
                        if resp.headers.get("content-type", "").startswith(
                            "application/json"
                        )
                        else {}
                    )
                    score = body.get("score_pct", body.get("score", body.get("overall_score", "-")))
                    passed = body.get("passed", "-")
                    print(
                        f"{qari_id:<10} {sid:3d}:{aid:<7} {rule.get('min_duration_sec', 0):<8} "
                        f"{resp.status_code:<8} {str(score):<7} {str(passed):<7}"
                    )
                    results.append(
                        {
                            "qari_id": qari_id,
                            "surah_id": sid,
                            "ayah_id": aid,
                            "min_duration_sec": rule.get("min_duration_sec"),
                            "status_code": resp.status_code,
                            "score": score,
                            "passed": passed,
                            "response": body,
                        }
                    )
                    done_keys.add((qari_id, sid, aid))
                    newly_tested += 1
                    if newly_tested % 10 == 0:
                        _save_report(results)
    except KeyboardInterrupt:
        print(
            "\n[PAUSED] Interrupted by user. Saving progress so you can continue with --resume..."
        )
    finally:
        _save_report(results)

    # Per-Qari summary
    by_qari: Dict[str, List[bool]] = defaultdict(list)
    for r in results:
        by_qari[r["qari_id"]].append(r.get("passed") is True)

    passed_count = sum(1 for r in results if r.get("passed") is True)
    print("-" * 62)
    for qid, flags in sorted(by_qari.items()):
        ok = sum(flags)
        pct = (ok / len(flags) * 100) if flags else 0.0
        print(f"  Qari {qid:<8} -> {ok:4d}/{len(flags):<4d} passed ({pct:5.1f}%)")
    print(
        f"[DONE] Total evaluated: {len(results)} | Passed: {passed_count}/{len(results)}"
    )
    print(f"[REPORT] Saved detailed JSON to {REPORT_PATH}")


if __name__ == "__main__":
    main()
