from __future__ import annotations

import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import librosa  # type: ignore[import-untyped]
import torch  # type: ignore[import-untyped]
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor  # type: ignore[import-untyped]

from src.ctc_forced_aligner import align_ayah_words_from_log_probs
from src.juz30_coaching_pipeline import Juz30CoachingPipeline
from src.tajweed_grammar_mapper import parse_uthmani_verses

ROOT = Path("D:/QuranAI")
MODEL_ID = "TBOGamer22/wav2vec2-quran-phonetics"

_STATE: dict[str, Any] = {}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(MODEL_ID)
    model = Wav2Vec2ForCTC.from_pretrained(MODEL_ID).to(device)
    model.eval()

    _STATE["device"] = device
    _STATE["processor"] = processor
    _STATE["model"] = model
    _STATE["vocab"] = processor.tokenizer.get_vocab()
    _STATE["blank_id"] = int(processor.tokenizer.pad_token_id)
    _STATE["verses"] = parse_uthmani_verses(
        ROOT / "data" / "reference" / "quran-uthmani.txt", juz30_only=True
    )
    _STATE["pipeline"] = Juz30CoachingPipeline(
        ROOT / "data" / "juz30_grammar_map.json",
        ROOT / "data" / "calibration" / "hujur_calibration.json",
    )
    yield
    _STATE.clear()


app = FastAPI(
    title="QuranAI Juz 30 Tajweed & Makhraj Coaching API",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "model_id": MODEL_ID,
        "device": _STATE.get("device", "uninitialized"),
        "indexed_verses": len(_STATE.get("verses", {})),
    }


@app.post("/v1/evaluate")
async def evaluate_recitation(
    surah: int = Form(..., ge=78, le=114),
    ayah: int = Form(..., ge=1),
    audio: UploadFile = File(...),
) -> dict[str, Any]:
    verses = _STATE.get("verses", {})
    if (surah, ayah) not in verses:
        raise HTTPException(status_code=404, detail=f"Verse {surah}:{ayah} not found in Juz 30.")

    suffix = Path(audio.filename or "audio.mp3").suffix or ".mp3"
    content = await audio.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        waveform, sr = librosa.load(str(tmp_path), sr=16000)
        processor = _STATE["processor"]
        model = _STATE["model"]
        device = _STATE["device"]

        inputs = processor(waveform, sampling_rate=sr, return_tensors="pt", padding=True)
        with torch.no_grad():
            logits = model(inputs.input_values.to(device)).logits[0]
            log_probs = torch.log_softmax(logits, dim=-1).cpu().tolist()

        frame_sec = (len(waveform) / sr) / max(len(log_probs), 1)
        words = [w for w in verses[(surah, ayah)].split() if w.strip()]

        aligned = align_ayah_words_from_log_probs(
            log_probs=log_probs,
            uthmani_words=words,
            vocab=_STATE["vocab"],
            blank_id=_STATE["blank_id"],
            frame_duration_sec=frame_sec,
            surah=surah,
            ayah=ayah,
        )
        report = _STATE["pipeline"].evaluate_aligned_recitation(
            aligned_words=aligned["aligned_words"],
            short_vowel_durations_sec=aligned["short_vowel_durations_sec"],
        )
        return {
            "surah": surah,
            "ayah": ayah,
            "ayah_text_uthmani": verses[(surah, ayah)],
            **report,
        }
    finally:
        tmp_path.unlink(missing_ok=True)
