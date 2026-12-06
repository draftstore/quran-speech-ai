from __future__ import annotations

import io
import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np

try:
    from scipy.signal import butter, sosfilt  # type: ignore

    HAS_SCIPY = True
except Exception:
    HAS_SCIPY = False

try:
    from faster_whisper import WhisperModel  # type: ignore

    HAS_FASTER_WHISPER = True
except Exception:
    WhisperModel = None  # type: ignore
    HAS_FASTER_WHISPER = False

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOCAL_MODEL_DIR = ROOT / "models" / "quranai-whisper-ct2-int8"
GROQ_TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
DEFAULT_CLOUD_MODEL = "whisper-large-v3"


@dataclass(frozen=True)
class WordTiming:
    word: str
    start: float
    end: float

    @property
    def duration(self) -> float:
        return round(max(0.0, self.end - self.start), 3)


@dataclass(frozen=True)
class ASRResult:
    text: str
    backend: str
    latency_sec: float
    words: List[WordTiming] = field(default_factory=list)
    speech_duration_sec: float = 0.0
    last_word_duration_sec: float = 0.0
    error: Optional[str] = None


def condition_studio_audio(
    audio_16k: np.ndarray,
    sample_rate: int = 16000,
    pad_sec: float = 0.30,
    target_rms: float = 0.12,
) -> np.ndarray:
    """
    Studio-grade DSP front-end before ASR:
    1) Mono float32 + DC offset removal
    2) 80Hz High-Pass Filter (removes fan/AC/desk rumble without touching voice)
    3) Safe RMS loudness normalization (-18 dBFS target)
    4) Leading & trailing silence padding (prevents clipping soft m/n endings)
    """
    arr = np.asarray(audio_16k, dtype=np.float32)
    if arr.ndim > 1:
        arr = np.mean(arr, axis=1).astype(np.float32)
    if len(arr) == 0:
        return arr

    # 1. Remove DC offset
    arr = arr - float(np.mean(arr))

    # 2. 80Hz High-Pass Filter
    if HAS_SCIPY and len(arr) > 32:
        try:
            sos = butter(4, 80.0, btype="highpass", fs=sample_rate, output="sos")
            arr = sosfilt(sos, arr).astype(np.float32)
        except Exception:
            pass

    # 3. RMS normalization with soft ceiling
    rms = float(np.sqrt(np.mean(np.square(arr))))
    if rms > 1e-5:
        gain = min(target_rms / rms, 6.0)
        arr = np.clip(arr * gain, -0.96, 0.96).astype(np.float32)

    # 4. Safe silence padding so ASR never cuts start/end phonemes
    if pad_sec > 0:
        pad = np.zeros(int(sample_rate * pad_sec), dtype=np.float32)
        arr = np.concatenate([pad, arr, pad]).astype(np.float32)

    return arr


def _encode_pcm16_wav_bytes(audio_16k: np.ndarray, sample_rate: int = 16000) -> bytes:
    pcm16 = (np.clip(audio_16k, -1.0, 1.0) * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


def _load_wav_to_16k_float32(wav_path: Path) -> np.ndarray:
    with wave.open(str(wav_path), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())

    if sampwidth == 2:
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        data = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth}")

    if n_channels > 1:
        data = data.reshape(-1, n_channels).mean(axis=1).astype(np.float32)

    if sr != 16000:
        import librosa  # lazy import only if resampling needed

        data = librosa.resample(data, orig_sr=sr, target_sr=16000).astype(np.float32)
    return data


def _build_multipart_payload(
    fields: List[Tuple[str, str]],
    file_field: str,
    filename: str,
    file_bytes: bytes,
    content_type: str = "audio/wav",
) -> Tuple[bytes, str]:
    boundary = f"----QuranAIBoundary{uuid.uuid4().hex}"
    body = bytearray()

    for key, val in fields:
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8")
        )
        body.extend(f"{val}\r\n".encode("utf-8"))

    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'.encode(
            "utf-8"
        )
    )
    body.extend(f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
    body.extend(file_bytes)
    body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode("utf-8"))

    return bytes(body), f"multipart/form-data; boundary={boundary}"


