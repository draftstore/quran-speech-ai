from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import tempfile
import time
from typing import Any
import uuid

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
import librosa  # type: ignore[import-untyped]
import numpy as np
import torch  # type: ignore[import-untyped]
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor  # type: ignore[import-untyped]

from src.ctc_forced_aligner import align_ayah_words_from_log_probs
from src.juz30_coaching_pipeline import Juz30CoachingPipeline
from src.ml_security import (
    PINNED_WAV2VEC2_MODEL_ID,
    PINNED_WAV2VEC2_REVISION,
    SecurityViolationError,
    validate_audio_file,
    verify_quran_reference_integrity,
)
from src.storage_adapter import capture_recitation_async, get_telemetry_summary
from src.tajweed_grammar_mapper import parse_uthmani_verses

ROOT = Path(__file__).resolve().parent.parent
MODEL_ID = PINNED_WAV2VEC2_MODEL_ID

INFERENCE_TIMEOUT_SEC = float(os.getenv("QURANAI_INFERENCE_TIMEOUT_SEC", "120.0"))
RATE_LIMIT_PER_MIN = int(os.getenv("QURANAI_RATE_LIMIT_PER_MIN", "60"))
MAX_CONCURRENT_INFERENCES = int(os.getenv("QURANAI_MAX_CONCURRENT_INFERENCES", "4"))
MAX_UPLOAD_BYTES = int(os.getenv("QURANAI_MAX_UPLOAD_BYTES", str(25 * 1024 * 1024)))
TRUSTED_PROXIES = frozenset(
    p.strip() for p in os.getenv("QURANAI_TRUSTED_PROXIES", "127.0.0.1,::1").split(",") if p.strip()
)
_SENSITIVE_ML_KEYS = frozenset(
    {"raw_logits", "log_probs", "hidden_states", "attentions", "input_values"}
)

_SEC_LOGGER = logging.getLogger("quranai.security")
_STATE: dict[str, Any] = {}
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_SECURITY_EVENTS: deque[dict[str, Any]] = deque(maxlen=500)
_ACTIVE_INFERENCES = 0


def _log_security_event(event: str, client_ip: str, path: str, detail: str) -> None:
    """Emit structured JSON security audit log for incident detection."""
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "ip": client_ip,
        "path": path,
        "detail": detail,
    }
    _SECURITY_EVENTS.append(entry)
    _SEC_LOGGER.warning(json.dumps(entry, ensure_ascii=False))


def _get_client_ip(request: Request) -> str:
    """Resolve real client IP while blocking X-Forwarded-For spoofing from untrusted hosts."""
    direct_ip = request.client.host if request.client else "unknown"
    if direct_ip in TRUSTED_PROXIES:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            candidate = forwarded.split(",")[0].strip()
            if candidate:
                return candidate
        real_ip = request.headers.get("x-real-ip", "").strip()
        if real_ip:
            return real_ip
    return direct_ip


def _enforce_rate_limit(request: Request) -> str:
    """Sliding-window per-IP rate limiter for inference endpoints. Returns resolved client IP."""
    client_ip = _get_client_ip(request)
    limit = RATE_LIMIT_PER_MIN
    if limit <= 0:
        return client_ip
    now = time.monotonic()
    bucket = _RATE_BUCKETS[client_ip]
    cutoff = now - 60.0
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    if len(bucket) >= limit:
        _log_security_event(
            "RATE_LIMIT_EXCEEDED", client_ip, request.url.path, f"limit={limit}/min"
        )
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Please wait before submitting more recitations.",
        )
    bucket.append(now)
    return client_ip


