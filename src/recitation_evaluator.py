from __future__ import annotations

import difflib
import re
import time
import unicodedata
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

ARABIC_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
TRAILING_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]+$")
UTHMANI_ORTHOGRAPHY_RE = re.compile(r"[\u0670\u06D6-\u06ED\u0640]")
NON_ARABIC_LETTERS_RE = re.compile(r"[^\u0621-\u064A\s]")
MULTI_SPACE_RE = re.compile(r"\s+")

# Standard Imla'i <-> Uthmani orthographic equivalents for Surah Fatiha
UTHMANI_IMLAI_MAP: Dict[str, str] = {
    "\u0627\u0644\u064a\u0644": "\u0627\u0644\u0644\u064a\u0644",
    "\u0627\u0644\u0631\u062d\u0645\u0627\u0646": "\u0627\u0644\u0631\u062d\u0645\u0646",
    "\u0631\u062d\u0645\u0627\u0646": "\u0631\u062d\u0645\u0646",
    "\u0645\u0644\u0643": "\u0645\u0627\u0644\u0643",
    "\u0627\u0644\u0635\u0631\u0637": "\u0627\u0644\u0635\u0631\u0627\u0637",
    "\u0635\u0631\u0637": "\u0635\u0631\u0627\u0637",
    "\u0627\u0644\u0639\u0644\u0645\u064a\u0646": "\u0627\u0644\u0639\u0627\u0644\u0645\u064a\u0646",
    "\u0647\u0627\u0630\u0627": "\u0647\u0630\u0627",
    "\u0628\u0647\u0627\u0630\u0627": "\u0628\u0647\u0630\u0627",
    "\u0648\u0647\u0627\u0630\u0627": "\u0648\u0647\u0630\u0627",
    "\u0647\u0627\u0630\u0647": "\u0647\u0630\u0647",
    "\u0630\u0627\u0644\u0643": "\u0630\u0644\u0643",
    "\u0628\u0630\u0627\u0644\u0643": "\u0628\u0630\u0644\u0643",
    "\u0641\u0630\u0627\u0644\u0643": "\u0641\u0630\u0644\u0643",
    "\u0648\u0630\u0627\u0644\u0643": "\u0648\u0630\u0644\u0643",
    "\u0630\u0627\u0644\u0643\u0645": "\u0630\u0644\u0643\u0645",
    "\u0627\u0644\u0627\u0647": "\u0627\u0644\u0647",
    "\u0647\u0627\u0648\u0644\u0627\u0621": "\u0647\u0648\u0644\u0627\u0621",
    "\u0627\u0648\u0644\u0627\u064a\u0643": "\u0627\u0648\u0644\u064a\u0643",
    "\u0644\u0627\u0643\u0646": "\u0644\u0643\u0646",
    "\u0648\u0644\u0627\u0643\u0646": "\u0648\u0644\u0643\u0646",
    "\u064a\u0627\u0627\u064a\u0647\u0627": "\u064a\u0627 \u0627\u064a\u0647\u0627",
    "\u064a\u0627\u0627\u064a\u062a\u0647\u0627": "\u064a\u0627 \u0627\u064a\u062a\u0647\u0627",
    "\u064a\u0627\u0644\u064a\u062a\u0646\u064a": "\u064a\u0627 \u0644\u064a\u062a\u0646\u064a",
}

WORD_LABELS_BN: Dict[str, str] = {
    "بسم": "বিসমি",
    "الله": "আল্লাহি",
    "الرحمن": "র-রহমানি",
    "الرحيم": "র-রহীম",
    "الحمد": "আল-হামদু",
    "لله": "লিল্লাহি",
    "رب": "রব্বিল",
    "العالمين": "আলামীন",
    "مالك": "মালিকি",
    "يوم": "ইয়াওমিদ",
    "الدين": "দীন",
    "اياك": "ইয়্যাকা",
    "نعبد": "না'বুদু",
    "واياك": "ওয়া ইয়্যাকা",
    "نستعين": "নাসতা'ঈন",
    "اهدنا": "ইহদিনাস",
    "الصراط": "সিরাত্বল",
    "المستقيم": "মুস্তাক্বীম",
    "صراط": "সিরাত্বল",
    "الذين": "লাযীনা",
    "انعمت": "আন'আমতা",
    "عليهم": "আলাইহিম",
    "غير": "গাইরিল",
    "المغضوب": "মাগদূবি",
    "ولا": "ওয়ালাদ",
    "الضالين": "দ্বল্লীন",
}


