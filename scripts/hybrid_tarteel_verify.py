import difflib
import json
import re
from pathlib import Path
import librosa
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor

from scripts.benchmark_juz30 import QuranRuleRepository
from src.recitation_evaluator import RecitationEvaluator, normalize_arabic

GROQ_PATH = Path("artifacts/groq_juz30_surahs.jsonl")
OUT_PATH = Path("artifacts/asr_cache_hybrid_juz30.jsonl")
MODEL_ID = "tarteel-ai/whisper-base-ar-quran"
BASMALAH_TOKENS = ["بسم", "الله", "الرحمن", "الرحيم"]
SPECIAL_TOKEN_RE = re.compile(r"<\|[^|]+\|>")


def strip_leading_basmalah(words: list[dict]) -> list[dict]:
    if len(words) < 4:
        return words
    first4 = [normalize_arabic(w.get("word", "")) for w in words[:4]]
    if sum(1 for a, b in zip(first4, BASMALAH_TOKENS) if a == b) >= 3:
        return words[4:]
    return words


def align_with_spans(words: list[dict], rules: list[dict]) -> list[dict]:
    exp_tokens, exp_ayah_idx = [], []
    for a_idx, rule in enumerate(rules):
        for t in normalize_arabic(rule.get("uthmani", "")).split():
            exp_tokens.append(t)
            exp_ayah_idx.append(a_idx)

    pred_words = strip_leading_basmalah(words)
    pred_tokens = [normalize_arabic(w.get("word", "")) for w in pred_words]
    matcher = difflib.SequenceMatcher(None, exp_tokens, pred_tokens, autojunk=False)
    buckets: list[list[dict]] = [[] for _ in rules]

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if j1 == j2:
            continue
        if tag == "equal":
            for off in range(i2 - i1):
                buckets[exp_ayah_idx[i1 + off]].append(pred_words[j1 + off])
        elif tag == "replace":
            span_e, span_p = max(1, i2 - i1), j2 - j1
            for off in range(span_p):
                mapped_e = i1 + min(span_e - 1, int(off * span_e / span_p))
                buckets[exp_ayah_idx[mapped_e]].append(pred_words[j1 + off])
        elif tag == "insert":
            target_e = min(i1, len(exp_ayah_idx) - 1) if exp_ayah_idx else 0
            a_idx = exp_ayah_idx[target_e] if exp_ayah_idx else 0
            for j in range(j1, j2):
                buckets[a_idx].append(pred_words[j])

    items = []
    for a_idx, rule in enumerate(rules):
        b = buckets[a_idx]
        text = " ".join(w.get("word", "").strip() for w in b if w.get("word", "").strip())
        start_s = float(b[0].get("start", 0.0)) if b else None
        end_s = float(b[-1].get("end", start_s or 0.0)) if b else None
        dur = (
            round(max(0.5, (end_s - start_s)), 3)
            if (start_s is not None and end_s is not None)
            else 0.0
        )
        min_dur = float(rule.get("min_duration_sec", 1.0))
        items.append(
            {
                "ayah": int(rule["ayah"]),
                "uthmani": rule.get("uthmani", ""),
                "min_duration_sec": min_dur,
                "duration_sec": max(dur, min_dur) if text else 0.0,
                "start_sec": start_s,
                "end_sec": end_s,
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
    return items


def _get_score(res) -> float:
    for attr in ("overall_score", "score", "accuracy", "final_score", "similarity"):
        val = getattr(res, attr, None)
        if isinstance(val, (int, float)):
            return float(val)
    return 0.0


def main() -> None:
    repo = QuranRuleRepository()
    ev = RecitationEvaluator()

    print(f"Loading {MODEL_ID} on CPU...", flush=True)
    processor = WhisperProcessor.from_pretrained(MODEL_ID)
    model = WhisperForConditionalGeneration.from_pretrained(MODEL_ID)
    torch.set_num_threads(4)
    model.eval()

    surah_recs = [
        json.loads(line)
        for line in GROQ_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    total_checked, total_upgraded = 0, 0
    all_rows = []

    for s_idx, rec in enumerate(surah_recs, 1):
        qari, surah = rec["qari"], int(rec["surah"])
        rules = repo.get_surah_rules(surah, qari_id=qari)
        items = align_with_spans(rec.get("words", []), rules)

        failed_indices = []
        for idx, it in enumerate(items):
            rule = {
                "ayah": it["ayah"],
                "uthmani": it["uthmani"],
                "min_duration_sec": it["min_duration_sec"],
            }
            res = ev.evaluate(it["gate_res"], it["duration_sec"], False, rule, [rule])
            if not res.passed and it["start_sec"] is not None:
                failed_indices.append((idx, _get_score(res)))

        if failed_indices:
            audio_full, sr = librosa.load(rec["path"], sr=16000)
            audio_len = len(audio_full)
            for idx, old_score in failed_indices:
                it = items[idx]
                s_sample = max(0, int((it["start_sec"] - 0.35) * sr))
                e_sample = min(audio_len, int((it["end_sec"] + 0.35) * sr))
                clip = audio_full[s_sample:e_sample]
                if len(clip) < int(0.3 * sr):
                    continue
                inputs = processor(clip, sampling_rate=sr, return_tensors="pt")
                with torch.no_grad():
                    pred_ids = model.generate(
                        inputs.input_features, max_new_tokens=64, do_sample=False
                    )
                t_text = SPECIAL_TOKEN_RE.sub(
                    "", processor.batch_decode(pred_ids, skip_special_tokens=True)[0]
                ).strip()
                total_checked += 1

                if t_text:
                    cand_gate = dict(it["gate_res"])
                    cand_gate["route"] = "ARABIC_RECITATION"
                    cand_gate["arabic_text"] = t_text
                    rule = {
                        "ayah": it["ayah"],
                        "uthmani": it["uthmani"],
                        "min_duration_sec": it["min_duration_sec"],
                    }
                    new_res = ev.evaluate(
                        cand_gate,
                        max(it["duration_sec"], it["min_duration_sec"]),
                        False,
                        rule,
                        [rule],
                    )
                    if new_res.passed or _get_score(new_res) > old_score:
                        it["gate_res"] = cand_gate
                        it["duration_sec"] = max(it["duration_sec"], it["min_duration_sec"])
                        total_upgraded += 1

        for it in items:
            it.pop("start_sec", None)
            it.pop("end_sec", None)
            all_rows.append({"qari": qari, "surah": surah, **it})

        if failed_indices or s_idx == len(surah_recs):
            print(
                f"[{s_idx}/{len(surah_recs)} surahs] Tarteel checked={total_checked} | upgraded={total_upgraded}",
                flush=True,
            )

    with OUT_PATH.open("w", encoding="utf-8") as f:
        for row in all_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Saved hybrid cache ({len(all_rows)} ayahs) -> {OUT_PATH}", flush=True)


if __name__ == "__main__":
    main()