async def _read_upload_bounded(audio: UploadFile, client_ip: str, path: str) -> bytes:
    """Stream-read upload with hard byte ceiling to prevent 2GB RAM OOM DoS."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await audio.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            _log_security_event("UPLOAD_TOO_LARGE", client_ip, path, f"limit={MAX_UPLOAD_BYTES}")
            raise HTTPException(
                status_code=413,
                detail=f"Audio file exceeds maximum allowed size ({MAX_UPLOAD_BYTES // (1024 * 1024)} MB).",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _strip_sensitive_ml_fields(obj: Any) -> Any:
    """Recursively strips raw ML tensors/logits while keeping all coaching fields intact."""
    if isinstance(obj, dict):
        return {
            k: _strip_sensitive_ml_fields(v) for k, v in obj.items() if k not in _SENSITIVE_ML_KEYS
        }
    if isinstance(obj, list):
        return [_strip_sensitive_ml_fields(item) for item in obj]
    return obj


@asynccontextmanager
async def lifespan(_app: FastAPI):
    uthmani_path = ROOT / "data" / "reference" / "quran-uthmani.txt"
    verify_quran_reference_integrity(uthmani_path)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(MODEL_ID, revision=PINNED_WAV2VEC2_REVISION)
    model = Wav2Vec2ForCTC.from_pretrained(
        MODEL_ID, revision=PINNED_WAV2VEC2_REVISION, use_safetensors=True
    ).to(device)
    model.eval()

    _STATE["device"] = device
    _STATE["processor"] = processor
    _STATE["model"] = model
    _STATE["vocab"] = processor.tokenizer.get_vocab()
    _STATE["blank_id"] = int(processor.tokenizer.pad_token_id)
    _STATE["verses"] = parse_uthmani_verses(uthmani_path, juz30_only=True)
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
        "model_revision": PINNED_WAV2VEC2_REVISION,
        "device": _STATE.get("device", "uninitialized"),
        "indexed_verses": len(_STATE.get("verses", {})),
    }


@app.get("/v1/telemetry/summary")
def telemetry_summary(recent_limit: int = 10) -> dict[str, Any]:
    return get_telemetry_summary(recent_limit=recent_limit)


def _run_single_ayah_inference(
    tmp_path: Path, surah: int, ayah: int, verse_text: str
) -> dict[str, Any]:
    try:
        waveform, sr = librosa.load(str(tmp_path), sr=16000)
    except Exception as exc:
        raise ValueError(f"Corrupt or undecodable audio stream: {type(exc).__name__}") from exc

    if waveform is None or len(waveform) == 0:
        raise ValueError("Decoded audio waveform is empty.")

    processor = _STATE["processor"]
    model = _STATE["model"]
    device = _STATE["device"]

    inputs = processor(waveform, sampling_rate=sr, return_tensors="pt", padding=True)
    with torch.no_grad():
        logits = model(inputs.input_values.to(device)).logits[0]
        log_probs = torch.log_softmax(logits, dim=-1).cpu().tolist()

    frame_sec = (len(waveform) / sr) / max(len(log_probs), 1)
    words = [w for w in verse_text.split() if w.strip()]

    aligned = align_ayah_words_from_log_probs(
        log_probs=log_probs,
        uthmani_words=words,
        vocab=_STATE["vocab"],
        blank_id=_STATE["blank_id"],
        frame_duration_sec=frame_sec,
        surah=surah,
        ayah=ayah,
    )
    return _STATE["pipeline"].evaluate_aligned_recitation(
        aligned_words=aligned["aligned_words"],
        short_vowel_durations_sec=aligned["short_vowel_durations_sec"],
    )


@app.post("/v1/evaluate")
async def evaluate_recitation(
    request: Request,
    background_tasks: BackgroundTasks,
    surah: int = Form(..., ge=78, le=114),
    ayah: int = Form(..., ge=1),
    audio: UploadFile = File(...),
    user_id: str = Form("anonymous"),
    consent_for_training: bool = Form(True),
) -> dict[str, Any]:
    global _ACTIVE_INFERENCES
    client_ip = _enforce_rate_limit(request)

    verses = _STATE.get("verses", {})
    if (surah, ayah) not in verses:
        raise HTTPException(status_code=404, detail=f"Verse {surah}:{ayah} not found in Juz 30.")

    suffix = Path(audio.filename or "audio.mp3").suffix or ".mp3"
    content = await _read_upload_bounded(audio, client_ip, request.url.path)
    if not content:
        _log_security_event("EMPTY_UPLOAD", client_ip, request.url.path, "0-byte payload")
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")

    session_id = uuid.uuid4().hex
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        try:
            validate_audio_file(tmp_path)
        except SecurityViolationError as exc:
            _log_security_event("PREFLIGHT_BLOCKED", client_ip, request.url.path, str(exc))
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if _ACTIVE_INFERENCES >= MAX_CONCURRENT_INFERENCES:
            _log_security_event(
                "CONCURRENCY_SATURATED",
                client_ip,
                request.url.path,
                f"active={_ACTIVE_INFERENCES}/{MAX_CONCURRENT_INFERENCES}",
            )
            raise HTTPException(
                status_code=503,
                detail="Server is at maximum inference capacity. Please retry shortly.",
            )

        _ACTIVE_INFERENCES += 1
        try:
            report = await asyncio.wait_for(
                asyncio.to_thread(
                    _run_single_ayah_inference, tmp_path, surah, ayah, verses[(surah, ayah)]
                ),
                timeout=INFERENCE_TIMEOUT_SEC,
            )
        except TimeoutError as exc:
            _log_security_event(
                "INFERENCE_TIMEOUT",
                client_ip,
                request.url.path,
                f"timeout={INFERENCE_TIMEOUT_SEC:.0f}s",
            )
            raise HTTPException(
                status_code=504,
                detail=f"Inference timed out after {INFERENCE_TIMEOUT_SEC:.0f}s.",
            ) from exc
        except ValueError as exc:
            _log_security_event("CORRUPT_AUDIO_STREAM", client_ip, request.url.path, str(exc))
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            _ACTIVE_INFERENCES = max(0, _ACTIVE_INFERENCES - 1)

        overall_score = float(report.get("overall_score", report.get("score", 0.0)))
        rule_evaluations = list(report.get("rule_evaluations", report.get("word_evaluations", [])))
        background_tasks.add_task(
            capture_recitation_async,
            audio_bytes=content,
            input_suffix=suffix,
            surah=surah,
            ayah=ayah,
            overall_score=overall_score,
            rule_evaluations=rule_evaluations,
            session_id=session_id,
            raw_user_id=user_id,
            consent_for_training=consent_for_training,
        )

        return _strip_sensitive_ml_fields(
            {
                "session_id": session_id,
                "surah": surah,
                "ayah": ayah,
                "ayah_text_uthmani": verses[(surah, ayah)],
                **report,
            }
        )
    finally:
        tmp_path.unlink(missing_ok=True)


DASHBOARD_FILE = Path(__file__).resolve().parent.parent / "web" / "index.html"


@app.get("/", include_in_schema=False)
def serve_dashboard() -> FileResponse:
    """Serve the interactive QuranAI quality gate and benchmark workbench."""
    if not DASHBOARD_FILE.is_file():
        raise HTTPException(status_code=404, detail="Dashboard UI not found.")
    return FileResponse(DASHBOARD_FILE, media_type="text/html; charset=utf-8")


def _evaluate_waveform_on_ayah(
    waveform_16k: np.ndarray,
    sr: int,
    surah: int,
    ayah: int,
    verse_text: str,
    word_rules: dict[int, str] | None = None,
) -> dict[str, Any]:
    """Run CTC forced alignment and recitation evaluation on a 16kHz ayah waveform."""
    wav = np.asarray(waveform_16k, dtype=np.float32)
    processor = _STATE["processor"]
    model = _STATE["model"]
    device = _STATE["device"]
    inputs = processor(wav, sampling_rate=sr, return_tensors="pt", padding=True)
    with torch.no_grad():
        logits = model(inputs.input_values.to(device)).logits[0]
        log_probs = torch.log_softmax(logits, dim=-1).cpu().tolist()
    frame_sec = len(wav) / sr / max(len(log_probs), 1)
    words = [w for w in verse_text.split() if w.strip()]
    aligned = align_ayah_words_from_log_probs(
        log_probs=log_probs,
        uthmani_words=words,
        vocab=_STATE["vocab"],
        blank_id=_STATE["blank_id"],
        frame_duration_sec=frame_sec,
        surah=surah,
        ayah=ayah,
        word_rules=word_rules,
    )
    report = _STATE["pipeline"].evaluate_aligned_recitation(
        aligned_words=aligned["aligned_words"],
        short_vowel_durations_sec=aligned["short_vowel_durations_sec"],
    )
    return {
        "surah": surah,
        "ayah": ayah,
        "ayah_text_uthmani": verse_text,
        **report,
    }


def _run_surah_segmented_inference(
    tmp_path: Path,
    surah: int,
    ayah_texts: dict[int, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    from src.surah_segmenter import slice_surah_audio_by_ayahs

    try:
        segments = slice_surah_audio_by_ayahs(
            audio_path=tmp_path,
            surah=surah,
            ayah_texts=ayah_texts,
            sample_rate=16000,
        )
    except Exception as exc:
        raise ValueError(
            f"Corrupt or undecodable surah audio stream: {type(exc).__name__}"
        ) from exc

    ayah_results: list[dict[str, Any]] = []
    capture_items: list[dict[str, Any]] = []

    for seg in segments:
        verse_word_count = len([w for w in ayah_texts[seg.ayah].split() if w.strip()])
        ayah_word_rules: dict[int, str] = {}
        pipeline_obj = _STATE.get("pipeline")
        if pipeline_obj is not None and hasattr(pipeline_obj, "get_word_rules"):
            for w_idx in range(1, verse_word_count + 1):
                w_rules = pipeline_obj.get_word_rules(surah, seg.ayah, w_idx)
                if w_rules:
                    non_base_r = [
                        r["rule_id"] for r in w_rules if r.get("rule_id") != "HARAKAAT_BASE"
                    ]
                    ayah_word_rules[w_idx] = (
                        non_base_r[0] if non_base_r else str(w_rules[0].get("rule_id", ""))
                    )
        eval_res = _evaluate_waveform_on_ayah(
            waveform_16k=seg.audio_16k,
            sr=16000,
            surah=surah,
            ayah=seg.ayah,
            verse_text=ayah_texts[seg.ayah],
            word_rules=ayah_word_rules or None,
        )
        overall_score = float(eval_res.get("overall_score", eval_res.get("score", 0.0)))
        rule_evaluations = list(
            eval_res.get("rule_evaluations", eval_res.get("word_evaluations", []))
        )
        if seg.audio_16k.size > 0:
            import io
            import soundfile as sf

            buf = io.BytesIO()
            sf.write(buf, seg.audio_16k, 16000, format="WAV")
            capture_items.append(
                {
                    "audio_bytes": buf.getvalue(),
                    "ayah": seg.ayah,
                    "overall_score": overall_score,
                    "rule_evaluations": rule_evaluations,
                }
            )
        ayah_results.append(
            {
                **eval_res,
                "start_sec": seg.start_sec,
                "end_sec": seg.end_sec,
                "duration_sec": seg.duration_sec,
                "segmentation_method": seg.method,
            }
        )
    return ayah_results, capture_items


@app.post("/v1/evaluate/surah")
async def evaluate_surah_segmented(
    request: Request,
    background_tasks: BackgroundTasks,
    surah: int = Form(..., ge=78, le=114),
    start_ayah: int = Form(1, ge=1),
    end_ayah: int | None = Form(None, ge=1),
    audio: UploadFile = File(...),
    user_id: str = Form("anonymous"),
    consent_for_training: bool = Form(True),
) -> dict[str, Any]:
    """Slice a full-surah or ayah-range audio file into per-ayah segments and evaluate each."""
    global _ACTIVE_INFERENCES
    client_ip = _enforce_rate_limit(request)

    verses = _STATE.get("verses", {})
    surah_ayahs = sorted(a for (s, a) in verses if s == surah)
    if not surah_ayahs:
        raise HTTPException(status_code=404, detail=f"Surah {surah} not found in Juz 30.")

    resolved_end = surah_ayahs[-1] if end_ayah is None else end_ayah
    if start_ayah > resolved_end:
        raise HTTPException(status_code=400, detail="start_ayah must not exceed end_ayah.")

    selected_ayahs = [a for a in surah_ayahs if start_ayah <= a <= resolved_end]
    if not selected_ayahs:
        raise HTTPException(
            status_code=404,
            detail=f"No verses found for surah {surah} in range {start_ayah}..{resolved_end}.",
        )

    suffix = Path(audio.filename or "audio.mp3").suffix or ".mp3"
    content = await _read_upload_bounded(audio, client_ip, request.url.path)
    if not content:
        _log_security_event("EMPTY_UPLOAD", client_ip, request.url.path, "0-byte payload")
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")

    session_id = uuid.uuid4().hex
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        try:
            validate_audio_file(tmp_path)
        except SecurityViolationError as exc:
            _log_security_event("PREFLIGHT_BLOCKED", client_ip, request.url.path, str(exc))
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if _ACTIVE_INFERENCES >= MAX_CONCURRENT_INFERENCES:
            _log_security_event(
                "CONCURRENCY_SATURATED",
                client_ip,
                request.url.path,
                f"active={_ACTIVE_INFERENCES}/{MAX_CONCURRENT_INFERENCES}",
            )
            raise HTTPException(
                status_code=503,
                detail="Server is at maximum inference capacity. Please retry shortly.",
            )

        ayah_texts = {a: verses[(surah, a)] for a in selected_ayahs}
        _ACTIVE_INFERENCES += 1
        try:
            ayah_results, capture_items = await asyncio.wait_for(
                asyncio.to_thread(_run_surah_segmented_inference, tmp_path, surah, ayah_texts),
                timeout=INFERENCE_TIMEOUT_SEC,
            )
        except TimeoutError as exc:
            _log_security_event(
                "INFERENCE_TIMEOUT",
                client_ip,
                request.url.path,
                f"timeout={INFERENCE_TIMEOUT_SEC:.0f}s",
            )
            raise HTTPException(
                status_code=504,
                detail=f"Surah inference timed out after {INFERENCE_TIMEOUT_SEC:.0f}s.",
            ) from exc
        except ValueError as exc:
            _log_security_event("CORRUPT_AUDIO_STREAM", client_ip, request.url.path, str(exc))
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            _ACTIVE_INFERENCES = max(0, _ACTIVE_INFERENCES - 1)

        if consent_for_training:
            for item in capture_items:
                background_tasks.add_task(
                    capture_recitation_async,
                    audio_bytes=item["audio_bytes"],
                    input_suffix=".wav",
                    surah=surah,
                    ayah=item["ayah"],
                    overall_score=item["overall_score"],
                    rule_evaluations=item["rule_evaluations"],
                    session_id=session_id,
                    raw_user_id=user_id,
                    consent_for_training=consent_for_training,
                )

        avg_score = round(
            sum(float(r.get("overall_score", r.get("score", 0.0))) for r in ayah_results)
            / max(len(ayah_results), 1),
            2,
        )
        return _strip_sensitive_ml_fields(
            {
                "session_id": session_id,
                "surah": surah,
                "start_ayah": selected_ayahs[0],
                "end_ayah": selected_ayahs[-1],
                "ayah_count": len(ayah_results),
                "average_score": avg_score,
                "results": ayah_results,
            }
        )
    finally:
        tmp_path.unlink(missing_ok=True)