class FailureReason(str, Enum):
    LOW_AUDIO = "low_audio"
    NON_QURAN = "unclear_or_non_quran"
    WRONG_AYAH = "wrong_ayah"
    MISSING_WORD = "missing_word"
    WRONG_WORD = "word_error"
    WORD_ORDER = "word_order_swap"
    EXTRA_WORD = "extra_word"
    HARAKAT_ISSUE = "harakat_issue"
    LONG_PAUSE = "long_pause"
    TOO_FAST = "too_fast"
    SHORT_STRETCH = "short_stretch"


@dataclass(frozen=True)
class EvaluationResult:
    passed: bool
    score_pct: float
    primary_reason: str
    failure_reasons: List[FailureReason]
    feedback_clips: List[str]
    error_summary: str
    feedback_bn: Optional[str]
    missing_words: List[str] = field(default_factory=list)
    wrong_words: List[Dict[str, str]] = field(default_factory=list)
    extra_words: List[str] = field(default_factory=list)
    harakat_issues: List[Dict[str, str]] = field(default_factory=list)
    word_order_error: bool = False
    effective_min_duration_sec: float = 1.2
    min_stretch_sec: float = 0.7
    telemetry_extra: Dict[str, Any] = field(default_factory=dict)


def strip_diacritics(text: str) -> str:
    if not text:
        return ""
    norm = unicodedata.normalize("NFC", text)
    norm = ARABIC_DIACRITICS_RE.sub("", norm)
    return MULTI_SPACE_RE.sub(" ", norm).strip()


def _normalize_harakat_comparable(text: str, ignore_final_vowel: bool = False) -> str:
    """Normalizes combining mark order, Uthmani Tajweed marks (shadda/sukun), and optionally Waqf."""
    if not text:
        return ""
    s = unicodedata.normalize("NFC", text)
    # Medial Uthmani small waw (\u06E5 -> ?) and small ya (\u06E6 -> ?) before Arabic letters
    s = re.sub(r"\u06e5(?=[\u0621-\u064a])", "\u0648", s)
    s = re.sub(r"\u06e6(?=[\u0621-\u064a])", "\u064a", s)
    s = s.replace("\u0670", "\u0627").replace("\u0671", "\u0627").replace("\u0640", "")
    s = UTHMANI_ORTHOGRAPHY_RE.sub("", s)
    # Ignore Uthmani vs Imla'i Idgham shadda/sukun & tanween-alif ordering differences
    s = s.replace("\u0651", "").replace("\u0652", "")
    s = s.replace("\u0627\u064b", "\u064b\u0627")
    if ignore_final_vowel:
        s = TRAILING_DIACRITICS_RE.sub("", s)
    return MULTI_SPACE_RE.sub(" ", s).strip()



def normalize_arabic(text: str) -> str:
    if not text:
        return ""
    s = unicodedata.normalize("NFC", text)
    # Handle Uthmani tatweel + optional diacritics/marks + hamza-above (e.g. ?????????, ??????????????, ??????????????)
    s = re.sub(r"(?:\u0649|\u064a\u0652?)\u0640[\u064B-\u0653\u06D6-\u06ED]*\u0654", "\u064a\u064a", s)
    s = re.sub(r"\u0640[\u064B-\u0653\u06D6-\u06ED]*\u0654[\u064B-\u0653]*\u0627", "\u0627", s)
    s = re.sub(r"\u0640[\u064B-\u0653\u06D6-\u06ED]*\u0654\u0650|\u0640\u0650\u0654", "\u064a", s)
    s = re.sub(r"\u0640[\u064B-\u0653\u06D6-\u06ED]*\u0654", "\u0627", s)
    # Handle Uthmani medial silent alif with rounded zero (e.g. ??????????)
    s = re.sub(r"\u0627\u06df(?=[\u0621-\u064a])", "", s)
    # Handle double-hamza ONLY after ?/? (never plain ?, preserving ??????/????/????????)
    s = re.sub(r"[\u0623\u0625][\u064B-\u065F]*[\u0621\u0623\u0625\u0626]", "\u0627\u0627", s)
    # Convert Uthmani special forms BEFORE strip_diacritics removes \u0670
    s = s.replace("\u0648\u0670", "\u0627")
    s = re.sub(r"\u0649\u0670[\u064B-\u065F]*(?=[\u0621-\u064A])", "\u0627", s)
    s = s.replace("\u0649\u0670", "\u0649")
    s = s.replace("\u0627\u0670", "\u0627")
    s = s.replace("\u0670", "\u0627").replace("\u0671", "\u0627").replace("\u0640", "")
    s = strip_diacritics(s)
    # Uthmani standalone hamza + alif (e.g. ?????????? -> ?????, ????????? -> ?????)
    s = s.replace("\u0621\u0627", "\u0627").replace("\u0621\u0623", "\u0627\u0627").replace("\u0621\u0625", "\u0627\u0627")
    s = s.replace("\u0623", "\u0627").replace("\u0625", "\u0627").replace("\u0622", "\u0627")
    s = s.replace("\u0649", "\u064a").replace("\u0624", "\u0648").replace("\u0626", "\u064a").replace("\u0629", "\u0647")
    s = NON_ARABIC_LETTERS_RE.sub(" ", s)
    s = re.sub(r"\b([\u0648\u0641\u0628\u0644]?)\u0627\u0644\u064a\u0644\b", lambda m: m.group(1) + "\u0627\u0644\u0644\u064a\u0644", s)
    mapped = [UTHMANI_IMLAI_MAP.get(tok, tok) for tok in s.split() if tok]
    return " ".join(" ".join(mapped).split()).strip()


