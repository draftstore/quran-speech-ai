"""Structured Quran rule repository for Surah 1 + Juz 30 (Surahs 78-114) + Multi-Qari & Scholar overrides."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from scripts.run_fatiha_coach import load_fatiha_rules

DEFAULT_QARI_ID = "husary"

QARI_REGISTRY: Dict[str, Dict[str, str]] = {
    "husary": {
        "id": "husary",
        "name": "Sheikh Mahmoud Khalil Al-Husary",
        "name_bn": "Shaikh Al-Husary (Slow / Tajweed)",
        "style": "Slow & Clear (Tartil Baseline)",
        "folder": "Husary_128kbps",
    },
    "alafasy": {
        "id": "alafasy",
        "name": "Sheikh Mishary Rashid Alafasy",
        "name_bn": "Shaikh Mishary Alafasy (Medium)",
        "style": "Medium & Balanced",
        "folder": "Alafasy_128kbps",
    },
    "sudais": {
        "id": "sudais",
        "name": "Sheikh Abdur-Rahman As-Sudais",
        "name_bn": "Shaikh As-Sudais (Moderate-Fast)",
        "style": "Moderate-Fast",
        "folder": "Abdurrahmaan_As-Sudais_192kbps",
    },
    "dosari": {
        "id": "dosari",
        "name": "Sheikh Yasser Al-Dosari",
        "name_bn": "Shaikh Yasser Al-Dosari (Melodic)",
        "style": "Expressive & Melodic",
        "folder": "Yasser_Ad-Dussary_128kbps",
    },
}

JUZ30_CANONICAL_AYAH_COUNTS: Dict[int, int] = {
    78: 40,
    79: 46,
    80: 42,
    81: 29,
    82: 19,
    83: 36,
    84: 25,
    85: 22,
    86: 17,
    87: 19,
    88: 26,
    89: 30,
    90: 20,
    91: 15,
    92: 21,
    93: 11,
    94: 8,
    95: 8,
    96: 19,
    97: 5,
    98: 8,
    99: 8,
    100: 11,
    101: 11,
    102: 8,
    103: 3,
    104: 9,
    105: 5,
    106: 4,
    107: 7,
    108: 3,
    109: 6,
    110: 3,
    111: 5,
    112: 4,
    113: 5,
    114: 6,
}

_BASMALAH_PREFIX_RE = re.compile(
    r"^\ufeff?\s*"
    r"\u0628\u0650\u0633\u0652\u0645\u0650\s+"
    r"[\u0671\u0627]\u0644\u0644[\u0651\u064e]{1,2}\u0647\u0650\s+"
    r"[\u0671\u0627]\u0644\u0631[\u0651\u064e]{1,2}\u062d\u0652\u0645\u064e[\u0670\u0640]?\u0646\u0650\s+"
    r"[\u0671\u0627]\u0644\u0631[\u0651\u064e]{1,2}\u062d\u0650\u064a\u0645\u0650\s+"
)


def get_qari_url(surah_id: int, ayah_id: int, qari_id: str = DEFAULT_QARI_ID) -> str:
    """Return EveryAyah MP3 URL for a given Surah, Ayah, and Qari."""
    key = (qari_id or DEFAULT_QARI_ID).strip().lower()
    if key not in QARI_REGISTRY:
        valid = ", ".join(sorted(QARI_REGISTRY.keys()))
        raise ValueError(f"Unsupported qari '{qari_id}'. Choose from: {valid}")
    folder = QARI_REGISTRY[key]["folder"]
    return f"https://everyayah.com/data/{folder}/{surah_id:03d}{ayah_id:03d}.mp3"


def list_qaris() -> List[Dict[str, Any]]:
    """Return supported Qaris with a 3-second Bismillah preview URL."""
    result: List[Dict[str, Any]] = []
    for qid, info in QARI_REGISTRY.items():
        entry = dict(info)
        entry["preview_url"] = get_qari_url(1, 1, qid)
        result.append(entry)
    return result


def strip_embedded_basmalah(surah_id: int, ayah_id: int, uthmani_text: str) -> str:
    """Remove prepended Basmalah from Ayah 1 of non-Fatihah surahs when API embeds it."""
    text = uthmani_text.strip()
    if surah_id != 1 and ayah_id == 1:
        cleaned = _BASMALAH_PREFIX_RE.sub("", text, count=1).strip()
        if cleaned:
            return cleaned
    return text


def build_ayah_rule(
    surah_id: int,
    ayah_id: int,
    uthmani: str,
    surah_name_ar: str = "",
    surah_name_en: str = "",
    qari_id: str = DEFAULT_QARI_ID,
) -> Dict[str, Any]:
    """Construct a standardized rule object for any Surah/Ayah."""
    clean_text = strip_embedded_basmalah(surah_id, ayah_id, uthmani)
    words = [w for w in clean_text.split() if w]
    est_min_dur = round(max(1.2, len(words) * 0.45), 2)
    return {
        "surah": surah_id,
        "ayah": ayah_id,
        "surah_name_ar": surah_name_ar,
        "surah_name_en": surah_name_en,
        "uthmani": clean_text,
        "uccharon_bn": "",
        "words_bn": words,
        "qari_id": qari_id,
        "qari_url": get_qari_url(surah_id, ayah_id, qari_id),
        "min_duration_sec": est_min_dur,
        "allow_mid_pause": len(words) >= 8,
        "breath_guide_bn": "",
        "tajweed_notes": [],
    }


def apply_scholar_overrides(
    rules_by_surah: Dict[int, List[Dict[str, Any]]],
    overrides: Dict[str, Dict[str, Any]],
) -> Dict[int, List[Dict[str, Any]]]:
    """Merge scholar review overrides keyed by 'surah:ayah' (e.g. '112:1')."""
    if not overrides:
        return rules_by_surah
    for key, patch in overrides.items():
        if ":" not in key or not isinstance(patch, dict):
            continue
        s_str, a_str = key.split(":", 1)
        if not (s_str.isdigit() and a_str.isdigit()):
            continue
        surah_id, ayah_id = int(s_str), int(a_str)
        surah_rules = rules_by_surah.get(surah_id)
        if not surah_rules:
            continue
        for rule in surah_rules:
            if int(rule.get("ayah", 0)) == ayah_id:
                rule.update(patch)
                break
    return rules_by_surah


class QuranRuleRepository:
    """In-memory repository for bundled Surahs (Surah 1 + Juz 30) and scholar overrides."""

    def __init__(
        self,
        juz30_path: Path = Path("data/quran_unified_master.json"),
        overrides_path: Path = Path("data/scholar_overrides.json"),
    ) -> None:
        self.juz30_path = juz30_path
        self.overrides_path = overrides_path
        self._surahs: Optional[Dict[int, List[Dict[str, Any]]]] = None
        self._metadata: Dict[int, Dict[str, Any]] = {}

    def reload(self) -> None:
        self._surahs = None
        self._metadata = {}
        self._ensure_loaded()

    def _ensure_loaded(self) -> None:
        if self._surahs is not None:
            return

        surahs: Dict[int, List[Dict[str, Any]]] = {}
        meta: Dict[int, Dict[str, Any]] = {}

        fatiha = load_fatiha_rules()
        surahs[1] = fatiha
        meta[1] = {
            "surah_id": 1,
            "name_ar": "\u0633\u064f\u0648\u0631\u064e\u0629\u064f \u0671\u0644\u0652\u0641\u064e\u0627\u062a\u0650\u062d\u064e\u0629\u0650",
            "name_en": "Al-Faatiha",
            "total_ayahs": len(fatiha),
            "juz": 1,
        }

        data_path = self.juz30_path
        if not data_path.exists() and data_path == Path("data/quran_unified_master.json"):
            data_path = Path("data/juz30_rules.json")

        if data_path.exists():
            raw = json.loads(data_path.read_text(encoding="utf-8"))
            if "records" in raw and isinstance(raw["records"], list):
                grouped: Dict[int, List[Dict[str, Any]]] = {}
                for rec in raw["records"]:
                    sid = int(rec["surah"])
                    grouped.setdefault(sid, []).append(rec)
                for sid, ayahs in grouped.items():
                    ayahs.sort(key=lambda r: int(r["ayah"]))
                    surahs[sid] = ayahs
                    first = ayahs[0] if ayahs else {}
                    meta[sid] = {
                        "surah_id": sid,
                        "name_ar": first.get("surah_name_ar", ""),
                        "name_en": first.get("surah_name_en", f"Surah {sid}"),
                        "total_ayahs": len(ayahs),
                        "juz": first.get("juz", 30 if sid >= 78 else 0),
                    }
            else:
                for s_key, ayahs in raw.get("surahs", {}).items():
                    sid = int(s_key)
                    surahs[sid] = ayahs
                    first = ayahs[0] if ayahs else {}
                    meta[sid] = {
                        "surah_id": sid,
                        "name_ar": first.get("surah_name_ar", ""),
                        "name_en": first.get("surah_name_en", f"Surah {sid}"),
                        "total_ayahs": len(ayahs),
                        "juz": first.get("juz", 30 if sid >= 78 else 0),
                    }

        if self.overrides_path.exists():
            ov = json.loads(self.overrides_path.read_text(encoding="utf-8"))
            apply_scholar_overrides(surahs, ov.get("overrides", {}))

        self._surahs = surahs
        self._metadata = meta

    def get_surah_rules(
        self,
        surah_id: int,
        qari_id: Optional[str] = None,
    ) -> Optional[List[Dict[str, Any]]]:
        self._ensure_loaded()
        assert self._surahs is not None
        rules = self._surahs.get(surah_id)
        if rules is None:
            return None
        if not qari_id:
            return rules
        active_qari = qari_id.strip().lower()
        return [
            {
                **r,
                "qari_id": active_qari,
                "qari_url": get_qari_url(surah_id, int(r.get("ayah", 1)), active_qari),
            }
            for r in rules
        ]

    def list_surahs(self) -> List[Dict[str, Any]]:
        self._ensure_loaded()
        return [self._metadata[sid] for sid in sorted(self._metadata.keys())]

    def is_juz30_complete(self) -> bool:
        self._ensure_loaded()
        assert self._surahs is not None
        return all(
            sid in self._surahs and len(self._surahs[sid]) == count
            for sid, count in JUZ30_CANONICAL_AYAH_COUNTS.items()
        )
