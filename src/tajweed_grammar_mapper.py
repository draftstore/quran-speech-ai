from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

HARAKAAT_CHARS = set("\u064e\u064f\u0650\u064b\u064c\u064d\u0670")
TANWEEN_CHARS = set("\u064b\u064c\u064d")
SHADDAH_CHAR = "\u0651"
SUKUN_CHARS = set("\u0652\u06e1")
IQLAB_MARKS = set("\u06e2\u06ed")
NOON_CHAR = "\u0646"
MEEM_CHAR = "\u0645"
BA_CHAR = "\u0628"
QALQALAH_LETTERS = set("قطبجد")
IKHFA_LETTERS = set("تثجدذزسشصضطظفقك")
IDGHAM_GHUNNAH_LETTERS = set("ينمو")
IDGHAM_NO_GHUNNAH_LETTERS = set("لر")
HAMZA_CHARS = set("ءأإؤئ\u0621\u0674")
ARABIC_LETTER_RE = re.compile(r"[\u0621-\u064a\u0671-\u0673\u0670]")


@dataclass(frozen=True)
class TajweedSegmentRule:
    surah: int
    ayah: int
    word_index: int
    word_uthmani: str
    rule_id: str
    rule_name: str
    timing_basis: str
    expected_ratio_range: tuple[float, float]
    morph_tags: list[str]
    segmented_word: str | None = None
    notes: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["expected_ratio_range"] = list(self.expected_ratio_range)
        return payload


def parse_uthmani_verses(uthmani_path: Path, juz30_only: bool = True) -> dict[tuple[int, int], str]:
    """Parse Tanzil quran-uthmani.txt (surah|ayah|text) and strip prepended Bismillah on Ayah 1."""
    verses: dict[tuple[int, int], str] = {}
    bismillah_prefix: str | None = None

    for raw_line in uthmani_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        parts = line.split("|", 2)
        if len(parts) != 3:
            continue
        surah, ayah, verse_text = int(parts[0]), int(parts[1]), parts[2].strip()

        if surah == 1 and ayah == 1:
            bismillah_prefix = verse_text

        if juz30_only and not (78 <= surah <= 114):
            continue

        if (
            surah not in (1, 9)
            and ayah == 1
            and bismillah_prefix
            and verse_text.startswith(bismillah_prefix)
        ):
            verse_text = verse_text[len(bismillah_prefix) :].strip()

        verses[(surah, ayah)] = verse_text

    return verses


