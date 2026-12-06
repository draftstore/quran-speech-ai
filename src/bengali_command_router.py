import collections
import queue
import time
from typing import Optional, Tuple

import numpy as np

try:
    import sounddevice as sd
except Exception:
    sd = None  # Headless server / CI safe fallback
import speech_recognition as sr
import torch

SAMPLE_RATE = 16000
VAD_CHUNK_SAMPLES = 512  # Silero VAD v5-এর জন্য 16kHz-এ ফিক্সড 512 samples (32ms)


def _chunk_rms(chunk: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(chunk.astype(np.float32)))))


def enhance_speech_audio(
    audio: np.ndarray,
    sample_rate: int = SAMPLE_RATE,
    target_rms: float = 0.09,
    max_gain: float = 6.0,
) -> np.ndarray:
    """
    Production DSP Conditioning (Zero extra dependencies):
    1) DC offset removal + 80Hz FFT High-Pass (ফ্যান/রুমের গুমগুম শব্দ বাদ দেয়)
    2) Lightweight Spectral Subtraction (ব্যাকগ্রাউন্ড নয়েজ কমায়)
    3) Soft AGC with tanh limiter (দূর থেকে বা স্পিকারে বললেও কণ্ঠ স্পষ্ট করে)
    """
    if audio is None or len(audio) < 512:
        return audio

    x = audio.astype(np.float32)
    x = x - float(np.mean(x))

    # ১. FFT High-Pass Filter (< 80Hz rumble removal)
    n = len(x)
    freqs = np.fft.rfftfreq(n, d=1.0 / sample_rate)
    spec = np.fft.rfft(x)
    spec[freqs < 80.0] = 0.0
    x = np.fft.irfft(spec, n=n).astype(np.float32)

    # ২. Lightweight STFT Spectral Subtraction (ব্যাকগ্রাউন্ড নয়েজ ফ্লোর কমানো)
    frame_len = 512
    hop = 256
    if len(x) >= frame_len * 4:
        window = np.hanning(frame_len).astype(np.float32)
        num_frames = 1 + (len(x) - frame_len) // hop
        frames = np.stack(
            [x[i * hop : i * hop + frame_len] * window for i in range(num_frames)]
        )
        stft = np.fft.rfft(frames, axis=1)
        mag = np.abs(stft)
        phase = np.angle(stft)

        frame_energy = np.mean(mag**2, axis=1)
        low_idx = np.argsort(frame_energy)[: max(2, int(num_frames * 0.15))]
        noise_mag = np.median(mag[low_idx], axis=0, keepdims=True)

        # Gentle oversubtraction + spectral floor (যাতে কণ্ঠ রোবোটিক না হয়)
        clean_mag = np.maximum(mag - 1.15 * noise_mag, 0.18 * mag)
        clean_stft = clean_mag * np.exp(1j * phase)
        clean_frames = np.fft.irfft(clean_stft, n=frame_len, axis=1)

        out = np.zeros(len(x), dtype=np.float32)
        win_sum = np.zeros(len(x), dtype=np.float32)
        for i in range(num_frames):
            start = i * hop
            out[start : start + frame_len] += clean_frames[i] * window
            win_sum[start : start + frame_len] += window**2
        valid = win_sum > 1e-6
        out[valid] /= win_sum[valid]
        x = out

    # ৩. Noise-Gated Soft AGC (ক্ষীণ কণ্ঠ বুস্ট, তবে বিশুদ্ধ নয়েজ বুস্ট করবে না)
    rms = _chunk_rms(x)
    if rms > 0.0018:
        gain = min(target_rms / rms, max_gain)
        x = np.tanh((x * gain) * 1.1) / 1.1

    return np.clip(x, -0.98, 0.98).astype(np.float32)


