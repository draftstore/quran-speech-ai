"""QuranAI FastAPI Bridge for VueJS Frontend & Laravel Backend.

Endpoints:
  GET  /api/v1/health                     - Service health & scheduler readiness
  GET  /api/v1/system/info                - Version, release tag, commit, uptime & scheduler telemetry
  GET  /api/v1/surah/{surah_id}/ayahs     - Fetch Ayah rules (Surah 1 built-in)
  POST /api/v1/evaluate                   - Evaluate uploaded recitation audio (1?114 Surahs)
  POST /api/v1/coach/chat                 - Interactive Bengali AI Coach chat
"""

from __future__ import annotations

import json as _json
import logging as _logging
import time as _time
from contextlib import asynccontextmanager as _asynccontextmanager
from fastapi import Request as _Request

import os
import subprocess
import tempfile
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src.quran_data_loader import (
    DEFAULT_QARI_ID,
    QARI_REGISTRY,
    QuranRuleRepository,
    build_ayah_rule,
    list_qaris,
)
from src.asr_engine import EnterpriseASREngine
from src.dual_brain_gate import DualBrainAudioGate
from src.dynamic_coach_brain import DynamicCoachBrain
from src.recitation_evaluator import RecitationEvaluator
from src.audio_denoiser import adaptive_denoise_audio
from src.audio_preflight import AudioPreflightError, inspect_and_load_audio
from src.hybrid_asr_engine import CommercialHybridEvaluator

TARGET_SR = 16000
MAX_AUDIO_MB = int(os.getenv("MAX_AUDIO_UPLOAD_MB", "10"))
MAX_AUDIO_BYTES = MAX_AUDIO_MB * 1024 * 1024


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_git_commit() -> str:
    env_sha = os.getenv("GIT_COMMIT_SHA", "").strip()
    if env_sha:
        return env_sha[:12]
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or "unknown"
    except Exception:
        return "unknown"


def _enum_to_str(val: Any) -> Optional[str]:
    if val is None:
        return None
    return str(getattr(val, "value", val))


def _decode_audio_to_16k_mono(raw_bytes: bytes, filename: str = "audio.wav") -> np.ndarray:
    """Validate and decode uploaded audio bytes to 16kHz mono float32 via audio_preflight."""
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")
    if len(raw_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded audio exceeds maximum allowed size of {MAX_AUDIO_MB} MB.",
        )

    suffix = Path(filename or "audio.webm").suffix or ".webm"
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(raw_bytes)
            tmp_path = Path(tmp.name)
        result = inspect_and_load_audio(tmp_path, target_sr=TARGET_SR)
        return np.asarray(result.waveform, dtype=np.float32)
    except AudioPreflightError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Audio preflight rejected '{filename}': {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Could not decode audio file '{filename}': {exc}",
        ) from exc
    finally:
        if tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _build_dynamic_rule(surah_id: int, ayah_id: int, uthmani: str) -> Dict[str, Any]:
    """Construct a dynamic rule dictionary for any of the 114 Surahs."""
    words = [w for w in uthmani.strip().split() if w]
    est_min_dur = round(max(1.2, len(words) * 0.45), 2)
    return {
        "surah": surah_id,
        "ayah": ayah_id,
        "uthmani": uthmani.strip(),
        "uccharon_bn": "",
        "words_bn": words,
        "qari_url": f"https://everyayah.com/data/Husary_128kbps/{surah_id:03d}{ayah_id:03d}.mp3",
        "min_duration_sec": est_min_dur,
        "allow_mid_pause": len(words) >= 8,
        "breath_guide_bn": "",
    }


class BridgeScheduler:
    """Lightweight background scheduler for periodic health/telemetry refresh & cleanup."""

    def __init__(self, interval_sec: float = 30.0) -> None:
        self.interval_sec = max(1.0, float(interval_sec))
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.running: bool = False
        self.tick_count: int = 0
        self.last_tick_at: Optional[str] = None
        self.last_status: str = "idle"
        self.last_error: Optional[str] = None

    def run_once(self) -> None:
        """Execute one scheduled housekeeping & telemetry refresh cycle."""
        try:
            cache_dir = Path("data/audio_cache")
            if cache_dir.exists() and cache_dir.is_dir():
                now_ts = time.time()
                max_age_sec = int(os.getenv("CACHE_MAX_AGE_SEC", "86400"))
                for item in cache_dir.iterdir():
                    if item.is_file():
                        try:
                            if (now_ts - item.stat().st_mtime) > max_age_sec:
                                item.unlink(missing_ok=True)
                        except OSError:
                            pass
            self.tick_count += 1
            self.last_tick_at = _iso_now()
            self.last_status = "healthy"
            self.last_error = None
        except Exception as exc:
            self.last_status = "degraded"
            self.last_error = str(exc)

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            self.run_once()
            if self._stop_event.wait(timeout=self.interval_sec):
                break

    def start(self) -> None:
        if self.running:
            return
        self._stop_event.clear()
        self.running = True
        self._thread = threading.Thread(target=self._loop, name="quranai-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self.running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "running": self.running,
            "interval_sec": self.interval_sec,
            "tick_count": self.tick_count,
            "last_tick_at": self.last_tick_at,
            "last_status": self.last_status,
            "last_error": self.last_error,
        }


