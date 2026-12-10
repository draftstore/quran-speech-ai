import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.recitation_evaluator import RecitationEvaluator


def main():
    parser = argparse.ArgumentParser(
        description="Offline 0-GPU benchmark replay from cached ASR JSONL."
    )
    parser.add_argument(
        "--cache", default="artifacts/asr_cache.jsonl", help="Path to ASR cache JSONL"
    )
    parser.add_argument(
        "--show-failures", type=int, default=15, help="Max failure samples to print"
    )
    args = parser.parse_args()

    cache_path = Path(args.cache)
    if not cache_path.exists():
        raise FileNotFoundError(f"Cache file not found: {cache_path}")

    t0 = time.perf_counter()
    evaluator = RecitationEvaluator()

    total = 0
    passed_count = 0
    by_qari = defaultdict(lambda: [0, 0])  # [passed, total]
    reasons = Counter()
    failures = []

    with cache_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            rule = {
                "ayah": int(row["ayah"]),
                "uthmani": row["uthmani"],
                "min_duration_sec": row.get("min_duration_sec", 1.0),
            }
            res = evaluator.evaluate(
                gate_res=row["gate_res"],
                speech_span_sec=float(row["duration_sec"]),
                has_long_pause=False,
                rule=rule,
                all_rules=[rule],
                snr_db=float(row.get("snr_db", 20.0)),
            )
            total += 1
            by_qari[row["qari"]][1] += 1
            if res.passed:
                passed_count += 1
                by_qari[row["qari"]][0] += 1
            else:
                reason = str(res.primary_reason)
                reasons[reason] += 1
                if len(failures) < args.show_failures:
                    failures.append(
                        f"{row['qari']} {row['surah']}:{row['ayah']} | score={res.score_pct} | reason={reason} | wrong={res.wrong_words}"
                    )

    elapsed = round(time.perf_counter() - t0, 2)
    pct = round((passed_count / total) * 100.0, 2) if total else 0.0
    print(f"\n=== OFFLINE REPLAY BENCHMARK ({elapsed}s, 0 GPU) ===")
    print(f"Overall: {passed_count}/{total} passed ({pct}%)")
    for qari, (p, t) in by_qari.items():
        print(f"  Qari {qari}: {p}/{t} ({round((p / t) * 100.0, 2)}%)")
    if reasons:
        print("\nTop Failure Reasons:")
        for r, c in reasons.most_common(10):
            print(f"  {r}: {c}")
    if failures:
        print(f"\nSample Failures (first {len(failures)}):")
        for item in failures:
            print(" ", item)


if __name__ == "__main__":
    main()
