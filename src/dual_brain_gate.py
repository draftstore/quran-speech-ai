import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from typing import Any, Dict, List

import numpy as np
import speech_recognition as sr

SAMPLE_RATE = 16000
ARABIC_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]")
BENGALI_SCRIPT = re.compile(r"[\u0980-\u09FF]")
MIN_RMS_ENERGY = 0.0025  # অত্যন্ত ক্ষীণ নয়েজ/নিঃশ্বাসের শব্দ ফিল্টার করার থ্রেশহোল্ড


def normalize_arabic_text(text: str) -> str:
    text = ARABIC_DIACRITICS.sub("", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    text = text.replace("ة", "ه").replace("ى", "ي")
    text = text.replace("الرحمان", "الرحمن").replace("العلمين", "العالمين")
    return " ".join(text.split()).strip()


def compute_rms_energy(audio_array: np.ndarray) -> float:
    if audio_array is None or len(audio_array) == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(audio_array.astype(np.float32)))))


class DualBrainAudioGate:
    """
    Ultra-Fast Commercial Audio Router:
    - RMS Energy Gate দিয়ে ক্ষীণ/ভুয়া শব্দ ছাঁকে
    - Parallel Execution দিয়ে Arabic Faster-Whisper ও Bengali STT একসাথে চালায়
    - Early-Exit + Phonetic Guard দিয়ে স্পষ্ট বাংলা কথোপকথন দ্রুত আলাদা করে
    """

    def __init__(self, asr_engine):
        self.asr = asr_engine
        self.bn_recognizer = sr.Recognizer()
        self._asr_lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=2)

    def _transcribe_arabic_fast(self, audio_array: np.ndarray):
        with self._asr_lock:
            if getattr(self.asr, "backend", "") == "faster_whisper":
                segments, _ = self.asr.model.transcribe(
                    audio_array.astype(np.float32),
                    language="ar",
                    beam_size=1,
                    best_of=1,
                    word_timestamps=True,
                    vad_filter=False,
                    condition_on_previous_text=False,
                    repetition_penalty=1.15,
                    no_repeat_ngram_size=3,
                )
                seg_list = list(segments)
                text = " ".join(s.text.strip() for s in seg_list).strip()
                words = [w for s in seg_list if s.words for w in s.words]
                last_word_sec = (
                    round(float(words[-1].end - words[-1].start), 2) if words else None
                )
                avg_logprob = (
                    round(float(np.mean([s.avg_logprob for s in seg_list])), 3)
                    if seg_list
                    else -5.0
                )
                return text, last_word_sec, avg_logprob

            text, last_word_sec = self.asr.transcribe(audio_array)
            return (
                text,
                (float(last_word_sec) if last_word_sec is not None else None),
                -0.5,
            )

    def _transcribe_bengali(self, audio_array: np.ndarray) -> str:
        pcm16 = (np.clip(audio_array, -1.0, 1.0) * 32767).astype(np.int16).tobytes()
        audio_sr = sr.AudioData(pcm16, SAMPLE_RATE, 2)
        try:
            return self.bn_recognizer.recognize_google(
                audio_sr, language="bn-BD"
            ).strip()
        except Exception:
            return ""

    def _max_surah_similarity(self, pred_norm: str, all_rules: List[dict]) -> float:
        return max(
            (
                SequenceMatcher(
                    None, normalize_arabic_text(r["uthmani"]), pred_norm
                ).ratio()
                for r in all_rules
            ),
            default=0.0,
        )

    def _max_pronunciation_similarity(
        self, bn_text: str, all_rules: List[dict]
    ) -> float:
        return max(
            (
                SequenceMatcher(
                    None, r.get("bangla_pronunciation", ""), bn_text
                ).ratio()
                for r in all_rules
            ),
            default=0.0,
        )

    def _is_meaningful_bengali_utterance(self, bn_text: str) -> bool:
        """খুব ছোট, এক-অক্ষরের বা অস্পষ্ট ট্রান্সক্রিপশন ফিল্টার করে।"""
        cleaned = re.sub(r"[0-9\s\.\,\!\?।]+", "", bn_text)
        if len(cleaned) < 4:
            return False
        words = bn_text.split()
        return len(words) >= 2

    def analyze_turn(
        self,
        trimmed_audio: np.ndarray,
        current_rule: dict,
        all_rules: List[dict],
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        rms = compute_rms_energy(trimmed_audio)

        if rms < MIN_RMS_ENERGY:
            return {
                "route": "LOW_ENERGY_NOISE",
                "arabic_text": "",
                "bengali_text": "",
                "current_similarity": 0.0,
                "avg_logprob": -5.0,
                "last_word_sec": None,
                "rms_energy": round(rms, 5),
                "latency_sec": round(time.perf_counter() - t0, 2),
                "early_exit": True,
            }

        bn_future = self._executor.submit(self._transcribe_bengali, trimmed_audio)
        ar_future = self._executor.submit(self._transcribe_arabic_fast, trimmed_audio)

        bn_text = bn_future.result()
        has_bengali = bool(BENGALI_SCRIPT.search(bn_text))
        max_pron_sim = (
            self._max_pronunciation_similarity(bn_text, all_rules)
            if has_bengali
            else 0.0
        )

        # স্পষ্ট বাংলা কথোপকথন হলে Early-Exit
        if (
            has_bengali
            and self._is_meaningful_bengali_utterance(bn_text)
            and max_pron_sim < 0.35
        ):
            return {
                "route": "BENGALI_CONVERSATION",
                "arabic_text": "",
                "bengali_text": bn_text,
                "current_similarity": 0.0,
                "avg_logprob": 0.0,
                "last_word_sec": None,
                "rms_energy": round(rms, 5),
                "latency_sec": round(time.perf_counter() - t0, 2),
                "early_exit": True,
            }

        ar_text, last_word_sec, avg_logprob = ar_future.result()
        exp_norm = normalize_arabic_text(current_rule["uthmani"])
        pred_norm = normalize_arabic_text(ar_text)
        current_sim = SequenceMatcher(None, exp_norm, pred_norm).ratio()
        max_surah_sim = self._max_surah_similarity(pred_norm, all_rules)

        # আরবির সাথে মিল কম হলে এবং অর্থবহ বাংলা পাওয়া গেলে
        if (
            max_surah_sim < 0.58
            and has_bengali
            and len(bn_text.strip()) >= 3
            and max_pron_sim < 0.45
        ):
            return {
                "route": "BENGALI_CONVERSATION",
                "arabic_text": ar_text,
                "bengali_text": bn_text,
                "current_similarity": round(current_sim, 3),
                "avg_logprob": avg_logprob,
                "last_word_sec": last_word_sec,
                "rms_energy": round(rms, 5),
                "latency_sec": round(time.perf_counter() - t0, 2),
                "early_exit": False,
            }

        return {
            "route": "ARABIC_RECITATION",
            "arabic_text": ar_text,
            "bengali_text": bn_text,
            "current_similarity": round(current_sim, 3),
            "avg_logprob": avg_logprob,
            "last_word_sec": last_word_sec,
            "rms_energy": round(rms, 5),
            "latency_sec": round(time.perf_counter() - t0, 2),
            "early_exit": False,
        }
