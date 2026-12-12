from pathlib import Path

from src.juz30_coaching_pipeline import AlignedWordInput, Juz30CoachingPipeline


def test_coaching_pipeline_end_to_end_with_calibration(tmp_path: Path) -> None:
    grammar_map = tmp_path / "juz30_grammar_map.json"
    grammar_map.write_text(
        """
        {
          "schema_version": "1.1.0",
          "rules": [
            {
              "surah": 112,
              "ayah": 1,
              "word_index": 1,
              "word_uthmani": "قُلْ",
              "rule_id": "HARAKAAT_BASE",
              "expected_ratio_range": [0.75, 1.35]
            },
            {
              "surah": 78,
              "ayah": 1,
              "word_index": 1,
              "word_uthmani": "عَمَّ",
              "rule_id": "GHUNNAH_SHADDAH",
              "expected_ratio_range": [1.6, 2.6]
            }
          ]
        }
        """,
        encoding="utf-8",
    )

    calibration = tmp_path / "hujur_calibration.json"
    calibration.write_text(
        '{"schema_version": "1.0.0", "rule_ratio_overrides": {"GHUNNAH_SHADDAH": [1.8, 2.8]}}',
        encoding="utf-8",
    )

    pipeline = Juz30CoachingPipeline(grammar_map, calibration)
    report = pipeline.evaluate_aligned_recitation(
        aligned_words=[
            AlignedWordInput(
                surah=112, ayah=1, word_index=1, observed_duration_sec=0.10, makhraj_confidence=0.95
            ),
            AlignedWordInput(
                surah=78, ayah=1, word_index=1, observed_duration_sec=0.22, makhraj_confidence=0.92
            ),
        ],
        short_vowel_durations_sec=[0.098, 0.102, 0.100, 0.099],
    )

    assert report["calibration_active"] is True
    assert report["session_score"] == 100.0
    assert report["segments"][1]["expected_ratio_range"] == [1.8, 2.8]
    assert len(report["coaching_priority"]) == 2
