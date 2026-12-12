from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.juz30_coaching_pipeline import AlignedWordInput

# Mapping from Uthmani Arabic letters & diacritics to TBOGamer22/wav2vec2-quran-phonetics vocab
UTHMANI_TO_PHONEME: dict[str, str] = {
    "ب": "b",
    "ت": "t",
    "ث": "t",
    "ج": "j",
    "ح": "ḥ",
    "خ": "H",
    "د": "d",
    "ذ": "z",
    "ر": "r",
    "ز": "z",
    "س": "s",
    "ش": "s",
    "ص": "ṣ",
    "ض": "ḍ",
    "ط": "ṭ",
    "ظ": "ẓ",
    "ع": "ʿ",
    "غ": "g",
    "ف": "f",
    "ق": "q",
    "ك": "k",
    "ل": "l",
    "م": "m",
    "ن": "n",
    "ه": "h",
    "ة": "h",
    "و": "w",
    "ي": "y",
    "ى": "ā",
    "أ": "a",
    "إ": "i",
    "ء": "'",
    "ؤ": "u",
    "ئ": "i",
    "ا": "ā",
    "\u0671": "a",  # Alif Wasla (elided in connected speech)
    "\u0670": "ā",  # Dagger Alif
    "\u064e": "a",  # Fatha
    "\u0650": "i",  # Kasra
    "\u064f": "u",  # Damma
    "\u064b": "a",  # Fathatan
    "\u064d": "i",  # Kasratan
    "\u064c": "u",  # Dammatan
}

SHORT_VOWELS = {"a", "i", "u"}
LONG_VOWELS = {"ā", "ī", "ū"}
NASAL_CONSONANTS = {"n", "m"}
FINAL_HARAKAAT = {"\u064e", "\u0650", "\u064f", "\u064b", "\u064d", "\u064c"}


@dataclass(frozen=True)
class AlignedPhonemeSpan:
    word_index: int
    token: str
    token_id: int
    start_frame: int
    end_frame: int
    start_sec: float
    end_sec: float
    duration_sec: float
    confidence: float


def uthmani_word_to_phonemes(
    word_uthmani: str,
    vocab: dict[str, int],
    *,
    is_first_word: bool = True,
    is_waqf_word: bool = False,
) -> list[str]:
    """
    Commercial Tajweed-aware Uthmani G2P mapper (100% ASCII-safe escapes):
    - Elides silent Alif Wasla (\u0671) in connected speech.
    - Elides silent Lam Shamsiyyah (\u0644 + consonant + Shaddah \u0651).
    - Merges Madd Tabii (Fatha+Alif -> a_long, Kasra+Ya -> i_long, Damma+Waw -> u_long).
    - Applies Waqf (stop) rule on the final ayah word by dropping trailing Harakah/Tanwin.
    """
    cleaned = word_uthmani.strip()
    if is_waqf_word:
        while cleaned and cleaned[-1] in FINAL_HARAKAAT:
            cleaned = cleaned[:-1]

    phonemes: list[str] = []
    n = len(cleaned)
    idx = 0
    while idx < n:
        ch = cleaned[idx]

        # 1. Elide Alif Wasla in connected recitation
        if ch == "\u0671" and not is_first_word and idx == 0:
            idx += 1
            continue

        # 2. Elide silent Lam Shamsiyyah (Lam followed by consonant + Shaddah)
        if ch == "\u0644" and idx + 2 < n and cleaned[idx + 2] == "\u0651":
            idx += 1
            continue

        # 3. Merge Madd Tabii vowel + mater lectionis into a single long vowel
        if ch == "\u064e" and idx + 1 < n and cleaned[idx + 1] in {"\u0627", "\u0670", "\u0649"}:
            if "\u0101" in vocab:
                phonemes.append("\u0101")
            idx += 2
            continue
        if ch == "\u0650" and idx + 1 < n and cleaned[idx + 1] in {"\u064a", "\u0649"}:
            next_is_vowel = idx + 2 < n and cleaned[idx + 2] in FINAL_HARAKAAT
            if not next_is_vowel and "\u012b" in vocab:
                phonemes.append("\u012b")
                idx += 2
                continue
        if ch == "\u064f" and idx + 1 < n and cleaned[idx + 1] == "\u0648":
            next_is_vowel = idx + 2 < n and cleaned[idx + 2] in FINAL_HARAKAAT
            if not next_is_vowel and "\u016b" in vocab:
                phonemes.append("\u016b")
                idx += 2
                continue

        mapped = UTHMANI_TO_PHONEME.get(ch)
        if not mapped or mapped not in vocab:
            idx += 1
            continue
        if phonemes and phonemes[-1] == mapped and mapped in (SHORT_VOWELS | LONG_VOWELS):
            idx += 1
            continue
        phonemes.append(mapped)
        idx += 1

    return phonemes