class BridgeRuntime:
    """Lazy-initialized runtime container for ML engines, rules, and background scheduler."""

    def __init__(self) -> None:
        self.started_at_monotonic: float = time.monotonic()
        self.started_at_iso: str = _iso_now()
        self.commit_sha: str = _resolve_git_commit()
        self._asr: Optional[EnterpriseASREngine] = None
        self._gate: Optional[DualBrainAudioGate] = None
        self._evaluator: Optional[RecitationEvaluator] = None
        self._hybrid_evaluator: Optional[CommercialHybridEvaluator] = None
        self._coach: Optional[DynamicCoachBrain] = None
        self._repo: QuranRuleRepository = QuranRuleRepository()
        self._scheduler: Optional[BridgeScheduler] = None

    @property
    def version(self) -> str:
        return os.getenv("QURANAI_VERSION", "1.0.0").strip() or "1.0.0"

    @property
    def release_tag(self) -> str:
        return os.getenv("QURANAI_RELEASE_TAG", f"v{self.version}").strip()

    @property
    def environment(self) -> str:
        return os.getenv("QURANAI_ENV", "development").strip() or "development"

    @property
    def repo(self) -> QuranRuleRepository:
        return self._repo

    @property
    def fatiha_rules(self) -> List[Dict[str, Any]]:
        return self._repo.get_surah_rules(1) or []

    @property
    def gate(self) -> DualBrainAudioGate:
        if self._gate is None:
            self._asr = EnterpriseASREngine()
            self._gate = DualBrainAudioGate(self._asr)
        return self._gate

    @property
    def evaluator(self) -> RecitationEvaluator:
        if self._evaluator is None:
            self._evaluator = RecitationEvaluator()
        return self._evaluator

    @property
    def hybrid_evaluator(self) -> CommercialHybridEvaluator:
        if self._hybrid_evaluator is None:
            self._hybrid_evaluator = CommercialHybridEvaluator(evaluator=self.evaluator)
        return self._hybrid_evaluator

    @property
    def coach(self) -> DynamicCoachBrain:
        if self._coach is None:
            self._coach = DynamicCoachBrain()
        return self._coach

    @property
    def scheduler(self) -> BridgeScheduler:
        if self._scheduler is None:
            interval = float(os.getenv("SCHEDULER_INTERVAL_SEC", "30.0"))
            self._scheduler = BridgeScheduler(interval_sec=interval)
        return self._scheduler

    def uptime_sec(self) -> float:
        return round(max(0.0, time.monotonic() - self.started_at_monotonic), 2)


runtime = BridgeRuntime()


