from __future__ import annotations

import asyncio
import hashlib
import json
import os
import random
import re
import subprocess
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import edge_tts
import librosa
import numpy as np

try:
    import sounddevice as sd
except Exception:
    sd = None
import soundfile as sf

MANIFEST_PATH = Path("configs/bengali_voice_bank.json")


def _resolve_writable_dir(primary: Path, fallback: Path) -> Path:
    for candidate in (primary, fallback):
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return candidate
        except OSError:
            continue
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


DEFAULT_HUMAN_DIR = _resolve_writable_dir(
    Path(os.getenv("HUMAN_VOICE_DIR", "assets/human_voice_bn")),
    Path("/tmp/quranai_assets/human_voice_bn"),
)

_default_cache = Path("/tmp/quranai_audio_cache") if os.name != "nt" else Path("audio_cache")
TTS_CACHE_DIR = Path(os.environ.get("TTS_CACHE_DIR") or _default_cache)
_default_qari_cache = (
    Path("/tmp/quranai_audio_cache/qari") if os.name != "nt" else Path("audio_cache/qari")
)
QARI_CACHE_DIR = Path(os.environ.get("QARI_CACHE_DIR") or _default_qari_cache)

# Strict Male-Only Neural Bengali Voices
PRIMARY_VOICE = "bn-BD-PradeepNeural"
SECONDARY_VOICE = "bn-IN-BashkarNeural"
MALE_VOICE_CHAIN = (PRIMARY_VOICE, SECONDARY_VOICE)

DEFAULT_TTS_RATE = "+0%"
TTS_TIMEOUT_SEC = 3.5
MAX_TTS_RETRIES = 1
MIN_VALID_AUDIO_BYTES = 256
SUPPORTED_EXTS = (".wav", ".mp3", ".flac", ".ogg")
CACHE_NAMESPACE = "male_v3"
TARGET_PLAYBACK_SR = 24000
SENTENCE_GAP_SEC = 0.16

_PLAYBACK_LOCK = threading.Lock()
_PCM_CACHE_LOCK = threading.Lock()
_PCM_CACHE: Dict[str, np.ndarray] = {}

ARABIC_SCRIPT_RE = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+"
)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[।!?])\s+")


@dataclass(frozen=True)
class TTSResult:
    ok: bool
    audio_path: Optional[Path]
    provider: str
    voice: str
    sanitized_text: str
    error: Optional[str] = None


