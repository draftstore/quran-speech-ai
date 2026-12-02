import argparse
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import evaluate
import librosa
import soundfile as sf
import torch
import yaml
from datasets import load_dataset
from transformers import (
    Seq2SeqTrainer,
    Seq2SeqTrainingArguments,
    WhisperForConditionalGeneration,
    WhisperProcessor,
    set_seed,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TRAIN_CONFIG = PROJECT_ROOT / "configs" / "whisper_train_config.yaml"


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


@dataclass
class DataCollatorSpeechSeq2SeqWithPadding:
    processor: Any
    decoder_start_token_id: int

    def __call__(self, features: list[dict[str, Any]]) -> dict[str, torch.Tensor]:
        input_features = [{"input_features": f["input_features"]} for f in features]
        batch = self.processor.feature_extractor.pad(
            input_features, return_tensors="pt"
        )

        label_features = [{"input_ids": f["labels"]} for f in features]
        labels_batch = self.processor.tokenizer.pad(label_features, return_tensors="pt")

        labels = labels_batch["input_ids"].masked_fill(
            labels_batch.attention_mask.ne(1), -100
        )
        if (labels[:, 0] == self.decoder_start_token_id).all().cpu().item():
            labels = labels[:, 1:]

        batch["labels"] = labels
        return batch


def train(mode: str) -> None:
    cfg = load_yaml(TRAIN_CONFIG)
    model_cfg = cfg["model"]
    mode_cfg = cfg["datasets"][mode]
    train_cfg = cfg["training"]

    set_seed(int(train_cfg["seed"]))
    base_model_id = model_cfg["base_model_id"]
    dataset_repo = mode_cfg["dataset_repo"]
    hub_model_repo = mode_cfg["hub_model_repo"]
    target_col = model_cfg["target_column"]
    max_label_len = int(model_cfg["max_label_length"])

    use_bf16 = torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    use_fp16 = torch.cuda.is_available() and not use_bf16

    print("=" * 70)
    print(f"QURAN AI - PRODUCTION WHISPER FINE-TUNING (MODE: {mode.upper()})")
    print(f"Base Model: {base_model_id} -> Target Hub Repo: {hub_model_repo}")
    print(f"Precision:  bf16={use_bf16}, fp16={use_fp16}")
    print("=" * 70)

    processor = WhisperProcessor.from_pretrained(
        base_model_id,
        language=model_cfg["language"],
        task=model_cfg["task"],
    )
    model = WhisperForConditionalGeneration.from_pretrained(base_model_id)
    model.generation_config.language = model_cfg["language"]
    model.generation_config.task = model_cfg["task"]
    model.generation_config.forced_decoder_ids = None
    model.config.use_cache = False

    ds_train = load_dataset(dataset_repo, split="train", streaming=True)
    ds_val = load_dataset(dataset_repo, split="val", streaming=True)

    eval_limit = mode_cfg.get("eval_max_samples")
    if eval_limit is not None:
        ds_val = ds_val.take(int(eval_limit))

    def prepare_example(batch: dict) -> dict:
        audio_16k = decode_audio_16k(batch["audio"], target_sr=16000)
        batch["input_features"] = processor.feature_extractor(
            audio_16k, sampling_rate=16000
        ).input_features[0]
        batch["labels"] = processor.tokenizer(
            str(batch[target_col]),
            truncation=True,
            max_length=max_label_len,
        ).input_ids
        return batch

    ds_train = ds_train.shuffle(seed=int(train_cfg["seed"]), buffer_size=500).map(
        prepare_example, remove_columns=list(ds_train.features.keys())
    )
    ds_val = ds_val.map(prepare_example, remove_columns=list(ds_val.features.keys()))

    wer_metric = evaluate.load("wer")
    cer_metric = evaluate.load("cer")

    def compute_metrics(pred):
        pred_ids = pred.predictions
        label_ids = pred.label_ids
        label_ids[label_ids == -100] = processor.tokenizer.pad_token_id

        pred_str = processor.tokenizer.batch_decode(pred_ids, skip_special_tokens=True)
        label_str = processor.tokenizer.batch_decode(
            label_ids, skip_special_tokens=True
        )
        wer = wer_metric.compute(predictions=pred_str, references=label_str)
        cer = cer_metric.compute(predictions=pred_str, references=label_str)
        return {
            "wer_uthmani": round(wer * 100, 2),
            "cer_uthmani": round(cer * 100, 2),
        }

    output_dir = PROJECT_ROOT / "outputs" / f"whisper-small-{mode}"
    training_args = Seq2SeqTrainingArguments(
        output_dir=str(output_dir),
        per_device_train_batch_size=int(mode_cfg["per_device_train_batch_size"]),
        per_device_eval_batch_size=int(mode_cfg["per_device_eval_batch_size"]),
        gradient_accumulation_steps=int(mode_cfg["gradient_accumulation_steps"]),
        learning_rate=float(mode_cfg["learning_rate"]),
        warmup_steps=int(mode_cfg["warmup_steps"]),
        max_steps=int(mode_cfg["max_steps"]),
        gradient_checkpointing=bool(train_cfg["gradient_checkpointing"]),
        bf16=use_bf16,
        fp16=use_fp16,
        eval_strategy="steps",
        eval_steps=int(mode_cfg["eval_steps"]),
        save_strategy="steps",
        save_steps=int(mode_cfg["save_steps"]),
        logging_steps=int(mode_cfg["logging_steps"]),
        predict_with_generate=True,
        generation_max_length=max_label_len,
        save_total_limit=int(train_cfg["save_total_limit"]),
        load_best_model_at_end=True,
        metric_for_best_model="cer_uthmani",
        greater_is_better=False,
        push_to_hub=bool(train_cfg["push_to_hub"]),
        hub_model_id=hub_model_repo,
        hub_private_repo=bool(train_cfg["hub_private_repo"]),
        report_to=["tensorboard"],
    )

    data_collator = DataCollatorSpeechSeq2SeqWithPadding(
        processor=processor,
        decoder_start_token_id=model.config.decoder_start_token_id,
    )

    trainer = Seq2SeqTrainer(
        args=training_args,
        model=model,
        train_dataset=ds_train,
        eval_dataset=ds_val,
        data_collator=data_collator,
        compute_metrics=compute_metrics,
        processing_class=processor,
    )

    trainer.train()
    trainer.push_to_hub(
        commit_message=f"feat(model): complete {mode} Whisper fine-tuning"
    )
    print("=" * 70)
    print(
        f"[SUCCESS] Model & checkpoints pushed to: https://huggingface.co/{hub_model_repo}"
    )
    print("=" * 70)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Production Whisper fine-tuning pipeline for QuranAI"
    )
    parser.add_argument("--mode", choices=["pilot", "full"], default="pilot")
    args = parser.parse_args()
    train(args.mode)


if __name__ == "__main__":
    main()
