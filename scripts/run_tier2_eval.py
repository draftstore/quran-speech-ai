from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import torch
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

from src.audio_preflight import inspect_and_load_audio
from src.acoustic_gateway import segment_surah_gateway
from src.makhraj_gop_scorer import evaluate_makhraj_gop
from src.tajweed_grammar_mapper import parse_uthmani_verses

MODEL_ID = "mdalaminsiam/wav2vec2-quran-reverb-v1"
SWEEP_THRESHOLDS = (0.0, -0.25, -0.5, -0.75, -1.5, -2.0, -2.5)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_error_ayahs(raw: str) -> set[int]:
    if not raw or not raw.strip():
        return set()
    return {int(x.strip()) for x in raw.split(";") if x.strip()}


def compute_metrics(tp: int, fp: int, tn: int, fn: int) -> dict[str, float | int]:
    prec = (tp / (tp + fp) * 100.0) if (tp + fp) else 0.0
    rec = (tp / (tp + fn) * 100.0) if (tp + fn) else 0.0
    spec = (tn / (tn + fp) * 100.0) if (tn + fp) else 0.0
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision_pct": round(prec, 2),
        "recall_pct": round(rec, 2),
        "specificity_pct": round(spec, 2),
        "f1_pct": round(f1, 2),
    }


def compute_roc_pr_auc(y_true: list[int], y_scores: list[float]) -> tuple[float, float]:
    """Deterministic ROC-AUC and PR-AUC (Average Precision) with zero external deps."""
    n_pos = sum(y_true)
    n_neg = len(y_true) - n_pos
    if n_pos == 0 or n_neg == 0:
        return 0.0, 0.0

    paired = sorted(zip(y_scores, y_true), key=lambda x: x[0], reverse=True)
    tp = fp = 0
    prev_fpr = prev_tpr = 0.0
    roc_auc = 0.0
    pr_auc = 0.0
    prev_rec = 0.0

    for _, label in paired:
        if label == 1:
            tp += 1
        else:
            fp += 1
        tpr = tp / n_pos
        fpr = fp / n_neg
        prec = tp / (tp + fp)
        roc_auc += (fpr - prev_fpr) * (tpr + prev_tpr) / 2.0
        if label == 1:
            pr_auc += (tpr - prev_rec) * prec
            prev_rec = tpr
        prev_fpr, prev_tpr = fpr, tpr

    return round(roc_auc, 4), round(pr_auc, 4)


