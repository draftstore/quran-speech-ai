import json
from pathlib import Path
import librosa

from scripts.hybrid_tarteel_verify import align_with_spans
from scripts.benchmark_juz30 import QuranRuleRepository
from src.pronunciation_aligner import ArabicPronunciationAligner
from src.recitation_evaluator import RecitationEvaluator

GROQ_PATH = Path("artifacts/groq_juz30_surahs.jsonl")
HYBRID_PATH = Path("artifacts/asr_cache_hybrid_juz30.jsonl")


def _report_score(rep) -> float:
    for attr in (
        "overall_score",
        "overall_gop",
        "overall_score_pct",
        "score",
        "mean_score",
        "score_pct",
    ):
        val = getattr(rep, attr, None)
        if isinstance(val, (int, float)):
            return round(float(val), 1)
    return 0.0


def main() -> None:
    repo = QuranRuleRepository()
    ev = RecitationEvaluator()
    aligner = ArabicPronunciationAligner(lazy=True)

    rows = [
        json.loads(line)
        for line in HYBRID_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    surah_map = {}
    for line in GROQ_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            surah_map[(r["qari"], int(r["surah"]))] = r

    failed_by_surah: dict[tuple[str, int], list[int]] = {}
    already_passed = 0
    for idx, row in enumerate(rows):
        rule = {
            "ayah": row["ayah"],
            "uthmani": row["uthmani"],
            "min_duration_sec": row["min_duration_sec"],
        }
        res = ev.evaluate(row["gate_res"], row["duration_sec"], False, rule, [rule])
        if res.passed:
            already_passed += 1
        else:
            failed_by_surah.setdefault((row["qari"], int(row["surah"])), []).append(idx)

    total_failed = sum(len(v) for v in failed_by_surah.values())
    print(
        f"Base Hybrid Passed: {already_passed}/{len(rows)} ({already_passed / len(rows) * 100:.2f}%)"
    )
    print(f"Running Tier-3 CTC GOP Audit on {total_failed} remaining ayahs...", flush=True)

    recovered = 0
    neg_tested = 0
    neg_false_pass = 0
    sample_recovered = []
    sample_still_failed = []

    for (qari, surah), idx_list in failed_by_surah.items():
        rec = surah_map.get((qari, surah))
        if not rec:
            continue
        rules = repo.get_surah_rules(surah, qari_id=qari)
        span_items = {it["ayah"]: it for it in align_with_spans(rec.get("words", []), rules)}
        audio_full, sr = librosa.load(rec["path"], sr=16000)
        audio_len = len(audio_full)

        for row_idx in idx_list:
            row = rows[row_idx]
            sp = span_items.get(int(row["ayah"]))
            if not sp or sp["start_sec"] is None:
                continue

            s_sample = max(0, int((sp["start_sec"] - 0.50) * sr))
            e_sample = min(audio_len, int((sp["end_sec"] + 0.50) * sr))
            clip = audio_full[s_sample:e_sample]
            if len(clip) < int(0.3 * sr):
                continue

            report = aligner.evaluate_recitation(clip, row["uthmani"])
            if report.all_words_passed():
                recovered += 1
                if len(sample_recovered) < 5:
                    sample_recovered.append((qari, surah, row["ayah"], _report_score(report)))
            else:
                if len(sample_still_failed) < 5:
                    sample_still_failed.append((qari, surah, row["ayah"], _report_score(report)))

            # Negative Control: test this clip against a DIFFERENT ayah's text (must FAIL)
            if neg_tested < 20 and len(rules) >= 2:
                wrong_rule = next((r for r in rules if int(r["ayah"]) != int(row["ayah"])), None)
                if wrong_rule:
                    neg_report = aligner.evaluate_recitation(clip, wrong_rule["uthmani"])
                    neg_tested += 1
                    if neg_report.all_words_passed():
                        neg_false_pass += 1

    final_passed = already_passed + recovered
    print("\n=== TIER-3 CTC GOP AUDIT RESULTS ===")
    print(f"Tier-3 Recovered: +{recovered}/{total_failed} ayahs")
    print(
        f"New Projected Overall: {final_passed}/{len(rows)} ({final_passed / len(rows) * 100:.2f}%)"
    )
    print(f"Negative Control (Zero False Pass): {neg_false_pass}/{neg_tested} false passes")
    print(f"Sample Recovered: {sample_recovered}")
    print(f"Sample Still Failed: {sample_still_failed}")


if __name__ == "__main__":
    main()