def bn_word_label(ar_word: str) -> str:
    return WORD_LABELS_BN.get(normalize_arabic(ar_word), ar_word)


def _levenshtein_words(
    a: List[str], b: List[str]
) -> Tuple[int, List[Tuple[str, Optional[str], Optional[str]]]]:
    n, m = len(a), len(b)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            dp[i][j] = min(
                dp[i - 1][j] + 1,
                dp[i][j - 1] + 1,
                dp[i - 1][j - 1] + cost,
            )

    ops: List[Tuple[str, Optional[str], Optional[str]]] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0:
            cost = 0 if a[i - 1] == b[j - 1] else 1
            if dp[i][j] == dp[i - 1][j - 1] + cost:
                ops.append(("match" if cost == 0 else "sub", a[i - 1], b[j - 1]))
                i -= 1
                j -= 1
                continue
        if i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            ops.append(("del", a[i - 1], None))
            i -= 1
        elif j > 0:
            ops.append(("ins", None, b[j - 1]))
            j -= 1

    ops.reverse()
    return dp[n][m], ops


_PHONETIC_TRANS = str.maketrans({
    "\u0630": "\u0632",  # ? -> ?
    "\u062b": "\u0633",  # ? -> ?
    "\u0638": "\u0636",  # ? -> ?
    "\u0637": "\u062a",  # ? -> ?
    "\u0642": "\u0643",  # ? -> ?
    "\u0635": "\u0633",  # ? -> ?
    "\u0621": "",        # standalone hamza
})


def _phonetic_key(word: str) -> str:
    return word.translate(_PHONETIC_TRANS)


def _is_asr_phonetic_match(raw_e: str, ew_s: str, pw_s: str) -> bool:
    if not ew_s or not pw_s:
        return False
    pk_e = _phonetic_key(ew_s)
    pk_p = _phonetic_key(pw_s)
    if len(pk_e) >= 2 and pk_e == pk_p:
        return True
    # Connected-speech silent Alif Wasla (e.g. ???????? -> ???)
    if raw_e.startswith("\u0671") and ew_s.startswith("\u0627") and len(ew_s) >= 3:
        pk_e_no_alif = _phonetic_key(ew_s[1:])
        if pk_e_no_alif == pk_p or (
            len(pk_e_no_alif) >= 2
            and difflib.SequenceMatcher(None, pk_e_no_alif, pk_p).ratio() >= 0.80
        ):
            return True
    # Exact consonant match with 1 inserted/dropped Arabic long-vowel (?/?/?) on 3+ letter words (e.g. ??? -> ????)
    if len(pk_e) >= 3 and len(pk_p) >= 3 and abs(len(pk_e) - len(pk_p)) == 1:
        short_w, long_w = (pk_e, pk_p) if len(pk_e) < len(pk_p) else (pk_p, pk_e)
        for idx_v, ch in enumerate(long_w):
            if ch in ("\u0627", "\u0648", "\u064a") and (long_w[:idx_v] + long_w[idx_v + 1 :]) == short_w:
                return True
    # 1-char ASR vowel-insertion / slip tolerance on 4+ letter words (e.g. ??????, ?????)
    if len(pk_e) >= 4 and len(pk_p) >= 4:
        if difflib.SequenceMatcher(None, pk_e, pk_p).ratio() >= 0.80:
            return True
    return False


