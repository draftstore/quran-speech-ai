import argparse
import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import evaluate
import librosa
import soundfile as sf
import torch
import yaml
from datasets import load_dataset
from transformers import WhisperForConditionalGeneration, WhisperProcessor

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TRAIN_CONFIG = PROJECT_ROOT / "configs" / "whisper_train_config.yaml"
REPORTS_DIR = PROJECT_ROOT / "reports"

ARABIC_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]")
TATWEEL_RE = re.compile(r"\u0640")


def normalize_arabic_text(text: str) -> str:
    """Strip tashkeel/diacritics and normalize alef/ya variants for clean WER."""
    cleaned = ARABIC_DIACRITICS_RE.sub("", text)
    cleaned = TATWEEL_RE.sub("", cleaned)
    cleaned = re.sub(r"[إأآٱ]", "ا", cleaned)
    cleaned = cleaned.replace("ى", "ي").replace("ؤ", "ء").replace("ئ", "ء")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def decode_audio_16k(audio_dict: dict, target_sr: int = 16000):
    raw_bytes = audio_dict["bytes"]
    samples, orig_sr = sf.read(io.BytesIO(raw_bytes), dtype="float32")
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    if orig_sr != target_sr:
        samples = librosa.resample(samples, orig_sr=orig_sr, target_sr=target_sr)
    return samples


def run_evaluation(mode: str, split: str, model_id: str | None) -> None:
    cfg = load_yaml(TRAIN_CONFIG)
    mode_cfg = cfg["datasets"][mode]
    dataset_repo = mode_cfg["dataset_repo"]
    eval_model_id = model_id or cfg["model"]["base_model_id"]
    max_samples = mode_cfg.get("eval_max_samples")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cuda" and torch.cuda.is_bf16_supported():
        dtype = torch.bfloat16
    elif device == "cuda":
        dtype = torch.float16
    else:
        dtype = torch.float32

    print("=" * 70)
    print(f"QURAN AI - PRODUCTION WHISPER EVALUATION ({mode.upper()} | {split})")
    print(f"Model: {eval_model_id} | Dataset: {dataset_repo} | Device: {device}")
    print("=" * 70)

    processor = WhisperProcessor.from_pretrained(
        eval_model_id,
        language=cfg["model"]["language"],
        task=cfg["model"]["task"],
    )
    model = WhisperForConditionalGeneration.from_pretrained(
        eval_model_id, torch_dtype=dtype
    ).to(device)
    model.eval()

    ds_stream = load_dataset(dataset_repo, split=split, streaming=True)
    wer_metric = evaluate.load("wer")
    cer_metric = evaluate.load("cer")

    preds_uthmani: list[str] = []
    refs_uthmani: list[str] = []
    preds_norm: list[str] = []
    refs_norm: list[str] = []

    for idx, row in enumerate(ds_stream):
        if max_samples is not None and idx >= int(max_samples):
            break
        audio_16k = decode_audio_16k(row["audio"], target_sr=16000)
        inputs = processor(
            audio_16k, sampling_rate=16000, return_tensors="pt"
        ).input_features.to(device, dtype=dtype)

        with torch.no_grad():
            pred_ids = model.generate(inputs)

        pred_text = processor.batch_decode(pred_ids, skip_special_tokens=True)[
            0
        ].strip()
        ref_uthmani = str(row["text_uthmani"]).strip()
        ref_norm = normalize_arabic_text(str(row["text_normalized"]))
        pred_norm = normalize_arabic_text(pred_text)

        preds_uthmani.append(pred_text)
        refs_uthmani.append(ref_uthmani)
        preds_norm.append(pred_norm)
        refs_norm.append(ref_norm)

        if (idx + 1) % 50 == 0:
            print(f"  Evaluated {idx + 1} samples...")

    wer_uthmani = wer_metric.compute(predictions=preds_uthmani, references=refs_uthmani)
    cer_uthmani = cer_metric.compute(predictions=preds_uthmani, references=refs_uthmani)
    wer_norm = wer_metric.compute(predictions=preds_norm, references=refs_norm)

    report = {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "split": split,
        "model_id": eval_model_id,
        "dataset_repo": dataset_repo,
        "num_samples": len(preds_uthmani),
        "metrics": {
            "wer_diacritic_uthmani_pct": round(wer_uthmani * 100, 2),
            "cer_diacritic_uthmani_pct": round(cer_uthmani * 100, 2),
            "wer_normalized_pct": round(wer_norm * 100, 2),
        },
        "sample_preview": {
            "pred_uthmani": preds_uthmani[0] if preds_uthmani else "",
            "ref_uthmani": refs_uthmani[0] if refs_uthmani else "",
        },
    }

    safe_name = eval_model_id.replace("/", "_")
    out_path = REPORTS_DIR / f"eval_{mode}_{split}_{safe_name}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("-" * 70)
    print(f"Samples Evaluated:            {report['num_samples']}")
    print(
        f"WER (Diacritic/Uthmani):      {report['metrics']['wer_diacritic_uthmani_pct']}%"
    )
    print(
        f"CER (Diacritic/Uthmani):      {report['metrics']['cer_diacritic_uthmani_pct']}%"
    )
    print(f"WER (Normalized):             {report['metrics']['wer_normalized_pct']}%")
    print(f"Report Saved:                 {out_path}")
    print("=" * 70)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate Whisper model on QuranAI Gold ASR splits"
    )
    parser.add_argument("--mode", choices=["pilot", "full"], default="pilot")
    parser.add_argument("--split", choices=["val", "test"], default="test")
    parser.add_argument(
        "--model-id",
        type=str,
        default=None,
        help="HF model repo or local checkpoint path (defaults to base_model_id)",
    )
    args = parser.parse_args()
    run_evaluation(args.mode, args.split, args.model_id)


if __name__ == "__main__":
    main()