@asynccontextmanager
async def lifespan(_: FastAPI):
    enable_scheduler = os.getenv("ENABLE_SCHEDULER", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    if enable_scheduler:
        runtime.scheduler.start()

    # Commercial Pre-Warmup: initialize gate & hybrid evaluator once at startup
    prewarm_env = os.getenv("PREWARM_MODELS", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    if prewarm_env:
        try:
            _ = runtime.gate
            _ = runtime.hybrid_evaluator
        except Exception:
            pass
    try:
        yield
    finally:
        runtime.scheduler.stop()


class EvaluationResponse(BaseModel):
    surah_id: int
    ayah_id: int
    passed: bool
    score_pct: float
    primary_reason: Optional[str] = None
    failure_reasons: List[str] = Field(default_factory=list)
    error_summary: str = ""
    feedback_bn: str = ""
    missing_words: List[Any] = Field(default_factory=list)
    wrong_words: List[Any] = Field(default_factory=list)
    extra_words: List[Any] = Field(default_factory=list)
    harakat_issues: List[Any] = Field(default_factory=list)
    word_order_error: bool = False
    audio_duration_sec: float = 0.0
    snr_db: float = 0.0
    transcript_ar: str = ""


class CoachChatRequest(BaseModel):
    user_text_bn: str = Field(..., min_length=1, description="Student message in Bengali")
    session_context: Dict[str, Any] = Field(default_factory=dict)


def verify_api_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    """Enforce X-API-Key when QURANAI_API_KEY is configured."""
    expected = os.getenv("QURANAI_API_KEY", "").strip()
    if expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header.")


cors_env = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://localhost:8000",
)
allowed_origins = [o.strip() for o in cors_env.split(",") if o.strip()]

app = FastAPI(
    title="QuranAI Speech Engine Bridge",
    description="Commercial REST API connecting QuranAI ML Engine with Laravel, VueJS & Admin Dashboard.",
    version=os.getenv("QURANAI_VERSION", "1.0.0"),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/v1/health")
def health_check() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "quranai-bridge",
        "version": runtime.version,
        "release_tag": runtime.release_tag,
        "environment": runtime.environment,
        "uptime_sec": runtime.uptime_sec(),
        "builtin_surah_1_ayahs": len(runtime.fatiha_rules),
        "scheduler": runtime.scheduler.to_dict(),
    }


@app.get("/api/v1/system/info", dependencies=[Depends(verify_api_key)])
def system_info() -> Dict[str, Any]:
    return {
        "service": "quranai-bridge",
        "version": runtime.version,
        "release_tag": runtime.release_tag,
        "environment": runtime.environment,
        "git_commit": runtime.commit_sha,
        "started_at": runtime.started_at_iso,
        "uptime_sec": runtime.uptime_sec(),
        "models": {
            "asr_cloud_model": os.getenv("GROQ_ASR_MODEL", "whisper-large-v3"),
            "coach_model": os.getenv("COACH_MODEL", "gemini-3.5-flash-lite"),
            "bundled_surahs_count": len(runtime.repo.list_surahs()),
            "juz30_loaded": runtime.repo.is_juz30_complete(),
            "supported_surahs": "1-114 (Surah 1 + Juz 30 bundled, others dynamic uthmani)",
        },
        "scheduler": runtime.scheduler.to_dict(),
    }


@app.get("/api/v1/surahs", dependencies=[Depends(verify_api_key)])
def list_bundled_surahs() -> Dict[str, Any]:
    surahs = runtime.repo.list_surahs()
    return {
        "total_surahs": len(surahs),
        "juz30_complete": runtime.repo.is_juz30_complete(),
        "surahs": surahs,
    }


@app.get("/api/v1/qaris", dependencies=[Depends(verify_api_key)])
def get_supported_qaris() -> Dict[str, Any]:
    return {
        "default_qari": DEFAULT_QARI_ID,
        "total_qaris": len(QARI_REGISTRY),
        "qaris": list_qaris(),
    }


@app.get("/api/v1/surah/{surah_id}/ayahs", dependencies=[Depends(verify_api_key)])
def get_surah_ayahs(surah_id: int, qari: str = DEFAULT_QARI_ID) -> Dict[str, Any]:
    qari_key = qari.strip().lower()
    if qari_key not in QARI_REGISTRY:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported qari '{qari}'. Supported: {', '.join(sorted(QARI_REGISTRY.keys()))}",
        )
    rules = runtime.repo.get_surah_rules(surah_id, qari_id=qari_key)
    if rules:
        return {
            "surah_id": surah_id,
            "qari_id": qari_key,
            "total_ayahs": len(rules),
            "ayahs": rules,
        }
    raise HTTPException(
        status_code=404,
        detail=(
            f"Surah {surah_id} rules are not bundled locally. "
            "Pass 'uthmani' text dynamically to POST /api/v1/evaluate for any of the 114 Surahs."
        ),
    )


