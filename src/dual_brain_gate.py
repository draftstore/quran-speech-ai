import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import speech_recognition as sr

from src.bengali_command_router import enhance_speech_audio

SAMPLE_RATE = 16000
ARABIC_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]")
BENGALI_SCRIPT = re.compile(r"[\u0980-\u09FF]")
LATIN_WORDS = re.compile(r"[A-Za-z]{3,}")

MIN_RMS_ENERGY = 0.0020  # দূর থেকে কথা ধরা ও ক্ষীণ নয়েজ আলাদা করার ব্যালান্সড থ্রেশহোল্ড
MIN_SPEECH_DURATION_SEC = 0.35


def normalize_arabic_text(text: str) -> str:
    text = ARABIC_DIACRITICS.sub("", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ٱ", "ا")
    text = text.replace("ة", "ه").replace("ى", "ي")
    text = text.replace("الرحمان", "الرحمن").replace("العلمين", "العالمين")
    return " ".join(text.split()).strip()


def compute_rms_energy(audio_array: np.ndarray) -> float:
    if audio_array is None or len(audio_array) == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(audio_array.astype(np.float32)))))


def estimate_snr_db(audio_array: np.ndarray, frame_len: int = 512) -> float:
    """অডিও ক্লিপের সিগন্যাল-টু-নয়েজ রেশিও (dB) অনুমান করে।"""
    if audio_array is None or len(audio_array) < frame_len * 3:
        return 0.0
    x = audio_array.astype(np.float32)
    n_frames = len(x) // frame_len
    frames = x[: n_frames * frame_len].reshape(n_frames, frame_len)
    energies = np.mean(frames**2, axis=1) + 1e-10
    noise_e = float(np.percentile(energies, 15))
    signal_e = float(np.percentile(energies, 85))
    return round(float(10.0 * np.log10(signal_e / noise_e)), 2)