def record_hands_free_vad(
    vad_model,
    silence_timeout_sec: float = 1.6,
    max_duration_sec: float = 18.0,
    no_speech_timeout_sec: float = 7.5,
    threshold: float = 0.45,
    prompt_msg: str = "🎙️  বলুন (কথা শেষ করে চুপ থাকলেই অটোমেটিক থামবে)...",
    min_onset_chunks: int = 4,
    min_speech_sec: float = 0.38,
    pre_roll_chunks: int = 10,
) -> Optional[np.ndarray]:
    """
    Enter না চেপেই Adaptive Silero VAD + Pre-Speech Ring Buffer + Onset Hysteresis:
    - প্রথম ~0.25s রুমের নয়েজ ফ্লোর মেপে নেয়
    - ছোট কাশি/ঠকঠক শব্দে ফালতু ট্রিগার হয় না
    - কথা শুরু হলে আগের 320ms জুড়ে দেয় যাতে প্রথম শব্দ না কাটে
    """
    vad_model.reset_states()
    audio_q: queue.Queue = queue.Queue()

    pre_roll = collections.deque(maxlen=pre_roll_chunks)
    recorded_chunks = []
    calibration_rms = []
    noise_floor = 0.0015

    speech_started = False
    onset_streak = 0
    speech_chunks = 0
    silence_chunks = 0
    max_silence_chunks = int(silence_timeout_sec * SAMPLE_RATE / VAD_CHUNK_SAMPLES)
    min_speech_chunks = int(min_speech_sec * SAMPLE_RATE / VAD_CHUNK_SAMPLES)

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

            if len(chunk) != VAD_CHUNK_SAMPLES:
                continue

            rms = _chunk_rms(chunk)

            # প্রথম ৮টি ফ্রেমে (~256ms) রুমের ব্যাকগ্রাউন্ড নয়েজ ফ্লোর ক্যালিব্রেট করা
            if not speech_started and len(calibration_rms) < 8:
                calibration_rms.append(rms)
                noise_floor = max(float(np.median(calibration_rms)), 0.0012)

            with torch.inference_mode():
                prob = float(vad_model(torch.from_numpy(chunk), SAMPLE_RATE).item())

            # দূর থেকে বললে (কম ভলিউম) Silero VAD-কে সহায়তা করতে ডায়নামিক গেট
            energy_gate = rms >= max(0.0016, noise_floor * 1.45)
            is_speech_frame = (prob >= threshold and energy_gate) or (
                prob >= min(0.75, threshold + 0.18) and rms >= 0.0014
            )

            if not speech_started:
                pre_roll.append(chunk)
                if is_speech_frame:
                    onset_streak += 1
                    if onset_streak >= min_onset_chunks:
                        speech_started = True
                        recorded_chunks.extend(pre_roll)
                        speech_chunks = onset_streak
                        silence_chunks = 0
                        print("🟢 কণ্ঠ শোনা যাচ্ছে...")
                else:
                    onset_streak = 0
            else:
                recorded_chunks.append(chunk)
                if is_speech_frame or prob >= (threshold * 0.72):
                    speech_chunks += 1
                    silence_chunks = 0
                else:
                    silence_chunks += 1
                    if silence_chunks >= max_silence_chunks:
                        print("⏹️  নীরবতা শনাক্ত হয়েছে, রেকর্ডিং শেষ।")
                        break

    vad_model.reset_states()
    if not speech_started or not recorded_chunks or speech_chunks < min_speech_chunks:
        return None

    raw_audio = np.concatenate(recorded_chunks)
    return enhance_speech_audio(raw_audio, SAMPLE_RATE)


class BengaliCommandRouter:
    """ইউজারের বাংলা ভয়েস শুনে কমার্শিয়াল Intent (NEXT, RETRY, SCORE, NAMAZ, PROGRESS, QUIT) বের করে।"""

    def __init__(self):
        self.recognizer = sr.Recognizer()

    def transcribe_bengali(self, audio_data: np.ndarray) -> str:
        clean_audio = enhance_speech_audio(audio_data, SAMPLE_RATE)
        pcm16 = (np.clip(clean_audio, -1.0, 1.0) * 32767).astype(np.int16).tobytes()
        audio_sr = sr.AudioData(pcm16, SAMPLE_RATE, 2)
        try:
            text = self.recognizer.recognize_google(audio_sr, language="bn-BD")
            return text.strip()
        except sr.UnknownValueError:
            return ""
        except sr.RequestError as e:
            print(f"[নেটওয়ার্ক ওয়ার্নিং]: বাংলা STT কানেক্ট হয়নি ({e})")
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

        # ২. নামাজ ও কবুলিয়াতের প্রশ্ন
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

        # ৩. কত পার্সেন্ট ঠিক হয়েছে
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

        # ৫. সঠিক তিলাওয়াত আবার শোনাও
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
            silence_timeout_sec=1.15,
            max_duration_sec=7.0,
            no_speech_timeout_sec=6.0,
            prompt_msg="🎤 [বাংলা কমান্ড বলুন]: (যেমন: 'সামনে আগাতে চাই', 'আবার চেষ্টা করব', 'কত পার্সেন্ট হলো?', 'এটা দিয়ে কি নামাজ হবে?', 'প্রগ্রেস দেখাও', বা 'আজ আর শিখব না')",
        )
        if audio is None:
            return "NO_SPEECH", ""

        spoken_text = self.transcribe_bengali(audio)
        intent = self.classify_intent(spoken_text)
        print(f"🗣️ আপনি বললেন: '{spoken_text}'  -->  🎯 Intent: [{intent}]")
        return intent, spoken_text