def sanitize_for_bengali_tts(text: str) -> str:
    """Strips Arabic tokens that break bn-BD/bn-IN neural voices while keeping clean Bengali."""
    s = (text or "").strip()
    if not s:
        return ""
    s = re.sub(r"সঠিক\s+রূপ\s*:\s*[\u0600-\u06FF\s]+[।.]?", "", s)
    s = ARABIC_SCRIPT_RE.sub("", s)
    for ch in ("'", '"', "`"):
        s = s.replace(ch, "")
    s = re.sub(r"\s+([।,.?!])", r"\1", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def split_atomic_sentences(clean_text: str) -> List[str]:
    """Splits multi-sentence Bengali coaching text into reusable atomic sentences for instant cache hits."""
    if not clean_text:
        return []
    parts = [p.strip() for p in SENTENCE_SPLIT_RE.split(clean_text) if p.strip()]
    return parts if parts else [clean_text]


class CircuitBreaker:
    """Prevents repeated blocking waits if Edge TTS is temporarily unreachable."""

    def __init__(self, failure_threshold: int = 4, recovery_timeout: float = 20.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.opened_at: Optional[float] = None
        self.state = "CLOSED"
        self._lock = threading.Lock()

    def allow_request(self) -> bool:
        with self._lock:
            if self.state == "CLOSED":
                return True
            if self.state == "OPEN":
                if time.monotonic() - (self.opened_at or 0.0) >= self.recovery_timeout:
                    self.state = "HALF_OPEN"
                    return True
                return False
            return True

    def record_success(self) -> None:
        with self._lock:
            self.failure_count = 0
            self.opened_at = None
            self.state = "CLOSED"

    def record_failure(self) -> None:
        with self._lock:
            self.failure_count += 1
            if self.failure_count >= self.failure_threshold:
                self.state = "OPEN"
                self.opened_at = time.monotonic()


def normalize_loudness(audio: np.ndarray, target_rms: float = 0.12) -> np.ndarray:
    rms = float(np.sqrt(np.mean(np.square(audio))))
    if rms < 1e-6:
        return audio
    gain = min(target_rms / rms, 4.0)
    return np.clip(audio * gain, -0.98, 0.98).astype(np.float32)


def _load_pcm_cached(audio_path: Path, target_sr: int = TARGET_PLAYBACK_SR) -> Optional[np.ndarray]:
    """Decodes an audio file once and caches normalized mono PCM in RAM for 0ms replay."""
    key = f"{audio_path.resolve()}@{target_sr}"
    with _PCM_CACHE_LOCK:
        cached = _PCM_CACHE.get(key)
        if cached is not None:
            return cached

    try:
        try:
            data, sr = sf.read(str(audio_path), dtype="float32")
        except Exception:
            data, sr = librosa.load(str(audio_path), sr=target_sr, mono=True)
        if data is None or len(data) == 0:
            return None
        arr = np.asarray(data, dtype=np.float32)
        if arr.ndim > 1:
            arr = np.mean(arr, axis=1).astype(np.float32)
        if sr != target_sr:
            arr = librosa.resample(arr, orig_sr=sr, target_sr=target_sr).astype(np.float32)
        arr = normalize_loudness(arr)
        with _PCM_CACHE_LOCK:
            if len(_PCM_CACHE) > 256:
                _PCM_CACHE.clear()
            _PCM_CACHE[key] = arr
        return arr
    except Exception:
        return None


def _play_mp3_windows(mp3_path: Path) -> bool:
    if os.name != "nt":
        return False
    abs_p = str(mp3_path.resolve()).replace("'", "''")
    ps_script = (
        "Add-Type -AssemblyName presentationCore; "
        "$mp = New-Object System.Windows.Media.MediaPlayer; "
        f"$mp.Open([Uri]::new('{abs_p}')); "
        "$mp.Play(); "
        "Start-Sleep -Milliseconds 300; "
        "$deadline = (Get-Date).AddSeconds(30); "
        "while ((Get-Date) -lt $deadline) { "
        "  if ($mp.NaturalDuration.HasTimeSpan -and $mp.Position -ge $mp.NaturalDuration.TimeSpan) { break } "
        "  Start-Sleep -Milliseconds 100 "
        "}; "
        "$mp.Stop(); $mp.Close()"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=35,
        )
        return res.returncode == 0
    except Exception:
        return False


def play_audio_blocking(audio_path: Optional[Path]) -> bool:
    """Serialized, crash-proof audio playback backed by RAM PCM cache."""
    if audio_path is None or not audio_path.exists():
        return False
    if audio_path.stat().st_size < MIN_VALID_AUDIO_BYTES:
        return False

    pcm = _load_pcm_cached(audio_path, TARGET_PLAYBACK_SR)
    with _PLAYBACK_LOCK:
        if pcm is not None and len(pcm) > 0:
            try:
                sd.play(pcm, TARGET_PLAYBACK_SR)
                sd.wait()
                return True
            except Exception as exc:
                if audio_path.suffix.lower() == ".mp3" and _play_mp3_windows(audio_path):
                    return True
                print(f"⚠️ [অডিও প্লেব্যাক স্কিপ হয়েছে]: {exc}")
                return False
        if audio_path.suffix.lower() == ".mp3" and _play_mp3_windows(audio_path):
            return True
    return False


def play_audio_sequence_gapless(audio_paths: List[Path]) -> bool:
    """Concatenates atomic sentence PCM buffers in RAM and plays them in ONE gapless stream."""
    valid_paths = [
        p
        for p in audio_paths
        if p is not None and p.exists() and p.stat().st_size >= MIN_VALID_AUDIO_BYTES
    ]
    if not valid_paths:
        return False

    segments: List[np.ndarray] = []
    gap = np.zeros(int(TARGET_PLAYBACK_SR * SENTENCE_GAP_SEC), dtype=np.float32)

    for idx, p in enumerate(valid_paths):
        pcm = _load_pcm_cached(p, TARGET_PLAYBACK_SR)
        if pcm is None or len(pcm) == 0:
            return all(play_audio_blocking(vp) for vp in valid_paths)
        if idx > 0:
            segments.append(gap)
        segments.append(pcm)

    combined = np.concatenate(segments)
    with _PLAYBACK_LOCK:
        try:
            sd.play(combined, TARGET_PLAYBACK_SR)
            sd.wait()
            return True
        except Exception as exc:
            print(f"⚠️ [অডিও প্লেব্যাক স্কিপ হয়েছে]: {exc}")
            return False


async def _generate_tts_atomic(
    text: str,
    output_path: Path,
    voice: str = PRIMARY_VOICE,
    rate: str = DEFAULT_TTS_RATE,
    timeout_sec: float = TTS_TIMEOUT_SEC,
) -> bool:
    tmp_path = output_path.with_name(
        f"{output_path.stem}_{os.getpid()}_{threading.get_ident()}.tmp"
    )
    try:
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
        await asyncio.wait_for(communicate.save(str(tmp_path)), timeout=timeout_sec)

        if tmp_path.exists() and tmp_path.stat().st_size >= MIN_VALID_AUDIO_BYTES:
            os.replace(tmp_path, output_path)
            return True
        return False
    except Exception:
        return False
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


class HybridVoiceEngine:
    """
    Commercial Hybrid Voice Engine (Strict Male-Only, Atomic Sentence Cache + RAM PCM):
    1) Tier 1 (0ms): Pre-recorded Real Human Bengali Clips
    2) Tier 2 (<5ms): RAM PCM Cache + Local Disk TTS Cache (Atomic per-sentence reuse)
    3) Tier 3: Fast Edge TTS (PradeepNeural -> BashkarNeural, 3.5s timeout, Circuit Breaker)
    4) Tier 4 (0ms): Zero-crash Text-Only fallback with explicit status
    """

    def __init__(self, manifest_path: Path = MANIFEST_PATH):
        self.manifest_path = manifest_path
        self.clips = {}
        self.human_dir = DEFAULT_HUMAN_DIR
        self.breaker = CircuitBreaker(failure_threshold=4, recovery_timeout=20.0)
        self._prefetch_pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="tts_prefetch")
        TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self._load_manifest()

    def _load_manifest(self) -> None:
        if self.manifest_path.exists():
            with open(self.manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.clips = data.get("clips", {})
            requested_dir = Path(data.get("audio_dir", DEFAULT_HUMAN_DIR))
        requested_dir = (
            Path(data.get("audio_dir", DEFAULT_HUMAN_DIR))
            if "data" in locals()
            else DEFAULT_HUMAN_DIR
        )
        self.human_dir = _resolve_writable_dir(
            requested_dir,
            Path("/tmp/quranai_assets/human_voice_bn"),
        )

    def _find_human_clip(self, clip_id: str) -> Optional[Path]:
        candidates = []
        for ext in SUPPORTED_EXTS:
            direct = self.human_dir / f"{clip_id}{ext}"
            if direct.exists() and direct.stat().st_size >= MIN_VALID_AUDIO_BYTES:
                candidates.append(direct)
            variants = sorted(
                p
                for p in self.human_dir.glob(f"{clip_id}_v*{ext}")
                if p.stat().st_size >= MIN_VALID_AUDIO_BYTES
            )
            candidates.extend(variants)
        return random.choice(candidates) if candidates else None

    def _cache_path_for_text(self, clean_text: str) -> Path:
        text_hash = hashlib.md5(
            f"{CACHE_NAMESPACE}:{clean_text.strip()}".encode("utf-8")
        ).hexdigest()[:12]
        return TTS_CACHE_DIR / f"{text_hash}.mp3"

    def _synthesize_single_sentence(self, clean_sentence: str) -> TTSResult:
        audio_path = self._cache_path_for_text(clean_sentence)

        if audio_path.exists():
            if audio_path.stat().st_size >= MIN_VALID_AUDIO_BYTES:
                return TTSResult(
                    ok=True,
                    audio_path=audio_path,
                    provider="disk_cache",
                    voice=PRIMARY_VOICE,
                    sanitized_text=clean_sentence,
                )
            try:
                audio_path.unlink()
            except OSError:
                pass

        if not self.breaker.allow_request():
            return TTSResult(
                ok=False,
                audio_path=None,
                provider="circuit_open",
                voice="none",
                sanitized_text=clean_sentence,
                error="circuit_breaker_open",
            )

        for attempt in range(MAX_TTS_RETRIES + 1):
            voice = MALE_VOICE_CHAIN[min(attempt, len(MALE_VOICE_CHAIN) - 1)]
            ok = asyncio.run(_generate_tts_atomic(clean_sentence, audio_path, voice=voice))
            if ok:
                self.breaker.record_success()
                return TTSResult(
                    ok=True,
                    audio_path=audio_path,
                    provider="edge_tts",
                    voice=voice,
                    sanitized_text=clean_sentence,
                )

            self.breaker.record_failure()
            if not self.breaker.allow_request() or attempt == MAX_TTS_RETRIES:
                break
            time.sleep(0.15)

        return TTSResult(
            ok=False,
            audio_path=None,
            provider="text_fallback",
            voice="none",
            sanitized_text=clean_sentence,
            error="tts_synthesis_failed",
        )

    def synthesize_detailed(self, text: str) -> TTSResult:
        clean_text = sanitize_for_bengali_tts(text)
        if not clean_text:
            return TTSResult(
                ok=False,
                audio_path=None,
                provider="none",
                voice="none",
                sanitized_text="",
                error="empty_after_sanitize",
            )
        return self._synthesize_single_sentence(clean_text)

    def _get_or_create_tts(self, text: str) -> Optional[Path]:
        res = self.synthesize_detailed(text)
        return res.audio_path if res.ok else None

    def prefetch_texts(self, texts: Iterable[str]) -> None:
        """Warms disk + RAM PCM cache in background for instant gapless playback."""

        def _warm_one(sentence: str) -> None:
            res = self._synthesize_single_sentence(sentence)
            if res.ok and res.audio_path is not None:
                _load_pcm_cached(res.audio_path, TARGET_PLAYBACK_SR)

        seen = set()
        for raw in texts:
            clean = sanitize_for_bengali_tts(raw)
            for sent in split_atomic_sentences(clean):
                if sent and sent not in seen:
                    seen.add(sent)
                    self._prefetch_pool.submit(_warm_one, sent)

    def prefetch_clips(self, clip_ids: Optional[Iterable[str]] = None) -> None:
        target_ids = list(clip_ids) if clip_ids is not None else list(self.clips.keys())
        texts = []
        for cid in target_ids:
            if self._find_human_clip(cid) is not None:
                continue
            text_bn = self.clips.get(cid, {}).get("text_bn", "").strip()
            if text_bn:
                texts.append(text_bn)
        self.prefetch_texts(texts)

    def resolve_clip(
        self, clip_id: str, fallback_text: Optional[str] = None
    ) -> Tuple[Optional[Path], str, str, str]:
        human_path = self._find_human_clip(clip_id)
        if human_path is not None:
            resolved_id = human_path.stem
            text_bn = fallback_text or self.clips.get(resolved_id, {}).get(
                "text_bn", self.clips.get(clip_id, {}).get("text_bn", "")
            )
            return human_path, text_bn, "human", resolved_id

        resolved_id = clip_id
        if clip_id not in self.clips:
            variant_keys = sorted(k for k in self.clips if k.startswith(f"{clip_id}_v"))
            if variant_keys:
                resolved_id = random.choice(variant_keys)

        text_bn = fallback_text or self.clips.get(resolved_id, {}).get("text_bn", "")
        if not text_bn:
            return None, "", "missing", resolved_id

        audio_path = self._get_or_create_tts(text_bn)
        source = "tts_fallback" if audio_path is not None else "text_fallback"
        return audio_path, text_bn, source, resolved_id

    def play_clip(
        self, clip_id: str, fallback_text: Optional[str] = None, play: bool = True
    ) -> Optional[Path]:
        audio_path, text_bn, source, resolved_id = self.resolve_clip(clip_id, fallback_text)
        if source == "missing":
            print(f"\n[⚠️ Missing Clip | {resolved_id}]: ক্লিপ টেক্সট পাওয়া যায়নি।")
            return None

        if source == "human":
            tag = "🎙️ Human Voice"
        elif source == "tts_fallback":
            tag = "🔊 Fallback TTS"
        else:
            tag = "🔇 Text-Only Fallback"

        print(f"\n[{tag} | {resolved_id}]: {text_bn}")
        if play and audio_path is not None:
            play_audio_blocking(audio_path)
        return audio_path

    def speak_dynamic(self, text_bn: str, play: bool = True) -> TTSResult:
        clean_text = sanitize_for_bengali_tts(text_bn)
        sentences = split_atomic_sentences(clean_text)
        if not sentences:
            return TTSResult(
                ok=False,
                audio_path=None,
                provider="none",
                voice="none",
                sanitized_text="",
                error="empty_after_sanitize",
            )

        paths: List[Path] = []
        last_provider = "disk_cache"
        last_voice = PRIMARY_VOICE
        for sent in sentences:
            res = self._synthesize_single_sentence(sent)
            if res.ok and res.audio_path is not None:
                paths.append(res.audio_path)
                last_provider = res.provider
                last_voice = res.voice

        ok = len(paths) > 0
        tag = "🔊 Dynamic Voice" if ok else "🔇 Dynamic Text-Only"
        print(f"\n[{tag}]: {text_bn}")
        if play and ok:
            if len(paths) == 1:
                play_audio_blocking(paths[0])
            else:
                play_audio_sequence_gapless(paths)

        return TTSResult(
            ok=ok,
            audio_path=paths[0] if paths else None,
            provider=last_provider if ok else "text_fallback",
            voice=last_voice if ok else "none",
            sanitized_text=clean_text,
            error=None if ok else "tts_synthesis_failed",
        )

    def get_coverage_stats(self) -> dict:
        total = len(self.clips)
        recorded = sum(1 for cid in self.clips if self._find_human_clip(cid) is not None)
        return {"total": total, "recorded_human": recorded, "missing": total - recorded}


_engine = HybridVoiceEngine()


def play_voice_clip(
    clip_id: str, fallback_text: Optional[str] = None, play: bool = True
) -> Optional[Path]:
    return _engine.play_clip(clip_id, fallback_text=fallback_text, play=play)


def speak_bengali(text: str, play: bool = True) -> Optional[Path]:
    res = _engine.speak_dynamic(text, play=play)
    return res.audio_path if res.ok else None


def speak_bengali_detailed(text: str, play: bool = True) -> TTSResult:
    return _engine.speak_dynamic(text, play=play)


def get_voice_bank_stats() -> dict:
    return _engine.get_coverage_stats()


def prefetch_voice_bank(clip_ids: Optional[Iterable[str]] = None) -> None:
    _engine.prefetch_clips(clip_ids)


def prefetch_texts(texts: Iterable[str]) -> None:
    _engine.prefetch_texts(texts)


def play_qari_ayah(ayah_num: int, qari_url: Optional[str] = None) -> Optional[Path]:
    """Plays local custom Hafiz audio if present, otherwise caches & plays Sheikh Husary MP3."""
    custom_dir = _resolve_writable_dir(
        Path(os.getenv("QARI_CUSTOM_DIR", "assets/qari_audio")),
        Path("/tmp/quranai_assets/qari_audio"),
    )
    for ext in SUPPORTED_EXTS:
        custom_file = custom_dir / f"fatiha_ayah_{ayah_num}{ext}"
        if custom_file.exists() and custom_file.stat().st_size >= MIN_VALID_AUDIO_BYTES:
            print(f"[Qari Audio] Playing local recitation for Ayah {ayah_num}...")
            play_audio_blocking(custom_file)
            return custom_file

    QARI_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    audio_path = QARI_CACHE_DIR / f"fatiha_ayah_{ayah_num}.mp3"
    url_to_fetch = (qari_url or "").strip() or (
        f"https://everyayah.com/data/Husary_128kbps/001{int(ayah_num):03d}.mp3"
    )

    if not (audio_path.exists() and audio_path.stat().st_size >= MIN_VALID_AUDIO_BYTES):
        tmp_path = audio_path.with_suffix(".mp3.tmp")
        try:
            req = urllib.request.Request(
                url_to_fetch,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                    "Referer": "https://everyayah.com/",
                },
            )
            with (
                urllib.request.urlopen(req, timeout=15) as resp,
                open(tmp_path, "wb") as f,
            ):
                f.write(resp.read())
            if tmp_path.exists() and tmp_path.stat().st_size >= MIN_VALID_AUDIO_BYTES:
                os.replace(tmp_path, audio_path)
        except Exception as exc:
            print(f"⚠️ [ক্বারী অডিও ডাউনলোড ব্যর্থ — আয়াত {ayah_num}]: {exc}")
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            return None

    print(f"[Qari Audio] Playing recitation for Ayah {ayah_num}...")
    play_audio_blocking(audio_path)
    return audio_path
