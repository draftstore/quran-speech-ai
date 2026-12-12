import math

from src.ctc_forced_aligner import (
    align_ayah_words_from_log_probs,
    ctc_viterbi_align,
    uthmani_word_to_phonemes,
)


def test_ctc_viterbi_aligns_synthetic_sequence() -> None:
    # Vocab: 0=blank, 1=q, 2=u, 3=l
    high = math.log(0.91)
    low = math.log(0.03)
    log_probs = [
        [high, low, low, low],  # frame 0: blank
        [low, high, low, low],  # frame 1: q
        [low, high, low, low],  # frame 2: q
        [low, low, high, low],  # frame 3: u
        [low, low, high, low],  # frame 4: u
        [low, low, low, high],  # frame 5: l
        [high, low, low, low],  # frame 6: blank
    ]
    spans = ctc_viterbi_align(log_probs, target_token_ids=[1, 2, 3], blank_id=0)
    assert len(spans) == 3
    assert spans[0][:2] == (1, 3)  # q
    assert spans[1][:2] == (3, 5)  # u
    assert spans[2][:2] == (5, 6)  # l
    assert spans[0][2] > 0.85


def test_uthmani_word_mapping_and_word_count() -> None:
    vocab = {"[PAD]": 0, "q": 1, "u": 2, "l": 3, "h": 4, "w": 5, "a": 6}
    assert uthmani_word_to_phonemes("قُلْ", vocab) == ["q", "u", "l"]

    # 2-word synthetic log_probs
    high, low = math.log(0.88), math.log(0.02)
    lp = [[low] * 7 for _ in range(8)]
    for t, idx in enumerate([1, 2, 3, 0, 4, 2, 5, 6]):
        lp[t][idx] = high

    res = align_ayah_words_from_log_probs(
        log_probs=lp,
        uthmani_words=["قُلْ", "هُوَ"],
        vocab=vocab,
        blank_id=0,
        frame_duration_sec=0.05,
        surah=112,
        ayah=1,
    )
    assert res["word_count"] == 2
    assert len(res["short_vowel_durations_sec"]) >= 2
