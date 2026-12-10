import hashlib
import json
from pathlib import Path
import pandas as pd

ROOT = Path(".")
MASTER_PATH = ROOT / "data" / "quran_unified_master.json"
EXCEL_PATH = ROOT / "artifacts" / "surah1_fatiha_review.xlsx"
JSON_OUT_PATH = ROOT / "artifacts" / "surah1_from_excel.json"

SURAH1_CLEAN = {
    1: {
        "uccharon_bn": "বিসমিল্লাহির রহমানির রহীম",
        "meaning_bn": "পরম করুণাময় ও অসীম দয়ালু আল্লাহর নামে",
        "qari_durations_sec": {"min": 2.2, "max": 5.5},
    },
    2: {
        "uccharon_bn": "আলহামদুলিল্লাহি রব্বিল আলামিন",
        "meaning_bn": "সকল প্রশংসা আল্লাহর জন্য, যিনি বিশ্বজগতের রব",
        "qari_durations_sec": {"min": 2.5, "max": 6.0},
    },
    3: {
        "uccharon_bn": "আর রাহমানির রাহিম",
        "meaning_bn": "যিনি পরম করুণাময়, অসীম দয়ালু",
        "qari_durations_sec": {"min": 2.0, "max": 5.0},
    },
    4: {
        "uccharon_bn": "মালিকি ইয়াওমিদ্দিন",
        "meaning_bn": "যিনি বিচার দিনের মালিক",
        "qari_durations_sec": {"min": 1.8, "max": 4.5},
    },
    5: {
        "uccharon_bn": "ইয়্যাকা নাবুদু ওয়া ইয়্যাকা নাস্তাইন",
        "meaning_bn": "আমরা একমাত্র তোমারই ইবাদত করি এবং একমাত্র তোমারই সাহায্য প্রার্থনা করি",
        "qari_durations_sec": {"min": 2.8, "max": 6.5},
    },
    6: {
        "uccharon_bn": "ইহদিনাস সিরাতাল মুস্তাকিম",
        "meaning_bn": "আমাদেরকে সরল পথ দেখাও",
        "qari_durations_sec": {"min": 2.0, "max": 5.0},
    },
    7: {
        "uccharon_bn": "সিরাতাল্লাজিনা আনআমতা আলাইহিম গাইরিল মাগদুবি আলাইহিম ওয়ালাদ দল্লিন",
        "meaning_bn": "তাদের পথ, যাদেরকে তুমি অনুগ্রহ করেছ; তাদের নয়, যাদের প্রতি তোমার গজব পড়েছে এবং যারা পথভ্রষ্ট হয়েছে",
        "qari_durations_sec": {"min": 4.5, "max": 10.0},
    },
}


def main() -> None:
    master = json.loads(MASTER_PATH.read_text(encoding="utf-8"))
    records = master.get("records", [])

    for rec in records:
        rec.pop("bangla_pronunciation", None)
        sid = int(rec["surah"])
        ayah_no = int(rec["ayah"])
        rec["id"] = f"{sid}:{ayah_no}"
        if sid == 1 and ayah_no in SURAH1_CLEAN:
            patch = SURAH1_CLEAN[ayah_no]
            rec["surah_name_ar"] = "سُورَةُ ٱلْفَاتِحَةِ"
            rec["surah_name_en"] = "Al-Faatiha"
            rec["uccharon_bn"] = patch["uccharon_bn"]
            rec["meaning_bn"] = patch["meaning_bn"]
            rec.setdefault("tajweed_notes", [])
            rec["qari_durations_sec"] = patch["qari_durations_sec"]

    records.sort(key=lambda r: (int(r["surah"]), int(r["ayah"])))

    surahs_map: dict[str, list[dict]] = {}
    for r in records:
        s_key = str(int(r["surah"]))
        surahs_map.setdefault(s_key, []).append(r)

    master["records"] = records
    master["surahs"] = surahs_map
    master["total_ayahs"] = len(records)
    master["total_surahs"] = len(surahs_map)

    serialized = json.dumps(master, ensure_ascii=False, indent=2)
    MASTER_PATH.write_text(serialized, encoding="utf-8")

    s1_records = [r for r in records if int(r["surah"]) == 1]
    JSON_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_OUT_PATH.write_text(json.dumps(s1_records, ensure_ascii=False, indent=2), encoding="utf-8")

    excel_rows = []
    for r in s1_records:
        words = r.get("words_bn", [])
        dur = r.get("qari_durations_sec", {})
        excel_rows.append(
            {
                "id": r["id"],
                "surah": r["surah"],
                "ayah": r["ayah"],
                "surah_name_ar": r["surah_name_ar"],
                "surah_name_en": r["surah_name_en"],
                "uthmani": r["uthmani"],
                "uccharon_bn": r["uccharon_bn"],
                "meaning_bn": r["meaning_bn"],
                "words_bn": " | ".join(words) if isinstance(words, list) else str(words),
                "qari_url": r["qari_url"],
                "min_duration_sec": r["min_duration_sec"],
                "qari_min_sec": dur.get("min", ""),
                "qari_max_sec": dur.get("max", ""),
                "allow_mid_pause": r["allow_mid_pause"],
                "breath_guide_bn": r["breath_guide_bn"],
            }
        )
    pd.DataFrame(excel_rows).to_excel(EXCEL_PATH, index=False)

    sha256 = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    print(
        json.dumps(
            {
                "status": "PASS",
                "s1_count": len(s1_records),
                "total_records": len(records),
                "sha256": sha256,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
