from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
ARABIC_BASE_LETTERS = set(
    "\u0621\u0622\u0623\u0624\u0625\u0626\u0627\u0628\u0629\u062a\u062b\u062c\u062d\u062e"
    "\u062f\u0630\u0631\u0632\u0633\u0634\u0635\u0636\u0637\u0638\u0639\u063a\u0641\u0642"
    "\u0643\u0644\u0645\u0646\u0647\u0648\u0649\u064a"
)

# Universal 114-Surah Makhraj & Tajweed confusion tips (expected -> heard)
MAKHRAJ_TIPS_BN: Dict[Tuple[str, str], str] = {
    ("\u0635", "\u0633"): "'সদ' (ص) পাতলা 'স' হয়ে যাচ্ছে, জিহ্বার পেছনটা উঁচু করে মোটা করে পড়ুন।",
    ("\u0635", "\u062b"): "'সদ' (ص) অস্পষ্ট হচ্ছে, দাঁতের গোড়া থেকে ভারী ও মোটা করে পড়ুন।",
    ("\u0636", "\u062f"): "'দদ' (ض) পাতলা 'দ' হয়ে যাচ্ছে, জিহ্বার পাশ উপরের মাড়ির দাঁতে লাগিয়ে ভারী করে পড়ুন।",
    ("\u0637", "\u062a"): "'ত্ব' (ط) পাতলা 'ত' হয়ে যাচ্ছে, মুখ ভরে মোটা করে উচ্চারণ করুন।",
    ("\u0637", "\u0629"): "'ত্ব' (ط) পাতলা হয়ে যাচ্ছে, মুখ ভরে মোটা করে উচ্চারণ করুন।",
    ("\u0638", "\u0632"): "'যোয়া' (ظ) মোটা করে এবং জিহ্বার আগা দাঁতের কিনারায় লাগিয়ে পড়ুন।",
    ("\u0630", "\u0632"): "'যাল' (ذ) শক্ত 'জ' হয়ে যাচ্ছে, জিহ্বার আগা উপরের দাঁতের কিনারায় লাগিয়ে নরম করে পড়ুন।",
    ("\u062b", "\u0633"): "'ছা' (ث) 'স'-এর মতো হয়ে যাচ্ছে, জিহ্বার আগা দাঁতের কিনারায় লাগিয়ে নরম করে পড়ুন।",
    ("\u0639", "\u0647"): "'আইন' (ع) গলার মাঝখান থেকে চাপ দিয়ে স্পষ্ট করে উচ্চারণ করুন।",
    ("\u0639", "\u0627"): "'আইন' (ع) 'আলিফ' হয়ে যাচ্ছে, গলার মাঝখান থেকে স্পষ্ট করে পড়ুন।",
    ("\u062d", "\u0647"): "'হা' (ح) গলার মাঝখান থেকে তীক্ষ্ণ বাতাস বের করে পড়ুন।",
    ("\u0642", "\u0643"): "'ক্বফ' (ق) পাতলা 'ক' হয়ে যাচ্ছে, জিহ্বার একদম গোড়া থেকে ভারী করে পড়ুন।",
    ("\u0627", "\u0648"): "টানের জায়গায় 'ও'-কার চলে আসছে, মুখ স্বাভাবিকভাবে খুলে 'আ' টানুন।",
}


@dataclass
class WordGOPResult:
    word: str
    gop_pct: float
    weak_pairs: List[Tuple[str, str, float]] = field(default_factory=list)


@dataclass
class AlignmentReport:
    ok: bool
    overall_gop_pct: float = 0.0
    words: List[WordGOPResult] = field(default_factory=list)
    makhraj_tips_bn: List[str] = field(default_factory=list)
    error: Optional[str] = None

    def all_words_passed(
        self, word_threshold: float = 74.0, overall_threshold: float = 82.0
    ) -> bool:
        if not self.ok or not self.words:
            return False
        return self.overall_gop_pct >= overall_threshold and all(
            w.gop_pct >= word_threshold for w in self.words
        )


def normalize_for_ctc(text: str, vocab: Dict[str, int]) -> str:
    t = DIACRITICS_RE.sub("", text).replace("\u0671", "\u0627")
    out: List[str] = []
    for ch in t:
        if ch == " " or ch in vocab:
            out.append(ch)
        elif ch in ("\u0623", "\u0625", "\u0622") and "\u0627" in vocab:
            out.append("\u0627")
        elif ch == "\u0649" and "\u064a" in vocab:
            out.append("\u064a")
        elif ch == "\u0629" and "\u0647" in vocab:
            out.append("\u0647")
    return " ".join("".join(out).split())


def ctc_forced_align(log_probs: np.ndarray, token_ids: List[int], blank_id: int) -> np.ndarray:
    T, U = log_probs.shape[0], 2 * len(token_ids) + 1
    states = np.full(U, blank_id, dtype=np.int32)
    states[1::2] = token_ids
    neg_inf = -1e9
    dp = np.full((T, U), neg_inf, dtype=np.float32)
    bp = np.zeros((T, U), dtype=np.int32)
    dp[0, 0] = log_probs[0, states[0]]
    if U > 1:
        dp[0, 1] = log_probs[0, states[1]]
    skip = np.array(
        [u >= 2 and states[u] != blank_id and states[u] != states[u - 2] for u in range(U)]
    )
    idx = np.arange(U, dtype=np.int32)
    for t in range(1, T):
        p = dp[t - 1]
        c1 = np.concatenate(([neg_inf], p[:-1]))
        c2 = np.concatenate(([neg_inf, neg_inf], np.where(skip[2:], p[:-2], neg_inf)))
        stacked = np.stack([p, c1, c2], axis=0)
        best = np.argmax(stacked, axis=0)
        dp[t] = stacked[best, idx] + log_probs[t, states]
        bp[t] = idx - best
    u = U - 1 if dp[T - 1, U - 1] >= dp[T - 1, U - 2] else U - 2
    path = np.zeros(T, dtype=np.int32)
    for t in range(T - 1, -1, -1):
        path[t] = u
        u = int(bp[t, u])
    return path


