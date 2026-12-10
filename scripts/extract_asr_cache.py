import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import api.ai_bridge as bridge
import scripts.benchmark_juz30 as b

CANARY_CASES = [(78, 1), (78, 2), (78, 3), (80, 2)]


def load_done_keys(cache_path: Path) -> set:
    done = set()
    if not cache_path.exists():
        return done
    with cache_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
                done.add((row["qari"], int(row["surah"]), int(row["ayah"])))
            except Exception:
                continue
    return done


def run_fail_fast_canary(repo, qari: str) -> None:
    print(f"[CANARY] Running fail-fast check on {len(CANARY_CASES)} ayahs (qari={qari})...")
    for surah, ayah in CANARY_CASES:
        rules = repo.get_surah_rules(surah, qari_id=qari)
        rule = next(r for r in rules if int(r["ayah"]) == ayah)
        mp3 = b._resolve_mp3(surah, ayah, qari)
        wav = b._to_wav_16k(mp3, qari)
        audio_16k = bridge._decode_audio_to_16k_mono(wav.read_bytes(), filename=wav.name)
        duration_sec = round(float(len(audio_16k)) / bridge.TARGET_SR, 3)
        snr_db = float(bridge.estimate_snr_db(audio_16k))
        gate_res = bridge.runtime.gate.analyze_turn(audio_16k, rule, rules)
        eval_res = bridge.runtime.evaluator.evaluate(
            gate_res=gate_res,
            speech_span_sec=duration_sec,
            has_long_pause=False,
            rule=rule,
            all_rules=rules,
            snr_db=snr_db,
        )
        print(
            f"  {surah}:{ayah} -> passed={eval_res.passed} | score={eval_res.score_pct} | route={gate_res.get('route')}"
        )
        if not eval_res.passed:
            raise RuntimeError(
                f"[FAIL-FAST ABORT] Canary {surah}:{ayah} failed (score={eval_res.score_pct}, reason={eval_res.primary_reason}). Stopping to save GPU."
            )
    print("[CANARY] All canary checks passed. Proceeding to extraction...\n")


def main():
    parser = argparse.ArgumentParser(
        description="Extract ASR cache once on GPU with Fail-Fast & Checkpointing."
    )
    parser.add_argument("--qaris", nargs="+", default=["husary"], help="List of Qari IDs")
    parser.add_argument(
        "--surahs",
        nargs="+",
        type=int,
        default=list(range(78, 115)),
        help="Surah numbers (default: Juz 30)",
    )
    parser.add_argument(
        "--out", default="artifacts/asr_cache.jsonl", help="Output JSONL cache path"
    )
    parser.add_argument("--skip-canary", action="store_true", help="Skip fail-fast canary check")
    args = parser.parse_args()

    cache_path = Path(args.out)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    repo = b.QuranRuleRepository()

    if not args.skip_canary:
        run_fail_fast_canary(repo, args.qaris[0])

    done_keys = load_done_keys(cache_path)
    print(f"[CACHE] Loaded {len(done_keys)} already-extracted ayahs from {cache_path}")

    extracted = 0
    with cache_path.open("a", encoding="utf-8") as out_f:
        for qari in args.qaris:
            for surah in args.surahs:
                rules = repo.get_surah_rules(surah, qari_id=qari)
                for rule in rules:
                    ayah = int(rule["ayah"])
                    key = (qari, surah, ayah)
                    if key in done_keys:
                        continue
                    try:
                        mp3 = b._resolve_mp3(surah, ayah, qari)
                        wav = b._to_wav_16k(mp3, qari)
                        audio_16k = bridge._decode_audio_to_16k_mono(
                            wav.read_bytes(), filename=wav.name
                        )
                        duration_sec = round(float(len(audio_16k)) / bridge.TARGET_SR, 3)
                        snr_db = float(bridge.estimate_snr_db(audio_16k))
                        gate_res = bridge.runtime.gate.analyze_turn(audio_16k, rule, rules)

                        record = {
                            "qari": qari,
                            "surah": surah,
                            "ayah": ayah,
                            "uthmani": rule.get("uthmani", ""),
                            "min_duration_sec": rule.get("min_duration_sec", 1.0),
                            "duration_sec": duration_sec,
                            "snr_db": round(snr_db, 2),
                            "gate_res": {
                                "route": gate_res.get("route"),
                                "arabic_text": gate_res.get("arabic_text", ""),
                                "bengali_text": gate_res.get("bengali_text", ""),
                                "current_similarity": gate_res.get("current_similarity", 0.0),
                                "max_surah_similarity": gate_res.get("max_surah_similarity", 0.0),
                                "matched_ayah_num": gate_res.get("matched_ayah_num"),
                                "avg_logprob": gate_res.get("avg_logprob", 0.0),
                                "early_exit": gate_res.get("early_exit", False),
                            },
                        }
                        out_f.write(json.dumps(record, ensure_ascii=False) + "\n")
                        out_f.flush()
                        done_keys.add(key)
                        extracted += 1
                    except Exception as exc:
                        print(f"[WARN] Failed {qari} {surah}:{ayah} -> {exc}")
            print(f"[DONE] Qari={qari} finished. Total newly extracted: {extracted}")


if __name__ == "__main__":
    main()
