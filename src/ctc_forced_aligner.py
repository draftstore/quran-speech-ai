from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.juz30_coaching_pipeline import AlignedWordInput

LONG_A = "\u0101"
LONG_I = "\u012b"
LONG_U = "\u016b"
AIN = "\u02bf"
DAD = "\u1e09"
HA_DOT = "\u1e25"
SAD = "\u1e63"
TA_DOT = "\u1e6d"
ZA_DOT = "\u1e93"

# Mapping from Uthmani Arabic letters & diacritics to TBOGamer22/wav2vec2-quran-phonetics vocab
UTHMANI_TO_PHONEME: dict[str, str] = {
    "\u0628": "b",
    "\u062a": "t",
    "\u062b": "t",
    "\u062c": "j",
    "\u062d": HA_DOT,
    "\u062e": "H",
    "\u062f": "d",
    "\u0630": "z",
    "\u0631": "r",
    "\u0632": "z",
    "\u0633": "s",
    "\u0634": "s",
    "\u0635": SAD,
    "\u0636": DAD,
    "\u0637": TA_DOT,
    "\u0638": ZA_DOT,
    "\u0639": AIN,
    "\u063a": "g",
    "\u0641": "f",
    "\u0642": "q",
    "\u0643": "k",
    "\u0644": "l",
    "\u0645": "m",
    "\u0646": "n",
    "\u0647": "h",
    "\u0629": "h",
    "\u0648": "w",
    "\u064a": "y",
    "\u0649": LONG_A,
    "\u0623": "a",
    "\u0625": "i",
    "\u0621": "\x27",
    "\u0624": "u",
    "\u0626": "i",
    "\u0627": LONG_A,
    "\u0671": "a",
    "\u0670": LONG_A,
    "\u064e": "a",
    "\u0650": "i",
    "\u064f": "u",
    "\u064b": "a",
    "\u064d": "i",
    "\u064c": "u",
}

SHORT_VOWELS = {"a", "i", "u"}
LONG_VOWELS = {LONG_A, LONG_I, LONG_U}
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
    """Tajweed-aware Uthmani G2P mapper aligned to the 40-token Quran phonetic vocabulary."""
    cleaned = word_uthmani.strip()
    if is_waqf_word:
        while cleaned and cleaned[-1] in FINAL_HARAKAAT:
            cleaned = cleaned[:-1]

    phonemes: list[str] = []
    n = len(cleaned)
    idx = 0
    while idx < n:
        ch = cleaned[idx]

        if ch == "\u0671" and not is_first_word and idx == 0:
            idx += 1
            continue

        if ch == "\u0644" and idx + 2 < n and cleaned[idx + 2] == "\u0651":
            idx += 1
            continue

        if ch == "\u064e" and idx + 1 < n and cleaned[idx + 1] in {"\u0627", "\u0670", "\u0649"}:
            if LONG_A in vocab:
                phonemes.append(LONG_A)
            idx += 2
            continue

        if ch == "\u0650" and idx + 1 < n and cleaned[idx + 1] in {"\u064a", "\u0649"}:
            next_is_vowel = idx + 2 < n and cleaned[idx + 2] in FINAL_HARAKAAT
            if not next_is_vowel and LONG_I in vocab:
                phonemes.append(LONG_I)
                idx += 2
                continue

        if ch == "\u064f" and idx + 1 < n and cleaned[idx + 1] == "\u0648":
            next_is_vowel = idx + 2 < n and cleaned[idx + 2] in FINAL_HARAKAAT
            if not next_is_vowel and LONG_U in vocab:
                phonemes.append(LONG_U)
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
    target_lp = frame_log_probs[target_id]
    best_other_lp = max(
        (lp for idx, lp in enumerate(frame_log_probs) if idx != blank_id),
        default=target_lp,
    )
    gop_diff = min(0.0, target_lp - best_other_lp)
    return math.exp(max(gop_diff, -10.0))


def ctc_viterbi_align(
    log_probs: list[list[float]],
    target_token_ids: list[int],
    blank_id: int,
) -> list[tuple[int, int, float]]:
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
            tail_frames = max(e_f - s_f, len(log_probs) - s_f)
            raw_dur = max(tail_frames * frame_duration_sec, frame_duration_sec)
        else:
            next_start_f = raw_spans[i + 1][0]
            raw_dur = max(e_f - s_f, next_start_f - s_f) * frame_duration_sec

        cap = 0.90 if tok in LONG_VOWELS else (0.65 if tok in NASAL_CONSONANTS else 0.30)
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
    model_id: str = "mdalaminsiam/wav2vec2-quran-reverb-v1",
) -> dict[str, Any]:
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
