from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SHORT_VOWEL_TOKENS = {"a", "i", "u", "\u064e", "\u0650", "\u064f"}
LONG_VOWEL_TOKENS = {"ā", "ī", "ū"}
WORD_DELIMITER_TOKENS = {"|", " "}
BLANK_TOKENS = {"<pad>", "[PAD]", "<s>", "</s>", "[UNK]"}


@dataclass(frozen=True)
class FrameToken:
    token: str
    confidence: float
    is_blank: bool = False


def extract_segments_from_ctc_frames(
    frames: list[FrameToken],
    frame_duration_sec: float = 0.02,
    short_vowel_tokens: set[str] | None = None,
    max_short_span_sec: float = 0.35,
    max_long_span_sec: float = 1.20,
) -> dict[str, Any]:
    """
    Commercial-grade CTC frame-to-phoneme & word-boundary extractor.
    Uses onset-to-onset span estimation to overcome CTC spike compression,
    and groups phonemes into words using model delimiter tokens ('|' / ' ').
    """
    if frame_duration_sec <= 0:
        raise ValueError("frame_duration_sec must be positive.")

    vowel_set = short_vowel_tokens or SHORT_VOWEL_TOKENS
    raw_events: list[dict[str, Any]] = []

    idx = 0
    n = len(frames)
    while idx < n:
        cur = frames[idx]
        if cur.is_blank or cur.token in BLANK_TOKENS:
            idx += 1
            continue

        start_idx = idx
        confs = [max(0.0, min(1.0, float(cur.confidence)))]
        idx += 1
        while idx < n and not frames[idx].is_blank and frames[idx].token == cur.token:
            confs.append(max(0.0, min(1.0, float(frames[idx].confidence))))
            idx += 1

        raw_events.append(
            {
                "token": cur.token,
                "start_idx": start_idx,
                "end_idx": idx,
                "start_sec": round(start_idx * frame_duration_sec, 4),
                "raw_end_sec": round(idx * frame_duration_sec, 4),
                "makhraj_confidence": round(sum(confs) / len(confs), 4),
                "is_delimiter": cur.token in WORD_DELIMITER_TOKENS,
            }
        )

    # Compute onset-to-onset durations and group into words
    segments: list[dict[str, Any]] = []
    short_vowel_durations: list[float] = []
    long_vowel_durations: list[float] = []
    words: list[dict[str, Any]] = []
    current_word_segs: list[dict[str, Any]] = []

    def _flush_word() -> None:
        if not current_word_segs:
            return
        w_start = current_word_segs[0]["start_sec"]
        w_end = current_word_segs[-1]["end_sec"]
        w_dur = round(max(w_end - w_start, sum(s["duration_sec"] for s in current_word_segs)), 4)
        w_conf = round(
            sum(s["makhraj_confidence"] for s in current_word_segs) / len(current_word_segs),
            4,
        )
        words.append(
            {
                "word_index": len(words) + 1,
                "phonemes": "".join(s["token"] for s in current_word_segs),
                "start_sec": w_start,
                "end_sec": w_end,
                "duration_sec": w_dur,
                "makhraj_confidence": w_conf,
            }
        )
        current_word_segs.clear()

    total_audio_sec = round(n * frame_duration_sec, 4)

    for i, ev in enumerate(raw_events):
        if ev["is_delimiter"]:
            _flush_word()
            continue

        next_start = raw_events[i + 1]["start_sec"] if i + 1 < len(raw_events) else total_audio_sec
        span = max(ev["raw_end_sec"] - ev["start_sec"], next_start - ev["start_sec"])
        cap = max_long_span_sec if ev["token"] in LONG_VOWEL_TOKENS else max_short_span_sec
        duration = round(min(span, cap), 4)
        end_sec = round(ev["start_sec"] + duration, 4)

        seg = {
            "token": ev["token"],
            "start_sec": ev["start_sec"],
            "end_sec": end_sec,
            "duration_sec": duration,
            "makhraj_confidence": ev["makhraj_confidence"],
        }
        segments.append(seg)
        current_word_segs.append(seg)

        if ev["token"] in vowel_set:
            short_vowel_durations.append(duration)
        elif ev["token"] in LONG_VOWEL_TOKENS:
            long_vowel_durations.append(duration)

    _flush_word()

    return {
        "frame_duration_sec": frame_duration_sec,
        "segment_count": len(segments),
        "word_count": len(words),
        "short_vowel_durations_sec": short_vowel_durations,
        "long_vowel_durations_sec": long_vowel_durations,
        "words": words,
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
        "schema_version": "1.1.0",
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
    model_id: str = "mdalaminsiam/wav2vec2-quran-reverb-v1",
) -> dict[str, Any]:
    """
    Execute GPU/CPU wav2vec2 CTC inference and export word-grouped JSON
    for Juz30CoachingPipeline.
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
            is_blank=(int(pid) == blank_id or str(tok) in BLANK_TOKENS),
        )
        for tok, conf, pid in zip(tokens, conf_vals.cpu().tolist(), pred_ids.cpu().tolist())
    ]

    extracted = extract_segments_from_ctc_frames(frames, frame_duration_sec=frame_sec)
    target_units = extracted["words"] if extracted["words"] else extracted["segments"]

    payload = build_pipeline_payload(
        surah=surah,
        ayah=ayah,
        word_segments=target_units,
        short_vowel_durations_sec=extracted["short_vowel_durations_sec"],
        audio_id=audio_path.stem,
    )
    payload["model_id"] = model_id
    payload["device"] = device
    payload["word_phonemes"] = [w["phonemes"] for w in extracted["words"]]
    payload["long_vowel_durations_sec"] = extracted["long_vowel_durations_sec"]

    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload
