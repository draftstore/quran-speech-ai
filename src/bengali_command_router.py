import queue
import time
from typing import Optional, Tuple

import numpy as np
import sounddevice as sd
import speech_recognition as sr
import torch

SAMPLE_RATE = 16000
VAD_CHUNK_SAMPLES = 512  # Silero VAD v5-এর জন্য 16kHz-এ ফিক্সড 512 samples (32ms)


def record_hands_free_vad(
    vad_model,
    silence_timeout_sec: float = 1.5,
    max_duration_sec: float = 18.0,
    no_speech_timeout_sec: float = 7.0,
    threshold: float = 0.45,
    prompt_msg: str = "🎙️  বলুন (কথা শেষ করে চুপ থাকলেই অটোমেটিক থামবে)...",
) -> Optional[np.ndarray]:
    """Enter না চেপেই Silero VAD দিয়ে অটো-স্টার্ট ও অটো-স্টপ রেকর্ডিং।"""
    vad_model.reset_states()
    audio_q: queue.Queue = queue.Queue()
    recorded_chunks = []
    speech_started = False
    silence_chunks = 0
    max_silence_chunks = int(silence_timeout_sec * SAMPLE_RATE / VAD_CHUNK_SAMPLES)

    def callback(indata, frames, time_info, status):
        audio_q.put(indata.copy().reshape(-1))

    print(f"\n{prompt_msg}")
    start_time = time.monotonic()

    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="float32",
        blocksize=VAD_CHUNK_SAMPLES,
        callback=callback,
    ):
        while True:
            elapsed = time.monotonic() - start_time
            if elapsed > max_duration_sec:
                break
            if not speech_started and elapsed > no_speech_timeout_sec:
                break

            try:
                chunk = audio_q.get(timeout=0.5)
            except queue.Empty:
                continue

            recorded_chunks.append(chunk)
            if len(chunk) != VAD_CHUNK_SAMPLES:
                continue

            with torch.inference_mode():
                prob = float(vad_model(torch.from_numpy(chunk), SAMPLE_RATE).item())

            if prob >= threshold:
                if not speech_started:
                    print("🟢 কণ্ঠ শোনা যাচ্ছে...")
                speech_started = True
                silence_chunks = 0
            elif speech_started:
                silence_chunks += 1
                if silence_chunks >= max_silence_chunks:
                    print("⏹️  নীরবতা শনাক্ত হয়েছে, রেকর্ডিং শেষ।")
                    break

    vad_model.reset_states()
    if not speech_started or not recorded_chunks:
        return None
    return np.concatenate(recorded_chunks)


class BengaliCommandRouter:
    """ইউজারের বাংলা ভয়েস শুনে কমার্শিয়াল Intent (NEXT, RETRY, SCORE, NAMAZ, PROGRESS, QUIT) বের করে।"""

    def __init__(self):
        self.recognizer = sr.Recognizer()

    def transcribe_bengali(self, audio_data: np.ndarray) -> str:
        pcm16 = (np.clip(audio_data, -1.0, 1.0) * 32767).astype(np.int16).tobytes()
        audio_sr = sr.AudioData(pcm16, SAMPLE_RATE, 2)
        try:
            text = self.recognizer.recognize_google(audio_sr, language="bn-BD")
            return text.strip()
        except sr.UnknownValueError:
            return ""
        except sr.RequestError as e:
            print(f"[নেটওয়ার্ক ওয়ার্নিং]: বাংলা STT কানেক্ট হয়নি ({e})")
            return ""

    def classify_intent(self, text: str) -> str:
        t = text.lower().strip()
        if not t:
            return "UNKNOWN"

        # ১. প্রোগ্রাম বন্ধ / আজ আর শিখব না
        if any(
            k in t
            for k in [
                "আর শিখব না",
                "শিখবো না",
                "বন্ধ",
                "শেষ কর",
                "বের হ",
                "আজকে না",
                "পরে শিখব",
                "রাখো",
                "stop",
                "quit",
            ]
        ):
            return "QUIT"

        # ২. নামাজ ও কবুলিয়াতের প্রশ্ন
        if any(
            k in t
            for k in [
                "নামাজ",
                "নামায",
                "কবুল",
                "আল্লাহ",
                "পড়া যাবে",
                "হবে কি",
                "সালাত",
            ]
        ):
            return "ASK_NAMAZ"

        # ৩. কত পার্সেন্ট ঠিক হয়েছে
        if any(
            k in t
            for k in [
                "পার্সেন্ট",
                "পারসেন্ট",
                "শতাংশ",
                "স্কোর",
                "কতটুকু ঠিক",
                "কত ঠিক",
                "percent",
                "score",
            ]
        ):
            return "ASK_SCORE"

        # ৪. প্রগ্রেস রিপোর্ট
        if any(
            k in t
            for k in ["প্রগ্রেস", "রিপোর্ট", "কোন লাইন", "কতদূর", "অবস্থা", "progress"]
        ):
            return "PROGRESS_REPORT"

        # ৫. সঠিক তিলাওয়াত আবার শোনাও
        if any(
            k in t
            for k in ["শোনাও", "শুনতে", "আবার বলো", "হুজুর", "কারী", "তিলাওয়াত শোনা"]
        ):
            return "REPEAT_QARI"

        # ৬. সামনে আগাতে চাই না / আবার চেষ্টা করব (এটি NEXT-এর আগে চেক করতে হবে!)
        if any(
            k in t
            for k in [
                "চাই না",
                "যাব না",
                "আগাব না",
                "আবার",
                "আরেকবার",
                "চেষ্টা",
                "পারফেক্ট",
                "নিখুঁত",
                "একশ",
                "১০০",
            ]
        ):
            return "RETRY"

        # ৭. পরের লাইনে / সামনে আগাতে চাই
        if any(
            k in t
            for k in [
                "সামনে",
                "পরের",
                "আগাতে",
                "এগিয়ে",
                "সন্তুষ্ট",
                "চলো",
                "নেক্সট",
                "next",
                "হ্যাঁ যাও",
            ]
        ):
            return "NEXT_AYAH"

        return "UNKNOWN"

    def listen_for_command(self, vad_model) -> Tuple[str, str]:
        audio = record_hands_free_vad(
            vad_model,
            silence_timeout_sec=1.1,
            max_duration_sec=7.0,
            no_speech_timeout_sec=6.0,
            prompt_msg="🎤 [বাংলা কমান্ড বলুন]: (যেমন: 'সামনে আগাতে চাই', 'আবার চেষ্টা করব', 'কত পার্সেন্ট হলো?', 'এটা দিয়ে কি নামাজ হবে?', 'প্রগ্রেস দেখাও', বা 'আজ আর শিখব না')",
        )
        if audio is None:
            return "NO_SPEECH", ""

        spoken_text = self.transcribe_bengali(audio)
        intent = self.classify_intent(spoken_text)
        print(f"🗣️ আপনি বললেন: '{spoken_text}'  -->  🎯 Intent: [{intent}]")
        return intent, spoken_text