def detect_word_and_harakat_errors(
    expected_uthmani: str, predicted_text: str, strict_mode: bool = False
) -> Tuple[List[str], List[Dict[str, str]], List[str], List[Dict[str, str]], bool]:
    # Filter out standalone Waqf/punctuation marks (e.g. ۚ) before alignment
    exp_pairs = [
        (w, tok)
        for w in (expected_uthmani or "").strip().split()
        for tok in normalize_arabic(w).split()
    ]
    pred_pairs = [
        (w, tok)
        for w in (predicted_text or "").strip().split()
        for tok in normalize_arabic(w).split()
    ]
    exp_raw_words = [p[0] for p in exp_pairs]
    exp_norm = [p[1] for p in exp_pairs]
    pred_raw_words = [p[0] for p in pred_pairs]
    pred_norm = [p[1] for p in pred_pairs]

    # Allow optional Bismillah prefix on Ayah 1 when not recited in isolated ayah audio
    _bismillah = ["\u0628\u0633\u0645", "\u0627\u0644\u0644\u0647", "\u0627\u0644\u0631\u062d\u0645\u0646", "\u0627\u0644\u0631\u062d\u064a\u0645"]
    if len(exp_norm) > 4 and exp_norm[:4] == _bismillah and pred_norm[:1] != ["\u0628\u0633\u0645"]:
        exp_raw_words = exp_raw_words[4:]
        exp_norm = exp_norm[4:]

    if not exp_norm:
        return [], [], pred_raw_words, [], False

    # Collapse Whisper 30s chunk-boundary verbatim repetitions (>= 3 words) not present in expected
    exp_joined_str = " ".join(exp_norm)
    dedup_raw: List[str] = []
    dedup_norm: List[str] = []
    idx_d = 0
    while idx_d < len(pred_norm):
        collapsed = False
        max_k = (len(pred_norm) - idx_d) // 2
        for k in range(max_k, 2, -1):
            chunk = pred_norm[idx_d : idx_d + k]
            if chunk == pred_norm[idx_d + k : idx_d + 2 * k]:
                phrase = " ".join(chunk)
                if f"{phrase} {phrase}" not in exp_joined_str:
                    dedup_raw.extend(pred_raw_words[idx_d : idx_d + k])
                    dedup_norm.extend(chunk)
                    idx_d += 2 * k
                    collapsed = True
                    break
        if not collapsed:
            dedup_raw.append(pred_raw_words[idx_d])
            dedup_norm.append(pred_norm[idx_d])
            idx_d += 1
    pred_raw_words, pred_norm = dedup_raw, dedup_norm

    # Align exact space-splits (e.g. "?? ??" -> "????") and space-merges (e.g. "??????" -> "??? ???")
    exp_set = set(exp_norm)
    merged_raw: List[str] = []
    merged_norm: List[str] = []
    j_m = 0
    while j_m < len(pred_norm):
        if j_m + 1 < len(pred_norm) and (pred_norm[j_m] + pred_norm[j_m + 1]) in exp_set:
            merged_raw.append(pred_raw_words[j_m] + pred_raw_words[j_m + 1])
            merged_norm.append(pred_norm[j_m] + pred_norm[j_m + 1])
            j_m += 2
        else:
            merged_raw.append(pred_raw_words[j_m])
            merged_norm.append(pred_norm[j_m])
            j_m += 1
    pred_raw_words, pred_norm = merged_raw, merged_norm

    exp_bigrams = {
        exp_norm[i] + exp_norm[i + 1]: (exp_norm[i], exp_norm[i + 1])
        for i in range(len(exp_norm) - 1)
    }
    split_raw: List[str] = []
    split_norm: List[str] = []
    for rw, nw in zip(pred_raw_words, pred_norm):
        if nw not in exp_set and nw in exp_bigrams:
            p1, p2 = exp_bigrams[nw]
            split_raw.extend([p1, p2])
            split_norm.extend([p1, p2])
        else:
            split_raw.append(rw)
            split_norm.append(nw)
    pred_raw_words, pred_norm = split_raw, split_norm

    _, ops = _levenshtein_words(exp_norm, pred_norm)

    missing_words: List[str] = []
    wrong_words: List[Dict[str, str]] = []
    extra_words: List[str] = []
    harakat_issues: List[Dict[str, str]] = []

    exp_idx = 0
    pred_idx = 0
    matched_exp_positions: List[int] = []
    last_exp_idx = len(exp_raw_words) - 1

    for op_type, ew, pw in ops:
        raw_e = exp_raw_words[exp_idx] if exp_idx < len(exp_raw_words) else (ew or "")
        raw_p = (
            pred_raw_words[pred_idx] if pred_idx < len(pred_raw_words) else (pw or "")
        )

        if op_type == "match":
            matched_exp_positions.append(exp_idx)
            # In Tajweed, stopping (Waqf) on the final word drops its ending vowel
            is_waqf_word = exp_idx == last_exp_idx
            comp_e = _normalize_harakat_comparable(
                raw_e, ignore_final_vowel=is_waqf_word
            )
            comp_p = _normalize_harakat_comparable(
                raw_p, ignore_final_vowel=is_waqf_word
            )
            pred_vowel_marks = re.findall(r'[\u064B-\u0650]', comp_p)
            base_len = len(strip_diacritics(comp_p))
            has_pred_diacritics = len(pred_vowel_marks) >= max(2, base_len - 1)
            if (
                has_pred_diacritics
                and strip_diacritics(comp_e) == strip_diacritics(comp_p)
                and comp_e != comp_p
            ):
                harakat_issues.append(
                    {
                        "label": bn_word_label(raw_e),
                        "expected": raw_e,
                        "predicted": raw_p,
                    }
                )
            exp_idx += 1
            pred_idx += 1
        elif op_type == "sub":
            ew_s, pw_s = ew or "", pw or ""
            is_waqf_tanween_alif = (
                "\u064b" in raw_e
                and ew_s.endswith("\u0627")
                and ew_s[:-1] == pw_s
            )
            is_alif_maqsura_equiv = (
                ("\u0649" in raw_e and ew_s.endswith("\u064a") and pw_s.endswith("\u0627") and ew_s[:-1] == pw_s[:-1])
                or (pw_s.endswith("\u064a") and ew_s.endswith("\u0627") and ew_s[:-1] == pw_s[:-1])
            )
            is_uthmani_dropped_ya = ("\u0650" in raw_e[-2:] and pw_s == ew_s + "\u064a")
            is_interrogative_ma = (ew_s in {"\u0641\u064a\u0645", "\u0639\u0645", "\u0645\u0645", "\u0628\u0645"} and pw_s == ew_s + "\u0627")
            is_dropped_alif_maqsura = ("\u0649" in raw_e and ew_s.endswith("\u064a") and len(ew_s) >= 4 and ew_s[:-1] == pw_s)
            is_phonetic_ok = (not strict_mode) and (_is_asr_phonetic_match(raw_e, ew_s, pw_s) or is_dropped_alif_maqsura)
            if is_waqf_tanween_alif or is_alif_maqsura_equiv or is_uthmani_dropped_ya or is_interrogative_ma or is_phonetic_ok:
                matched_exp_positions.append(exp_idx)
            else:
                wrong_words.append(
                    {
                        "label": bn_word_label(raw_e),
                        "expected": raw_e,
                        "predicted": raw_p,
                    }
                )
            exp_idx += 1
            pred_idx += 1
        elif op_type == "del":
            missing_words.append(raw_e)
            exp_idx += 1
        elif op_type == "ins":
            extra_words.append(raw_p)
            pred_idx += 1

    word_order_error = False
    if len(matched_exp_positions) >= 2:
        for idx in range(1, len(matched_exp_positions)):
            if matched_exp_positions[idx] < matched_exp_positions[idx - 1]:
                word_order_error = True
                break

    if not word_order_error and len(exp_norm) >= 2 and len(pred_norm) >= 2:
        if sorted(exp_norm) == sorted(pred_norm) and exp_norm != pred_norm:
            word_order_error = True
        else:
            unmatched_exp = {normalize_arabic(w["expected"]) for w in wrong_words} | {
                normalize_arabic(w) for w in missing_words
            }
            unmatched_pred = {normalize_arabic(w["predicted"]) for w in wrong_words} | {
                normalize_arabic(w) for w in extra_words
            }
            if len(unmatched_exp & unmatched_pred) >= 2:
                word_order_error = True

    return missing_words, wrong_words, extra_words, harakat_issues, word_order_error