class EnterpriseASREngine:
    """
    Production Model-First ASR Engine for QuranAI:
    - Primary: Cloud GPU whisper-large-v3-turbo (Groq API) + word-level timestamps
    - Conditioning: Studio DSP (80Hz HPF + RMS normalization + 0.30s safe padding)
    - Failover: Local faster_whisper CPU model (zero-crash offline backup)
    """

    def __init__(
        self,
        groq_api_key: Optional[str] = None,
        cloud_model: str = DEFAULT_CLOUD_MODEL,
        local_model_dir: Path = DEFAULT_LOCAL_MODEL_DIR,
        timeout_sec: float = 12.0,
        enable_local_fallback: bool = True,
    ):
        self.groq_api_key = (groq_api_key or os.getenv("GROQ_API_KEY", "")).strip()
        self.cloud_model = cloud_model
        self.local_model_dir = local_model_dir
        self.timeout_sec = timeout_sec
        self.enable_local_fallback = enable_local_fallback
        self._local_model = None
        self.backend = (
            f"groq:{self.cloud_model}" if self.groq_api_key else "local:faster_whisper"
        )

    @staticmethod
    def _ensure_cuda_libs_on_path() -> None:
        """Expose pip-installed NVIDIA shared libs (cublas/cudnn) to dynamic loader."""
        import ctypes
        import site
        import sysconfig

        candidate_dirs = []
        for base in [
            sysconfig.get_paths().get("purelib"),
            sysconfig.get_paths().get("platlib"),
            *(site.getsitepackages() if hasattr(site, "getsitepackages") else []),
        ]:
            if not base:
                continue
            nvidia_root = Path(base) / "nvidia"
            if nvidia_root.exists():
                for lib_dir in nvidia_root.glob("*/lib"):
                    if lib_dir.is_dir():
                        candidate_dirs.append(str(lib_dir))

        if not candidate_dirs:
            return

        current_ld = os.environ.get("LD_LIBRARY_PATH", "")
        ld_parts = [p for p in current_ld.split(":") if p]
        for d in candidate_dirs:
            if d not in ld_parts:
                ld_parts.insert(0, d)
        os.environ["LD_LIBRARY_PATH"] = ":".join(ld_parts)

        for d in candidate_dirs:
            cublas_so = Path(d) / "libcublas.so.12"
            if cublas_so.exists():
                try:
                    ctypes.CDLL(str(cublas_so), mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    pass

    def _ensure_local_model(self):
        if (
            self._local_model is None
            and HAS_FASTER_WHISPER
            and WhisperModel is not None
        ):
            use_cuda = False
            try:
                import torch

                use_cuda = torch.cuda.is_available()
            except Exception:
                use_cuda = False

            env_model = os.getenv("QURANAI_WHISPER_MODEL", "").strip()
            target = (
                env_model
                if env_model
                else (
                    str(self.local_model_dir)
                    if self.local_model_dir.exists()
                    else ("large-v3" if use_cuda else "small")
                )
            )

            if use_cuda:
                self._ensure_cuda_libs_on_path()
                try:
                    self._local_model = WhisperModel(
                        target, device="cuda", compute_type="float16"
                    )
                    self.backend = f"local:faster_whisper:cuda:{target}"
                    return self._local_model
                except Exception as exc:
                    if (
                        "libcublas" not in str(exc).lower()
                        and "cublas" not in str(exc).lower()
                    ):
                        raise
                    fallback_target = env_model or (
                        str(self.local_model_dir)
                        if self.local_model_dir.exists()
                        else "small"
                    )
                    self._local_model = WhisperModel(
                        fallback_target, device="cpu", compute_type="int8"
                    )
                    self.backend = f"local:faster_whisper:cpu:{fallback_target}"
                    return self._local_model

            self._local_model = WhisperModel(
                target if env_model or self.local_model_dir.exists() else "small",
                device="cpu",
                compute_type="int8",
            )
            self.backend = "local:faster_whisper:cpu"
        return self._local_model

    def _transcribe_groq_gpu(
        self, conditioned_16k: np.ndarray, language: str = "ar"
    ) -> ASRResult:
        t0 = time.perf_counter()
        wav_bytes = _encode_pcm16_wav_bytes(conditioned_16k, sample_rate=16000)

        arabic_script_prompt = "\u062a\u0644\u0627\u0648\u0629 \u0627\u0644\u0642\u0631\u0622\u0646 \u0627\u0644\u0643\u0631\u064a\u0645 \u0628\u0627\u0644\u0644\u063a\u0629 \u0627\u0644\u0639\u0631\u0628\u064a\u0629 \u0627\u0644\u0641\u0635\u062d\u0649 \u0641\u0642\u0637."
        fields = [
            ("model", self.cloud_model),
            ("language", language),
            ("temperature", "0"),
            ("response_format", "verbose_json"),
            ("timestamp_granularities[]", "word"),
            ("timestamp_granularities[]", "segment"),
        ]
        if language == "ar":
            fields.append(("prompt", arabic_script_prompt))
        payload, content_type = _build_multipart_payload(
            fields=fields,
            file_field="file",
            filename="recitation.wav",
            file_bytes=wav_bytes,
            content_type="audio/wav",
        )

        req = urllib.request.Request(
            GROQ_TRANSCRIPTION_URL,
            data=payload,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.groq_api_key}",
                "Content-Type": content_type,
                "User-Agent": "QuranAI-EnterpriseASR/2.0",
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                raw_json = resp.read().decode("utf-8", errors="replace")
            data: Dict[str, Any] = json.loads(raw_json)
            text = str(data.get("text", "") or "").strip()
            segments = data.get("segments") or []
            if segments:
                avg_no_speech = sum(
                    float(s.get("no_speech_prob", 0.0)) for s in segments
                ) / len(segments)
                max_comp_ratio = max(
                    float(s.get("compression_ratio", 1.0)) for s in segments
                )
                if avg_no_speech > 0.78 or max_comp_ratio > 2.6:
                    return ASRResult(
                        text="",
                        backend=f"groq:{self.cloud_model}",
                        latency_sec=round(time.perf_counter() - t0, 3),
                        error=f"hallucination_guard:no_speech={avg_no_speech:.2f},cr={max_comp_ratio:.2f}",
                    )
            if language == "ar" and text in (
                arabic_script_prompt,
                arabic_script_prompt.rstrip("."),
            ):
                text = ""
            if (
                language == "ar"
                and text
                and re.search(r"[A-Za-z]", text)
                and not re.search(r"[\u0600-\u06FF]", text)
            ):
                return ASRResult(
                    text="",
                    backend=f"groq:{self.cloud_model}",
                    latency_sec=round(time.perf_counter() - t0, 3),
                    error=f"latin_script_rejected:{text}",
                )

            words: List[WordTiming] = []
            for w in data.get("words") or []:
                w_txt = str(w.get("word", "") or "").strip()
                if w_txt:
                    words.append(
                        WordTiming(
                            word=w_txt,
                            start=float(w.get("start", 0.0)),
                            end=float(w.get("end", 0.0)),
                        )
                    )

            speech_dur = (
                round(max(0.0, words[-1].end - words[0].start), 2)
                if len(words) >= 1
                else round(float(data.get("duration", 0.0)), 2)
            )
            last_word_dur = words[-1].duration if words else 0.0

            return ASRResult(
                text=text,
                backend=f"groq:{self.cloud_model}",
                latency_sec=round(time.perf_counter() - t0, 3),
                words=words,
                speech_duration_sec=speech_dur,
                last_word_duration_sec=last_word_dur,
                error=None,
            )
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:200]
            return ASRResult(
                text="",
                backend=f"groq:{self.cloud_model}",
                latency_sec=round(time.perf_counter() - t0, 3),
                error=f"HTTP {exc.code}: {err_body}",
            )
        except Exception as exc:
            return ASRResult(
                text="",
                backend=f"groq:{self.cloud_model}",
                latency_sec=round(time.perf_counter() - t0, 3),
                error=str(exc),
            )

    def _transcribe_local_cpu(
        self, conditioned_16k: np.ndarray, language: str = "ar"
    ) -> ASRResult:
        t0 = time.perf_counter()
        model = self._ensure_local_model()
        if model is None:
            return ASRResult(
                text="",
                backend="local:unavailable",
                latency_sec=0.0,
                error="faster_whisper not available",
            )
        try:
            segments, _ = model.transcribe(
                conditioned_16k.astype(np.float32),
                language=language,
                beam_size=2,
                vad_filter=False,
                condition_on_previous_text=False,
                word_timestamps=True,
            )
            texts: List[str] = []
            words: List[WordTiming] = []
            for seg in segments:
                seg_t = getattr(seg, "text", "").strip()
                if seg_t:
                    texts.append(seg_t)
                for w in getattr(seg, "words", None) or []:
                    wt = str(getattr(w, "word", "") or "").strip()
                    if wt:
                        words.append(
                            WordTiming(
                                word=wt,
                                start=float(getattr(w, "start", 0.0)),
                                end=float(getattr(w, "end", 0.0)),
                            )
                        )
            speech_dur = (
                round(max(0.0, words[-1].end - words[0].start), 2) if words else 0.0
            )
            last_word_dur = words[-1].duration if words else 0.0
            joined_text = " ".join(texts).strip()
            return ASRResult(
                text=joined_text,
                backend="local:faster_whisper",
                latency_sec=round(time.perf_counter() - t0, 3),
                words=words,
                speech_duration_sec=speech_dur,
                last_word_duration_sec=last_word_dur,
                error=None if joined_text else "empty_transcript",
            )
        except Exception as exc:
            return ASRResult(
                text="",
                backend="local:faster_whisper",
                latency_sec=round(time.perf_counter() - t0, 3),
                error=str(exc),
            )

    def transcribe_detailed(
        self,
        audio_input: Union[np.ndarray, Path, str],
        language: str = "ar",
        force_backend: Optional[str] = None,
    ) -> ASRResult:
        if isinstance(audio_input, (str, Path)):
            raw_16k = _load_wav_to_16k_float32(Path(audio_input))
        else:
            raw_16k = np.asarray(audio_input, dtype=np.float32)

        if len(raw_16k) == 0:
            return ASRResult(
                text="", backend="none", latency_sec=0.0, error="empty_audio"
            )

        conditioned = condition_studio_audio(raw_16k, sample_rate=16000)

        if force_backend == "local":
            return self._transcribe_local_cpu(conditioned, language=language)

        if self.groq_api_key:
            cloud_res = self._transcribe_groq_gpu(conditioned, language=language)
            if cloud_res.error is None:
                self.backend = cloud_res.backend
                return cloud_res
            if force_backend == "cloud" or not self.enable_local_fallback:
                return cloud_res

        local_res = self._transcribe_local_cpu(conditioned, language=language)
        self.backend = local_res.backend
        return local_res

    def transcribe(self, audio_16k: np.ndarray) -> Tuple[str, Optional[str]]:
        """Drop-in interface compatible with DualBrainAudioGate and LocalWhisperASR."""
        res = self.transcribe_detailed(audio_16k, language="ar")
        return res.text, res.error
