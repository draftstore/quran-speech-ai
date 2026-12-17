"""Layer 3 Permanent Acoustic Fix: Reverb-Augmented LoRA Fine-Tuning for Wav2Vec2 CTC.

Industry-standard domain adaptation pipeline:
  1. Slices Tier-1 Qari recitations into ayah-level clips using Layer 2
     (segment_surah_whisper) and converts Uthmani text to target phonemes via
     uthmani_word_to_phonemes (zero duplicated logic).
  2. Applies on-the-fly Synthetic Mosque Reverb (RIR convolution) + light additive
     noise so the model learns reverb-invariant emphatic distinctions (ص vs س, etc.).
  3. Fine-tunes LoRA adapters (q_proj, k_proj, v_proj, out_proj) + CTC lm_head on
     TBOGamer22/wav2vec2-quran-phonetics, merges weights, and pushes to HF Hub.

Usage (Cloud T4 GPU - Colab/Kaggle):
  python scripts/train_lora_reverb.py --data-dir data/tier1_bengali_hujurs --epochs 12 --push-to-hub <hf_repo_id>

Usage (Local CPU sanity check):
  python scripts/train_lora_reverb.py --data-dir data/tier1_bengali_hujurs --dry-run
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import random
import re
from typing import Any

import numpy as np
from scipy.signal import fftconvolve
import torch
from torch.utils.data import Dataset
from transformers import (
    Trainer,
    TrainingArguments,
    Wav2Vec2ForCTC,
    Wav2Vec2Processor,
)

from src.audio_preflight import inspect_and_load_audio
from src.ctc_forced_aligner import uthmani_word_to_phonemes
from src.tajweed_grammar_mapper import parse_uthmani_verses
from src.whisper_surah_segmenter import segment_surah_whisper

BASE_MODEL_ID = "TBOGamer22/wav2vec2-quran-phonetics"
TAAWUDH_TEXT = "أَعُوذُ بِٱللَّهِ مِنَ ٱلشَّيْطَـٰنِ ٱلرَّجِيمِ"
SADAQALLAH_TEXT = "صَدَقَ ٱللَّهُ ٱلْعَظِيمُ"
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".flac", ".ogg")
_SURAH_DIR_RE = re.compile(r"^s(\d{3})$")
_SURAH_FILE_RE = re.compile(r"^(\d{3})_")


def apply_synthetic_mosque_reverb(
    waveform: np.ndarray,
    sr: int = 16000,
    rt60_range: tuple[float, float] = (0.35, 1.45),
    wet_mix_range: tuple[float, float] = (0.20, 0.55),
) -> np.ndarray:
    """Convolve waveform with a randomized synthetic Room Impulse Response (RIR)."""
    rt60 = random.uniform(*rt60_range)
    wet = random.uniform(*wet_mix_range)
    rir_len = max(64, int(sr * min(rt60, 1.6)))
    t = np.arange(rir_len, dtype=np.float32) / float(sr)
    decay = np.exp(-6.907755 * t / max(rt60, 0.05))
    noise = np.random.randn(rir_len).astype(np.float32)
    rir = noise * decay
    rir[0] = 1.0  # direct path impulse
    rir /= float(np.sqrt(np.sum(rir**2)) + 1e-8)

    convolved = fftconvolve(waveform, rir, mode="full")[: len(waveform)].astype(np.float32)
    out = (1.0 - wet) * waveform + wet * convolved
    # Optional light microphone noise floor
    if random.random() < 0.5:
        snr_db = random.uniform(18.0, 32.0)
        sig_rms = float(np.sqrt(np.mean(out**2)) + 1e-8)
        noise_rms = sig_rms / (10.0 ** (snr_db / 20.0))
        out = out + np.random.randn(len(out)).astype(np.float32) * noise_rms

    peak = float(np.max(np.abs(out)) + 1e-8)
    if peak > 0.99:
        out = out * (0.98 / peak)
    return out.astype(np.float32)


def encode_uthmani_ayah(text: str, vocab: dict[str, int]) -> list[int]:
    space_id = vocab.get("|", vocab.get(" ", None))
    words = [w for w in (text or "").split() if w.strip()]
    ids: list[int] = []
    for w_i, w in enumerate(words):
        phs = uthmani_word_to_phonemes(
            w, vocab, is_first_word=(w_i == 0), is_waqf_word=(w_i == len(words) - 1)
        )
        for ph in phs:
            if ph in vocab:
                ids.append(int(vocab[ph]))
        if space_id is not None and w_i + 1 < len(words):
            ids.append(int(space_id))
    return ids


@dataclass
class AyahSample:
    audio_16k: np.ndarray
    label_ids: list[int]
    surah: int
    ayah: int
    source: str


def _infer_surah(fpath: Path) -> int | None:
    m_dir = _SURAH_DIR_RE.match(fpath.parent.name)
    if m_dir:
        return int(m_dir.group(1))
    m_file = _SURAH_FILE_RE.match(fpath.name)
    if m_file:
        return int(m_file.group(1))
    return None


def build_ayah_samples(
    data_dir: Path,
    verses: dict[tuple[int, int], str],
    vocab: dict[str, int],
    whisper_size: str = "small",
    device: str = "cpu",
    max_files: int | None = None,
    exclude_pattern: str = "",
) -> list[AyahSample]:
    samples: list[AyahSample] = []
    audio_files: list[tuple[int, Path]] = []

    for f in sorted(data_dir.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in AUDIO_EXTS:
            continue
        if exclude_pattern and exclude_pattern.lower() in f.name.lower():
            print(f"[Hold-Out] Skipping unseen eval file: {f.name}", flush=True)
            continue
        surah = _infer_surah(f)
        if surah is None or not (78 <= surah <= 114):
            continue
        audio_files.append((surah, f))

    if max_files is not None:
        audio_files = audio_files[:max_files]

    compute_type = "float16" if device == "cuda" else "int8"
    for surah, fpath in audio_files:
        print(f"[Dataset] Segmenting Surah {surah:03d}: {fpath.name}", flush=True)
        wav = np.asarray(inspect_and_load_audio(fpath, target_sr=16000).waveform, dtype=np.float32)
        main_ayahs = sorted(k[1] for k in verses if k[0] == surah)
        ayah_nums = [0, *main_ayahs, 999]
        ayah_texts = [TAAWUDH_TEXT, *[verses[(surah, a)] for a in main_ayahs], SADAQALLAH_TEXT]
        segs = segment_surah_whisper(
            waveform_16k=wav,
            surah=surah,
            ayah_numbers=ayah_nums,
            ayah_texts=ayah_texts,
            sr=16000,
            model_size=whisper_size,
            device=device,
            compute_type=compute_type,
        )
        for seg, txt in zip(segs, ayah_texts):
            if seg.ayah in (0, 999) or seg.audio_16k.size < 4000:
                continue
            label_ids = encode_uthmani_ayah(txt, vocab)
            if not label_ids:
                continue
            samples.append(
                AyahSample(
                    audio_16k=seg.audio_16k,
                    label_ids=label_ids,
                    surah=surah,
                    ayah=seg.ayah,
                    source=fpath.name,
                )
            )
    return samples


class QuranReverbCTCDataset(Dataset):
    def __init__(
        self,
        samples: list[AyahSample],
        processor: Wav2Vec2Processor,
        reverb_prob: float = 0.65,
    ) -> None:
        self.samples = samples
        self.processor = processor
        self.reverb_prob = reverb_prob

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> dict[str, Any]:
        s = self.samples[idx]
        wav = s.audio_16k
        if self.reverb_prob > 0.0 and random.random() < self.reverb_prob:
            wav = apply_synthetic_mosque_reverb(wav, sr=16000)
        inputs = self.processor(wav, sampling_rate=16000, return_tensors=None)
        return {
            "input_values": inputs["input_values"][0],
            "labels": s.label_ids,
        }


@dataclass
class DataCollatorCTCWithPadding:
    processor: Wav2Vec2Processor

    def __call__(self, features: list[dict[str, Any]]) -> dict[str, torch.Tensor]:
        input_features = [{"input_values": f["input_values"]} for f in features]
        batch = self.processor.pad(input_features, padding=True, return_tensors="pt")
        max_len = max(len(f["labels"]) for f in features)
        labels = torch.full((len(features), max_len), -100, dtype=torch.long)
        for i, f in enumerate(features):
            lab = f["labels"]
            labels[i, : len(lab)] = torch.tensor(lab, dtype=torch.long)
        batch["labels"] = labels
        return batch


def main() -> None:
    parser = argparse.ArgumentParser(description="Layer 3 Reverb-Augmented LoRA Fine-Tuning")
    parser.add_argument("--data-dir", type=Path, default=Path("data/tier1_bengali_hujurs"))
    parser.add_argument(
        "--uthmani-file", type=Path, default=Path("data/reference/quran-uthmani.txt")
    )
    parser.add_argument("--base-model", type=str, default=BASE_MODEL_ID)
    parser.add_argument(
        "--output-dir", type=Path, default=Path("checkpoints/wav2vec2-quran-reverb-lora")
    )
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--push-to-hub", type=str, default="")
    parser.add_argument("--exclude-pattern", type=str, default="nasser_al_qata")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Verify dataset & augmentation on CPU without training",
    )
    args = parser.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"[Init] Device={device} | BaseModel={args.base_model}", flush=True)

    processor = Wav2Vec2Processor.from_pretrained(args.base_model)
    vocab = processor.tokenizer.get_vocab()
    verses = parse_uthmani_verses(args.uthmani_file, juz30_only=True)

    samples = build_ayah_samples(
        data_dir=args.data_dir,
        verses=verses,
        vocab=vocab,
        whisper_size="small",
        device=device,
        max_files=1 if args.dry_run else None,
        exclude_pattern=args.exclude_pattern,
    )
    print(f"[Dataset] Total ayah clips prepared: {len(samples)}", flush=True)
    if not samples:
        raise RuntimeError(f"No audio samples found under {args.data_dir}")

    if args.dry_run:
        ds = QuranReverbCTCDataset(samples, processor, reverb_prob=1.0)
        item = ds[0]
        print(
            f"[DryRun OK] Sample 0: input_len={len(item['input_values'])}, "
            f"label_len={len(item['labels'])}, reverb_augmentation=OK"
        )
        return

    from peft import LoraConfig, get_peft_model

    model = Wav2Vec2ForCTC.from_pretrained(
        args.base_model,
        ctc_loss_reduction="mean",
        ctc_zero_infinity=True,
        pad_token_id=processor.tokenizer.pad_token_id,
    )
    model.freeze_feature_encoder()

    lora_cfg = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        target_modules=["q_proj", "k_proj", "v_proj", "out_proj"],
        lora_dropout=0.05,
        bias="none",
        modules_to_save=["lm_head"],
    )
    model = get_peft_model(model, lora_cfg)
    model.print_trainable_parameters()

    train_ds = QuranReverbCTCDataset(samples, processor, reverb_prob=0.65)
    collator = DataCollatorCTCWithPadding(processor=processor)

    training_args = TrainingArguments(
        output_dir=str(args.output_dir),
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=2,
        num_train_epochs=args.epochs,
        learning_rate=args.lr,
        warmup_steps=50,
        fp16=False,
        max_grad_norm=1.0,
        logging_steps=10,
        save_strategy="epoch",
        save_total_limit=2,
        report_to="none",
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        data_collator=collator,
    )
    trainer.train()

    merged_dir = args.output_dir / "merged"
    merged_dir.mkdir(parents=True, exist_ok=True)
    merged_model = model.merge_and_unload()
    merged_model.save_pretrained(merged_dir)
    processor.save_pretrained(merged_dir)
    print(f"[Done] Merged model saved to: {merged_dir}", flush=True)

    if args.push_to_hub:
        print(f"[Hub] Pushing merged model to Hugging Face: {args.push_to_hub}", flush=True)
        merged_model.push_to_hub(args.push_to_hub)
        processor.push_to_hub(args.push_to_hub)
        print("[Hub] Push complete!", flush=True)


if __name__ == "__main__":
    main()