def load_masaq_index(
    masaq_path: Path | None, juz30_only: bool = True
) -> dict[tuple[int, int, int], dict[str, Any]]:
    if masaq_path is None or not masaq_path.exists():
        return {}
    rows = json.loads(masaq_path.read_text(encoding="utf-8"))
    index: dict[tuple[int, int, int], list[dict[str, Any]]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        surah, ayah, word_no = row.get("Sura_No"), row.get("Verse_No"), row.get("Word_No")
        if not (isinstance(surah, int) and isinstance(ayah, int) and isinstance(word_no, int)):
            continue
        if juz30_only and not (78 <= surah <= 114):
            continue
        index.setdefault((surah, ayah, word_no), []).append(row)

    merged: dict[tuple[int, int, int], dict[str, Any]] = {}
    for key, items in index.items():
        items.sort(key=lambda r: int(r.get("Morpheme_No", 0)))
        tags = [str(r["Morph_Tag"]) for r in items if r.get("Morph_Tag")]
        seg_parts = [str(r["Segmented_Word"]) for r in items if r.get("Segmented_Word")]
        merged[key] = {
            "morph_tags": tags,
            "segmented_word": "+".join(seg_parts) if seg_parts else None,
            "without_diacritics": items[0].get("Without_Diacritics"),
        }
    return merged


def _strip_diacritics(token: str) -> str:
    return "".join(ch for ch in token if ARABIC_LETTER_RE.match(ch))


def _base_letters(token: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for ch in token:
        if ARABIC_LETTER_RE.match(ch):
            pairs.append((ch, ""))
        elif pairs:
            prev_ch, marks = pairs[-1]
            pairs[-1] = (prev_ch, marks + ch)
    return pairs


def _is_sakin_or_bare(marks: str) -> bool:
    """In Uthmani script, Noon/Meem Sakin before Ikhfa/Idgham/Iqlab often appears bare (no vowel)."""
    has_vowel_or_shaddah = any(m in HARAKAAT_CHARS or m == SHADDAH_CHAR for m in marks)
    return (not has_vowel_or_shaddah) or any(m in SUKUN_CHARS for m in marks)


def classify_word_rules(
    surah: int,
    ayah: int,
    word_index: int,
    word_uthmani: str,
    next_word_uthmani: str | None = None,
    masaq_meta: dict[str, Any] | None = None,
) -> list[TajweedSegmentRule]:
    morph_tags = list((masaq_meta or {}).get("morph_tags") or [])
    segmented_word = (masaq_meta or {}).get("segmented_word")
    pairs = _base_letters(word_uthmani)
    next_pairs = _base_letters(next_word_uthmani) if next_word_uthmani else []

    rules: list[TajweedSegmentRule] = []

    def add_rule(
        rule_id: str,
        rule_name: str,
        ratio_range: tuple[float, float],
        notes: str,
    ) -> None:
        rules.append(
            TajweedSegmentRule(
                surah=surah,
                ayah=ayah,
                word_index=word_index,
                word_uthmani=word_uthmani,
                rule_id=rule_id,
                rule_name=rule_name,
                timing_basis="t_short_ratio",
                expected_ratio_range=ratio_range,
                morph_tags=morph_tags,
                segmented_word=segmented_word,
                notes=notes,
            )
        )

    for idx, (letter, marks) in enumerate(pairs):
        next_letter = (
            pairs[idx + 1][0]
            if idx + 1 < len(pairs)
            else (next_pairs[0][0] if next_pairs else None)
        )
        is_last = idx == len(pairs) - 1

        # 1. Ghunnah on Mushaddad Noon/Meem
        if letter in {NOON_CHAR, MEEM_CHAR} and SHADDAH_CHAR in marks:
            add_rule(
                "GHUNNAH_SHADDAH",
                "Ghunnah (Mushaddad Noon/Meem)",
                (1.6, 2.6),
                f"Sustained nasalization on mushaddad {letter} relative to t_short.",
            )

        # 2. Noon Sakin (intra-word & cross-word) or Tanween (word-end)
        has_tanween = is_last and any(m in TANWEEN_CHARS for m in marks)
        has_iqlab_mark = any(m in IQLAB_MARKS for m in marks)
        has_noon_sakin = letter == NOON_CHAR and _is_sakin_or_bare(marks)

        if has_iqlab_mark or ((has_tanween or has_noon_sakin) and next_letter == BA_CHAR):
            add_rule(
                "IQLAB",
                "Iqlab (Noon/Tanween -> Ba)",
                (1.6, 2.6),
                "Conversion to Meem sound with ghunnah before Ba.",
            )
        elif (has_tanween or has_noon_sakin) and next_letter:
            if is_last and next_letter in IDGHAM_GHUNNAH_LETTERS:
                add_rule(
                    "IDGHAM_GHUNNAH",
                    "Idgham with Ghunnah",
                    (1.6, 2.6),
                    f"Merging with ghunnah into '{next_letter}'.",
                )
            elif is_last and next_letter in IDGHAM_NO_GHUNNAH_LETTERS:
                add_rule(
                    "IDGHAM_NO_GHUNNAH",
                    "Idgham without Ghunnah",
                    (0.9, 1.5),
                    f"Merging without ghunnah into '{next_letter}'.",
                )
            elif next_letter in IKHFA_LETTERS:
                add_rule(
                    "IKHFA",
                    "Ikhfa (Concealed Nasalization)",
                    (1.6, 2.6),
                    f"Concealed nasalization before '{next_letter}'.",
                )

        # 3. Meem Sakinah (Ikhfa Shafawi & Idgham Shafawi)
        if letter == MEEM_CHAR and _is_sakin_or_bare(marks) and next_letter:
            if next_letter == BA_CHAR:
                add_rule(
                    "IKHFA_SHAFAWI",
                    "Ikhfa Shafawi (Meem Sakin -> Ba)",
                    (1.6, 2.6),
                    "Labial concealment with ghunnah before Ba.",
                )
            elif next_letter == MEEM_CHAR:
                add_rule(
                    "IDGHAM_SHAFAWI",
                    "Idgham Shafawi (Meem Sakin -> Meem)",
                    (1.6, 2.6),
                    "Labial merging with ghunnah into Meem.",
                )

        # 4. Qalqalah on Sakin/Waqf letters from قطبجد
        if letter in QALQALAH_LETTERS and (
            any(m in SUKUN_CHARS for m in marks) or (is_last and next_word_uthmani is None)
        ):
            add_rule(
                "QALQALAH",
                "Qalqalah (Echoing Stop)",
                (0.7, 1.4),
                f"Controlled bounce on Qalqalah letter '{letter}'.",
            )

        # 5. Madd Tabii vs Madd Far'i
        is_mad = False
        if letter == "\u0670":
            is_mad = True
        elif letter == "ا" and idx > 0 and "\u064e" in pairs[idx - 1][1]:
            is_mad = True
        elif (
            letter == "و" and _is_sakin_or_bare(marks) and idx > 0 and "\u064f" in pairs[idx - 1][1]
        ):
            is_mad = True
        elif (
            letter == "ي" and _is_sakin_or_bare(marks) and idx > 0 and "\u0650" in pairs[idx - 1][1]
        ):
            is_mad = True

        if is_mad:
            has_hamzah_next = False
            has_sukun_next = False
            if idx + 1 < len(pairs):
                n_let, n_marks = pairs[idx + 1]
                has_hamzah_next = n_let in HAMZA_CHARS
                has_sukun_next = any(m in SUKUN_CHARS for m in n_marks) or SHADDAH_CHAR in n_marks
            elif next_pairs:
                n_let, n_marks = next_pairs[0]
                has_hamzah_next = n_let in HAMZA_CHARS
                has_sukun_next = any(m in SUKUN_CHARS for m in n_marks) or SHADDAH_CHAR in n_marks

            if has_hamzah_next:
                add_rule(
                    "MADD_MUTTASIL_MUNFASIL",
                    "Madd with Hamzah (4-5 Harakaat)",
                    (3.5, 5.5),
                    "Lengthened Madd due to following Hamzah relative to t_short.",
                )
            elif has_sukun_next:
                add_rule(
                    "MADD_LAZIM_ARID",
                    "Madd before Sukun/Shaddah",
                    (3.5, 6.5),
                    "Extended Madd before Sukun/Shaddah relative to t_short.",
                )
            else:
                add_rule(
                    "MADD_TABII",
                    "Madd Tabii (Natural 2 Harakaat)",
                    (1.7, 2.4),
                    "Natural 2-count elongation relative to t_short.",
                )

    if not rules:
        add_rule(
            "HARAKAAT_BASE",
            "Standard Short Vowel / Harakaat Baseline",
            (0.75, 1.35),
            "Baseline short vowel cadence (1x t_short).",
        )

    return rules


def build_juz30_grammar_map(
    uthmani_path: Path,
    masaq_path: Path | None = None,
    juz30_only: bool = True,
) -> dict[str, Any]:
    verses = parse_uthmani_verses(uthmani_path, juz30_only=juz30_only)
    masaq_index = load_masaq_index(masaq_path, juz30_only=juz30_only)

    items: list[dict[str, Any]] = []
    rule_counts: dict[str, int] = {}

    for (surah, ayah), verse_text in sorted(verses.items()):
        raw_tokens = [tok for tok in verse_text.split() if _strip_diacritics(tok)]
        for idx, tok in enumerate(raw_tokens, start=1):
            next_tok = raw_tokens[idx] if idx < len(raw_tokens) else None
            word_rules = classify_word_rules(
                surah=surah,
                ayah=ayah,
                word_index=idx,
                word_uthmani=tok,
                next_word_uthmani=next_tok,
                masaq_meta=masaq_index.get((surah, ayah, idx)),
            )
            for r in word_rules:
                rule_counts[r.rule_id] = rule_counts.get(r.rule_id, 0) + 1
                items.append(r.to_dict())

    return {
        "schema_version": "1.1.0",
        "timing_policy": "t_short_relative_ratio",
        "uses_fixed_reciter_min_max_seconds": False,
        "juz30_only": juz30_only,
        "verse_count": len(verses),
        "masaq_words_indexed": len(masaq_index),
        "rule_counts": dict(sorted(rule_counts.items())),
        "rules": items,
    }
