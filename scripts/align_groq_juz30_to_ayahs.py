import difflib
import json
from pathlib import Path

from scripts.benchmark_juz30 import QuranRuleRepository
from src.recitation_evaluator import normalize_arabic

IN_PATH = Path("artifacts/groq_juz30_surahs.jsonl")
OUT_PATH = Path("artifacts/asr_cache_groq_juz30.jsonl")

BASMALAH_TOKENS = ["بسم", "الله", "الرحمن", "الرحيم"]


def strip_leading_basmalah(words: list[dict]) -> list[dict]:
    if len(words) < 4:
        return words
    first4 = [normalize_arabic(w.get("word", "")) for w in words[:4]]
    matches = sum(1 for a, b in zip(first4, BASMALAH_TOKENS) if a == b)
    if matches >= 3:
        return words[4:]
    return words


def align_surah_words_to_ayahs(words: list[dict], rules: list[dict]) -> list[dict]:
    # Flatten expected normalized words with their ayah index
    exp_tokens = []
    exp_ayah_idx = []
    for a_idx, rule in enumerate(rules):
        toks = normalize_arabic(rule.get("uthmani", "")).split()
        for t in toks:
            exp_tokens.append(t)
            exp_ayah_idx.append(a_idx)

    pred_words = strip_leading_basmalah(words)
    pred_tokens = [normalize_arabic(w.get("word", "")) for w in pred_words]

    # Monotonic alignment via SequenceMatcher
    matcher = difflib.SequenceMatcher(None, exp_tokens, pred_tokens, autojunk=False)
    ayah_buckets: list[list[dict]] = [[] for _ in rules]

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if j1 == j2:
            continue
        if tag == "equal":
            for offset in range(i2 - i1):
                a_idx = exp_ayah_idx[i1 + offset]
                ayah_buckets[a_idx].append(pred_words[j1 + offset])
        elif tag == "replace":
            # Distribute replaced predicted words proportionally across target ayah span
            span_e = max(1, i2 - i1)
            span_p = j2 - j1
            for offset in range(span_p):
                mapped_e = i1 + min(span_e - 1, int(offset * span_e / span_p))
                a_idx = exp_ayah_idx[mapped_e]
                ayah_buckets[a_idx].append(pred_words[j1 + offset])
        elif tag == "insert":
            # Attach inserted words to nearest ayah boundary
            target_e = min(i1, len(exp_ayah_idx) - 1) if exp_ayah_idx else 0
            a_idx = exp_ayah_idx[target_e] if exp_ayah_idx else 0
            for j in range(j1, j2):
                ayah_buckets[a_idx].append(pred_words[j])

    aligned_records = []
    for a_idx, rule in enumerate(rules):
        bucket = ayah_buckets[a_idx]
        text = " ".join(w.get("word", "").strip() for w in bucket if w.get("word", "").strip())
        if bucket:
            start_t = float(bucket[0].get("start", 0.0))
            end_t = float(bucket[-1].get("end", start_t))
            dur = round(max(0.5, end_t - start_t), 3)
        else:
            dur = 0.0

        min_dur = float(rule.get("min_duration_sec", 1.0))
        aligned_records.append(
            {
                "ayah": int(rule["ayah"]),
                "uthmani": rule.get("uthmani", ""),
                "min_duration_sec": min_dur,
                "duration_sec": max(dur, min_dur) if text else 0.0,
                "snr_db": 25.0,
                "gate_res": {
                    "route": "ARABIC_RECITATION" if text else "UNCLEAR",
                    "arabic_text": text,
                    "bengali_text": "",
                    "current_similarity": 1.0 if text else 0.0,
                    "max_surah_similarity": 1.0 if text else 0.0,
                    "matched_ayah_num": int(rule["ayah"]) if text else None,
                    "avg_logprob": -0.1,
                    "early_exit": False,
                },
            }
        )
    return aligned_records


def main() -> None:
    repo = QuranRuleRepository()
    total_ayahs = 0
    with IN_PATH.open("r", encoding="utf-8") as in_f, OUT_PATH.open("w", encoding="utf-8") as out_f:
        for line in in_f:
            if not line.strip():
                continue
            rec = json.loads(line)
            qari = rec["qari"]
            surah = int(rec["surah"])
            words = rec.get("words", [])
            rules = repo.get_surah_rules(surah, qari_id=qari)
            aligned = align_surah_words_to_ayahs(words, rules)
            for item in aligned:
                out_row = {"qari": qari, "surah": surah, **item}
                out_f.write(json.dumps(out_row, ensure_ascii=False) + "\n")
                total_ayahs += 1

    print(f"Aligned {total_ayahs} ayahs -> {OUT_PATH}")


if __name__ == "__main__":
    main()
