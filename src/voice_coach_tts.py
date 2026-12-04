import asyncio
import hashlib
import json
import os
import random
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable, Optional, Tuple

import edge_tts
import librosa
import numpy as np
import sounddevice as sd
import soundfile as sf

MANIFEST_PATH = Path("configs/bengali_voice_bank.json")
DEFAULT_HUMAN_DIR = Path("assets/human_voice_bn")
TTS_CACHE_DIR = Path("audio_cache/bn_male")
QARI_CACHE_DIR = Path("audio_cache/qari")

PRIMARY_VOICE = "bn-BD-PradeepNeural"
SECONDARY_VOICE = "bn-BD-NabanitaNeural"
DEFAULT_TTS_RATE = "+0%"  # আগের -5% এর চেয়ে স্বাভাবিক ও কিছুটা দ্রুত আউটপুট
TTS_TIMEOUT_SEC = 4.5
MAX_TTS_RETRIES = 2
MIN_VALID_AUDIO_BYTES = 256
SUPPORTED_EXTS = (".wav", ".mp3", ".flac", ".ogg")


class CircuitBreaker:
    """edge_tts সার্ভার ডাউন বা রেট-লিমিটেড হলে বারবার অপেক্ষা না করে দ্রুত ফলব্যাক দেয়।"""

    def __init__(self, failure_threshold: int = 3, recovery_timeout: float = 60.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.opened_at: Optional[float] = None
        self.state = "CLOSED"  # CLOSED | OPEN | HALF_OPEN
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
            return True  # HALF_OPEN probe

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


def play_audio_blocking(audio_path: Optional[Path]) -> bool:
    """ক্র্যাশ-প্রুফ অডিও প্লেব্যাক; ফাইল না থাকলে বা নষ্ট হলে False রিটার্ন করে।"""
    if audio_path is None or not audio_path.exists():
        return False
    if audio_path.stat().st_size < MIN_VALID_AUDIO_BYTES:
        return False

    try:
        try:
            data, sr = sf.read(str(audio_path), dtype="float32")
        except Exception:
            data, sr = librosa.load(str(audio_path), sr=None)
        if data is None or len(data) == 0:
            return False
        data = normalize_loudness(np.asarray(data, dtype=np.float32))
        sd.play(data, sr)
        sd.wait()
        return True
    except Exception as exc:
        print(f"⚠️ [অডিও প্লেব্যাক স্কিপ হয়েছে]: {exc}")
        return False


async def _generate_tts_atomic(
    text: str,
    output_path: Path,
    voice: str = PRIMARY_VOICE,
    rate: str = DEFAULT_TTS_RATE,
    timeout_sec: float = TTS_TIMEOUT_SEC,
) -> bool:
    """অস্থায়ী ফাইলে TTS ডাউনলোড করে বৈধতা নিশ্চিত হলে তবেই আসল ক্যাশে সেভ করে।"""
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
    Production Hybrid Voice Engine (4-Tier Resolution):
    1) Tier 1 (0ms): Pre-recorded 100% Real Human Bengali Clips (_v1/_v2/_v3 rotation)
    2) Tier 2 (~5ms): Local Disk TTS Cache (Atomic, corruption-free)
    3) Tier 3: Live edge_tts (Timeout + Exponential Backoff + Circuit Breaker + Backup Voice)
    4) Tier 4 (0ms, Zero-Crash): Text-only graceful fallback
    """

    def __init__(self, manifest_path: Path = MANIFEST_PATH):
        self.manifest_path = manifest_path
        self.clips = {}
        self.human_dir = DEFAULT_HUMAN_DIR
        self.breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=60.0)
        self._prefetch_pool = ThreadPoolExecutor(
            max_workers=2, thread_name_prefix="tts_prefetch"
        )
        TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self._load_manifest()

    def _load_manifest(self):
        if self.manifest_path.exists():
            with open(self.manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.clips = data.get("clips", {})
            self.human_dir = Path(data.get("audio_dir", DEFAULT_HUMAN_DIR))
        self.human_dir.mkdir(parents=True, exist_ok=True)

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

    def _cache_path_for_text(self, text: str) -> Path:
        text_hash = hashlib.md5(text.strip().encode("utf-8")).hexdigest()[:12]
        return TTS_CACHE_DIR / f"{text_hash}.mp3"

    def _get_or_create_tts(self, text: str) -> Optional[Path]:
        clean_text = (text or "").strip()
        if not clean_text:
            return None

        audio_path = self._cache_path_for_text(clean_text)

        # Tier 2: ডিস্ক ক্যাশ হিট (০-বাইট বা নষ্ট ফাইল হলে মুছে নতুন করে তৈরি করবে)
        if audio_path.exists():
            if audio_path.stat().st_size >= MIN_VALID_AUDIO_BYTES:
                return audio_path
            try:
                audio_path.unlink()
            except OSError:
                pass

        # Circuit Breaker চেক
        if not self.breaker.allow_request():
            return None

        # Tier 3: Retry + Exponential Backoff + Jitter + Backup Voice
        voices = [PRIMARY_VOICE, PRIMARY_VOICE, SECONDARY_VOICE]
        for attempt in range(MAX_TTS_RETRIES + 1):
            voice = voices[min(attempt, len(voices) - 1)]
            ok = asyncio.run(_generate_tts_atomic(clean_text, audio_path, voice=voice))
            if ok:
                self.breaker.record_success()
                return audio_path

            self.breaker.record_failure()
            if not self.breaker.allow_request() or attempt == MAX_TTS_RETRIES:
                break

            backoff = random.uniform(0.15, 0.35 * (2**attempt))
            time.sleep(backoff)

        # Tier 4: কোনো এরর থ্রো না করে None রিটার্ন (Text-Only Fallback)
        return None

    def prefetch_clips(self, clip_ids: Optional[Iterable[str]] = None) -> None:
        """ব্যাকগ্রাউন্ডে স্ট্যাটিক ক্লিপগুলো আগে থেকে ক্যাশে ডাউনলোড করে রাখে।"""
        target_ids = list(clip_ids) if clip_ids is not None else list(self.clips.keys())
        for cid in target_ids:
            if self._find_human_clip(cid) is not None:
                continue
            text_bn = self.clips.get(cid, {}).get("text_bn", "").strip()
            if not text_bn:
                continue
            cache_path = self._cache_path_for_text(text_bn)
            if not (
                cache_path.exists()
                and cache_path.stat().st_size >= MIN_VALID_AUDIO_BYTES
            ):
                self._prefetch_pool.submit(self._get_or_create_tts, text_bn)

    def resolve_clip(
        self, clip_id: str, fallback_text: Optional[str] = None
    ) -> Tuple[Optional[Path], str, str, str]:
        # ১. আগে আসল মানুষের রেকর্ড করা ক্লিপ খোঁজা
        human_path = self._find_human_clip(clip_id)
        if human_path is not None:
            resolved_id = human_path.stem
            text_bn = fallback_text or self.clips.get(resolved_id, {}).get(
                "text_bn", self.clips.get(clip_id, {}).get("text_bn", "")
            )
            return human_path, text_bn, "human", resolved_id

        # ২. হিউম্যান ক্লিপ না থাকলে ম্যানিফেস্ট থেকে সরাসরি বা ভ্যারিয়েন্ট বেছে TTS ফলব্যাক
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
        audio_path, text_bn, source, resolved_id = self.resolve_clip(
            clip_id, fallback_text
        )
        if source == "missing":
            print(f"\n[⚠️ Missing Clip | {resolved_id}]: ক্লিপ টেক্সট পাওয়া যায়নি।")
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

    def speak_dynamic(self, text_bn: str, play: bool = True) -> Optional[Path]:
        audio_path = self._get_or_create_tts(text_bn)
        tag = "🔊 Dynamic Voice" if audio_path is not None else "🔇 Dynamic Text-Only"
        print(f"\n[{tag}]: {text_bn}")
        if play and audio_path is not None:
            play_audio_blocking(audio_path)
        return audio_path

    def get_coverage_stats(self) -> dict:
        total = len(self.clips)
        recorded = sum(
            1 for cid in self.clips if self._find_human_clip(cid) is not None
        )
        return {"total": total, "recorded_human": recorded, "missing": total - recorded}


_engine = HybridVoiceEngine()


def play_voice_clip(
    clip_id: str, fallback_text: Optional[str] = None, play: bool = True
) -> Optional[Path]:
    return _engine.play_clip(clip_id, fallback_text=fallback_text, play=play)


def speak_bengali(text: str, play: bool = True) -> Optional[Path]:
    return _engine.speak_dynamic(text, play=play)


def get_voice_bank_stats() -> dict:
    return _engine.get_coverage_stats()


def prefetch_voice_bank(clip_ids: Optional[Iterable[str]] = None) -> None:
    """সেশন শুরুর সময় স্ট্যাটিক ক্লিপগুলো ব্যাকগ্রাউন্ডে ক্যাশ করে রাখার হেল্পার।"""
    _engine.prefetch_clips(clip_ids)


def play_qari_ayah(ayah_num: int, qari_url: str) -> Optional[Path]:
    """আগে assets/qari_audio/-এ নিজস্ব হাফেজের তিলাওয়াত খোঁজে, না পেলে শাইখ হুসারী প্লে করে।"""
    custom_dir = Path("assets/qari_audio")
    for ext in SUPPORTED_EXTS:
        custom_file = custom_dir / f"fatiha_ayah_{ayah_num}{ext}"
        if custom_file.exists() and custom_file.stat().st_size >= MIN_VALID_AUDIO_BYTES:
            print(f"🔊 [নিজস্ব হাফেজের তিলাওয়াত — আয়াত {ayah_num}]...")
            play_audio_blocking(custom_file)
            return custom_file

    QARI_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    audio_path = QARI_CACHE_DIR / f"fatiha_ayah_{ayah_num}.mp3"

    if not (audio_path.exists() and audio_path.stat().st_size >= MIN_VALID_AUDIO_BYTES):
        tmp_path = audio_path.with_suffix(".mp3.tmp")
        try:
            req = urllib.request.Request(
                qari_url, headers={"User-Agent": "Mozilla/5.0"}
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

    print(f"🔊 [সঠিক তিলাওয়াত শোনানো হচ্ছে — আয়াত {ayah_num}]...")
    play_audio_blocking(audio_path)
    return audio_path
