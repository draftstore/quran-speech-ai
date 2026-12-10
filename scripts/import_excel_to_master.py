import hashlib
import json
import re
from pathlib import Path
import pandas as pd

ROOT = Path(".")
EXCEL_PATH = ROOT / "artifacts" / "surah1_fatiha_review.xlsx"
JSON_OUT_PATH = ROOT / "artifacts" / "surah1_from_excel.json"
MASTER_PATH = ROOT / "data" / "quran_unified_master.json"


def clean_str(val) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return re.sub(r"\s+", " ", str(val)).strip()


def parse_bool(val, default: bool = False) -> bool:
    if isinstance(val, bool):
        return val
    s = clean_str(val).lower()
    if s in {"true", "1", "yes"}:
        return True
    if s in {"false", "0", "no"}:
        return False
    return default


def parse_float(val, default: float = 2.0) -> float:
    try:
        if val is None or (isinstance(val, float) and pd.isna(val)) or clean_str(val) == "":
            return default
        return float(val)
    except Exception:
        return default


def main() -> None:
    if not EXCEL_PATH.exists():
        raise FileNotFoundError(f"Excel file not found: {EXCEL_PATH}")

    df = pd.read_excel(EXCEL_PATH)
    master = json.loads(MASTER_PATH.read_text(encoding="utf-8"))
    existing_records = master.get("records", [])

    existing_by_id = {
        clean_str(r.get("id")) or f"{int(r['surah'])}:{int(r['ayah'])}": dict(r)
        for r in existing_records
    }

    excel_converted: list[dict] = []
    for _, row in df.iterrows():
        surah_no = int(row["surah"])
        ayah_no = int(row["ayah"])
        rec_id = f"{surah_no}:{ayah_no}"
        base = dict(existing_by_id.get(rec_id, {}))
        base.pop("bangla_pronunciation", None)

        raw_words = clean_str(row.get("words_bn", ""))
        words_list = (
            [w.strip() for w in raw_words.split("|") if w.strip()]
            if raw_words
            else base.get("words_bn", [])
        )

        rec = {
            **base,
            "surah": surah_no,
            "ayah": ayah_no,
            "surah_name_ar": clean_str(row.get("surah_name_ar"))
            or base.get("surah_name_ar", "سُورَةُ ٱلْفَاتِحَةِ"),
            "surah_name_en": clean_str(row.get("surah_name_en"))
            or base.get("surah_name_en", "Al-Faatiha"),
            "uthmani": clean_str(row.get("uthmani")) or base.get("uthmani", ""),
            "words_bn": words_list,
            "qari_url": clean_str(row.get("qari_url")) or base.get("qari_url", ""),
            "min_duration_sec": parse_float(
                row.get("min_duration_sec"), base.get("min_duration_sec", 2.0)
            ),
            "allow_mid_pause": parse_bool(
                row.get("allow_mid_pause"), base.get("allow_mid_pause", False)
            ),
            "breath_guide_bn": clean_str(row.get("breath_guide_bn"))
            or base.get("breath_guide_bn", ""),
            "id": rec_id,
            "uccharon_bn": clean_str(row.get("uccharon_bn")),
            "meaning_bn": clean_str(row.get("meaning_bn")),
        }
        excel_converted.append(rec)

    JSON_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_OUT_PATH.write_text(
        json.dumps(excel_converted, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    updated_ids = {item["id"] for item in excel_converted}
    remaining = [
        r
        for r in existing_records
        if (clean_str(r.get("id")) or f"{int(r['surah'])}:{int(r['ayah'])}") not in updated_ids
    ]
    for r in remaining:
        r.pop("bangla_pronunciation", None)
        r["id"] = f"{int(r['surah'])}:{int(r['ayah'])}"

    merged = excel_converted + remaining
    merged.sort(key=lambda r: (int(r["surah"]), int(r["ayah"])))

    surahs_map: dict[str, list[dict]] = {}
    for r in merged:
        s_key = str(int(r["surah"]))
        surahs_map.setdefault(s_key, []).append(r)

    master["records"] = merged
    master["surahs"] = surahs_map
    master["total_ayahs"] = len(merged)
    master["total_surahs"] = len(surahs_map)

    serialized = json.dumps(master, ensure_ascii=False, indent=2)
    MASTER_PATH.write_text(serialized, encoding="utf-8")

    sha256 = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    print(
        json.dumps(
            {
                "status": "PASS",
                "json_saved_to": str(JSON_OUT_PATH),
                "updated_from_excel": len(excel_converted),
                "total_records": len(merged),
                "sha256": sha256,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
