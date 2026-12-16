from src.coaching_feedback_mapper import (
    lpr_to_severity,
    lpr_to_tuner_needle,
    map_makhraj_to_coaching,
)


def test_severity_and_tuner_mapping() -> None:
    assert lpr_to_severity(-8.5) == "red"
    assert lpr_to_severity(-3.5) == "yellow"
    assert lpr_to_severity(-1.2) == "green"

    assert lpr_to_tuner_needle(0.0) == 1.0
    assert lpr_to_tuner_needle(-5.0) == 0.5
    assert lpr_to_tuner_needle(-12.0) == 0.0


def test_top2_priority_and_yellow_does_not_penalize_score() -> None:
    mock_gop = {
        "checked_phonemes": 10,
        "error_count": 3,
        "findings": [
            {"word_uthmani": "عَمَّ", "arabic_pair": "ع → ء", "lpr_margin": -3.1},
            {"word_uthmani": "يَذُوقُونَ", "arabic_pair": "ق → ك", "lpr_margin": -10.6},
            {"word_uthmani": "صَفًّا", "arabic_pair": "ص → س", "lpr_margin": -9.3},
        ],
    }
    res = map_makhraj_to_coaching(mock_gop, max_tips=2)

    assert res["overall_status"] == "red"
    assert res["red_errors"] == 2
    assert res["yellow_tips"] == 1
    assert res["score_pct"] == 80.0
    assert len(res["top_coaching_items"]) == 2
    assert res["top_coaching_items"][0]["word_uthmani"] == "يَذُوقُونَ"
    assert res["top_coaching_items"][0]["xray"]["zone"] == "uvula_tongue_root"
