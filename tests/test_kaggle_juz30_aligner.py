from pathlib import Path

from scripts.kaggle_juz30_aligner import (
    FrameToken,
    build_pipeline_payload,
    extract_segments_from_ctc_frames,
)
from src.juz30_coaching_pipeline import AlignedWordInput, Juz30CoachingPipeline


def test_ctc_onset_to_onset_and_word_grouping(tmp_path: Path) -> None:
    frames = [
        FrameToken("a", 0.95),
        FrameToken("[PAD]", 0.99, is_blank=True),
        FrameToken("[PAD]", 0.99, is_blank=True),
        FrameToken("|", 0.99),
        FrameToken("m", 0.90),
        FrameToken("a", 0.92),
        FrameToken("[PAD]", 0.99, is_blank=True),
        FrameToken("[PAD]", 0.99, is_blank=True),
        FrameToken("[PAD]", 0.99, is_blank=True),
        FrameToken("m", 0.93),
    ]
    extracted = extract_segments_from_ctc_frames(frames, frame_duration_sec=0.02)
    assert extracted["word_count"] == 2
    assert extracted["words"][0]["phonemes"] == "a"
    assert extracted["words"][1]["phonemes"] == "mam"
    assert extracted["short_vowel_durations_sec"] == [0.06, 0.08]

    payload = build_pipeline_payload(
        surah=78,
        ayah=1,
        word_segments=extracted["words"],
        short_vowel_durations_sec=[0.06, 0.06, 0.058, 0.062],
    )

    grammar_map = tmp_path / "juz30_grammar_map.json"
    grammar_map.write_text(
        """
        {
          "schema_version": "1.1.0",
          "rules": [
            {
              "surah": 78,
              "ayah": 1,
              "word_index": 1,
              "word_uthmani": "عَمَّ",
              "rule_id": "HARAKAAT_BASE",
              "expected_ratio_range": [0.75, 1.35]
            },
            {
              "surah": 78,
              "ayah": 1,
              "word_index": 2,
              "word_uthmani": "يَتَسَآءَلُونَ",
              "rule_id": "MADD_TABII",
              "expected_ratio_range": [1.7, 2.4]
            }
          ]
        }
        """,
        encoding="utf-8",
    )

    pipeline = Juz30CoachingPipeline(grammar_map)
    aligned_inputs = [AlignedWordInput(**w) for w in payload["aligned_words"]]
    report = pipeline.evaluate_aligned_recitation(
        aligned_words=aligned_inputs,
        short_vowel_durations_sec=payload["short_vowel_durations_sec"],
    )
    assert report["recitation_pace"] == "FAST_HADR"
    assert report["session_score"] == 100.0
