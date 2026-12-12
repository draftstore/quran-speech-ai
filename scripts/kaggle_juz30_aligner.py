from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class FrameToken:
    token: str
    confidence: float
    is_blank: bool = False


def extract_segments_from_ctc_frames(
    frames: list[FrameToken],
    frame_duration_sec: float = 0.02,
    short_vowel_tokens: set[str] | None = None,
) -> dict[str, Any]:
    """
    Collapse frame-level CTC predictions into contiguous phonetic segments,
    computing segment durations, mean makhraj confidence, and short-vowel
    durations for dynamic t_short estimation.
    """
    if frame_duration_sec <= 0:
        raise ValueError("frame_duration_sec must be positive.")

    vowel_set = short_vowel_tokens or {"a", "i", "u", "\u064e", "\u0650", "\u064f"}
    segments: list[dict[str, Any]] = []
    short_vowel_durations: list[float] = []

    idx = 0
    n = len(frames)
    while idx < n:
        cur = frames[idx]
        if cur.is_blank or not cur.token.strip():
            idx += 1
            continue

        start_idx = idx
        confs = [max(0.0, min(1.0, float(cur.confidence)))]
        idx += 1
        while idx < n and not frames[idx].is_blank and frames[idx].token == cur.token:
            confs.append(max(0.0, min(1.0, float(frames[idx].confidence))))
            idx += 1

        duration = round((idx - start_idx) * frame_duration_sec, 4)
        mean_conf = round(sum(confs) / len(confs), 4)
        seg = {
            "token": cur.token,
            "start_sec": round(start_idx * frame_duration_sec, 4),
            "end_sec": round(idx * frame_duration_sec, 4),
            "duration_sec": duration,
            "makhraj_confidence": mean_conf,
        }
        segments.append(seg)
        if cur.token in vowel_set:
            short_vowel_durations.append(duration)

    return {
        "frame_duration_sec": frame_duration_sec,
        "segment_count": len(segments),
        "short_vowel_durations_sec": short_vowel_durations,
        "segments": segments,
    }


def build_pipeline_payload(
    surah: int,
    ayah: int,
    word_segments: list[dict[str, Any]],
    short_vowel_durations_sec: list[float],
    audio_id: str = "sample_audio",
) -> dict[str, Any]:
    """Build the standardized JSON contract consumed by Juz30CoachingPipeline."""
    aligned_words = [
        {
            "surah": surah,
            "ayah": ayah,
            "word_index": i,
            "observed_duration_sec": float(seg["duration_sec"]),
            "makhraj_confidence": float(seg["makhraj_confidence"]),
        }
        for i, seg in enumerate(word_segments, start=1)
    ]
    return {
        "schema_version": "1.0.0",
        "audio_id": audio_id,
        "surah": surah,
        "ayah": ayah,
        "short_vowel_durations_sec": short_vowel_durations_sec,
        "aligned_words": aligned_words,
    }


def run_kaggle_wav2vec2_alignment(
    audio_path: Path,
    surah: int,
    ayah: int,
    output_json: Path,
    model_id: str = "TBOGamer22/wav2vec2-quran-phonetics",
) -> dict[str, Any]:
    """
    Execute GPU/CPU wav2vec2 CTC inference on Kaggle T4 (or local torch env)
    and export standardized JSON for Juz30CoachingPipeline.
    """
    import librosa  # type: ignore[import-untyped]
    import torch  # type: ignore[import-untyped]
    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor  # type: ignore[import-untyped]

    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(model_id)
    model = Wav2Vec2ForCTC.from_pretrained(model_id).to(device)
    model.eval()

    waveform, sr = librosa.load(str(audio_path), sr=16000)
    inputs = processor(waveform, sampling_rate=sr, return_tensors="pt", padding=True)

    with torch.no_grad():
        logits = model(inputs.input_values.to(device)).logits[0]
        probs = torch.softmax(logits, dim=-1)
        conf_vals, pred_ids = torch.max(probs, dim=-1)

    blank_id = processor.tokenizer.pad_token_id
    tokens = processor.tokenizer.convert_ids_to_tokens(pred_ids.cpu().tolist())
    frame_sec = (len(waveform) / sr) / max(len(tokens), 1)

    frames = [
        FrameToken(
            token=str(tok),
            confidence=float(conf),
            is_blank=(int(pid) == blank_id or tok in {"<pad>", "|"}),
        )
        for tok, conf, pid in zip(tokens, conf_vals.cpu().tolist(), pred_ids.cpu().tolist())
    ]

    extracted = extract_segments_from_ctc_frames(frames, frame_duration_sec=frame_sec)
    payload = build_pipeline_payload(
        surah=surah,
        ayah=ayah,
        word_segments=extracted["segments"],
        short_vowel_durations_sec=extracted["short_vowel_durations_sec"],
        audio_id=audio_path.stem,
    )
    payload["model_id"] = model_id
    payload["device"] = device

    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return asdict(FrameToken("", 0.0)) if False else payload