class DualBrainAudioGate:
    """
    Ultra-Fast Commercial Audio Router:
    1) RMS + Duration + SNR Gate দিয়ে ক্ষীণ নয়েজ/কাশি ছাঁকে
    2) DSP Conditioning (Denoise + Soft AGC) চালিয়ে দূরের কণ্ঠ স্পষ্ট করে
    3) Parallel Execution-এ Arabic Faster-Whisper ও Bengali/Multilingual STT চালায়
    4) Early-Exit + Phonetic Guard + Ayah Sequence Matcher দিয়ে সঠিক রাউট ও আয়াত শনাক্ত করে
    """

    def __init__(self, asr_engine):
        self.asr = asr_engine
        self.bn_recognizer = sr.Recognizer()
        self._asr_lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=2)

    def _transcribe_arabic_fast(self, audio_array: np.ndarray):
        with self._asr_lock:
            if (
                "faster_whisper" in str(getattr(self.asr, "backend", ""))
                and getattr(self.asr, "model", None) is not None
            ):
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
                last_word_sec = round(float(words[-1].end - words[-1].start), 2) if words else None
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
            return self.bn_recognizer.recognize_google(audio_sr, language="bn-BD").strip()
        except Exception:
            return ""

    def _best_surah_match(
        self, pred_norm: str, all_rules: List[dict]
    ) -> Tuple[Optional[int], float]:
        best_ayah: Optional[int] = None
        best_sim = 0.0
        for r in all_rules:
            sim = SequenceMatcher(None, normalize_arabic_text(r["uthmani"]), pred_norm).ratio()
            if sim > best_sim:
                best_sim = sim
                best_ayah = r.get("ayah")
        return best_ayah, round(best_sim, 3)

    def _max_pronunciation_similarity(self, bn_text: str, all_rules: List[dict]) -> float:
        return max(
<<<<<<< HEAD
            (
                SequenceMatcher(None, r.get("bangla_pronunciation", ""), bn_text).ratio()
                for r in all_rules
            ),
=======
            (SequenceMatcher(None, r.get("uccharon_bn", ""), bn_text).ratio() for r in all_rules),
>>>>>>> 4c17202 (feat(data-pipeline): integrate Bengali Quran NLP dataset, multi-reciter audio discovery, and CI/CD quality gate)
            default=0.0,
        )

    def _is_meaningful_conversation_utterance(self, bn_text: str) -> bool:
        """বাংলা বা ইংরেজি অর্থবহ কথোপকথন শনাক্ত করে এবং ১-অক্ষরের নয়েজ বাদ দেয়।"""
        cleaned = re.sub(r"[0-9\s\.\,\!\?।]+", "", bn_text)
        if len(cleaned) < 4:
            return False
        words = bn_text.split()
        has_bn = bool(BENGALI_SCRIPT.search(bn_text))
        has_en = len(LATIN_WORDS.findall(bn_text)) >= 2
        return (has_bn and len(words) >= 2) or has_en

    def analyze_turn(
        self,
        trimmed_audio: np.ndarray,
        current_rule: dict,
        all_rules: List[dict],
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        duration_sec = (
            round(len(trimmed_audio) / float(SAMPLE_RATE), 2) if trimmed_audio is not None else 0.0
        )
        raw_rms = compute_rms_energy(trimmed_audio)
        snr_db = estimate_snr_db(trimmed_audio)

        # ১. অতি ক্ষীণ নয়েজ, কাশি বা অসম্পূর্ণ শূন্য ক্লিপ ছাঁকা
        if raw_rms < MIN_RMS_ENERGY or duration_sec < MIN_SPEECH_DURATION_SEC:
            return {
                "route": "LOW_ENERGY_NOISE",
                "arabic_text": "",
                "bengali_text": "",
                "current_similarity": 0.0,
                "max_surah_similarity": 0.0,
                "matched_ayah_num": None,
                "avg_logprob": -5.0,
                "last_word_sec": None,
                "rms_energy": round(raw_rms, 5),
                "snr_db": snr_db,
                "speech_duration_sec": duration_sec,
                "latency_sec": round(time.perf_counter() - t0, 2),
                "early_exit": True,
            }

        # ২. দূরের কণ্ঠ/স্পিকার ও ব্যাকগ্রাউন্ড নয়েজ কন্ডিশনিং
        conditioned_audio = enhance_speech_audio(trimmed_audio, SAMPLE_RATE)

        bn_future = self._executor.submit(self._transcribe_bengali, conditioned_audio)
        ar_future = self._executor.submit(self._transcribe_arabic_fast, conditioned_audio)

        ar_text, last_word_sec, avg_logprob = ar_future.result()
        bn_text = bn_future.result()
        has_bengali = bool(BENGALI_SCRIPT.search(bn_text))
        has_english = len(LATIN_WORDS.findall(bn_text)) >= 2
        max_pron_sim = (
            self._max_pronunciation_similarity(bn_text, all_rules) if has_bengali else 0.0
        )

        exp_norm = normalize_arabic_text(current_rule["uthmani"])
        pred_norm = normalize_arabic_text(ar_text)
        current_sim = round(SequenceMatcher(None, exp_norm, pred_norm).ratio(), 3)
        matched_ayah_num, max_surah_sim = self._best_surah_match(pred_norm, all_rules)
        best_ar_sim = max(current_sim, max_surah_sim)

        # ?. ?????? ????? ?? ?????? ??????? ??? Early-Exit (?????? ???? ??????????? ??????? ????? ???)
        if (
            best_ar_sim < 0.50
            and self._is_meaningful_conversation_utterance(bn_text)
            and max_pron_sim < 0.35
        ):
            return {
                "route": "BENGALI_CONVERSATION",
                "arabic_text": "",
                "bengali_text": bn_text,
                "current_similarity": current_sim,
                "max_surah_similarity": max_surah_sim,
                "matched_ayah_num": matched_ayah_num,
                "avg_logprob": avg_logprob,
                "last_word_sec": last_word_sec,
                "rms_energy": round(raw_rms, 5),
                "snr_db": snr_db,
                "speech_duration_sec": duration_sec,
                "latency_sec": round(time.perf_counter() - t0, 2),
                "early_exit": True,
            }

        # ৪. আরবির সাথে মিল কম হলে এবং বাংলা/ইংরেজি কথোপকথন পাওয়া গেলে
        if (
            max_surah_sim < 0.58
            and (has_bengali or has_english)
            and len(bn_text.strip()) >= 3
            and max_pron_sim < 0.45
        ):
            return {
                "route": "BENGALI_CONVERSATION",
                "arabic_text": ar_text,
                "bengali_text": bn_text,
                "current_similarity": current_sim,
                "max_surah_similarity": max_surah_sim,
                "matched_ayah_num": matched_ayah_num,
                "avg_logprob": avg_logprob,
                "last_word_sec": last_word_sec,
                "rms_energy": round(raw_rms, 5),
                "snr_db": snr_db,
                "speech_duration_sec": duration_sec,
                "latency_sec": round(time.perf_counter() - t0, 2),
                "early_exit": False,
            }

        # ৫. Whisper-এর কনফিডেন্স খুব খারাপ ও নয়েজ বেশি হলে আন্দাজ না করে LOW_ENERGY_NOISE
        if not pred_norm and not bn_text and avg_logprob < -1.8:
            return {
                "route": "LOW_ENERGY_NOISE",
                "arabic_text": "",
                "bengali_text": "",
                "current_similarity": 0.0,
                "max_surah_similarity": 0.0,
                "matched_ayah_num": None,
                "avg_logprob": avg_logprob,
                "last_word_sec": None,
                "rms_energy": round(raw_rms, 5),
                "snr_db": snr_db,
                "speech_duration_sec": duration_sec,
                "latency_sec": round(time.perf_counter() - t0, 2),
                "early_exit": False,
            }

        return {
            "route": "ARABIC_RECITATION",
            "arabic_text": ar_text,
            "bengali_text": bn_text,
            "current_similarity": current_sim,
            "max_surah_similarity": max_surah_sim,
            "matched_ayah_num": matched_ayah_num,
            "avg_logprob": avg_logprob,
            "last_word_sec": last_word_sec,
            "rms_energy": round(raw_rms, 5),
            "snr_db": snr_db,
            "speech_duration_sec": duration_sec,
            "latency_sec": round(time.perf_counter() - t0, 2),
            "early_exit": False,
        }
