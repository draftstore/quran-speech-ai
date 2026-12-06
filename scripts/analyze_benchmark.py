"""Analyze benchmark_juz30_report.json into executive KPIs and an actionable failure triage CSV."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT = ROOT / "data" / "benchmark_juz30_report.json"
DEFAULT_OUT_DIR = ROOT / "reports" / "juz30_eval"


def _to_float(val: Any) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return 0.0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate MLOps KPI summary and failure triage CSV"
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=DEFAULT_REPORT,
        help="Path to benchmark JSON report",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for artifacts",
    )
    args = parser.parse_args()

    if not args.report.exists():
        raise SystemExit(f"Benchmark report not found: {args.report}")

    records: List[Dict[str, Any]] = json.loads(args.report.read_text(encoding="utf-8"))
    if not records:
        raise SystemExit("Benchmark report is empty.")

    args.out_dir.mkdir(parents=True, exist_ok=True)

    by_qari: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_surah: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    failures: List[Dict[str, Any]] = []

    for rec in records:
        qid = str(rec.get("qari_id", "unknown"))
        sid = int(rec.get("surah_id", 0))
        by_qari[qid].append(rec)
        by_surah[sid].append(rec)

        if rec.get("passed") is not True or int(rec.get("status_code", 0)) != 200:
            resp = rec.get("response") or {}
            failures.append(
                {
                    "qari_id": qid,
                    "surah_id": sid,
                    "ayah_id": int(rec.get("ayah_id", 0)),
                    "status_code": rec.get("status_code"),
                    "score": _to_float(rec.get("score_pct", rec.get("score"))),
                    "min_duration_sec": rec.get("min_duration_sec"),
                    "feedback_or_detail": resp.get("feedback_bn")
                    or resp.get("detail")
                    or "",
                }
            )

    qari_kpis: Dict[str, Dict[str, Any]] = {}
    for qid, items in sorted(by_qari.items()):
        passed = sum(1 for x in items if x.get("passed") is True)
        avg_score = round(sum(_to_float(x.get("score_pct", x.get("score"))) for x in items) / len(items), 2)
        qari_kpis[qid] = {
            "total": len(items),
            "passed": passed,
            "failed": len(items) - passed,
            "pass_rate_pct": round((passed / len(items)) * 100, 2),
            "avg_score": avg_score,
        }

    surah_kpis: List[Dict[str, Any]] = []
    for sid, items in sorted(by_surah.items()):
        passed = sum(1 for x in items if x.get("passed") is True)
        surah_kpis.append(
            {
                "surah_id": sid,
                "total": len(items),
                "passed": passed,
                "pass_rate_pct": round((passed / len(items)) * 100, 2),
                "avg_score": round(
                    sum(_to_float(x.get("score_pct", x.get("score"))) for x in items) / len(items), 2
                ),
            }
        )
    worst_surahs = sorted(
        surah_kpis, key=lambda s: (s["pass_rate_pct"], s["avg_score"])
    )[:10]

    total_passed = sum(1 for r in records if r.get("passed") is True)
    summary = {
        "total_clips": len(records),
        "total_passed": total_passed,
        "total_failed": len(records) - total_passed,
        "overall_pass_rate_pct": round((total_passed / len(records)) * 100, 2),
        "per_qari": qari_kpis,
        "worst_10_surahs": worst_surahs,
    }

    summary_path = args.out_dir / "benchmark_summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    failures.sort(key=lambda f: (f["score"], f["surah_id"], f["ayah_id"]))
    csv_path = args.out_dir / "failure_triage.csv"
    fieldnames = [
        "qari_id",
        "surah_id",
        "ayah_id",
        "status_code",
        "score",
        "min_duration_sec",
        "feedback_or_detail",
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(failures)

    print(
        f"[KPI] Overall Pass Rate: {total_passed}/{len(records)} ({summary['overall_pass_rate_pct']}%)"
    )
    for qid, stat in qari_kpis.items():
        print(
            f"  - {qid:<8}: {stat['passed']:4d}/{stat['total']:<4d} ({stat['pass_rate_pct']:5.1f}%) | avg={stat['avg_score']}"
        )
    print(f"[SAVED] Summary -> {summary_path}")
    print(f"[SAVED] Failures ({len(failures)}) -> {csv_path}")


if __name__ == "__main__":
    main()