def main() -> None:
    parser = argparse.ArgumentParser(description="Tier-2 Continuous Evaluation Harness")
    parser.add_argument(
        "--csv",
        type=Path,
        default=Path("data/tier2_learner/ground_truth.csv"),
    )
    parser.add_argument(
        "--audio-dir",
        type=Path,
        default=Path("data/tier2_learner/audio"),
    )
    parser.add_argument("--threshold", type=float, default=-2.0)
    parser.add_argument("--out-dir", type=Path, default=Path("reports"))
    parser.add_argument(
        "--min-roc-auc",
        type=float,
        default=0.70,
        help="Regression gate: minimum acceptable ROC-AUC",
    )
    parser.add_argument(
        "--min-specificity",
        type=float,
        default=90.0,
        help="Regression gate: minimum acceptable Specificity (%%) at primary threshold",
    )
    args = parser.parse_args()

    root = Path(".").resolve()
    csv_path = (root / args.csv).resolve()
    audio_dir = (root / args.audio_dir).resolve()
    out_dir = (root / args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"No evaluation rows found in {csv_path}")

    # 1. Update SHA-256 manifest
    manifest_files = []
    for row in rows:
        ap = audio_dir / row["filename"].strip()
        if not ap.exists():
            raise FileNotFoundError(f"Audio missing for {row['sample_id']}: {ap}")
        manifest_files.append(
            {
                "sample_id": row["sample_id"].strip(),
                "speaker_id": row["speaker_id"].strip(),
                "filename": ap.name,
                "size_bytes": ap.stat().st_size,
                "sha256": sha256_file(ap),
            }
        )
    manifest_path = csv_path.parent / "tier2_manifest.json"
    manifest_path.write_text(
        json.dumps({"dataset": "tier2_learner", "files": manifest_files}, indent=2),
        encoding="utf-8",
    )

    # 2. Load model once
    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(MODEL_ID)
    model = Wav2Vec2ForCTC.from_pretrained(MODEL_ID).to(device)
    model.eval()
    vocab = processor.tokenizer.get_vocab()
    blank_id = int(processor.tokenizer.pad_token_id)

    verses = parse_uthmani_verses(
        root / "data" / "reference" / "quran-uthmani.txt", juz30_only=True
    )

    # 3. Extract per-ayah log-probabilities
    eval_units: list[dict[str, Any]] = []
    for row in rows:
        sample_id = row["sample_id"].strip()
        speaker_id = row["speaker_id"].strip()
        surah = int(row["surah"])
        scope = row["scope"].strip().lower()
        target_ayah = int(row["ayah"])
        raw_err = row.get("error_ayahs", "").strip()
        if raw_err.upper() == "PENDING_LABEL":
            print(f"[SKIP] {sample_id}: awaiting teacher labels (PENDING_LABEL)")
            continue
        gt_error_ayahs = parse_error_ayahs(raw_err)
        audio_path = audio_dir / row["filename"].strip()

        lr = inspect_and_load_audio(audio_path, target_sr=16000)
        wav_full = np.asarray(lr.waveform, dtype=np.float32)

        if scope == "full_surah":
            ayah_nums = sorted(k[1] for k in verses if k[0] == surah)
            ayah_texts = [verses[(surah, a)] for a in ayah_nums]
            segs = segment_surah_gateway(
                waveform_16k=wav_full,
                surah=surah,
                ayah_numbers=ayah_nums,
                ayah_texts=ayah_texts,
                sr=16000,
                device=device,
                compute_type="float16" if device == "cuda" else "int8",
            )
            items = [(seg.ayah, seg.audio_16k, txt) for seg, txt in zip(segs, ayah_texts)]
        elif scope == "single_ayah":
            txt = verses[(surah, target_ayah)]
            items = [(target_ayah, wav_full, txt)]
        else:
            raise ValueError(f"Unsupported scope '{scope}' in {sample_id}")

        for ayah_no, wav_seg, txt in items:
            if wav_seg.size == 0:
                continue
            inputs = processor(wav_seg, sampling_rate=16000, return_tensors="pt", padding=True)
            with torch.no_grad():
                logits = model(inputs.input_values.to(device)).logits[0]
                lp = torch.log_softmax(logits, dim=-1).cpu().numpy()
            frame_sec = (len(wav_seg) / 16000.0) / max(lp.shape[0], 1)
            words = [w for w in txt.split() if w.strip()]
            eval_units.append(
                {
                    "sample_id": sample_id,
                    "speaker_id": speaker_id,
                    "surah": surah,
                    "ayah": ayah_no,
                    "words": words,
                    "lp": lp,
                    "frame_sec": frame_sec,
                    "gt_error": ayah_no in gt_error_ayahs,
                }
            )

    # 4. Continuous error severity scores for ROC-AUC & PR-AUC
    y_true: list[int] = []
    y_scores: list[float] = []
    for u in eval_units:
        res_all = evaluate_makhraj_gop(
            u["lp"], u["words"], vocab, blank_id, u["frame_sec"], lpr_threshold=999.0
        )
        if res_all["checked_phonemes"] == 0 or not res_all["findings"]:
            continue
        worst_margin = min(float(f["lpr_margin"]) for f in res_all["findings"])
        y_true.append(1 if u["gt_error"] else 0)
        y_scores.append(-worst_margin)

    roc_auc, pr_auc = compute_roc_pr_auc(y_true, y_scores)

    # 5. Threshold sweep & primary findings
    sweep_results: dict[str, dict[str, float | int]] = {}
    primary_findings: list[dict[str, Any]] = []

    print(
        f"=== TIER-2 CONTINUOUS EVAL HARNESS | Samples={len(rows)} | Evaluated Ayahs={len(eval_units)} ==="
    )
    print(f"Threshold-Independent Metrics | ROC-AUC={roc_auc:.4f} | PR-AUC={pr_auc:.4f}")

    for thr in SWEEP_THRESHOLDS:
        tp = fp = tn = fn = 0
        for u in eval_units:
            res = evaluate_makhraj_gop(
                u["lp"], u["words"], vocab, blank_id, u["frame_sec"], lpr_threshold=thr
            )
            if res["checked_phonemes"] == 0:
                continue
            pred_err = res["error_count"] > 0
            gt_err = u["gt_error"]
            if pred_err and gt_err:
                tp += 1
            elif pred_err and not gt_err:
                fp += 1
            elif not pred_err and not gt_err:
                tn += 1
            else:
                fn += 1

            if abs(thr - args.threshold) < 1e-6 and res["findings"]:
                for fnd in res["findings"]:
                    primary_findings.append(
                        {
                            "sample_id": u["sample_id"],
                            "surah": u["surah"],
                            "ayah": u["ayah"],
                            "gt_error": gt_err,
                            "word": fnd["word_uthmani"],
                            "pair": fnd["arabic_pair"],
                            "lpr_margin": round(float(fnd["lpr_margin"]), 3),
                        }
                    )

        m = compute_metrics(tp, fp, tn, fn)
        sweep_results[f"{thr:.2f}"] = m
        print(
            f"Threshold={thr:5.2f} | TP={tp:2d} FP={fp:2d} TN={tn:2d} FN={fn:2d} "
            f"| Prec={m['precision_pct']:6.2f}% | Rec={m['recall_pct']:6.2f}% "
            f"| Spec={m['specificity_pct']:6.2f}% | F1={m['f1_pct']:6.2f}%"
        )

    # 6. Automated Regression Quality Gate
    primary_key = f"{args.threshold:.2f}"
    primary_spec = float(sweep_results[primary_key]["specificity_pct"])
    gate_passed = (roc_auc >= args.min_roc_auc) and (primary_spec >= args.min_specificity)
    gate_status = "PASS" if gate_passed else "FAIL"
    print(
        f"\nREGRESSION GATE: [{gate_status}] "
        f"(ROC-AUC {roc_auc:.4f} >= {args.min_roc_auc:.2f}, "
        f"Specificity {primary_spec:.2f}% >= {args.min_specificity:.2f}%)"
    )

    # 7. Save reports
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "model_id": MODEL_ID,
        "samples_count": len(rows),
        "evaluated_ayahs": len(eval_units),
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "primary_threshold": args.threshold,
        "regression_gate": {
            "status": gate_status,
            "min_roc_auc": args.min_roc_auc,
            "min_specificity_pct": args.min_specificity,
        },
        "sweep": sweep_results,
        "primary_findings": primary_findings,
    }
    json_path = out_dir / "tier2_eval_latest.json"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    md_lines = [
        "# Tier-2 Continuous Evaluation Report",
        f"- **Generated (UTC):** {report['generated_at_utc']}",
        f"- **Model:** `{MODEL_ID}`",
        f"- **Samples:** {len(rows)} | **Evaluated Ayahs:** {len(eval_units)}",
        f"- **ROC-AUC:** `{roc_auc:.4f}` | **PR-AUC:** `{pr_auc:.4f}`",
        f"- **Regression Gate:** **{gate_status}** (ROC-AUC >= {args.min_roc_auc:.2f}, Specificity >= {args.min_specificity:.2f}%)",
        "",
        "## Threshold Sweep",
        "| Threshold | TP | FP | TN | FN | Precision | Recall | Specificity | F1 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for thr_k, m in sweep_results.items():
        md_lines.append(
            f"| `{thr_k}` | {m['tp']} | {m['fp']} | {m['tn']} | {m['fn']} "
            f"| {m['precision_pct']:.2f}% | {m['recall_pct']:.2f}% "
            f"| {m['specificity_pct']:.2f}% | {m['f1_pct']:.2f}% |"
        )
    md_lines.extend(["", f"## Detected Findings @ Threshold `{args.threshold:.2f}`"])
    if primary_findings:
        md_lines.append("| Sample | Ayah | GT Error | Word | Pair | LPR Margin |")
        md_lines.append("| :--- | ---: | :---: | :--- | :---: | ---: |")
        for fnd in primary_findings:
            md_lines.append(
                f"| `{fnd['sample_id']}` | {fnd['ayah']} | {fnd['gt_error']} "
                f"| {fnd['word']} | {fnd['pair']} | {fnd['lpr_margin']} |"
            )
    else:
        md_lines.append("_No Makhraj errors flagged at primary threshold._")

    md_path = out_dir / "tier2_eval_latest.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Saved reports: {json_path.name}, {md_path.name}, {manifest_path.name}")

    if not gate_passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
