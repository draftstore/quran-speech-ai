from pathlib import Path
from src.tajweed_grammar_mapper import build_juz30_grammar_map, parse_uthmani_verses


def test_skips_comment_and_copyright_lines(tmp_path: Path) -> None:
    sample_uthmani = tmp_path / "quran-uthmani.txt"
    sample_uthmani.write_text(
        "# Header comment\n"
        "78|1|عَمَّ يَتَسَآءَلُونَ\n"
        "114|6|مِنَ ٱلْجِنَّةِ وَٱلنَّاسِ\n"
        "# PLEASE DO NOT REMOVE OR CHANGE THIS COPYRIGHT BLOCK\n",
        encoding="utf-8",
    )
    verses = parse_uthmani_verses(sample_uthmani, juz30_only=True)
    assert (78, 1) in verses
    assert (114, 6) in verses
    assert len(verses) == 2


def test_build_grammar_map_uses_t_short_ratio(tmp_path: Path) -> None:
    sample_uthmani = tmp_path / "quran-uthmani.txt"
    sample_uthmani.write_text(
        "112|1|قُلْ هُوَ ٱللَّهُ أَحَدٌ\n",
        encoding="utf-8",
    )
    masaq = tmp_path / "MASAQ.json"
    masaq.write_text(
        '[{"Sura_No": 112, "Verse_No": 1, "Word_No": 1, "Morpheme_No": 1, '
        '"Morph_Tag": "IV", "Segmented_Word": "قُلْ", "Without_Diacritics": "قل"}]',
        encoding="utf-8",
    )
    result = build_juz30_grammar_map(sample_uthmani, masaq, juz30_only=True)
    assert result["timing_policy"] == "t_short_relative_ratio"
    assert result["uses_fixed_reciter_min_max_seconds"] is False
    assert result["verse_count"] == 1
    assert len(result["rules"]) >= 1
    assert result["rules"][0]["morph_tags"] == ["IV"]
