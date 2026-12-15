from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any
import numpy as np

from src.ctc_forced_aligner import ctc_viterbi_align, uthmani_word_to_phonemes

# Format: target_phoneme -> (target_variants, confusable_phonemes, arabic_label, coaching_tip)
MAKHRAJ_CONFUSION_MAP: dict[str, tuple[list[str], list[str], str, str]] = {
    # disabled in base checkpoint (wav2vec2-quran-phonetics collapses ha->h)
    "ṣ": (
        ["ṣ"],
        ["s"],
        "ص → س",
        "Pronounce ص (Sad) with heavy Tafkheem (elevated tongue), not light س.",
    ),
    "q": (
        ["q"],
        ["k"],
        "ق → ك",
        "Pronounce ق (Qaf) from the deepest back of the tongue, not front ك.",
    ),
    "ʿ": (["ʿ"], ["'"], "ع → ء", "Pronounce ع (Ayn) from the middle throat, not glottal stop ء."),
    "ḍ": (
        ["ḍ"],
        ["d"],
        "ض → د",
        "Pronounce ض (Dad) using the side edge of the tongue against upper molars.",
    ),
    "ṭ": (["ṭ"], ["t"], "ط → ت", "Pronounce ط (Ta) with heavy Tafkheem, not light ت."),
    "ẓ": (
        ["ẓ"],
        ["z", "d"],
        "ظ → ز",
        "Pronounce ظ (Za) with tongue tip against upper incisors + Tafkheem.",
    ),
}


@dataclass
class MakhrajFinding:
    word_index: int
    word_uthmani: str
    target_phoneme: str
    confused_with: str
    arabic_pair: str
    lpr_margin: float
    target_log_prob: float
    confuser_log_prob: float
    start_sec: float
    end_sec: float
    coaching_tip: str


def evaluate_makhraj_gop(
    log_probs: np.ndarray | list[list[float]],
    uthmani_words: list[str],
    vocab: dict[str, int],
    blank_id: int,
    frame_duration_sec: float,
    lpr_threshold: float = -2.0,
) -> dict[str, Any]:
    """
    Computes Tier-2 Phoneme GOP and Targeted Makhraj Confusion Margin (LPR)
    directly from wav2vec2-quran-phonetics CTC log-probabilities.
    """
    lp = np.asarray(log_probs, dtype=np.float32)
    if lp.ndim != 2 or lp.shape[0] == 0:
        return {"makhraj_score": 0.0, "findings": [], "checked_phonemes": 0, "error_count": 0}

    token_ids: list[int] = []
    token_meta: list[tuple[int, str, str]] = []

    for w_idx, word in enumerate(uthmani_words):
        phonemes = uthmani_word_to_phonemes(
            word,
            vocab,
            is_first_word=(w_idx == 0),
            is_waqf_word=(w_idx == len(uthmani_words) - 1),
        )
        for ph in phonemes:
            tid = vocab.get(ph)
            if tid is not None and tid != blank_id:
                token_ids.append(tid)
                token_meta.append((w_idx, word, ph))

    if not token_ids:
        return {"makhraj_score": 100.0, "findings": [], "checked_phonemes": 0, "error_count": 0}

    spans = ctc_viterbi_align(lp.tolist(), token_ids, blank_id)
    findings: list[MakhrajFinding] = []
    checked = 0

    for (start_f, end_f, _score), (w_idx, word, ph) in zip(spans, token_meta):
        if ph not in MAKHRAJ_CONFUSION_MAP:
            continue
        checked += 1
        target_variants, confusers, arabic_pair, tip = MAKHRAJ_CONFUSION_MAP[ph]

        f0 = max(0, start_f - 1)
        f1 = min(lp.shape[0], end_f + 2)
        seg = lp[f0:f1]
        if seg.shape[0] == 0:
            continue

        # Best log-prob among valid target variants (e.g., ḥ or H for ح)
        target_lp = -1e9
        for t_ph in target_variants:
            tid = vocab.get(t_ph)
            if tid is not None:
                target_lp = max(target_lp, float(np.max(seg[:, tid])))

        best_conf_ph = ""
        best_conf_lp = -1e9
        for c_ph in confusers:
            cid = vocab.get(c_ph)
            if cid is None:
                continue
            c_lp = float(np.max(seg[:, cid]))
            if c_lp > best_conf_lp:
                best_conf_lp = c_lp
                best_conf_ph = c_ph

        if not best_conf_ph or target_lp <= -1e8:
            continue

        lpr_margin = target_lp - best_conf_lp
        if lpr_margin < lpr_threshold:
            findings.append(
                MakhrajFinding(
                    word_index=w_idx,
                    word_uthmani=word,
                    target_phoneme=ph,
                    confused_with=best_conf_ph,
                    arabic_pair=arabic_pair,
                    lpr_margin=round(lpr_margin, 3),
                    target_log_prob=round(target_lp, 3),
                    confuser_log_prob=round(best_conf_lp, 3),
                    start_sec=round(start_f * frame_duration_sec, 3),
                    end_sec=round(end_f * frame_duration_sec, 3),
                    coaching_tip=tip,
                )
            )

    if checked == 0:
        makhraj_score = 100.0
    else:
        penalty_ratio = len(findings) / checked
        makhraj_score = round(max(0.0, 100.0 * (1.0 - penalty_ratio)), 2)

    return {
        "makhraj_score": makhraj_score,
        "checked_phonemes": checked,
        "error_count": len(findings),
        "findings": [asdict(f) for f in findings],
    }