def check_if_wrong_ayah(
    normalized_pred: str, rules: List[Dict[str, Any]], current_ayah: int
) -> Tuple[Optional[int], float]:
    if not normalized_pred or len(normalized_pred) < 4:
        return None, 0.0

    pred_tokens = set(normalized_pred.split())
    best_ayah: Optional[int] = None
    best_score = 0.0

    for r in rules:
        ayah_num = int(r.get("ayah", 0))
        if ayah_num == current_ayah:
            continue
        exp_norm = normalize_arabic(r.get("uthmani", ""))
        if not exp_norm:
            continue
        exp_tokens = set(exp_norm.split())
        if not exp_tokens:
            continue

        overlap = len(pred_tokens & exp_tokens) / max(len(exp_tokens), 1)
        substring_hit = (normalized_pred in exp_norm) or (exp_norm in normalized_pred)
        score = max(overlap, 0.85 if substring_hit else 0.0)

        if score > best_score:
            best_score = score
            best_ayah = ayah_num

    if best_ayah is not None and best_score >= 0.72:
        return best_ayah, round(best_score, 2)
    return None, round(best_score, 2)


def compute_recitation_score(
    expected_uthmani: str,
    predicted_text: str,
    missing_words: List[str],
    wrong_words: List[Dict[str, str]],
    extra_words: List[str],
    harakat_issues: List[Dict[str, str]],
    word_order_error: bool,
) -> float:
    exp_words = [w for w in normalize_arabic(expected_uthmani).split() if w]
    if not exp_words or not (predicted_text or "").strip():
        return 0.0

    total_exp = len(exp_words)
    penalties = (
        len(missing_words) * 1.0
        + len(wrong_words) * 1.0
        + len(extra_words) * 0.45
        + len(harakat_issues) * 0.25
        + (0.8 if word_order_error else 0.0)
    )
    correct_equiv = max(0.0, total_exp - penalties)
    return round(max(0.0, min(100.0, (correct_equiv / total_exp) * 100.0)), 1)