@app.post(
    "/api/v1/evaluate",
    response_model=EvaluationResponse,
    dependencies=[Depends(verify_api_key)],
)
async def evaluate_recitation(
    audio: UploadFile = File(..., description="Recitation audio (WAV/WebM/MP3/OGG)"),
    surah_id: int = Form(1, ge=1, le=114),
    ayah_id: int = Form(1, ge=1),
    uthmani: Optional[str] = Form(None, description="Required for Surah 2-114 dynamic evaluation"),
    prev_score: Optional[float] = Form(None),
    attempt_num: int = Form(1, ge=1),
    has_long_pause: bool = Form(False),
) -> EvaluationResponse:
    bundled_rules = runtime.repo.get_surah_rules(surah_id)
    if bundled_rules and not uthmani:
        all_rules = bundled_rules
        rule = next((r for r in all_rules if int(r.get("ayah", 0)) == ayah_id), None)
        if rule is None:
            raise HTTPException(
                status_code=404, detail=f"Surah {surah_id} Ayah {ayah_id} not found."
            )
    else:
        if not uthmani or not uthmani.strip():
            raise HTTPException(
                status_code=422,
                detail=f"Field 'uthmani' is required for unbundled Surah {surah_id}.",
            )
        rule = build_ayah_rule(surah_id, ayah_id, uthmani)
        all_rules = [rule]

    raw_bytes = await audio.read()
    audio_16k = _decode_audio_to_16k_mono(raw_bytes, filename=audio.filename or "audio.wav")
    duration_sec = round(float(len(audio_16k)) / TARGET_SR, 3)
    if duration_sec < 0.25:
        raise HTTPException(status_code=400, detail="Audio clip is too short (< 0.25s).")

    denoise_res = adaptive_denoise_audio(audio_16k, sr=TARGET_SR, use_vad=True)
    audio_16k = denoise_res.waveform
    duration_sec = round(float(len(audio_16k)) / TARGET_SR, 3)
    if duration_sec < 0.25:
        raise HTTPException(status_code=400, detail="Recitation speech is too short (< 0.25s).")
    snr_db = float(denoise_res.snr_after_db)
    gate_res = runtime.gate.analyze_turn(audio_16k, rule, all_rules)
    hybrid_out = runtime.hybrid_evaluator.evaluate_with_cascade(
        tier1_gate_res=gate_res,
        speech_span_sec=duration_sec,
        has_long_pause=has_long_pause,
        rule=rule,
        all_rules=all_rules,
        audio_16k=audio_16k,
        sr=TARGET_SR,
        snr_db=snr_db,
        prev_score=prev_score,
        attempt_num=attempt_num,
    )
    eval_res = hybrid_out.result

    return EvaluationResponse(
        surah_id=surah_id,
        ayah_id=ayah_id,
        passed=bool(eval_res.passed),
        score_pct=round(float(eval_res.score_pct), 2),
        primary_reason=_enum_to_str(eval_res.primary_reason),
        failure_reasons=[
            s for s in (_enum_to_str(r) for r in (eval_res.failure_reasons or [])) if s
        ],
        error_summary=str(eval_res.error_summary or ""),
        feedback_bn=str(eval_res.feedback_bn or ""),
        missing_words=list(eval_res.missing_words or []),
        wrong_words=list(eval_res.wrong_words or []),
        extra_words=list(eval_res.extra_words or []),
        harakat_issues=list(eval_res.harakat_issues or []),
        word_order_error=bool(eval_res.word_order_error),
        audio_duration_sec=duration_sec,
        snr_db=round(snr_db, 2),
        transcript_ar=str(
            hybrid_out.transcript_used or gate_res.get("transcript", gate_res.get("text", "")) or ""
        ),
    )


@app.post("/api/v1/coach/chat", dependencies=[Depends(verify_api_key)])
def coach_chat(payload: CoachChatRequest) -> Dict[str, Any]:
    return runtime.coach.respond(
        user_text_bn=payload.user_text_bn,
        session_context=payload.session_context,
    )


# --- Production Observability & Startup Warmup (MLOps #4 & #5) ---

_obs_logger = _logging.getLogger("quranai.observability")


@_asynccontextmanager
async def _quranai_lifespan(_app: FastAPI):
    try:
        from src.audio_denoiser import _get_silero_vad_model

        _get_silero_vad_model()
        _obs_logger.info(
            _json.dumps({"event": "startup_warmup", "component": "silero_vad_onnx", "status": "ok"})
        )
    except Exception as exc:
        _obs_logger.warning(
            _json.dumps(
                {
                    "event": "startup_warmup",
                    "component": "silero_vad_onnx",
                    "status": "skipped",
                    "error": str(exc),
                }
            )
        )
    yield


app.router.lifespan_context = _quranai_lifespan


@app.middleware("http")
async def _observability_middleware(request: _Request, call_next):
    t0 = _time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((_time.perf_counter() - t0) * 1000.0, 3)
    response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
    _obs_logger.info(
        _json.dumps(
            {
                "event": "http_request",
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "process_time_ms": elapsed_ms,
            }
        )
    )
    return response