def score_from_log_probs(
    log_probs: np.ndarray,
    ref_uthmani: str,
    vocab: Dict[str, int],
    blank_id: int,
    delim_id: int,
) -> AlignmentReport:
    ref = normalize_for_ctc(ref_uthmani, vocab)
    words = ref.split()
    if not words:
        return AlignmentReport(ok=False, error="empty_reference")

    id2t = {v: k for k, v in vocab.items()}
    tids: List[int] = []
    meta: List[Tuple[int, str]] = []
    for wi, w in enumerate(words):
        if wi > 0 and delim_id >= 0:
            tids.append(delim_id)
            meta.append((-1, " "))
        for ch in w:
            if ch in vocab:
                tids.append(vocab[ch])
                meta.append((wi, ch))

    if not tids or log_probs.shape[0] < len(tids):
        return AlignmentReport(ok=False, error="audio_too_short_for_alignment")

    path = ctc_forced_align(log_probs, tids, blank_id)

    # Mask blank, delimiter, punctuation & harakaat so ONLY base Arabic letters compete
    letter_lp = log_probs.copy()
    for tid, tok in id2t.items():
        if tid < letter_lp.shape[1] and (
            tid == blank_id or tid == delim_id or tok not in ARABIC_BASE_LETTERS
        ):
            letter_lp[:, tid] = -1e9

    ws: Dict[int, List[float]] = {i: [] for i in range(len(words))}
    wp: Dict[int, List[Tuple[str, str, float]]] = {i: [] for i in range(len(words))}
    tips: List[str] = []

    for pos, (wi, ch) in enumerate(meta):
        if wi < 0:
            continue
        frames = np.where(path == 2 * pos + 1)[0]
        if len(frames) == 0:
            sc, comp = 0.0, "?"
        else:
            best_ids = np.argmax(letter_lp[frames], axis=1)
            gop = min(
                0.0,
                float(np.mean(log_probs[frames, tids[pos]]) - np.mean(letter_lp[frames, best_ids])),
            )
            sc = float(np.exp(gop * 0.5) * 100.0)
            vals, cnts = np.unique(best_ids, return_counts=True)
            comp = id2t.get(int(vals[np.argmax(cnts)]), "?")
        ws[wi].append(sc)
        if sc < 72.0 and comp != ch:
            wp[wi].append((ch, comp, round(sc, 1)))
            tip = MAKHRAJ_TIPS_BN.get((ch, comp))
            if tip and tip not in tips:
                tips.append(tip)

    word_results = [
        WordGOPResult(
            word=w,
            gop_pct=round(float(np.mean(ws[i])) if ws[i] else 0.0, 1),
            weak_pairs=wp[i],
        )
        for i, w in enumerate(words)
    ]
    overall = round(float(np.mean([r.gop_pct for r in word_results])), 1)
    return AlignmentReport(
        ok=True, overall_gop_pct=overall, words=word_results, makhraj_tips_bn=tips
    )


class ArabicPronunciationAligner:
    """Lazy-loaded, GPU/CPU-ready Stage 2 Acoustic Aligner for all 114 Surahs."""

    def __init__(self, model_id: Optional[str] = None, lazy: bool = True):
        self.model_id = model_id or os.getenv(
            "QURANAI_CTC_MODEL", "jonatasgrosman/wav2vec2-large-xlsr-53-arabic"
        )
        self.enabled = os.getenv("QURANAI_ENABLE_STAGE2", "1").strip().lower() not in (
            "0",
            "false",
            "no",
        )
        self._processor = None
        self._model = None
        self._device = "cpu"
        self._vocab: Dict[str, int] = {}
        self._blank_id = 0
        self._delim_id = -1
        if not lazy and self.enabled:
            self._ensure_loaded()

    def _ensure_loaded(self) -> bool:
        if not self.enabled:
            return False
        if self._model is not None:
            return True
        try:
            import torch
            from transformers import AutoModelForCTC, AutoProcessor

            self._device = "cuda" if torch.cuda.is_available() else "cpu"
            self._processor = AutoProcessor.from_pretrained(self.model_id)
            self._model = AutoModelForCTC.from_pretrained(self.model_id).to(self._device).eval()
            self._vocab = self._processor.tokenizer.get_vocab()
            self._blank_id = int(getattr(self._processor.tokenizer, "pad_token_id", 0) or 0)
            self._delim_id = self._vocab.get("|", self._vocab.get(" ", -1))
            return True
        except Exception:
            return False

    def evaluate_recitation(self, audio_16k: np.ndarray, ref_uthmani: str) -> AlignmentReport:
        if not self._ensure_loaded():
            return AlignmentReport(ok=False, error="stage2_unavailable")
        try:
            import torch

            inputs = self._processor(
                audio_16k.astype(np.float32), sampling_rate=16000, return_tensors="pt"
            ).input_values.to(self._device)
            with torch.no_grad():
                logits = self._model(inputs).logits[0]
                lp = torch.log_softmax(logits, dim=-1).cpu().numpy()
            return score_from_log_probs(
                lp, ref_uthmani, self._vocab, self._blank_id, self._delim_id
            )
        except Exception as exc:
            return AlignmentReport(ok=False, error=str(exc))