def _is_valid_quran_recitation(
    pred_norm: str, all_rules: List[Dict[str, Any]], score_pct: float
) -> bool:
    if not pred_norm:
        return False
    quran_vocab = {
        tok
        for r in all_rules
        for tok in normalize_arabic(str(r.get("uthmani", ""))).split()
    }
    pred_tokens = pred_norm.split()
    if not pred_tokens:
        return False
    if score_pct > 0.0:
        return True
    return any(t in quran_vocab for t in pred_tokens)


def _build_motivation_prefix(
    score_pct: float,
    prev_score: Optional[float],
    passed: bool,
) -> Optional[str]:
    """Generates encouraging score-delta feedback comparing current attempt to previous attempt."""
    curr_i = int(round(score_pct))
    if passed:
        if prev_score is not None and prev_score < 90.0:
            prev_i = int(round(prev_score))
            return f"মাশাআল্লাহ! আগে ছিল {prev_i} শতাংশ, এখন {curr_i} শতাংশ নিয়ে একদম চমৎকার হয়েছে।"
        return "মাশাআল্লাহ! একদম চমৎকার হয়েছে।"

    if prev_score is None:
        return None

    prev_i = int(round(prev_score))
    if curr_i > prev_i:
        return f"দারুণ উন্নতি! আগের বার ছিল {prev_i} শতাংশ, এখন বেড়ে {curr_i} শতাংশ হয়েছে।"
    if curr_i == prev_i and curr_i > 0:
        return f"এবারও {curr_i} শতাংশ হয়েছে, আরেকটু চেষ্টা করলেই হয়ে যাবে।"
    if prev_i > 0:
        return (
            f"চিন্তা নেই, আগের বার {prev_i} শতাংশ হয়েছিল, এবার {curr_i} শতাংশ হয়েছে।"
        )
    return None


