import json
import os
import re
import sys
import time
import warnings
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

# Windows টার্মিনালে UTF-8 নিশ্চিত করা
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from dotenv import load_dotenv

load_dotenv()

warnings.filterwarnings("ignore")

import numpy as np
import soundfile as sf
import torch
from silero_vad import get_speech_timestamps, load_silero_vad

sys.path.append(str(Path(__file__).resolve().parent.parent))
from src.bengali_command_router import record_hands_free_vad
from src.dual_brain_gate import DualBrainAudioGate
from src.dynamic_coach_brain import DynamicCoachBrain
from src.progress_tracker import UserProgressTracker
from src.voice_coach_tts import (
    get_voice_bank_stats,
    play_qari_ayah,
    play_voice_clip,
    prefetch_voice_bank,
    speak_bengali,
)

MODEL_ID = "mdalaminsiam/quranai-whisper-small-pilot"
CT2_MODEL_DIR = Path("models/quranai-whisper-ct2-int8")
RULES_PATH = Path("configs/surah_fatiha_rules.json")
RECORDINGS_DIR = Path("recordings")
TELEMETRY_LOG = RECORDINGS_DIR / "sessions_log.jsonl"
SAMPLE_RATE = 16000

ARABIC_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]")
HARAKAT_ONLY = re.compile(r"[\u064B-\u0652]")

LETTER_TO_CLIP_ID = {
    "ا": "makhraj_alif",
    "ب": "makhraj_ba",
    "ت": "makhraj_ta",
    "ث": "makhraj_tha",
    "ج": "makhraj_jeem",
    "ح": "makhraj_ha",
    "خ": "makhraj_kha",
    "د": "makhraj_dal",
    "ذ": "makhraj_dhal",
    "ر": "makhraj_ra",
    "ز": "makhraj_zay",
    "س": "makhraj_seen",
    "ش": "makhraj_sheen",
    "ص": "makhraj_sad",
    "ض": "makhraj_dad",
    "ط": "makhraj_tah",
    "ظ": "makhraj_zah",
    "ع": "makhraj_ayn",
    "غ": "makhraj_ghayn",
    "ف": "makhraj_fa",
    "ق": "makhraj_qaf",
    "ك": "makhraj_kaf",
    "ل": "makhraj_lam",
    "م": "makhraj_meem",
    "ن": "makhraj_noon",
    "ه": "makhraj_haa_soft",
    "و": "makhraj_waw",
    "ي": "makhraj_ya",
}


def canonicalize_arabic(text: str) -> str:
    return re.sub(r"([\u064B-\u0650])(\u0651)", r"\2\1", text)


def normalize_arabic(text: str) -> str:
    text = ARABIC_DIACRITICS.sub("", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    text = text.replace("ة", "ه").replace("ى", "ي")
    text = text.replace("الرحمان", "الرحمن").replace("العلمين", "العالمين")
    return " ".join(text.split()).strip()


def get_word_name_bn(rule: dict, pos: int) -> str:
    words_bn = rule.get("words_bn", [])
    if 1 <= pos <= len(words_bn):
        return f"'{words_bn[pos - 1]}'"
    return f"{pos} নম্বর"


def get_makhraj_clip_id(expected_word: str, predicted_word: str):
    exp_n = normalize_arabic(expected_word)
    pred_n = normalize_arabic(predicted_word)
    matcher = SequenceMatcher(None, exp_n, pred_n)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "delete"):
            for ch in exp_n[i1:i2]:
                if ch in LETTER_TO_CLIP_ID:
                    return LETTER_TO_CLIP_ID[ch]
    for ch in reversed(exp_n):
        if ch in LETTER_TO_CLIP_ID:
            return LETTER_TO_CLIP_ID[ch]
    return None


def merge_split_predictions(exp_words_norm: list, pred_words_raw: list) -> list:
    merged = []
    i = 0
    exp_set = set(exp_words_norm)
    while i < len(pred_words_raw):
        if i + 1 < len(pred_words_raw):
            combined = pred_words_raw[i] + pred_words_raw[i + 1]
            if normalize_arabic(combined) in exp_set:
                merged.append(combined)
                i += 2
                continue
        merged.append(pred_words_raw[i])
        i += 1
    return merged


