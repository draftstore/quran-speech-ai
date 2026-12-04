from __future__ import annotations

from dataclasses import replace as dc_replace
import inspect
import json
import os
import sys
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except Exception:
    pass

DATA_DIR = ROOT / "data"
CONFIGS_DIR = ROOT / "configs"
RECORDINGS_DIR = ROOT / "recordings"
MODELS_DIR = ROOT / "models"

RULES_FILE = CONFIGS_DIR / "surah_fatiha_rules.json"
PROGRESS_FILE = DATA_DIR / "user_progress.json"
TELEMETRY_FILE = RECORDINGS_DIR / "sessions_log.jsonl"

DATA_DIR.mkdir(parents=True, exist_ok=True)
RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)

from src.asr_engine import EnterpriseASREngine
from src.pronunciation_aligner import ArabicPronunciationAligner
from src.bengali_command_router import enhance_speech_audio
from src.dual_brain_gate import DualBrainAudioGate, estimate_snr_db
from src.dynamic_coach_brain import DynamicCoachBrain
from src.recitation_evaluator import (
    EvaluationResult,
    FailureReason,
    RecitationEvaluator,
    bn_word_label,
    check_if_wrong_ayah,
    compute_recitation_score,
    detect_word_and_harakat_errors,
    normalize_arabic,
    strip_diacritics,
)
from src.voice_coach_tts import (
    CircuitBreaker,
    get_voice_bank_stats,
    play_qari_ayah,
    play_voice_clip,
    prefetch_texts,
    speak_bengali_detailed,
)

try:
    from faster_whisper import WhisperModel  # type: ignore

    HAS_FASTER_WHISPER = True
except Exception:
    WhisperModel = None  # type: ignore
    HAS_FASTER_WHISPER = False

try:
    import sounddevice as sd  # type: ignore

    HAS_SOUNDDEVICE = True
except Exception:
    sd = None  # type: ignore
    HAS_SOUNDDEVICE = False

try:
    import torch  # type: ignore
    from silero_vad import load_silero_vad  # type: ignore

    HAS_SILERO = True
except Exception:
    HAS_SILERO = False


_EVALUATOR = RecitationEvaluator()


# ---------------------------------------------------------------------------
# Fast Rule-Based Bengali Intent Router (~0.00s)
# ---------------------------------------------------------------------------
def fast_bengali_intent(
    bn_text: str,
    ayah_num: int,
    rule: Dict[str, Any],
    tracker: "UserProgressTracker",
) -> Optional[Dict[str, Any]]:
    t = (bn_text or "").strip().lower()
    if not t:
        return None

    if any(
        k in t
        for k in (
            "\u09ac\u09a8\u09cd\u09a7 \u0995\u09b0\u09cb",
            "\u09b6\u09c7\u09b7 \u0995\u09b0\u09bf",
            "\u09b6\u09c7\u09b7 \u0995\u09b0\u09cb",
            "\u09ac\u09c7\u09b0 \u09b9\u0987",
            "\u0986\u09b2\u09cd\u09b2\u09be\u09b9 \u09b9\u09be\u09ab\u09c7\u099c",
            "\u09ac\u09bf\u09a6\u09be\u09af\u09bc",
            "\u0986\u099c\u0995\u09c7 \u09a5\u09be\u0995",
            "\u09a5\u09be\u09ae\u09cb",
            "\u09aa\u09b0\u09c7 \u09aa\u09a1\u09bc\u09ac",
            "\u09b8\u09cd\u099f\u09aa",
            "stop",
            "exit",
            "quit",
        )
    ):
        return {
            "action": "QUIT",
            "reply_bn": f"{tracker.user_name}, আজকের অনুশীলনের জন্য জাযাকাল্লাহ খাইরান। আবার দেখা হবে, আসসালামু আলাইকুম।",
            "llm_latency_sec": 0.0,
            "guardrail_flag": "FAST_PATH_QUIT",
        }

    if any(k in t for k in ("পরের আয়াত", "পরের আয়াতে", "নেক্সট", "পরেরটা")):
        return {
            "action": "NEXT_AYAH",
            "reply_bn": "ঠিক আছে, আমরা পরের আয়াতের দিকে এগোচ্ছি।",
            "llm_latency_sec": 0.0,
            "guardrail_flag": "FAST_PATH_NEXT",
        }

    if any(k in t for k in ("আবার শোনান", "আরেকবার শোনান", "ক্বারী", "শুনতে চাই")):
        return {
            "action": "REPEAT_QARI",
            "reply_bn": f"অবশ্যই, আয়াত {ayah_num} আবার শোনানো হচ্ছে।",
            "llm_latency_sec": 0.0,
            "guardrail_flag": "FAST_PATH_QARI",
        }

    if any(k in t for k in ("মানে", "অর্থ")):
        meaning = str(rule.get("meaning_bn", "") or "").strip()
        if meaning:
            return {
                "action": "CHAT",
                "reply_bn": f"আয়াত {ayah_num}-এর অর্থ: {meaning}",
                "llm_latency_sec": 0.0,
                "guardrail_flag": "FAST_PATH_MEANING",
            }

    if any(k in t for k in ("কত", "স্কোর", "প্রগ্রেস", "অগ্রগতি", "কতদূর")):
        info = tracker.get_ayah_info(ayah_num)
        return {
            "action": "CHAT",
            "reply_bn": (
                f"{tracker.user_name}, আপনি এখন আয়াত {ayah_num}-এ আছেন। "
                f"এই আয়াতে বেস্ট স্কোর {info['best_score']}% এবং চেষ্টা করেছেন {info['attempts']} বার।"
            ),
            "llm_latency_sec": 0.0,
            "guardrail_flag": "FAST_PATH_PROGRESS",
        }

    return None