class RecitationEvaluator:
    """
    Single Source of Truth for recitation evaluation.
    Guarantees clear, motivational Bengali feedback for both pass and retry turns.
    """

    def evaluate(
        self,
        gate_res: Dict[str, Any],
        speech_span_sec: float,
        has_long_pause: bool,
        rule: Dict[str, Any],
        all_rules: List[Dict[str, Any]],
        snr_db: float = 0.0,
        prev_score: Optional[float] = None,
        attempt_num: int = 1,
    ) -> EvaluationResult:
        t0 = time.perf_counter()
        ayah_num = int(rule.get("ayah", 1))
        expected_uthmani = str(rule.get("uthmani", ""))
        raw_min_duration = float(
            rule.get("min_duration_sec", rule.get("min_speech_sec", 1.5))
        )
        effective_min_duration = round(raw_min_duration * 0.75, 2)
        min_stretch_sec = float(rule.get("min_stretch_sec", 0.7))

        route = str(gate_res.get("route", "ARABIC_RECITATION"))
        pred_raw = str(gate_res.get("arabic_text", "") or "").strip()
        pred_norm = normalize_arabic(pred_raw)

        if (
            route in ("LOW_ENERGY_NOISE", "REJECT", "HALLUCINATION")
            or speech_span_sec < 0.45
        ):
            lat = round(time.perf_counter() - t0, 2)
            return EvaluationResult(
                passed=False,
                score_pct=0.0,
                primary_reason=(
                    FailureReason.NON_QURAN.value
                    if (route == "NON_QURAN" or not pred_norm)
                    else FailureReason.LOW_AUDIO.value
                ),
                failure_reasons=[
                    FailureReason.NON_QURAN
                    if (route == "NON_QURAN" or not pred_norm)
                    else FailureReason.LOW_AUDIO
                ],
                feedback_clips=["err_low_audio"],
                error_summary="কণ্ঠস্বর স্পষ্ট বা যথেষ্ট জোরে শোনা যায়নি।",
                feedback_bn="আমি আপনার কণ্ঠ স্পষ্ট শুনতে পাইনি। মাইক্রোফোনের আরেকটু কাছে এসে পরিষ্কারভাবে পড়ুন।",
                effective_min_duration_sec=effective_min_duration,
                min_stretch_sec=min_stretch_sec,
                telemetry_extra={
                    "predicted_text": pred_raw,
                    "inference_latency_sec": lat,
                    "speech_sec_vad": speech_span_sec,
                    "snr_db": snr_db,
                    "word_order_error": False,
                    "extra_words_count": 0,
                },
            )

        missing_words, wrong_words, extra_words, harakat_issues, word_order_error = (
            detect_word_and_harakat_errors(expected_uthmani, pred_raw)
        )
        score_pct = compute_recitation_score(
            expected_uthmani=expected_uthmani,
            predicted_text=pred_raw,
            missing_words=missing_words,
            wrong_words=wrong_words,
            extra_words=extra_words,
            harakat_issues=harakat_issues,
            word_order_error=word_order_error,
        )

        if not _is_valid_quran_recitation(pred_norm, all_rules, score_pct):
            lat = round(time.perf_counter() - t0, 2)
            return EvaluationResult(
                passed=False,
                score_pct=0.0,
                primary_reason=FailureReason.NON_QURAN.value,
                failure_reasons=[FailureReason.NON_QURAN],
                feedback_clips=["err_low_audio"],
                error_summary="কণ্ঠস্বর বা উচ্চারণ স্পষ্ট নয়।",
                feedback_bn=f"আয়াত {ayah_num} স্পষ্টভাবে বোঝা যায়নি। অনুগ্রহ করে শান্তভাবে আবার আয়াত {ayah_num} পড়ুন।",
                effective_min_duration_sec=effective_min_duration,
                min_stretch_sec=min_stretch_sec,
                telemetry_extra={
                    "predicted_text": pred_raw,
                    "inference_latency_sec": lat,
                    "speech_sec_vad": speech_span_sec,
                    "snr_db": snr_db,
                    "word_order_error": False,
                    "extra_words_count": len(extra_words),
                },
            )

        wrong_ayah_num, wrong_sim = check_if_wrong_ayah(pred_norm, all_rules, ayah_num)
        if (
            wrong_ayah_num is not None
            and wrong_ayah_num != ayah_num
            and score_pct < 40.0
        ):
            lat = round(time.perf_counter() - t0, 2)
            return EvaluationResult(
                passed=False,
                score_pct=0.0,
                primary_reason=f"recited_ayah_{wrong_ayah_num}",
                failure_reasons=[FailureReason.WRONG_AYAH],
                feedback_clips=["wrong_ayah_guide"],
                error_summary=f"ভুল আয়াত (আয়াত {wrong_ayah_num}) পড়া হয়েছে।",
                feedback_bn=(
                    f"আপনি এখন আয়াত {ayah_num} অনুশীলন করছেন, কিন্তু আয়াত {wrong_ayah_num}-এর মতো শোনা যাচ্ছে। "
                    f"অনুগ্রহ করে আয়াত {ayah_num} পড়ুন।"
                ),
                effective_min_duration_sec=effective_min_duration,
                min_stretch_sec=min_stretch_sec,
                telemetry_extra={
                    "predicted_text": pred_raw,
                    "inference_latency_sec": lat,
                    "speech_sec_vad": speech_span_sec,
                    "snr_db": snr_db,
                    "word_order_error": False,
                    "extra_words_count": 0,
                },
            )

        length_ok = (speech_span_sec >= effective_min_duration) or (
            score_pct >= 98.0 and speech_span_sec >= 1.0
        )
        stretch_ok = speech_span_sec >= min_stretch_sec

        failure_reasons: List[FailureReason] = []
        feedback_clips: List[str] = []
        spoken_parts: List[str] = []
        err_parts: List[str] = []

        if missing_words:
            failure_reasons.append(FailureReason.MISSING_WORD)
            feedback_clips.append("missing_word_guide")
            m_labels = ", ".join(bn_word_label(w) for w in missing_words)
            err_parts.append(f"বাদ পড়া শব্দ: {m_labels}")
            spoken_parts.append(
                f"আপনি {', '.join(bn_word_label(w) for w in missing_words[:2])} শব্দটি বাদ দিয়েছেন।"
            )

        if wrong_words:
            failure_reasons.append(FailureReason.WRONG_WORD)
            feedback_clips.append("word_accuracy_guide")
            w_str = ", ".join(
                f"'{w['label']}' [সঠিক: {w['expected']} | পড়েছেন: {w['predicted']}]"
                for w in wrong_words
            )
            err_parts.append(f"ভুল শব্দ: {w_str}")
            spoken_parts.append(
                f"{', '.join(w['label'] for w in wrong_words[:2])} শব্দটি আরেকটু স্পষ্ট করে পড়ুন।"
            )

        if word_order_error:
            failure_reasons.append(FailureReason.WORD_ORDER)
            feedback_clips.append("word_order_guide")
            err_parts.append("শব্দের ক্রম এলোমেলো হয়েছে")
            spoken_parts.append("শব্দের ক্রম ঠিক রাখুন।")

        if extra_words:
            failure_reasons.append(FailureReason.EXTRA_WORD)
            e_labels = ", ".join(bn_word_label(w) for w in extra_words)
            err_parts.append(f"অতিরিক্ত শব্দ: {e_labels}")
            spoken_parts.append("অতিরিক্ত শব্দ চলে এসেছে।")

        if harakat_issues:
            failure_reasons.append(FailureReason.HARAKAT_ISSUE)
            h_str = ", ".join(
                f"'{h['label']}' [সঠিক: {h['expected']} | পড়েছেন: {h['predicted']}]"
                for h in harakat_issues
            )
            err_parts.append(f"টান/স্বরবর্ণ: {h_str}")
            spoken_parts.append(
                f"{', '.join(h['label'] for h in harakat_issues[:2])} শব্দের টান ও স্বরবর্ণ স্পষ্ট করুন।"
            )

        if has_long_pause and not rule.get("allow_mid_pause", False):
            failure_reasons.append(FailureReason.LONG_PAUSE)
            err_parts.append("মাঝখানে দীর্ঘ বিরতি হয়েছে")
            spoken_parts.append("মাঝখানে না থেমে এক দমে পড়ুন।")

        if not length_ok:
            failure_reasons.append(FailureReason.TOO_FAST)
            err_parts.append("খুব দ্রুত পড়া হয়েছে")
            spoken_parts.append(
                "আপনি খুব দ্রুত পড়েছেন, আরেকটু ধীরে ও স্পষ্ট করে পড়ুন।"
            )

        if not stretch_ok:
            failure_reasons.append(FailureReason.SHORT_STRETCH)
            err_parts.append("শেষ শব্দের টান কম হয়েছে")
            spoken_parts.append(
                f"শেষের শব্দে অন্তত {round(min_stretch_sec, 1)} সেকেন্ড টান দিন।"
            )

        blocking_errors = {
            FailureReason.MISSING_WORD,
            FailureReason.WRONG_WORD,
            FailureReason.WORD_ORDER,
            FailureReason.TOO_FAST,
        }
        passed = score_pct >= 90.0 and not any(
            r in blocking_errors for r in failure_reasons
        )

        motivation = _build_motivation_prefix(score_pct, prev_score, passed)

        if passed:
            failure_reasons = []
            feedback_clips = ["praise_excellent"]
            primary_reason = "perfect_or_mastered"
            feedback_bn = motivation or "মাশাআল্লাহ! একদম চমৎকার হয়েছে।"
            error_summary = "ভালো হয়েছে"
        else:
            primary_reason = (
                failure_reasons[0].value if failure_reasons else "needs_refinement"
            )
            if not spoken_parts:
                spoken_parts.append("আরেকটু ধীরে ও স্পষ্ট করে আবার চেষ্টা করুন।")
            if motivation:
                spoken_parts.insert(0, motivation)
            feedback_bn = " ".join(spoken_parts)
            error_summary = (
                " | ".join(err_parts) if err_parts else "আরেকটু স্পষ্ট করে পড়ুন"
            )

        lat = round(time.perf_counter() - t0, 2)
        return EvaluationResult(
            passed=passed,
            score_pct=score_pct,
            primary_reason=primary_reason,
            failure_reasons=failure_reasons,
            feedback_clips=feedback_clips,
            error_summary=error_summary,
            feedback_bn=feedback_bn,
            missing_words=missing_words,
            wrong_words=wrong_words,
            extra_words=extra_words,
            harakat_issues=harakat_issues,
            word_order_error=word_order_error,
            effective_min_duration_sec=effective_min_duration,
            min_stretch_sec=min_stretch_sec,
            telemetry_extra={
                "predicted_text": pred_raw,
                "inference_latency_sec": lat,
                "speech_sec_vad": speech_span_sec,
                "snr_db": snr_db,
                "word_order_error": word_order_error,
                "extra_words_count": len(extra_words),
            },
        )
