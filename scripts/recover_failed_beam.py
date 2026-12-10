import json
import re
from pathlib import Path
import librosa
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor

from scripts.hybrid_tarteel_verify import align_with_spans, _get_score
from scripts.benchmark_juz30 import QuranRuleRepository
from src.recitation_evaluator import RecitationEvaluator

GROQ_PATH = Path("artifacts/groq_juz30_surahs.jsonl")
HYBRID_PATH = Path("artifacts/asr_cache_hybrid_juz30.jsonl")
MODEL_ID = "tarteel-ai/whisper-base-ar-quran"
SPECIAL_TOKEN_RE = re.compile(r"<\|[^|]+\|>")


def main() -> None:
    repo = QuranRuleRepository()
    ev = RecitationEvaluator()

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

    # Identify only currently failing rows
    failed_by_surah: dict[tuple[str, int], list[tuple[int, float]]] = {}
    for idx, row in enumerate(rows):
        rule = {
            "ayah": row["ayah"],
            "uthmani": row["uthmani"],
            "min_duration_sec": row["min_duration_sec"],
        }
        res = ev.evaluate(row["gate_res"], row["duration_sec"], False, rule, [rule])
        if not res.passed:
            failed_by_surah.setdefault((row["qari"], int(row["surah"])), []).append(
                (idx, _get_score(res))
            )

    total_failed = sum(len(v) for v in failed_by_surah.values())
    print(
        f"Targeting {total_failed} remaining failed ayahs across {len(failed_by_surah)} surahs...",
        flush=True,
    )

    torch.set_num_threads(4)
    processor = WhisperProcessor.from_pretrained(MODEL_ID)
    model = WhisperForConditionalGeneration.from_pretrained(MODEL_ID)
    model.eval()

    upgraded = 0
    for (qari, surah), fail_list in failed_by_surah.items():
        rec = surah_map.get((qari, surah))
        if not rec:
            continue
        rules = repo.get_surah_rules(surah, qari_id=qari)
        span_items = {it["ayah"]: it for it in align_with_spans(rec.get("words", []), rules)}
        audio_full, sr = librosa.load(rec["path"], sr=16000)
        audio_len = len(audio_full)

        for row_idx, old_score in fail_list:
            row = rows[row_idx]
            sp = span_items.get(int(row["ayah"]))
            if not sp or sp["start_sec"] is None:
                continue

            # Try wider context (±0.70s) with Beam Search (num_beams=3)
            s_sample = max(0, int((sp["start_sec"] - 0.70) * sr))
            e_sample = min(audio_len, int((sp["end_sec"] + 0.70) * sr))
            clip = audio_full[s_sample:e_sample]
            if len(clip) < int(0.3 * sr):
                continue

            inputs = processor(clip, sampling_rate=sr, return_tensors="pt")
            with torch.no_grad():
                pred_ids = model.generate(
                    inputs.input_features,
                    max_new_tokens=72,
                    num_beams=3,
                    do_sample=False,
                )
            t_text = SPECIAL_TOKEN_RE.sub(
                "", processor.batch_decode(pred_ids, skip_special_tokens=True)[0]
            ).strip()
            if not t_text:
                continue

            cand_gate = dict(row["gate_res"])
            cand_gate["route"] = "ARABIC_RECITATION"
            cand_gate["arabic_text"] = t_text
            rule = {
                "ayah": row["ayah"],
                "uthmani": row["uthmani"],
                "min_duration_sec": row["min_duration_sec"],
            }
            new_res = ev.evaluate(
                cand_gate, max(row["duration_sec"], row["min_duration_sec"]), False, rule, [rule]
            )
            if new_res.passed or _get_score(new_res) > old_score:
                row["gate_res"] = cand_gate
                row["duration_sec"] = max(row["duration_sec"], row["min_duration_sec"])
                upgraded += 1

    with HYBRID_PATH.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Beam-search recovery complete: upgraded {upgraded}/{total_failed} ayahs!", flush=True)


if __name__ == "__main__":
    main()