def record_turn_hands_free(ayah_num: int, vad_model):
    """দ্রুত ও হ্যান্ডস-ফ্রি ভয়েস রেকর্ডিং (কোনো বাটন বা Enter ছাড়াই)।"""
    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    silence_wait = 1.65 if ayah_num == 7 else 1.25
    max_sec = 22.0 if ayah_num == 7 else 14.0

    audio_data = record_hands_free_vad(
        vad_model,
        silence_timeout_sec=silence_wait,
        max_duration_sec=max_sec,
        no_speech_timeout_sec=9.0,
        prompt_msg=f"🎙️  [আয়াত {ayah_num}] তিলাওয়াত করুন অথবা বাংলায় কথা বলুন...",
    )
    if audio_data is None:
        return None, None

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = RECORDINGS_DIR / f"ayah_{ayah_num}_{timestamp}.wav"
    sf.write(output_path, audio_data, SAMPLE_RATE)
    return audio_data, output_path


def analyze_and_trim_with_vad(audio_data: np.ndarray, vad_model, sr: int = SAMPLE_RATE):
    vad_model.reset_states()
    wav_tensor = torch.from_numpy(audio_data.astype(np.float32))
    segments = get_speech_timestamps(
        wav_tensor,
        vad_model,
        sampling_rate=sr,
        threshold=0.45,
        min_speech_duration_ms=180,
        min_silence_duration_ms=180,
        return_seconds=True,
    )

    if not segments:
        return 0.0, False, audio_data

    speech_sec = sum(seg["end"] - seg["start"] for seg in segments)
    has_long_pause = any(
        (segments[i]["start"] - segments[i - 1]["end"]) > 0.85
        for i in range(1, len(segments))
    )

    start_sample = max(0, int((segments[0]["start"] - 0.12) * sr))
    end_sample = min(len(audio_data), int((segments[-1]["end"] + 0.12) * sr))
    return speech_sec, has_long_pause, audio_data[start_sample:end_sample]


def detect_word_and_harakat_errors(expected_uthmani: str, predicted_uthmani: str):
    """
    উন্নত শব্দ-স্তরের বিশ্লেষণ:
    - missing_words (বাদ পড়া শব্দ)
    - wrong_words (ভুল উচ্চারিত শব্দ)
    - extra_words (অতিরিক্ত বা দুইবার পড়া শব্দ - TC014)
    - harakat_errors (হরকত/স্বরচিহ্নের ত্রুটি)
    - word_order_error (শব্দের ক্রম উল্টে যাওয়া - TC017)
    """
    exp_words_raw = canonicalize_arabic(expected_uthmani).split()
    exp_words_norm = [normalize_arabic(w) for w in exp_words_raw]

    pred_words_raw = merge_split_predictions(
        exp_words_norm, canonicalize_arabic(predicted_uthmani).split()
    )
    pred_words_norm = [normalize_arabic(w) for w in pred_words_raw]

    matcher = SequenceMatcher(None, exp_words_norm, pred_words_norm)

    missing_words, wrong_words, extra_words, harakat_errors = [], [], [], []
    last_exp_idx = len(exp_words_raw) - 1

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "delete":
            for idx in range(i1, i2):
                missing_words.append((idx + 1, exp_words_raw[idx]))
        elif tag == "insert":
            for idx in range(j1, j2):
                extra_words.append((i1 + 1, pred_words_raw[idx]))
        elif tag == "replace":
            common = min(i2 - i1, j2 - j1)
            for k in range(common):
                exp_w = exp_words_raw[i1 + k]
                pred_w = pred_words_raw[j1 + k]
                wrong_words.append((i1 + k + 1, exp_w, pred_w))
            if (i2 - i1) > common:
                for idx in range(i1 + common, i2):
                    missing_words.append((idx + 1, exp_words_raw[idx]))
            if (j2 - j1) > common:
                for idx in range(j1 + common, j2):
                    extra_words.append((i2 + 1, pred_words_raw[idx]))
        elif tag == "equal":
            for k in range(i2 - i1):
                exp_idx = i1 + k
                exp_w = exp_words_raw[exp_idx]
                pred_w = pred_words_raw[j1 + k]

                if len(HARAKAT_ONLY.findall(pred_w)) == 0:
                    continue

                is_last_word = exp_idx == last_exp_idx
                exp_check = (
                    re.sub(r"[\u064B-\u0652]+$", "", exp_w) if is_last_word else exp_w
                )
                pred_check = (
                    re.sub(r"[\u064B-\u0652]+$", "", pred_w) if is_last_word else pred_w
                )

                if "".join(HARAKAT_ONLY.findall(exp_check)) != "".join(
                    HARAKAT_ONLY.findall(pred_check)
                ):
                    harakat_errors.append((exp_idx + 1, exp_w, pred_w))

    # শব্দের ক্রম উল্টে গেছে কি না (একই শব্দগুলো আছে কিন্তু সিরিয়াল ঠিক নেই)
    word_order_error = (
        len(exp_words_norm) >= 2
        and Counter(exp_words_norm) == Counter(pred_words_norm)
        and exp_words_norm != pred_words_norm
    )

    return missing_words, wrong_words, extra_words, harakat_errors, word_order_error


