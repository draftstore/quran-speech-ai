from pathlib import Path

from fastapi.testclient import TestClient

from api.ai_bridge import app
from src.quran_data_loader import (
    JUZ30_CANONICAL_AYAH_COUNTS,
    QuranRuleRepository,
    apply_scholar_overrides,
    build_ayah_rule,
    strip_embedded_basmalah,
)

client = TestClient(app)

_BASMALAH = (
    "\u0628\u0650\u0633\u0652\u0645\u0650 "
    "\u0671\u0644\u0644\u0651\u064e\u0647\u0650 "
    "\u0671\u0644\u0631\u0651\u064e\u062d\u0652\u0645\u064e\u0670\u0646\u0650 "
    "\u0671\u0644\u0631\u0651\u064e\u062d\u0650\u064a\u0645\u0650"
)
_IKHLAS_1 = (
    "\u0642\u064f\u0644\u0652 "
    "\u0647\u064f\u0648\u064e "
    "\u0671\u0644\u0644\u0651\u064e\u0647\u064f "
    "\u0623\u064e\u062d\u064e\u062f\u064c"
)


def test_canonical_juz30_totals():
    assert len(JUZ30_CANONICAL_AYAH_COUNTS) == 37
    assert sum(JUZ30_CANONICAL_AYAH_COUNTS.values()) == 564


def test_strip_embedded_basmalah_on_non_fatiha():
    raw = f"{_BASMALAH} {_IKHLAS_1}"
    cleaned = strip_embedded_basmalah(112, 1, raw)
    assert cleaned == _IKHLAS_1
    assert strip_embedded_basmalah(1, 1, raw) == raw


def test_scholar_override_merges_cleanly():
    rules = {112: [build_ayah_rule(112, 1, _IKHLAS_1)]}
    apply_scholar_overrides(
        rules,
        {"112:1": {"min_duration_sec": 2.4, "tajweed_notes": ["Qalqalah on Dal"]}},
    )
    assert rules[112][0]["min_duration_sec"] == 2.4
    assert "Qalqalah on Dal" in rules[112][0]["tajweed_notes"]


def test_list_surahs_endpoint():
    res = client.get("/api/v1/surahs")
    assert res.status_code == 200
    body = res.json()
    assert body["total_surahs"] >= 1


def test_qari_registry_and_endpoint():
    res = client.get("/api/v1/qaris")
    assert res.status_code == 200
    body = res.json()
    qari_ids = {q["id"] for q in body["qaris"]}
    assert {"husary", "alafasy", "sudais", "dosari"}.issubset(qari_ids)

    surah_res = client.get("/api/v1/surah/112/ayahs?qari=dosari")
    if surah_res.status_code == 200:
        ayah1 = surah_res.json()["ayahs"][0]
        assert "Yasser_Ad-Dussary_128kbps/112001.mp3" in ayah1["qari_url"]

    bad_res = client.get("/api/v1/surah/1/ayahs?qari=unknown_qari")
    assert bad_res.status_code == 400


def test_juz30_dataset_integrity_when_present():
    juz30_file = Path("data/juz30_rules.json")
    if not juz30_file.exists():
        return
    repo = QuranRuleRepository(juz30_path=juz30_file)
    assert repo.is_juz30_complete() is True
    for sid, expected_count in JUZ30_CANONICAL_AYAH_COUNTS.items():
        ayahs = repo.get_surah_rules(sid)
        assert ayahs is not None
        assert len(ayahs) == expected_count
        assert all(a["uthmani"].strip() for a in ayahs)