# ---------------------------------------------------------------------------
# User Progress Tracker (Strictly Synced with Evaluator `passed` Result)
# ---------------------------------------------------------------------------
class UserProgressTracker:
    def __init__(self, user_name: str, progress_path: Path = PROGRESS_FILE):
        self.user_name = (user_name or "demo_student").strip() or "demo_student"
        self.progress_path = progress_path
        self._data: Dict[str, Any] = self._load_all()
        if self.user_name not in self._data or not isinstance(
            self._data[self.user_name], dict
        ):
            self._data[self.user_name] = {"ayahs": {}}
        if "ayahs" not in self._data[self.user_name] or not isinstance(
            self._data[self.user_name]["ayahs"], dict
        ):
            self._data[self.user_name]["ayahs"] = {}
        self._save_all()

    def _load_all(self) -> Dict[str, Any]:
        if not self.progress_path.exists():
            return {}
        try:
            loaded = json.loads(self.progress_path.read_text(encoding="utf-8"))
            return loaded if isinstance(loaded, dict) else {}
        except Exception:
            return {}

    def _save_all(self) -> None:
        tmp_path = self.progress_path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        os.replace(tmp_path, self.progress_path)

    def get_ayah_info(self, ayah_num: int) -> Dict[str, Any]:
        info = self._data[self.user_name]["ayahs"].get(str(ayah_num))
        if not isinstance(info, dict):
            return {
                "best_score": 0.0,
                "last_score": 0.0,
                "attempts": 0,
                "status": "not_started",
            }
        return {
            "best_score": float(info.get("best_score", 0.0)),
            "last_score": float(info.get("last_score", 0.0)),
            "attempts": int(info.get("attempts", 0)),
            "status": str(info.get("status", "in_progress")),
        }

    def get_summary_dict(self) -> Dict[str, Any]:
        ayahs = self._data[self.user_name]["ayahs"]
        mastered = [
            int(k)
            for k, v in ayahs.items()
            if isinstance(v, dict) and v.get("status") == "mastered"
        ]
        in_progress = [
            int(k)
            for k, v in ayahs.items()
            if isinstance(v, dict) and v.get("status") != "mastered"
        ]
        return {
            "student_name": self.user_name,
            "mastered_ayahs": sorted(mastered),
            "in_progress_ayahs": sorted(in_progress),
        }

    def record_attempt(
        self, ayah_num: int, score_pct: float, passed: bool
    ) -> Dict[str, Any]:
        key = str(ayah_num)
        prev = self.get_ayah_info(ayah_num)
        new_best = max(prev["best_score"], float(score_pct))
        new_attempts = prev["attempts"] + 1
        new_status = (
            "mastered" if (passed or prev["status"] == "mastered") else "in_progress"
        )

        self._data[self.user_name]["ayahs"][key] = {
            "best_score": round(new_best, 1),
            "last_score": round(float(score_pct), 1),
            "attempts": new_attempts,
            "status": new_status,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self._save_all()

        return {
            "prev_score": prev["best_score"] if prev["attempts"] > 0 else None,
            "new_score": round(float(score_pct), 1),
            "best_score": round(new_best, 1),
            "improvement": (
                round(float(score_pct) - prev["best_score"], 1)
                if prev["attempts"] > 0
                else 0.0
            ),
            "attempts": new_attempts,
            "status": new_status,
        }

    def print_report(self) -> None:
        ayahs = self._data[self.user_name]["ayahs"]
        print("\n================ আপনার প্রগ্রেস রিপোর্ট ================")
        if not ayahs:
            print("এখনো কোনো আয়াতের অনুশীলন রেকর্ড হয়নি।")
        else:
            for k in sorted(ayahs.keys(), key=lambda x: int(x) if x.isdigit() else 999):
                v = ayahs[k]
                print(
                    f"আয়াত {k}: বেস্ট স্কোর {v.get('best_score', 0.0)}% | "
                    f"চেষ্টা: {v.get('attempts', 0)} বার | স্ট্যাটাস: {v.get('status', 'in_progress')}"
                )
        print("=======================================================")


# ---------------------------------------------------------------------------
# Faster-Whisper ASR Wrapper (Greedy Decoding for Fast CPU Latency)
# ---------------------------------------------------------------------------
class LocalWhisperASR:
    def __init__(self, model_dir: Path = MODELS_DIR / "quranai-whisper-ct2-int8"):
        self.backend = "faster_whisper"
        self.model = None
        if HAS_FASTER_WHISPER and WhisperModel is not None:
            try:
                target = str(model_dir) if model_dir.exists() else "small"
                self.model = WhisperModel(target, device="cpu", compute_type="int8")
            except Exception as exc:
                print(f"⚠️ Whisper মডেল লোড করতে সমস্যা: {exc}")
                self.model = None

    def transcribe(self, audio_16k: np.ndarray) -> Tuple[str, Optional[str]]:
        if self.model is None or audio_16k is None or len(audio_16k) == 0:
            return "", None
        try:
            segments, _ = self.model.transcribe(
                audio_16k.astype(np.float32),
                language="ar",
                beam_size=1,
                vad_filter=True,
            )
            text = " ".join(
                seg.text.strip() for seg in segments if getattr(seg, "text", "").strip()
            ).strip()
            return text, None
        except Exception as exc:
            return "", str(exc)


# ---------------------------------------------------------------------------
# Voice Output Helpers (Backed by Serialized Male-Only TTS Engine)
# ---------------------------------------------------------------------------
def safe_play_clip(clip_id: str, play: bool = True) -> None:
    if not clip_id:
        return
    try:
        sig = inspect.signature(play_voice_clip)
        if "play" in sig.parameters:
            play_voice_clip(clip_id, play=play)
        else:
            play_voice_clip(clip_id)
    except Exception as exc:
        print(f"⚠️ ভয়েস ক্লিপ '{clip_id}' চালাতে সমস্যা: {exc}")


def speak_or_fallback(text: str, fallback_clip: str = "try_again_short") -> bool:
    clean = (text or "").strip()
    if clean:
        res = speak_bengali_detailed(clean, play=True)
        if res.ok:
            return True
    if fallback_clip:
        safe_play_clip(fallback_clip, play=True)
    return False


# ---------------------------------------------------------------------------
# Microphone Recorder: True 32ms Silero VAD + Wall-Clock Speech Span
# ---------------------------------------------------------------------------
class HandsFreeMicRecorder:
    def __init__(self, sample_rate: int = 16000):
        self.sample_rate = sample_rate
        self.silero_model = None
        if HAS_SILERO:
            try:
                print("Silero VAD (Noise Filter) লোড হচ্ছে...")
                self.silero_model = load_silero_vad()
            except Exception as exc:
                print(f"⚠️ Silero VAD লোড হয়নি ({exc}), এনার্জি VAD ব্যবহার হবে।")
                self.silero_model = None

    def _is_speech_chunk(self, chunk: np.ndarray, noise_rms: float) -> bool:
        if chunk is None or len(chunk) == 0:
            return False
        rms = float(np.sqrt(np.mean(np.square(chunk.astype(np.float32)))))
        if (
            self.silero_model is not None
            and len(chunk) == 512
            and self.sample_rate == 16000
        ):
            try:
                tensor = torch.from_numpy(chunk.astype(np.float32))
                speech_prob = float(self.silero_model(tensor, self.sample_rate).item())
                return speech_prob >= 0.48 and rms > max(noise_rms * 1.8, 0.005)
            except Exception:
                pass
        return rms > max(noise_rms * 2.4, 0.01)

    def record_turn(
        self,
        max_sec: float = 9.0,
        silence_hangover_sec: float = 0.55,
        pre_roll_sec: float = 0.25,
    ) -> Tuple[np.ndarray, float, bool, Optional[str]]:
        sr = self.sample_rate
        chunk_samples = 512 if sr == 16000 else int(sr * 0.032)
        chunk_sec = chunk_samples / float(sr)
        pre_roll_chunks = max(1, int(pre_roll_sec / chunk_sec))

        if not HAS_SOUNDDEVICE or sd is None:
            return np.zeros(int(sr * 2.0), dtype=np.float32), 0.0, False, None

        pre_buffer: List[np.ndarray] = []
        active_chunks: List[np.ndarray] = []
        speech_started = False
        first_speech_idx: Optional[int] = None
        last_speech_idx: Optional[int] = None
        silence_chunks = 0
        has_long_pause = False

        max_chunks = int(max_sec / chunk_sec)
        hangover_chunks = max(4, int(silence_hangover_sec / chunk_sec))
        long_pause_chunks = int(0.75 / chunk_sec)
        noise_samples: List[float] = []

        try:
            with sd.InputStream(
                samplerate=sr, channels=1, dtype="float32", blocksize=chunk_samples
            ) as stream:
                for step_idx in range(max_chunks):
                    data, _ = stream.read(chunk_samples)
                    mono = np.asarray(data[:, 0], dtype=np.float32)
                    rms = float(np.sqrt(np.mean(np.square(mono))))

                    if not speech_started:
                        pre_buffer.append(mono)
                        if len(pre_buffer) > pre_roll_chunks:
                            pre_buffer.pop(0)
                        if rms < 0.015:
                            noise_samples.append(rms)
                            if len(noise_samples) > 30:
                                noise_samples.pop(0)

                        noise_floor = (
                            float(np.median(noise_samples)) if noise_samples else 0.003
                        )
                        if self._is_speech_chunk(mono, noise_floor):
                            speech_started = True
                            first_speech_idx = step_idx
                            last_speech_idx = step_idx
                            print("🟢 কণ্ঠ শোনা যাচ্ছে...")
                            active_chunks.extend(pre_buffer)
                            active_chunks.append(mono)
                            silence_chunks = 0
                    else:
                        active_chunks.append(mono)
                        noise_floor = (
                            float(np.median(noise_samples)) if noise_samples else 0.003
                        )
                        if self._is_speech_chunk(mono, noise_floor):
                            if silence_chunks >= long_pause_chunks:
                                has_long_pause = True
                            last_speech_idx = step_idx
                            silence_chunks = 0
                        else:
                            silence_chunks += 1
                            if silence_chunks >= hangover_chunks:
                                print("⏹️  নীরবতা শনাক্ত হয়েছে, রেকর্ডিং শেষ।")
                                break
        except Exception as exc:
            print(f"⚠️ মাইক্রোফোন রেকর্ডিং সমস্যা: {exc}")
            return np.zeros(sr, dtype=np.float32), 0.0, False, None

        if not active_chunks or first_speech_idx is None or last_speech_idx is None:
            return np.zeros(int(sr * 1.2), dtype=np.float32), 0.0, False, None

        full_audio = np.concatenate(active_chunks).astype(np.float32)
        speech_span_sec = round((last_speech_idx - first_speech_idx + 1) * chunk_sec, 2)
        wav_path = self._save_wav(full_audio)
        return full_audio, speech_span_sec, has_long_pause, wav_path

    def _save_wav(self, audio: np.ndarray) -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        out_file = RECORDINGS_DIR / f"turn_{ts}.wav"
        pcm16 = (np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16)
        with wave.open(str(out_file), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(pcm16.tobytes())
        return str(out_file)


# ---------------------------------------------------------------------------
# Telemetry, Rules & Display Helpers
# ---------------------------------------------------------------------------
def log_telemetry(record: Dict[str, Any]) -> None:
    try:
        with open(TELEMETRY_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception as exc:
        print(f"⚠️ Telemetry log write error: {exc}")


def load_fatiha_rules(rules_path: Path = RULES_FILE) -> List[Dict[str, Any]]:
    if not rules_path.exists():
        raise FileNotFoundError(f"Rules file not found: {rules_path}")
    data = json.loads(rules_path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("surah_fatiha_rules.json must contain a non-empty list.")
    return sorted(data, key=lambda x: int(x.get("ayah", 0)))


def build_session_context(
    user_name: str,
    tracker: UserProgressTracker,
    rule: Dict[str, Any],
    total_ayahs: int,
    last_score: Optional[float],
    fail_streak: int,
    last_error_summary: str,
    last_transcript: str,
    last_reason: str,
) -> Dict[str, Any]:
    return {
        "student_name": user_name,
        "current_ayah": int(rule.get("ayah", 1)),
        "total_ayahs": total_ayahs,
        "expected_uthmani": rule.get("uthmani", ""),
        "expected_transliteration_bn": rule.get("bangla_pronunciation")
        or rule.get("transliteration_bn", ""),
        "expected_meaning_bn": rule.get("meaning_bn", ""),
        "last_score": last_score,
        "fail_streak": fail_streak,
        "last_error_summary": last_error_summary,
        "last_transcript": last_transcript,
        "last_reason": last_reason,
        "progress_summary": tracker.get_summary_dict(),
    }


def print_evaluation_report(
    res: EvaluationResult,
    ayah_num: int,
    expected_uthmani: str,
    asr_backend: str,
    speech_span_sec: float,
    snr_db: float,
) -> None:
    if res.primary_reason in (
        FailureReason.LOW_AUDIO.value,
        FailureReason.NON_QURAN.value,
    ):
        return
    pred_raw = str(res.telemetry_extra.get("predicted_text", ""))
    lat = float(res.telemetry_extra.get("inference_latency_sec", 0.0))

    print(
        f"\n================ বিশ্লেষণ (আয়াত {ayah_num} | {asr_backend} | {lat}s | SNR {snr_db:.2f}dB) ================"
    )
    print(f"সঠিক আয়াত:     {expected_uthmani}")
    print(f"আপনি পড়েছেন:   {pred_raw}")
    print(f"শব্দের মিল:     {res.score_pct:.1f}%")
    print(
        f"তিলাওয়াতের সময়: {speech_span_sec:.2f}s (ন্যূনতম {res.effective_min_duration_sec:.1f}s)"
    )
    print(
        f"শেষ শব্দের টান:  {min(speech_span_sec, 2.2):.2f}s (ন্যূনতম {res.min_stretch_sec:.1f}s)"
    )

    if res.missing_words:
        print(
            f"বাদ পড়া শব্দ:   {', '.join(bn_word_label(w) for w in res.missing_words)}"
        )
    if res.wrong_words:
        w_str = ", ".join(
            f"'{w['label']}' [সঠিক: {w['expected']} | পড়েছেন: {w['predicted']}]"
            for w in res.wrong_words
        )
        print(f"ভুল শব্দ:        {w_str}")
    if res.extra_words:
        print(f"অতিরিক্ত শব্দ:  {', '.join(bn_word_label(w) for w in res.extra_words)}")
    if res.harakat_issues:
        h_str = ", ".join(
            f"'{h['label']}' [সঠিক: {h['expected']} | পড়েছেন: {h['predicted']}]"
            for h in res.harakat_issues
        )
        print(f"টান/স্বরবর্ণ:     {h_str}")
    if res.word_order_error:
        print("শব্দের ক্রম:     শব্দের ক্রম উল্টে গেছে বা এলোমেলো হয়েছে")
    if FailureReason.LONG_PAUSE in res.failure_reasons:
        print("শ্বাস/বিরতি:     মাঝখানে দীর্ঘ বিরতি লক্ষ্য করা গেছে")
    print("===========================================================================")


def evaluate_arabic_turn(
    user_name: str,
    gate_res: Dict[str, Any],
    speech_sec: float,
    has_long_pause: bool,
    audio_path: Optional[str],
    rule: Dict[str, Any],
    all_rules: List[Dict[str, Any]],
    asr_backend: str,
    snr_db: float = 0.0,
) -> Tuple[bool, float, str, List[str], str, Optional[str], Dict[str, Any]]:
    """Backward-compatible adapter over RecitationEvaluator."""
    res = _EVALUATOR.evaluate(
        gate_res=gate_res,
        speech_span_sec=speech_sec,
        has_long_pause=has_long_pause,
        rule=rule,
        all_rules=all_rules,
        snr_db=snr_db,
    )
    print_evaluation_report(
        res=res,
        ayah_num=int(rule.get("ayah", 1)),
        expected_uthmani=str(rule.get("uthmani", "")),
        asr_backend=asr_backend,
        speech_span_sec=speech_sec,
        snr_db=snr_db,
    )
    return (
        res.passed,
        res.score_pct,
        res.primary_reason,
        res.feedback_clips,
        res.error_summary,
        res.feedback_bn,
        res.telemetry_extra,
    )


# ---------------------------------------------------------------------------
# Main Hands-Free Coaching Loop
# ---------------------------------------------------------------------------
def main() -> None:
    vb_stats = get_voice_bank_stats()
    print(
        f"🎙️ Human Voice Bank: {vb_stats.get('recorded_human', 0)}/{vb_stats.get('total', 78)} ক্লিপ রেডি।"
    )
    print(
        "💡 ১০০% Hands-Free & Dynamic Mode: কোনো বাটন বা Enter লাগবে না—তিলাওয়াত করুন বা বাংলায় কথা বলুন।"
    )

    try:
        user_name = input("আপনার নাম লিখুন (প্রগ্রেস সেভ করার জন্য): ").strip()
    except EOFError:
        user_name = "demo_student"
    if not user_name:
        user_name = "demo_student"

    rules = load_fatiha_rules(RULES_FILE)
    prefetch_texts(
        [
            "\u0986\u09b8\u09b8\u09be\u09b2\u09be\u09ae\u09c1 \u0986\u09b2\u09be\u0987\u0995\u09c1\u09ae\u0964 \u0995\u09c1\u09b0\u0986\u09a8 \u098f\u0986\u0987-\u09a4\u09c7 \u0986\u09aa\u09a8\u09be\u0995\u09c7 \u09b8\u09cd\u09ac\u09be\u0997\u09a4\u09ae\u0964",
            "\u0986\u099c \u0986\u09ae\u09b0\u09be \u09b8\u09c2\u09b0\u09be \u09ab\u09be\u09a4\u09bf\u09b9\u09be \u09ac\u09bf\u09b6\u09c1\u09a6\u09cd\u09a7\u09ad\u09be\u09ac\u09c7 \u09b6\u09bf\u0996\u09ac\u0964 \u098f\u0995\u09a6\u09ae \u09a7\u09c0\u09b0\u09c7 \u09b8\u09c1\u09b8\u09cd\u09a5\u09c7, \u0995\u09cb\u09a8\u09cb \u09a4\u09be\u09a1\u09bc\u09be\u09b9\u09c1\u09a1\u09bc\u09cb \u09a8\u09c7\u0987\u0964",
            "\u09ae\u09be\u09b6\u09be\u0986\u09b2\u09cd\u09b2\u09be\u09b9! \u098f\u0995\u09a6\u09ae \u099a\u09ae\u09ce\u0995\u09be\u09b0 \u09b9\u09af\u09bc\u09c7\u099b\u09c7\u0964",
            "\u0986\u09aa\u09a8\u09bf \u0996\u09c1\u09ac \u09a6\u09cd\u09b0\u09c1\u09a4 \u09aa\u09a1\u09bc\u09c7\u099b\u09c7\u09a8, \u0986\u09b0\u09c7\u0995\u099f\u09c1 \u09a7\u09c0\u09b0\u09c7 \u0993 \u09b8\u09cd\u09aa\u09b7\u09cd\u099f \u0995\u09b0\u09c7 \u09aa\u09a1\u09bc\u09c1\u09a8\u0964",
            "\u09ae\u09be\u099d\u0996\u09be\u09a8\u09c7 \u09a8\u09be \u09a5\u09c7\u09ae\u09c7 \u098f\u0995 \u09a6\u09ae\u09c7 \u09aa\u09a1\u09bc\u09c1\u09a8\u0964",
            "\u09b6\u09ac\u09cd\u09a6\u09c7\u09b0 \u0995\u09cd\u09b0\u09ae \u09a0\u09bf\u0995 \u09b0\u09be\u0996\u09c1\u09a8\u0964",
            *[str(r.get("breath_guide_bn", "")) for r in rules],
            *[
                f"\u0986\u09af\u09bc\u09be\u09a4 {int(r.get('ayah', i + 1))} \u09a7\u09c0\u09b0\u09c7 \u0993 \u09b8\u09cd\u09aa\u09b7\u09cd\u099f \u0995\u09b0\u09c7 \u09aa\u09a1\u09bc\u09c1\u09a8\u0964"
                for i, r in enumerate(rules)
            ],
        ]
    )
    if PROGRESS_FILE.exists():
        try:
            import json as _json

            _all_prog = _json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
            if isinstance(_all_prog, dict):
                _matches = [
                    k for k in _all_prog.keys() if str(k).lower() == user_name.lower()
                ]
                if _matches:

                    def _prog_rank(k: str):
                        u_data = _all_prog.get(k) or {}
                        ayahs = (
                            u_data.get("ayahs", u_data)
                            if isinstance(u_data, dict)
                            else {}
                        )
                        if not isinstance(ayahs, dict):
                            return (0, 0)
                        mastered = sum(
                            1
                            for v in ayahs.values()
                            if isinstance(v, dict) and v.get("status") == "mastered"
                        )
                        attempts = sum(
                            int(v.get("attempts", 0))
                            for v in ayahs.values()
                            if isinstance(v, dict)
                        )
                        return (mastered, attempts)

                    user_name = max(_matches, key=_prog_rank)
        except Exception:
            pass
    tracker = UserProgressTracker(user_name, PROGRESS_FILE)
    asr = EnterpriseASREngine()
    gate = DualBrainAudioGate(asr)
    brain = DynamicCoachBrain()
    recorder = HandsFreeMicRecorder(sample_rate=16000)
    aligner = ArabicPronunciationAligner(lazy=True)

    speak_or_fallback(
        "\u0986\u09b8\u09b8\u09be\u09b2\u09be\u09ae\u09c1 \u0986\u09b2\u09be\u0987\u0995\u09c1\u09ae\u0964 \u0995\u09c1\u09b0\u0986\u09a8 \u098f\u0986\u0987-\u09a4\u09c7 \u0986\u09aa\u09a8\u09be\u0995\u09c7 \u09b8\u09cd\u09ac\u09be\u0997\u09a4\u09ae\u0964 "
        "\u0986\u099c \u0986\u09ae\u09b0\u09be \u09b8\u09c2\u09b0\u09be \u09ab\u09be\u09a4\u09bf\u09b9\u09be \u09ac\u09bf\u09b6\u09c1\u09a6\u09cd\u09a7\u09ad\u09be\u09ac\u09c7 \u09b6\u09bf\u0996\u09ac\u0964 \u098f\u0995\u09a6\u09ae \u09a7\u09c0\u09b0\u09c7 \u09b8\u09c1\u09b8\u09cd\u09a5\u09c7, \u0995\u09cb\u09a8\u09cb \u09a4\u09be\u09a1\u09bc\u09be\u09b9\u09c1\u09a1\u09bc\u09cb \u09a8\u09c7\u0987\u0964",
        fallback_clip="greeting_welcome_v1",
    )

    current_idx = 0
    mastered_count = 0
    for idx, r in enumerate(rules):
        info = tracker.get_ayah_info(int(r.get("ayah", idx + 1)))
        if info.get("status") == "mastered":
            mastered_count += 1
        elif current_idx == 0 and mastered_count == idx:
            current_idx = idx
    if mastered_count == len(rules):
        current_idx = 0

    if mastered_count > 0:
        resume_ayah = int(rules[current_idx].get("ayah", current_idx + 1))
        if mastered_count == len(rules):
            resume_voice = (
                f"{user_name}, তুমি আগেই সূরা ফাতিহার সব আয়াত শেষ করেছো। "
                "প্রথম থেকে আবার শুরু করতে 1 প্রেস করো অথবা এন্টার চাপো।"
            )
            prompt_label = f"\n[{user_name}] সব আয়াত mastered! প্রথম থেকে শুরু করতে Enter বা 1 প্রেস করুন: "
        else:
            resume_voice = (
                f"{user_name}, তুমি আগের বার আয়াত {resume_ayah}-এ অনুশীলন থামিয়ে দিয়েছিলে। "
                "এখন আমরা সেখান থেকেই শুরু করব? নাকি প্রথম থেকে শুরু করবে? "
                "যদি প্রথম থেকে শুরু করতে চাও তাহলে 1 প্রেস করো, আর আগের জায়গা থেকে শুরু করতে চাইলে এন্টার চাপো।"
            )
            prompt_label = (
                f"\n[{user_name}] আয়াত {resume_ayah} থেকে শুরু করতে Enter চাপুন, "
                "অথবা প্রথম থেকে শুরু করতে 1 প্রেস করুন: "
            )
        speak_or_fallback(resume_voice, fallback_clip="greeting_welcome_v1")
        try:
            choice = input(prompt_label).strip()
        except EOFError:
            choice = ""
        if choice == "1":
            current_idx = 0

    last_score: Optional[float] = None
    ayah_prev_score: Optional[float] = None
    fail_streak = 0
    last_error_summary = ""
    last_transcript = ""
    last_reason = ""
    announced_ayah_idx: Optional[int] = None

    try:
        while current_idx < len(rules):
            rule = rules[current_idx]
            ayah_num = int(rule.get("ayah", current_idx + 1))
            uthmani = str(rule.get("uthmani", ""))
            translit_bn = str(
                rule.get("bangla_pronunciation") or rule.get("transliteration_bn") or ""
            )

            if announced_ayah_idx != current_idx:
                print(f"\n👉 এখন শিখবেন [আয়াত {ayah_num}]: {uthmani}")
                if translit_bn:
                    print(f"   (উচ্চারণ: {translit_bn})")
                play_qari_ayah(ayah_num, rule.get("qari_url"))
                breath_guide = str(rule.get("breath_guide_bn", "") or "").strip()
                prompt_bn = f"\u0986\u09af\u09bc\u09be\u09a4 {ayah_num} \u09a7\u09c0\u09b0\u09c7 \u0993 \u09b8\u09cd\u09aa\u09b7\u09cd\u099f \u0995\u09b0\u09c7 \u09aa\u09a1\u09bc\u09c1\u09a8\u0964"
                combined_guide = (
                    f"{breath_guide} {prompt_bn}".strip() if breath_guide else prompt_bn
                )
                speak_or_fallback(
                    combined_guide, fallback_clip=f"fatiha_guide_{ayah_num}"
                )
                announced_ayah_idx = current_idx

            print(f"\n🎙️  [আয়াত {ayah_num}] তিলাওয়াত করুন অথবা বাংলায় কথা বলুন...")
            raw_audio, speech_span_sec, has_long_pause, audio_path = (
                recorder.record_turn(
                    max_sec=16.0 if rule.get("allow_mid_pause", False) else 10.0,
                    silence_hangover_sec=(
                        2.0 if rule.get("allow_mid_pause", False) else 0.90
                    ),
                    pre_roll_sec=0.55,
                )
            )

            cleaned_audio = enhance_speech_audio(raw_audio)
            snr_db = float(estimate_snr_db(cleaned_audio))

            gate_res = gate.analyze_turn(cleaned_audio, rule, rules)
            if not isinstance(gate_res, dict):
                gate_res = {
                    "route": "LOW_ENERGY_NOISE",
                    "arabic_text": "",
                    "bengali_text": "",
                    "latency_sec": 0.0,
                }

            if gate_res.get("route") == "BENGALI_CONVERSATION":
                bn_said = str(gate_res.get("bengali_text", "") or "").strip()
                gate_lat = float(gate_res.get("latency_sec", 0.0) or 0.0)
                print(f"\n🗣️ [বাংলা কথোপকথন | Gate {gate_lat:.2f}s]: '{bn_said}'")

                decision = fast_bengali_intent(bn_said, ayah_num, rule, tracker)
                if decision is None:
                    ctx = build_session_context(
                        user_name=user_name,
                        tracker=tracker,
                        rule=rule,
                        total_ayahs=len(rules),
                        last_score=last_score,
                        fail_streak=fail_streak,
                        last_error_summary=last_error_summary,
                        last_transcript=last_transcript,
                        last_reason=last_reason,
                    )
                    try:
                        decision = brain.respond(bn_said, ctx)
                    except Exception as exc:
                        print(
                            f"⚠️ Coach brain error ({exc}), fallback response ব্যবহৃত হচ্ছে।"
                        )
                        decision = {
                            "action": "CHAT",
                            "reply_bn": f"{user_name}, আয়াত {ayah_num} আরেকবার ধীরে পড়ে দেখুন।",
                            "llm_latency_sec": 0.0,
                            "guardrail_flag": "OK",
                        }

                action = str(decision.get("action", "CHAT") or "CHAT").upper()
                reply_bn = str(decision.get("reply_bn", "") or "").strip()
                llm_lat = float(decision.get("llm_latency_sec", 0.0) or 0.0)
                guard_flag = str(decision.get("guardrail_flag", "OK") or "OK")

                print(
                    f"🤖 [AI Coach | {action} | {guard_flag} | LLM {llm_lat:.2f}s]: {reply_bn}"
                )
                speak_or_fallback(reply_bn, fallback_clip="try_again_short")

                log_telemetry(
                    {
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                        "student_name": user_name,
                        "route": "BENGALI_CONVERSATION",
                        "ayah": ayah_num,
                        "user_text_bn": bn_said,
                        "coach_action": action,
                        "coach_reply_bn": reply_bn,
                        "guardrail_flag": guard_flag,
                        "gate_latency_sec": gate_lat,
                        "llm_latency_sec": llm_lat,
                    }
                )

                if action == "QUIT":
                    break
                if action == "NEXT_AYAH":
                    current_idx += 1
                    fail_streak = 0
                    ayah_prev_score = None
                    last_error_summary = ""
                    announced_ayah_idx = None
                elif action == "REPEAT_QARI":
                    play_qari_ayah(ayah_num, rule.get("qari_url"))
                continue

            print("বিশ্লেষণ চলছে...")
            eval_res = _EVALUATOR.evaluate(
                gate_res=gate_res,
                speech_span_sec=speech_span_sec,
                has_long_pause=has_long_pause,
                rule=rule,
                all_rules=rules,
                snr_db=snr_db,
                prev_score=ayah_prev_score,
                attempt_num=fail_streak + 1,
            )
            if (
                not eval_res.passed
                and eval_res.wrong_words
                and not eval_res.missing_words
                and not eval_res.extra_words
                and not eval_res.word_order_error
                and eval_res.primary_reason
                not in (
                    FailureReason.LOW_AUDIO.value,
                    FailureReason.NON_QURAN.value,
                    FailureReason.WRONG_AYAH.value,
                    "rushed", "RUSHED", "too_fast", "TOO_FAST", "too_short", "TOO_SHORT",
                    FailureReason.LONG_PAUSE.value,
                )
            ):
                print(
                    "[Stage 2 Acoustic Aligner] Checking phoneme & makhraj accuracy..."
                )
                s2 = aligner.evaluate_recitation(cleaned_audio, uthmani)
                if s2.ok:
                    if s2.all_words_passed(word_threshold=74.0, overall_threshold=82.0):
                        eval_res = dc_replace(
                            eval_res,
                            passed=True,
                            score_pct=max(eval_res.score_pct, s2.overall_gop_pct),
                            wrong_words=[],
                            failure_reasons=[],
                            primary_reason="PASSED_STAGE2_GOP",
                            feedback_bn=(
                                "\u09ae\u09be\u09b6\u09be\u0986\u09b2\u09cd\u09b2\u09be\u09b9! "
                                "\u0989\u099a\u09cd\u099a\u09be\u09b0\u09a3 \u09b8\u09cd\u09aa\u09b7\u09cd\u099f \u0993 \u09b8\u09c1\u09a8\u09cd\u09a6\u09b0 \u09b9\u09af\u09bc\u09c7\u099b\u09c7\u0964"
                            ),
                        )
                        print(f"[Stage 2 Rescue] Hallucination filtered -> Passed (Acoustic GOP {s2.overall_gop_pct:.1f}%)")
                    elif s2.makhraj_tips_bn:
                        tip = s2.makhraj_tips_bn[0]
                        eval_res = dc_replace(
                            eval_res,
                            feedback_bn=f"{eval_res.feedback_bn or ''} {tip}".strip(),
                        )
                        print(f"[Stage 2 Makhraj] Overall GOP {s2.overall_gop_pct:.1f}% | Tip: {tip}")

            print_evaluation_report(
                res=eval_res,
                ayah_num=ayah_num,
                expected_uthmani=uthmani,
                asr_backend=asr.backend,
                speech_span_sec=speech_span_sec,
                snr_db=snr_db,
            )

            last_transcript = str(
                eval_res.telemetry_extra.get("predicted_text", "") or ""
            )
            last_reason = eval_res.primary_reason
            last_error_summary = eval_res.error_summary
            tracker.record_attempt(ayah_num, eval_res.score_pct, eval_res.passed)
            last_score = eval_res.score_pct
            if eval_res.primary_reason not in (
                FailureReason.LOW_AUDIO.value,
                FailureReason.NON_QURAN.value,
            ):
                ayah_prev_score = eval_res.score_pct

            log_telemetry(
                {
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    "student_name": user_name,
                    "route": "ARABIC_RECITATION",
                    "ayah": ayah_num,
                    "expected_uthmani": uthmani,
                    "predicted_text": last_transcript,
                    "score_pct": eval_res.score_pct,
                    "passed": eval_res.passed,
                    "reason": eval_res.primary_reason,
                    "inference_latency_sec": eval_res.telemetry_extra.get(
                        "inference_latency_sec", 0.0
                    ),
                    "speech_sec_vad": speech_span_sec,
                    "snr_db": snr_db,
                    "word_order_error": eval_res.word_order_error,
                    "extra_words_count": len(eval_res.extra_words),
                    "audio_path": audio_path or "",
                    "guardrail_flag": "OK",
                }
            )

            if eval_res.passed:
                speak_or_fallback(
                    eval_res.feedback_bn
                    or "\u09ae\u09be\u09b6\u09be\u0986\u09b2\u09cd\u09b2\u09be\u09b9! \u098f\u0995\u09a6\u09ae \u099a\u09ae\u09ce\u0995\u09be\u09b0 \u09b9\u09af\u09bc\u09c7\u099b\u09c7\u0964",
                    fallback_clip="praise_excellent",
                )
                current_idx += 1
                fail_streak = 0
                ayah_prev_score = None
                last_error_summary = ""
                announced_ayah_idx = None
                continue

            fail_streak += 1
            fb_clip = (
                eval_res.feedback_clips[0]
                if eval_res.feedback_clips
                else "try_again_short"
            )
            speak_or_fallback(eval_res.feedback_bn or "", fallback_clip=fb_clip)

            if fail_streak % 3 == 0 and eval_res.primary_reason not in (
                FailureReason.LOW_AUDIO.value,
                FailureReason.NON_QURAN.value,
            ):
                remedial_msg = (
                    f"{user_name}, \u098f\u0987 \u0986\u09af\u09bc\u09be\u09a4\u099f\u09be \u0986\u09ac\u09be\u09b0 "
                    "\u09ad\u09be\u09b2\u09cb \u0995\u09b0\u09c7 \u09b6\u09c1\u09a8\u09cb, "
                    "\u0986\u09ae\u09bf \u09e9 \u09ac\u09be\u09b0 \u09aa\u09cd\u09b2\u09c7 \u0995\u09b0\u099b\u09bf\u0964 "
                    "\u09e9 \u09ac\u09be\u09b0 \u09aa\u09cd\u09b2\u09c7 \u0995\u09b0\u099b\u09bf \u098f\u0987 "
                    "\u0995\u09be\u09b0\u09a3\u09c7 \u09af\u09c7\u09a8 \u09a4\u09cb\u09ae\u09be\u09b0 "
                    "\u09a4\u09bf\u09b2\u09be\u0993\u09af\u09bc\u09be\u09a4 \u0986\u09b0\u09c7\u0995\u099f\u09c1 "
                    "\u0987\u09ae\u09aa\u09cd\u09b0\u09c1\u09ad \u09b9\u09af\u09bc\u0964"
                )
                speak_or_fallback(
                    remedial_msg, fallback_clip=f"fatiha_guide_{ayah_num}"
                )
                for rep in range(1, 4):
                    print(f"[Repeat {rep}/3] Playing Qari audio for Ayah {ayah_num}...")
                    play_qari_ayah(ayah_num, rule.get("qari_url"))
                    if rep < 3:
                        time.sleep(0.8)
                speak_or_fallback(
                    "\u098f\u09ac\u09be\u09b0 \u09ae\u09a8 \u09a6\u09bf\u09af\u09bc\u09c7 "
                    "\u0986\u09b0\u09c7\u0995\u09ac\u09be\u09b0 \u09aa\u09a1\u09bc\u09cb\u0964",
                    fallback_clip="try_again_short",
                )

        if current_idx >= len(rules):
            speak_or_fallback(
                f"মাশাআল্লাহ {user_name}, আজকের সূরা ফাতিহার অনুশীলন সফলভাবে সম্পন্ন হয়েছে।",
                fallback_clip="praise_excellent",
            )

    except KeyboardInterrupt:
        print("\n⏹️  সেশন বন্ধ করা হয়েছে।")
    finally:
        tracker.print_report()


if __name__ == "__main__":
    main()