def check_if_wrong_ayah(predicted_norm: str, all_rules: list, current_ayah: int):
    best_ayah, best_score = None, 0.0
    for r in all_rules:
        if r["ayah"] == current_ayah:
            continue
        score = SequenceMatcher(
            None, normalize_arabic(r["uthmani"]), predicted_norm
        ).ratio()
        if score > best_score:
            best_score, best_ayah = score, r["ayah"]
    return (best_ayah, best_score) if best_score >= 0.70 else (None, 0.0)


def log_telemetry(record: dict):
    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    with open(TELEMETRY_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


class FastQuranASR:
    def __init__(self):
        self.backend = "transformers"
        if CT2_MODEL_DIR.exists():
            try:
                from faster_whisper import WhisperModel

                device = "cuda" if torch.cuda.is_available() else "cpu"
                compute_type = "float16" if device == "cuda" else "int8"
                print(
                    f"⚡ Faster-Whisper ({compute_type.upper()}) লোড হচ্ছে: {CT2_MODEL_DIR}..."
                )
                self.model = WhisperModel(
                    str(CT2_MODEL_DIR), device=device, compute_type=compute_type
                )
                self.backend = "faster_whisper"
                return
            except Exception as e:
                print(
                    f"[নোট] Faster-Whisper লোড করা যায়নি ({e}), Transformers ব্যবহার হচ্ছে..."
                )

        from transformers import pipeline
        from transformers.utils import logging as hf_logging

        hf_logging.set_verbosity_error()
        device = 0 if torch.cuda.is_available() else -1
        self.model = pipeline(
            "automatic-speech-recognition",
            model=MODEL_ID,
            device=device,
            token=os.getenv("HF_TOKEN"),
        )

    def transcribe(self, audio_array: np.ndarray):
        if self.backend == "faster_whisper":
            segments, _ = self.model.transcribe(
                audio_array.astype(np.float32),
                language="ar",
                beam_size=1,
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
            return text, last_word_sec

        with torch.inference_mode():
            res = self.model({"array": audio_array, "sampling_rate": SAMPLE_RATE})
        return res["text"].strip(), None


def build_session_context(
    user_name: str,
    tracker: UserProgressTracker,
    rule: dict,
    total_ayahs: int,
    last_score: float,
    fail_streak: int,
    last_error_summary: str,
    last_transcript: str,
    last_reason: str,
) -> dict:
    summary_rows = tracker.get_summary()
    mastered_ayahs = [a for a, info in summary_rows if info["status"] == "mastered"]
    satisfied_ayahs = [
        a
        for a, info in summary_rows
        if info["status"] != "mastered" and a != rule["ayah"]
    ]
    best_scores = [float(info["best_score"]) for _, info in summary_rows]
    avg_best_score = (
        round(sum(best_scores) / len(best_scores), 1) if best_scores else 0.0
    )
    remaining_ayahs = [a for a in range(rule["ayah"], total_ayahs + 1)]

    return {
        "student_name": user_name,
        "current_ayah": rule["ayah"],
        "current_ayah_uthmani": rule["uthmani"],
        "current_ayah_bangla": rule.get("bangla_pronunciation", ""),
        "last_transcript": last_transcript or "এখনো তিলাওয়াত করা হয়নি",
        "last_score_pct": last_score,
        "last_reason": last_reason or "none",
        "last_error_summary": last_error_summary or "কোনো নির্দিষ্ট ত্রুটি নেই",
        "fail_streak_on_current_ayah": fail_streak,
        "completed_mastered_ayahs": mastered_ayahs,
        "completed_mastered_count": len(mastered_ayahs),
        "satisfied_moved_on_ayahs": satisfied_ayahs,
        "remaining_ayahs": remaining_ayahs,
        "remaining_count": len(remaining_ayahs),
        "is_surah_completed": len(mastered_ayahs) >= total_ayahs,
        "total_ayahs": total_ayahs,
        "overall_avg_best_score": avg_best_score,
    }


def load_models():
    asr = FastQuranASR()
    print("Silero VAD (Noise Filter) লোড হচ্ছে...")
    vad = load_silero_vad()
    gate = DualBrainAudioGate(asr)
    brain = DynamicCoachBrain()
    return asr, vad, gate, brain


def demonstrate_ayah(rule: dict):
    play_voice_clip("listen_first")
    play_qari_ayah(rule["ayah"], rule["qari_url"])
    play_voice_clip(f"fatiha_guide_{rule['ayah']}")
    play_voice_clip("your_turn")


def evaluate_arabic_turn(
    user_name: str,
    gate_res: dict,
    speech_sec: float,
    has_long_pause: bool,
    audio_path: Path,
    rule: dict,
    all_rules: list,
    backend_name: str,
):
    predicted_text = gate_res["arabic_text"]
    last_word_sec = gate_res["last_word_sec"]
    latency_sec = gate_res["latency_sec"]
    avg_logprob = gate_res.get("avg_logprob", -0.5)
    max_surah_sim = gate_res.get("max_surah_similarity", 0.0)
    snr_db = gate_res.get("snr_db", 0.0)
    rms_energy = gate_res.get("rms_energy", 0.0)

    if speech_sec < 0.4:
        return (
            False,
            0.0,
            "low_audio",
            ["err_low_audio"],
            "কণ্ঠ খুব ক্ষীণ ছিল",
            None,
        )

    expected_norm = normalize_arabic(rule["uthmani"])
    predicted_norm = normalize_arabic(predicted_text)

    similarity = SequenceMatcher(None, expected_norm, predicted_norm).ratio()
    missing_words, wrong_words, extra_words, harakat_errors, word_order_error = (
        detect_word_and_harakat_errors(rule["uthmani"], predicted_text)
    )

    if (
        expected_norm.replace(" ", "") == predicted_norm.replace(" ", "")
        and not extra_words
        and not word_order_error
    ):
        missing_words, wrong_words, similarity = [], [], 1.0

    score_pct = round(similarity * 100, 1)
    min_last_word_sec = 1.8 if rule["ayah"] == 7 else 0.9

    print(
        f"\n================ বিশ্লেষণ (আয়াত {rule['ayah']} | {backend_name} | {latency_sec}s | SNR {snr_db}dB) ================"
    )
    print(f"সঠিক আয়াত:     {rule['uthmani']}")
    print(f"আপনি পড়েছেন:   {predicted_text}")
    print(f"শব্দের মিল:     {score_pct}%")
    print(f"আসল কণ্ঠের সময়: {speech_sec:.2f}s (ন্যূনতম {rule['min_duration_sec']}s)")
    if last_word_sec is not None:
        print(
            f"শেষ শব্দের টান:  {float(last_word_sec):.2f}s (ন্যূনতম {min_last_word_sec}s)"
        )
    if missing_words:
        print(
            "বাদ পড়া শব্দ:    ",
            ", ".join(
                [f"{get_word_name_bn(rule, pos)} ({w})" for pos, w in missing_words]
            ),
        )
    if extra_words:
        print(
            "অতিরিক্ত/পুনরাবৃত্তি:",
            ", ".join([f"{w} (অবস্থান {pos})" for pos, w in extra_words]),
        )
    if wrong_words:
        print(
            "ভুল শব্দ:       ",
            ", ".join(
                [
                    f"{get_word_name_bn(rule, pos)} [সঠিক: {ew} | পড়েছেন: {pw}]"
                    for pos, ew, pw in wrong_words
                ]
            ),
        )
    if word_order_error:
        print("শব্দের ক্রম:      আয়াতের শব্দের ক্রম উল্টে গেছে।")
    if harakat_errors:
        print(
            "টান/স্বরবর্ণ:    ",
            ", ".join(
                [
                    f"{get_word_name_bn(rule, pos)} [সঠিক: {ew} | পড়েছেন: {pw}]"
                    for pos, ew, pw in harakat_errors
                ]
            ),
        )
    print("===========================================================================")

    wrong_ayah, _ = check_if_wrong_ayah(predicted_norm, all_rules, rule["ayah"])
    error_summary = ""
    dynamic_alert_bn = None

    if similarity < 0.78 and wrong_ayah is not None:
        passed, reason, clips = False, f"recited_ayah_{wrong_ayah}", ["err_wrong_ayah"]
        if wrong_ayah < rule["ayah"]:
            error_summary = f"আপনি আগের আয়াত ({wrong_ayah}) আবার পড়েছেন; এখন আয়াত {rule['ayah']} পড়তে হবে"
            dynamic_alert_bn = (
                f"আপনি সূরা ফাতিহার {wrong_ayah} নম্বর আয়াতটি আবার পড়েছেন। "
                f"ধারাবাহিকভাবে এখন আমাদের {rule['ayah']} নম্বর আয়াতটি পড়তে হবে।"
            )
        else:
            error_summary = f"মাঝখানের আয়াত বাদ দিয়ে আয়াত {wrong_ayah} পড়া হয়েছে; এখন আয়াত {rule['ayah']} পড়তে হবে"
            dynamic_alert_bn = (
                f"আপনি {wrong_ayah} নম্বর আয়াতে চলে গেছেন। "
                f"সূরা ফাতিহার ক্রম অনুযায়ী এখন {rule['ayah']} নম্বর আয়াতটিই পড়তে হবে।"
            )
    elif (
        max_surah_sim < 0.45 and len(predicted_norm.split()) >= 2 and avg_logprob > -1.0
    ):
        passed, reason, clips = False, "non_fatiha_arabic", []
        error_summary = "পড়া অংশটি সূরা ফাতিহার বর্তমান আয়াতের সাথে মিলছে না"
        dynamic_alert_bn = (
            f"আপনি যা পড়েছেন তা সূরা ফাতিহার {rule['ayah']} নম্বর আয়াতের সাথে মিলছে না। "
            f"চলুন, সঠিকভাবে {rule['ayah']} নম্বর আয়াতটি অনুশীলন করি।"
        )
    elif similarity < 0.55:
        passed, reason, clips = False, "unclear_audio", ["err_unclear_audio"]
        error_summary = "উচ্চারণ অস্পষ্ট ছিল বা নয়েজ বেশি ছিল"
    elif word_order_error:
        passed, reason, clips = False, "word_order_error", []
        error_summary = "আয়াতের শব্দের ক্রম উল্টে গেছে"
        dynamic_alert_bn = (
            f"আপনি আয়াত {rule['ayah']}-এর শব্দগুলো ঠিক ক্রমে পড়েননি। "
            f"দয়া করে সঠিক ধারাবাহিকতায় আরেকবার পড়ুন।"
        )
    elif extra_words and not missing_words and not wrong_words:
        passed, reason, clips = False, "repeated_or_extra_word", []
        error_summary = f"অতিরিক্ত বা পুনরাবৃত্তি শব্দ শোনা গেছে ({extra_words[0][1]})"
        dynamic_alert_bn = (
            "আয়াতের ভেতরে একটি শব্দ অতিরিক্ত বা দুইবার উচ্চারণ হয়েছে। "
            "চলুন, একদম পরিষ্কার করে আরেকবার পড়ি।"
        )
    elif similarity < 0.80 or missing_words or wrong_words or extra_words:
        passed, reason = False, "word_error"
        if wrong_words:
            pos, exp_w, pred_w = wrong_words[0]
            makhraj_clip = get_makhraj_clip_id(exp_w, pred_w)
            clips = [makhraj_clip] if makhraj_clip else ["err_word_unclear"]
            error_summary = f"{get_word_name_bn(rule, pos)} শব্দে উচ্চারণ পার্থক্য"
        elif missing_words:
            pos, _ = missing_words[0]
            clips = ["err_word_missing"]
            error_summary = f"{get_word_name_bn(rule, pos)} শব্দ বাদ পড়েছে"
        else:
            clips = ["err_word_unclear"]
            error_summary = "অতিরিক্ত শব্দ যুক্ত হয়েছে"
    elif harakat_errors:
        passed, reason, clips = False, "harakat_error", ["err_harakat_error"]
        pos, _, _ = harakat_errors[0]
        error_summary = f"{get_word_name_bn(rule, pos)} শব্দে হরকত বা টানের পার্থক্য"
    elif has_long_pause and not rule.get("allow_mid_pause", False):
        passed, reason, clips = False, "mid_ayah_pause", ["err_mid_pause"]
        error_summary = "আয়াতের মাঝখানে দীর্ঘ বিরতি হয়েছে"
    elif last_word_sec is not None and float(last_word_sec) < min_last_word_sec:
        passed, reason = False, "short_ending_madd"
        madd_clip = "tajweed_madd_4sec" if rule["ayah"] == 7 else "tajweed_madd_2sec"
        clips = ["err_rushed", madd_clip]
        error_summary = "শেষ শব্দের টান একটু ছোট হয়েছে"
    elif speech_sec < rule["min_duration_sec"]:
        passed, reason, clips = (
            False,
            "short_total_duration",
            ["err_rushed", f"fatiha_guide_{rule['ayah']}"],
        )
        error_summary = "পুরো আয়াতটি একটু দ্রুত পড়া হয়েছে"
    else:
        passed, reason = True, "passed"
        clips = ["praise_surah_complete"] if rule["ayah"] == 7 else ["praise_perfect"]
        error_summary = "একদম নিখুঁত হয়েছে"

    log_telemetry(
        {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "student_name": user_name,
            "route": "ARABIC_RECITATION",
            "backend": backend_name,
            "model_id": MODEL_ID,
            "ayah": rule["ayah"],
            "matched_ayah_num": gate_res.get("matched_ayah_num"),
            "audio_path": audio_path.as_posix(),
            "expected_uthmani": rule["uthmani"],
            "predicted_text": predicted_text,
            "score_pct": score_pct,
            "speech_sec_vad": round(speech_sec, 2),
            "last_word_sec": (
                float(last_word_sec) if last_word_sec is not None else None
            ),
            "rms_energy": rms_energy,
            "snr_db": snr_db,
            "avg_logprob": avg_logprob,
            "extra_words_count": len(extra_words),
            "word_order_error": word_order_error,
            "passed": passed,
            "reason": reason,
            "feedback_clips": clips,
            "inference_latency_sec": latency_sec,
        }
    )

    return passed, score_pct, reason, clips, error_summary, dynamic_alert_bn


def main():
    with open(RULES_PATH, "r", encoding="utf-8") as f:
        rules = json.load(f)

    # ব্যাকগ্রাউন্ডে স্ট্যাটিক ভয়েস ক্লিপ প্রি-ফেচ করে অডিও আউটপুট ফাস্ট করা
    prefetch_voice_bank(
        [
            "greeting_welcome_v1",
            "session_start_fatiha",
            "listen_first_v1",
            "your_turn_v1",
            "try_again_short_v1",
            "choice_satisfied_prompt",
        ]
        + [f"fatiha_guide_{r['ayah']}" for r in rules]
    )

    vb_stats = get_voice_bank_stats()
    print(
        f"🎙️ Human Voice Bank: {vb_stats['recorded_human']}/{vb_stats['total']} ক্লিপ রেডি।"
    )
    print(
        "💡 ১০০% Hands-Free & Dynamic Mode: কোনো বাটন বা Enter লাগবে না—তিলাওয়াত করুন বা বাংলায় কথা বলুন।"
    )

    user_name = (
        input("আপনার নাম লিখুন (প্রগ্রেস সেভ করার জন্য): ").strip() or "demo_user"
    )
    tracker = UserProgressTracker(user_id=user_name)

    asr, vad_model, gate, brain = load_models()
    play_voice_clip("greeting_welcome")
    play_voice_clip("session_start_fatiha")

    current_idx = 0
    demonstrated_ayah = -1
    fail_streak = 0
    last_score = 0.0
    last_error_summary = ""
    last_transcript = ""
    last_reason = ""

    try:
        while current_idx < len(rules):
            rule = rules[current_idx]

            if demonstrated_ayah != rule["ayah"]:
                print(f"\n👉 এখন শিখবেন [আয়াত {rule['ayah']}]: {rule['uthmani']}")
                print(f"   (উচ্চারণ: {rule['bangla_pronunciation']})")
                demonstrate_ayah(rule)
                demonstrated_ayah = rule["ayah"]
                fail_streak = 0
                last_score = 0.0
                last_error_summary = ""
                last_transcript = ""
                last_reason = ""

            audio_data, audio_path = record_turn_hands_free(rule["ayah"], vad_model)
            if audio_data is None or len(audio_data) < SAMPLE_RATE * 0.35:
                continue

            speech_sec, has_long_pause, trimmed_audio = analyze_and_trim_with_vad(
                audio_data, vad_model
            )
            if speech_sec < 0.35:
                continue

            gate_res = gate.analyze_turn(trimmed_audio, rule, rules)

            if gate_res["route"] == "LOW_ENERGY_NOISE":
                continue

            if gate_res["route"] == "BENGALI_CONVERSATION":
                bn_said = gate_res["bengali_text"]
                print(
                    f"\n🗣️ [বাংলা কথোপকথন | Gate {gate_res['latency_sec']}s]: '{bn_said}'"
                )
                ctx = build_session_context(
                    user_name,
                    tracker,
                    rule,
                    len(rules),
                    last_score,
                    fail_streak,
                    last_error_summary,
                    last_transcript,
                    last_reason,
                )
                decision = brain.respond(bn_said, ctx)
                action = decision["action"]
                reply_bn = decision["reply_bn"]
                llm_lat = decision.get("llm_latency_sec", 0.0)
                guard_flag = decision.get("guardrail_flag", "OK")
                print(
                    f"🤖 [AI Coach | {action} | {guard_flag} | LLM {llm_lat}s]: {reply_bn}"
                )
                speak_bengali(reply_bn)

                log_telemetry(
                    {
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                        "student_name": user_name,
                        "route": "BENGALI_CONVERSATION",
                        "ayah": rule["ayah"],
                        "user_text_bn": bn_said,
                        "coach_action": action,
                        "coach_reply_bn": reply_bn,
                        "guardrail_flag": guard_flag,
                        "gate_latency_sec": gate_res.get("latency_sec", 0.0),
                        "llm_latency_sec": llm_lat,
                    }
                )

                if action == "QUIT":
                    break
                if action == "NEXT_AYAH":
                    current_idx += 1
                    fail_streak = 0
                    last_error_summary = ""
                elif action == "REPEAT_QARI":
                    play_qari_ayah(rule["ayah"], rule["qari_url"])
                    play_voice_clip("your_turn")
                continue

            print("বিশ্লেষণ চলছে...")
            (
                passed,
                score_pct,
                reason,
                feedback_clips,
                last_error_summary,
                dynamic_alert_bn,
            ) = evaluate_arabic_turn(
                user_name,
                gate_res,
                speech_sec,
                has_long_pause,
                audio_path,
                rule,
                rules,
                asr.backend,
            )

            last_transcript = gate_res.get("arabic_text", "")
            last_reason = reason
            prog = tracker.record_attempt(rule["ayah"], score_pct, passed)
            last_score = score_pct

            if passed:
                for cid in feedback_clips:
                    play_voice_clip(cid)
                current_idx += 1
                fail_streak = 0
                last_error_summary = ""
                continue

            fail_streak += 1

            if prog["prev_score"] is not None and prog["improvement"] >= 8.0:
                play_voice_clip("praise_improved_big")
            elif prog["prev_score"] is not None and prog["improvement"] >= 3.0:
                play_voice_clip("praise_improved_small")
            elif 90.0 <= score_pct < 100.0:
                play_voice_clip("praise_almost_there")

            if dynamic_alert_bn:
                speak_bengali(dynamic_alert_bn)
            else:
                for cid in feedback_clips:
                    play_voice_clip(cid)

            if (score_pct >= 85.0 or fail_streak >= 2) and reason not in (
                "low_audio",
                "unclear_audio",
                "non_fatiha_arabic",
            ):
                play_voice_clip("choice_satisfied_prompt")
            elif fail_streak == 1 and reason not in (
                "low_audio",
                "unclear_audio",
                "non_fatiha_arabic",
            ):
                play_voice_clip("listen_again")
                play_qari_ayah(rule["ayah"], rule["qari_url"])
                play_voice_clip("try_again_short")
            else:
                play_voice_clip("try_again_short")

    except KeyboardInterrupt:
        print("\n⏹️  সেশন নিরাপদে বন্ধ করা হয়েছে।")

    print("\n================ আপনার প্রগ্রেস রিপোর্ট ================")
    for ayah_num, info in tracker.get_summary():
        print(
            f"আয়াত {ayah_num}: বেস্ট স্কোর {info['best_score']}% | চেষ্টা: {info['attempts']} বার | স্ট্যাটাস: {info['status']}"
        )
    print("=======================================================")


if __name__ == "__main__":
    main()
