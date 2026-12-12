from src.dynamic_ratio_evaluator import (
    ObservedSegment,
    estimate_reciter_t_short,
    evaluate_recitation_session,
)


def test_t_short_rejects_outliers_across_speeds() -> None:
    # Fast Hadr reciter (~0.06s) with one huge pause outlier (0.35s)
    fast_t = estimate_reciter_t_short([0.058, 0.061, 0.060, 0.059, 0.062, 0.350])
    assert 0.055 <= fast_t <= 0.065

    # Slow Tartil reciter (~0.15s)
    slow_t = estimate_reciter_t_short([0.145, 0.152, 0.148, 0.155, 0.150])
    assert 0.145 <= slow_t <= 0.155


def test_dynamic_session_passes_both_fast_and_slow_reciters() -> None:
    # 2-harakaat Madd Tabii (expected 1.7-2.4x t_short)
    fast_res = evaluate_recitation_session(
        segments=[ObservedSegment(78, 1, 1, "MADD_TABII", 0.12, (1.7, 2.4), 0.96, "عَمَّ")],
        short_vowel_durations_sec=[0.06, 0.06, 0.058, 0.062],
    )
    slow_res = evaluate_recitation_session(
        segments=[ObservedSegment(78, 1, 1, "MADD_TABII", 0.30, (1.7, 2.4), 0.95, "عَمَّ")],
        short_vowel_durations_sec=[0.15, 0.15, 0.148, 0.152],
    )
    assert fast_res["recitation_pace"] == "FAST_HADR"
    assert slow_res["recitation_pace"] == "SLOW_TARTIL"
    assert fast_res["segments"][0]["timing_status"] == "PASS"
    assert slow_res["segments"][0]["timing_status"] == "PASS"
    assert fast_res["session_score"] == 100.0
