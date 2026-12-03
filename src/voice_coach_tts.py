import asyncio
import hashlib
import json
import random
import urllib.request
from pathlib import Path
from typing import Optional, Tuple

import edge_tts
import librosa
import numpy as np
import sounddevice as sd
import soundfile as sf

MANIFEST_PATH = Path("configs/bengali_voice_bank.json")
DEFAULT_HUMAN_DIR = Path("assets/human_voice_bn")
TTS_CACHE_DIR = Path("audio_cache/bn_male")
QARI_CACHE_DIR = Path("audio_cache/qari")
FALLBACK_VOICE = "bn-BD-PradeepNeural"
SUPPORTED_EXTS = (".wav", ".mp3", ".flac", ".ogg")


def normalize_loudness(audio: np.ndarray, target_rms: float = 0.12) -> np.ndarray:
    rms = float(np.sqrt(np.mean(np.square(audio))))
    if rms < 1e-6:
        return audio
    gain = min(target_rms / rms, 4.0)
    return np.clip(audio * gain, -0.98, 0.98).astype(np.float32)


def play_audio_blocking(audio_path: Path):
    try:
        data, sr = sf.read(str(audio_path), dtype="float32")
    except Exception:
        data, sr = librosa.load(str(audio_path), sr=None)
    data = normalize_loudness(data)
    sd.play(data, sr)
    sd.wait()


async def _generate_tts(text: str, output_path: Path, rate: str = "-5%"):
    communicate = edge_tts.Communicate(text=text, voice=FALLBACK_VOICE, rate=rate)
    await communicate.save(str(output_path))


class HybridVoiceEngine:
    """
    Production Hybrid Voice Engine:
    1) Priority 1: Pre-recorded 100% Real Human Bengali Clips (with _v1/_v2/_v3 rotation)
    2) Priority 2: Cached Fallback TTS (only if human clip is not recorded yet)
    """

    def __init__(self, manifest_path: Path = MANIFEST_PATH):
        self.manifest_path = manifest_path
        self.clips = {}
        self.human_dir = DEFAULT_HUMAN_DIR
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
            if direct.exists():
                candidates.append(direct)
            variants = sorted(self.human_dir.glob(f"{clip_id}_v*{ext}"))
            candidates.extend(variants)
        return random.choice(candidates) if candidates else None

    def _get_or_create_tts(self, text: str) -> Path:
        TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        text_hash = hashlib.md5(text.encode("utf-8")).hexdigest()[:12]
        audio_path = TTS_CACHE_DIR / f"{text_hash}.mp3"
        if not audio_path.exists():
            asyncio.run(_generate_tts(text, audio_path))
        return audio_path

    def resolve_clip(
        self, clip_id: str, fallback_text: Optional[str] = None
    ) -> Tuple[Path, str, str, str]:
        # ১. আগে আসল মানুষের রেকর্ড করা ক্লিপ (সরাসরি বা _v1/_v2 ভ্যারিয়েন্ট) খোঁজা
        human_path = self._find_human_clip(clip_id)
        if human_path is not None:
            resolved_id = human_path.stem
            text_bn = fallback_text or self.clips.get(resolved_id, {}).get(
                "text_bn", self.clips.get(clip_id, {}).get("text_bn", "")
            )
            return human_path, text_bn, "human", resolved_id

        # ২. হিউম্যান ক্লিপ না থাকলে ম্যানিফেস্ট থেকে সরাসরি বা ভ্যারিয়েন্ট বেছে TTS ফলব্যাক
        resolved_id = clip_id
        if clip_id not in self.clips:
            variant_keys = sorted(k for k in self.clips if k.startswith(f"{clip_id}_v"))
            if variant_keys:
                resolved_id = random.choice(variant_keys)

        text_bn = fallback_text or self.clips.get(resolved_id, {}).get("text_bn", "")
        if not text_bn:
            raise ValueError(
                f"Clip ID '{clip_id}' manifest-এ পাওয়া যায়নি এবং fallback_text নেই।"
            )

        return self._get_or_create_tts(text_bn), text_bn, "tts_fallback", resolved_id

    def play_clip(
        self, clip_id: str, fallback_text: Optional[str] = None, play: bool = True
    ) -> Path:
        audio_path, text_bn, source, resolved_id = self.resolve_clip(
            clip_id, fallback_text
        )
        tag = "🎙️ Human Voice" if source == "human" else "🔊 Fallback TTS"
        print(f"\n[{tag} | {resolved_id}]: {text_bn}")
        if play:
            play_audio_blocking(audio_path)
        return audio_path

    def speak_dynamic(self, text_bn: str, play: bool = True) -> Path:
        audio_path = self._get_or_create_tts(text_bn)
        print(f"\n[🔊 Dynamic Voice]: {text_bn}")
        if play:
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
) -> Path:
    return _engine.play_clip(clip_id, fallback_text=fallback_text, play=play)


def speak_bengali(text: str, play: bool = True) -> Path:
    return _engine.speak_dynamic(text, play=play)


def get_voice_bank_stats() -> dict:
    return _engine.get_coverage_stats()


def play_qari_ayah(ayah_num: int, qari_url: str) -> Path:
    """আগে assets/qari_audio/-এ নিজস্ব হাফেজের তিলাওয়াত খোঁজে, না পেলে শাইখ হুসারী প্লে করে।"""
    custom_dir = Path("assets/qari_audio")
    for ext in SUPPORTED_EXTS:
        custom_file = custom_dir / f"fatiha_ayah_{ayah_num}{ext}"
        if custom_file.exists():
            print(f"🔊 [নিজস্ব হাফেজের তিলাওয়াত — আয়াত {ayah_num}]...")
            play_audio_blocking(custom_file)
            return custom_file

    QARI_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    audio_path = QARI_CACHE_DIR / f"fatiha_ayah_{ayah_num}.mp3"
    if not audio_path.exists():
        req = urllib.request.Request(qari_url, headers={"User-Agent": "Mozilla/5.0"})
        with (
            urllib.request.urlopen(req, timeout=15) as resp,
            open(audio_path, "wb") as f,
        ):
            f.write(resp.read())

    print(f"🔊 [সঠিক তিলাওয়াত শোনানো হচ্ছে — আয়াত {ayah_num}]...")
    play_audio_blocking(audio_path)
    return audio_path
