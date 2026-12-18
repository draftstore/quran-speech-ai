from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
from pathlib import Path

import numpy as np
import torch
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

from scripts.build_eval_dashboard import build_dashboard
from src.audio_preflight import inspect_and_load_audio
from src.ml_security import (
    PINNED_WAV2VEC2_REVISION,
    validate_audio_file,
    verify_quran_reference_integrity,
)
from src.coaching_feedback_mapper import YELLOW_THRESHOLD, map_makhraj_to_coaching
from src.makhraj_gop_scorer import evaluate_makhraj_gop
from src.surah_identifier import (
    detect_ayah_range,
    detect_surah_from_audio,
    transcribe_arabic_clip,
)
from src.tajweed_grammar_mapper import parse_uthmani_verses
from src.whisper_surah_segmenter import segment_surah_whisper

MODEL_ID = "mdalaminsiam/wav2vec2-quran-reverb-v1"
TAAWUDH_TEXT = "\u0623\u064e\u0639\u064f\u0648\u0630\u064f \u0628\u0650\u0671\u0644\u0644\u064e\u0651\u0647\u0650 \u0645\u0650\u0646\u064e \u0671\u0644\u0634\u064e\u0651\u064a\u0652\u0637\u064e\u0640\u0670\u0646\u0650 \u0671\u0644\u0631\u064e\u0651\u062c\u0650\u064a\u0645\u0650"
SADAQALLAH_TEXT = "\u0635\u064e\u062f\u064e\u0642\u064e \u0671\u0644\u0644\u064e\u0651\u0647\u064f \u0671\u0644\u0652\u0639\u064e\u0638\u0650\u064a\u0645\u064f"
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".flac", ".ogg")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def make_ascii_slug(stem: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", stem).strip("_").lower()
    return cleaned[:24] if cleaned else "learner"


def load_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def next_sample_index(samples_dir: Path, surah: int) -> int:
    pat = re.compile(rf"^t2_s{surah:03d}_u(\d{{3}})_")
    max_idx = 0
    if samples_dir.exists():
        for p in samples_dir.iterdir():
            m = pat.match(p.name)
            if m:
                max_idx = max(max_idx, int(m.group(1)))
    return max_idx + 1


def evaluate_learner_audio(
    wav_full: np.ndarray,
    surah: int,
    ayah_start: int,
    ayah_end: int,
    verses: dict[tuple[int, int], str],
    model: Wav2Vec2ForCTC,
    processor: Wav2Vec2Processor,
    device: str,
) -> dict[str, object]:
    vocab = processor.tokenizer.get_vocab()
    blank_id = int(processor.tokenizer.pad_token_id)

    main_ayah_nums = [
        a for a in sorted(k[1] for k in verses if k[0] == surah) if ayah_start <= a <= ayah_end
    ]
    ayah_nums = [0, *main_ayah_nums, 999]
    ayah_texts = [
        TAAWUDH_TEXT,
        *[verses[(surah, a)] for a in main_ayah_nums],
        SADAQALLAH_TEXT,
    ]

    segs = segment_surah_whisper(
        waveform_16k=wav_full,
        surah=surah,
        ayah_numbers=ayah_nums,
        ayah_texts=ayah_texts,
        sr=16000,
        model_size="small",
        device="cuda" if device == "cuda" else "cpu",
        compute_type="float16" if device == "cuda" else "int8",
    )

    total_checked = 0
    total_red = 0
    total_yellow = 0
    flagged_tips: list[str] = []
    all_errors: list[dict[str, object]] = []

    for seg, txt in zip(segs, ayah_texts):
        if seg.ayah in (0, 999) or seg.audio_16k.size == 0:
            continue
        inp = processor(seg.audio_16k, sampling_rate=16000, return_tensors="pt", padding=True)
        with torch.no_grad():
            lp = (
                torch.log_softmax(model(inp.input_values.to(device)).logits[0], dim=-1)
                .cpu()
                .numpy()
            )
        fsec = (len(seg.audio_16k) / 16000.0) / max(lp.shape[0], 1)
        words = [w for w in txt.split() if w.strip()]
        gop = evaluate_makhraj_gop(lp, words, vocab, blank_id, fsec, lpr_threshold=YELLOW_THRESHOLD)
        coach = map_makhraj_to_coaching(gop, max_tips=999)

        total_checked += int(gop["checked_phonemes"])
        total_red += int(coach["red_errors"])
        total_yellow += int(coach["yellow_tips"])
        for tip in coach.get("tips", []):
            flagged_tips.append(f"A{seg.ayah}:{tip}")
            all_errors.append({"ayah": seg.ayah, "tip": tip})

    score_pct = round((1.0 - total_red / total_checked) * 100.0, 2) if total_checked > 0 else 100.0
    model_pred = "WRONG" if total_red > 0 else "RIGHT"
    return {
        "score_pct": score_pct,
        "checked": total_checked,
        "red": total_red,
        "yellow": total_yellow,
        "model_pred": model_pred,
        "top_flags": " | ".join(flagged_tips[:3]),
        "all_errors": all_errors,
    }


def print_tier2_metrics(eval_rows: list[dict[str, str]], label_rows: list[dict[str, str]]) -> None:
    label_map = {
        r["sample_id"]: r.get("ustad_label", "PENDING").strip().upper() for r in label_rows
    }
    tp = fp = tn = fn = pending = 0

    for r in eval_rows:
        sid = r["sample_id"]
        gt = label_map.get(sid, "PENDING")
        pred = r.get("model_pred", "RIGHT").strip().upper()
        if gt not in ("RIGHT", "WRONG"):
            pending += 1
            continue
        if gt == "WRONG" and pred == "WRONG":
            tp += 1
        elif gt == "RIGHT" and pred == "WRONG":
            fp += 1
        elif gt == "RIGHT" and pred == "RIGHT":
            tn += 1
        elif gt == "WRONG" and pred == "RIGHT":
            fn += 1

    labeled = tp + fp + tn + fn
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

    print("\n================ TIER-2 LEARNER EVAL METRICS ================")
    print(
        f"  Total Samples : {len(eval_rows)} | Ustad Labeled: {labeled} | Pending Label: {pending}"
    )
    if labeled > 0:
        print(
            f"  Confusion     : TP={tp} (Caught Error) | FN={fn} (Missed Error) | TN={tn} (Correct OK) | FP={fp} (False Alarm)"
        )
        print(
            f"  Precision     : {precision * 100:.2f}% | Recall: {recall * 100:.2f}% | F1-Score: {f1 * 100:.2f}%"
        )
    else:
        print(
            "  -> Open data/tier2_learners/ustad_labels.csv and mark ustad_label as RIGHT or WRONG."
        )
    print("=============================================================")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Tier-2 Learner Ingestion, Partial-Ayah Eval & Ustad Metrics."
    )
    parser.add_argument("--surah", type=int, default=None, help="Optional Surah override (1-114)")
    parser.add_argument("--ayah-start", type=int, default=None, help="Optional start ayah")
    parser.add_argument("--ayah-end", type=int, default=None, help="Optional end ayah")
    parser.add_argument(
        "--metrics-only",
        action="store_true",
        help="Recompute Precision/Recall/F1 from ustad_labels.csv",
    )
    args = parser.parse_args()

    root = Path(".").resolve()
    base_dir = root / "data" / "tier2_learners"
    inbox_dir = base_dir / "inbox"
    samples_dir = base_dir / "samples"
    reports_dir = base_dir / "reports"
    inbox_dir.mkdir(parents=True, exist_ok=True)
    samples_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    eval_csv = base_dir / "eval_results.csv"
    label_csv = base_dir / "ustad_labels.csv"

    eval_rows = load_csv(eval_csv)
    label_rows = load_csv(label_csv)

    if args.metrics_only:
        print_tier2_metrics(eval_rows, label_rows)
        build_dashboard(root)
        return

    existing_hashes = {r.get("sha256", "") for r in eval_rows if r.get("sha256")}
    inbox_files = sorted(
        [f for f in inbox_dir.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS]
    )
    if not inbox_files:
        print(f"Tier-2 inbox is empty: {inbox_dir}")
        print_tier2_metrics(eval_rows, label_rows)
        build_dashboard(root)
        return

    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(MODEL_ID, revision=PINNED_WAV2VEC2_REVISION)
    model = (
        Wav2Vec2ForCTC.from_pretrained(
            MODEL_ID, revision=PINNED_WAV2VEC2_REVISION, use_safetensors=True
        )
        .to(device)
        .eval()
    )
    verify_quran_reference_integrity(root / "data" / "reference" / "quran-uthmani.txt")
    verses = parse_uthmani_verses(
        root / "data" / "reference" / "quran-uthmani.txt", juz30_only=False
    )

    eval_fields = [
        "sample_id",
        "surah",
        "ayah_range",
        "renamed_file",
        "original_name",
        "sha256",
        "checked_phonemes",
        "red_errors",
        "yellow_tips",
        "score_pct",
        "model_pred",
        "top_flags",
    ]
    label_fields = [
        "sample_id",
        "surah",
        "ayah_range",
        "renamed_file",
        "ustad_label",
        "error_type",
        "target_letter",
        "notes",
    ]
    write_eval_hdr = not eval_csv.exists() or eval_csv.stat().st_size == 0
    write_label_hdr = not label_csv.exists() or label_csv.stat().st_size == 0

    for idx, raw_file in enumerate(inbox_files, start=1):
        print(f"\n[{idx}/{len(inbox_files)}] Processing Tier-2: {raw_file.name}", flush=True)
        fhash = sha256_file(raw_file)
        if fhash in existing_hashes:
            print("  -> [SKIP] Duplicate SHA-256.", flush=True)
            continue

        validate_audio_file(raw_file)
        lr = inspect_and_load_audio(raw_file, target_sr=16000)
        wav_full = np.asarray(lr.waveform, dtype=np.float32)

        if args.surah is not None:
            surah = args.surah
            hyp_norm = transcribe_arabic_clip(wav_full, device=device, max_sec=60)
        else:
            try:
                surah, hyp_norm = detect_surah_from_audio(wav_full, verses, device=device)
            except ValueError as e:
                print(f"  -> [SKIP / LOW_CONFIDENCE] {e}", flush=True)
                continue

        if args.ayah_start is not None and args.ayah_end is not None:
            a_start, a_end = args.ayah_start, args.ayah_end
        else:
            a_start, a_end = detect_ayah_range(hyp_norm, surah, verses)

        u_idx = next_sample_index(samples_dir, surah)
        slug = make_ascii_slug(raw_file.stem)
        sample_id = f"t2_s{surah:03d}_u{u_idx:03d}"
        new_name = f"{sample_id}_a{a_start:03d}-{a_end:03d}_{slug}{raw_file.suffix.lower()}"
        dest = samples_dir / new_name
        shutil.move(str(raw_file), str(dest))

        print(
            f"  -> Surah {surah} (Ayahs {a_start}-{a_end}) | Moved -> samples/{new_name}",
            flush=True,
        )
        res = evaluate_learner_audio(
            wav_full, surah, a_start, a_end, verses, model, processor, device
        )
        print(
            f"  -> PRED: {res['model_pred']} | Score={res['score_pct']}% | "
            f"Red={res['red']}, Yellow={res['yellow']}, Checked={res['checked']}",
            flush=True,
        )

        report_payload = {
            "sample_id": sample_id,
            "surah": surah,
            "ayah_range": f"{a_start}-{a_end}",
            "file": f"samples/{new_name}",
            "score_pct": res["score_pct"],
            "red_errors": res["red"],
            "yellow_tips": res["yellow"],
            "checked_phonemes": res["checked"],
            "model_pred": res["model_pred"],
            "total_logged_errors": len(res["all_errors"]),
            "errors": res["all_errors"],
        }
        (reports_dir / f"{sample_id}.json").write_text(
            json.dumps(report_payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        erow = {
            "sample_id": sample_id,
            "surah": str(surah),
            "ayah_range": f"{a_start}-{a_end}",
            "renamed_file": f"samples/{new_name}",
            "original_name": raw_file.name,
            "sha256": fhash,
            "checked_phonemes": str(res["checked"]),
            "red_errors": str(res["red"]),
            "yellow_tips": str(res["yellow"]),
            "score_pct": str(res["score_pct"]),
            "model_pred": str(res["model_pred"]),
            "top_flags": str(res["top_flags"]),
        }
        lrow = {
            "sample_id": sample_id,
            "surah": str(surah),
            "ayah_range": f"{a_start}-{a_end}",
            "renamed_file": f"samples/{new_name}",
            "ustad_label": "PENDING",
            "error_type": "",
            "target_letter": "",
            "notes": "",
        }

        with eval_csv.open("a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=eval_fields)
            if write_eval_hdr:
                w.writeheader()
                write_eval_hdr = False
            w.writerow(erow)

        with label_csv.open("a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=label_fields)
            if write_label_hdr:
                w.writeheader()
                write_label_hdr = False
            w.writerow(lrow)

        eval_rows.append(erow)
        label_rows.append(lrow)
        existing_hashes.add(fhash)

    print_tier2_metrics(eval_rows, label_rows)
    build_dashboard(root)


if __name__ == "__main__":
    main()