def _non_blank_gop_score(frame_log_probs: list[float], target_id: int, blank_id: int) -> float:
    """
    Industry-standard CTC Normalized Goodness of Pronunciation (GOP).
    Removes CTC blank-token probability theft by comparing the target phoneme's
    log-posterior against the best competing non-blank phoneme on that frame.
    """
    target_lp = frame_log_probs[target_id]
    best_other_lp = max(
        (lp for idx, lp in enumerate(frame_log_probs) if idx != blank_id),
        default=target_lp,
    )
    # GOP ratio in [0, 1]: 1.0 when target is the top non-blank phoneme
    gop_diff = min(0.0, target_lp - best_other_lp)
    return math.exp(max(gop_diff, -10.0))


def ctc_viterbi_align(
    log_probs: list[list[float]],
    target_token_ids: list[int],
    blank_id: int,
) -> list[tuple[int, int, float]]:
    """
    Exact log-space CTC Viterbi forced alignment in O(T * S) time.
    Returns (start_frame, end_frame, peak_normalized_gop) for each target token.
    """
    num_frames = len(log_probs)
    if num_frames == 0 or not target_token_ids:
        return []

    states: list[int] = [blank_id]
    for tid in target_token_ids:
        states.append(tid)
        states.append(blank_id)

    num_states = len(states)
    neg_inf = -1e18

    dp = [[neg_inf] * num_states for _ in range(num_frames)]
    backptr = [[0] * num_states for _ in range(num_frames)]

    dp[0][0] = log_probs[0][states[0]]
    if num_states > 1:
        dp[0][1] = log_probs[0][states[1]]

    for t in range(1, num_frames):
        frame_lp = log_probs[t]
        prev_dp = dp[t - 1]
        cur_dp = dp[t]
        cur_bp = backptr[t]

        for s in range(num_states):
            best_score = prev_dp[s]
            best_prev = s

            if s > 0 and prev_dp[s - 1] > best_score:
                best_score = prev_dp[s - 1]
                best_prev = s - 1

            if (
                s > 1
                and states[s] != blank_id
                and states[s] != states[s - 2]
                and prev_dp[s - 2] > best_score
            ):
                best_score = prev_dp[s - 2]
                best_prev = s - 2

            cur_dp[s] = best_score + frame_lp[states[s]]
            cur_bp[s] = best_prev

    last_s = num_states - 1
    if num_states > 1 and dp[num_frames - 1][num_states - 2] > dp[num_frames - 1][last_s]:
        last_s = num_states - 2

    path = [0] * num_frames
    curr = last_s
    for t in range(num_frames - 1, -1, -1):
        path[t] = curr
        curr = backptr[t][curr]

    token_frames: dict[int, list[int]] = {i: [] for i in range(len(target_token_ids))}
    for t, state_idx in enumerate(path):
        if state_idx % 2 == 1:
            token_frames[state_idx // 2].append(t)

    results: list[tuple[int, int, float]] = []
    for i, tid in enumerate(target_token_ids):
        frames = token_frames[i]
        if not frames:
            results.append((0, 0, 0.0))
            continue
        start_f = frames[0]
        end_f = frames[-1] + 1
        # Evaluate peak normalized GOP in a ±1 frame acoustic window around the aligned span
        win_start = max(0, start_f - 1)
        win_end = min(num_frames, end_f + 1)
        peak_gop = max(
            _non_blank_gop_score(log_probs[f], tid, blank_id) for f in range(win_start, win_end)
        )
        results.append((start_f, end_f, round(peak_gop, 4)))

    return results


def align_ayah_words_from_log_probs(
    log_probs: list[list[float]],
    uthmani_words: list[str],
    vocab: dict[str, int],
    blank_id: int,
    frame_duration_sec: float,
    surah: int,
    ayah: int,
    word_rules: dict[int, str] | None = None,
) -> dict[str, Any]:
    """
    Align all words of an ayah against frame-level log_probs using CTC Viterbi.
    Computes Waqf-safe short-vowel durations for dynamic t_short and Normalized GOP
    makhraj confidence per word.
    """
    flat_tokens: list[tuple[int, str, int]] = []
    total_words = len(uthmani_words)
    for w_idx, word in enumerate(uthmani_words, start=1):
        phs = uthmani_word_to_phonemes(
            word,
            vocab,
            is_first_word=(w_idx == 1),
            is_waqf_word=(w_idx == total_words),
        )
        for ph in phs:
            flat_tokens.append((w_idx, ph, vocab[ph]))

    target_ids = [tid for _, _, tid in flat_tokens]
    raw_spans = ctc_viterbi_align(log_probs, target_ids, blank_id=blank_id)

    total_sec = len(log_probs) * frame_duration_sec
    phoneme_spans: list[AlignedPhonemeSpan] = []

    for i, ((w_idx, tok, tid), (s_f, e_f, conf)) in enumerate(zip(flat_tokens, raw_spans)):
        start_sec = round(s_f * frame_duration_sec, 4)
        is_last_phoneme = i == len(raw_spans) - 1
        if is_last_phoneme:
            # Do not include trailing ayah silence in the final phoneme's duration
            raw_dur = max((e_f - s_f) * frame_duration_sec, frame_duration_sec)
        else:
            next_start_f = raw_spans[i + 1][0]
            raw_dur = max(e_f - s_f, next_start_f - s_f) * frame_duration_sec

        cap = 0.85 if tok in LONG_VOWELS else (0.60 if tok in NASAL_CONSONANTS else 0.25)
        dur = round(min(max(raw_dur, frame_duration_sec), cap), 4)
        end_sec = round(min(start_sec + dur, total_sec), 4)
        phoneme_spans.append(
            AlignedPhonemeSpan(
                word_index=w_idx,
                token=tok,
                token_id=tid,
                start_frame=s_f,
                end_frame=e_f,
                start_sec=start_sec,
                end_sec=end_sec,
                duration_sec=dur,
                confidence=conf,
            )
        )

    short_vowel_durations = [p.duration_sec for p in phoneme_spans if p.token in SHORT_VOWELS]

    aligned_words: list[AlignedWordInput] = []
    for w_idx in range(1, total_words + 1):
        w_spans = [p for p in phoneme_spans if p.word_index == w_idx]
        if not w_spans:
            continue
        long_v = [p.duration_sec for p in w_spans if p.token in LONG_VOWELS]
        short_v = [p.duration_sec for p in w_spans if p.token in SHORT_VOWELS]
        nasal = [p.duration_sec for p in w_spans if p.token in NASAL_CONSONANTS]

        rule_id = (word_rules or {}).get(w_idx, "")
        if rule_id in {"GHUNNAH_SHADDAH", "IKHFA", "IQLAB", "IDGHAM_GHUNNAH"} and nasal:
            target_dur = max(nasal)
        elif rule_id.startswith("MADD") and long_v:
            target_dur = max(long_v)
        elif short_v:
            target_dur = sum(short_v) / len(short_v)
        elif long_v:
            target_dur = max(long_v)
        elif nasal:
            target_dur = max(nasal)
        else:
            target_dur = sum(p.duration_sec for p in w_spans) / len(w_spans)

        # Robust word-level makhraj confidence: median of upper-half phoneme GOP scores
        sorted_confs = sorted(p.confidence for p in w_spans)
        mid = len(sorted_confs) // 2
        word_conf = sum(sorted_confs[mid:]) / len(sorted_confs[mid:])

        aligned_words.append(
            AlignedWordInput(
                surah=surah,
                ayah=ayah,
                word_index=w_idx,
                observed_duration_sec=round(target_dur, 4),
                makhraj_confidence=round(min(1.0, word_conf), 4),
            )
        )

    return {
        "surah": surah,
        "ayah": ayah,
        "word_count": len(aligned_words),
        "phoneme_count": len(phoneme_spans),
        "short_vowel_durations_sec": short_vowel_durations,
        "aligned_words": aligned_words,
    }


def run_forced_alignment_on_audio(
    audio_path: Path,
    uthmani_text: str,
    surah: int,
    ayah: int,
    model_id: str = "TBOGamer22/wav2vec2-quran-phonetics",
) -> dict[str, Any]:
    """Run wav2vec2 acoustic model + CTC Viterbi forced alignment on a single ayah audio."""
    import librosa  # type: ignore[import-untyped]
    import torch  # type: ignore[import-untyped]
    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor  # type: ignore[import-untyped]

    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(model_id)
    model = Wav2Vec2ForCTC.from_pretrained(model_id).to(device)
    model.eval()

    waveform, sr = librosa.load(str(audio_path), sr=16000)
    inputs = processor(waveform, sampling_rate=sr, return_tensors="pt", padding=True)

    with torch.no_grad():
        logits = model(inputs.input_values.to(device)).logits[0]
        log_probs = torch.log_softmax(logits, dim=-1).cpu().tolist()

    vocab = processor.tokenizer.get_vocab()
    blank_id = int(processor.tokenizer.pad_token_id)
    frame_sec = (len(waveform) / sr) / max(len(log_probs), 1)
    words = [w for w in uthmani_text.split() if w.strip()]

    return align_ayah_words_from_log_probs(
        log_probs=log_probs,
        uthmani_words=words,
        vocab=vocab,
        blank_id=blank_id,
        frame_duration_sec=frame_sec,
        surah=surah,
        ayah=ayah,
    )
