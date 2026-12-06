from src.recitation_evaluator import (
    _normalize_harakat_comparable,
    detect_word_and_harakat_errors,
    normalize_arabic,
)


def test_uthmani_alif_wasla_and_layla_comparison():
    uthmani_word = "\u0671\u0644\u0651\u064e\u064a\u0652\u0644\u064e"
    imla_word = "\u0627\u0644\u0644\u0651\u064e\u064a\u0652\u0644\u064e"

    assert normalize_arabic(uthmani_word) == normalize_arabic(imla_word)
    assert _normalize_harakat_comparable(uthmani_word) == _normalize_harakat_comparable(imla_word)

    missing, wrong, extra, harakat, order_err = detect_word_and_harakat_errors(
        uthmani_word, imla_word
    )
    assert missing == []
    assert wrong == []
    assert extra == []
    assert harakat == []
    assert order_err is False


def test_empty_asr_transcript_stays_empty_normalized():
    assert normalize_arabic("") == ""
    assert _normalize_harakat_comparable("") == ""
