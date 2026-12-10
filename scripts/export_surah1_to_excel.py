import json
from pathlib import Path
import pandas as pd

ROOT = Path(".")
MASTER_PATH = ROOT / "data" / "quran_unified_master.json"
EXCEL_PATH = ROOT / "artifacts" / "surah1_fatiha_review.xlsx"


def main() -> None:
    master = json.loads(MASTER_PATH.read_text(encoding="utf-8"))
    surah1_rows = [r for r in master.get("records", []) if int(r.get("surah", 0)) == 1]
    surah1_rows.sort(key=lambda r: int(r["ayah"]))

    formatted = []
    for r in surah1_rows:
        words = r.get("words_bn", [])
        formatted.append(
            {
                "id": r.get("id", f"1:{r['ayah']}"),
                "surah": int(r["surah"]),
                "ayah": int(r["ayah"]),
                "surah_name_ar": r.get("surah_name_ar", "سُورَةُ ٱلْفَاتِحَةِ"),
                "surah_name_en": r.get("surah_name_en", "Al-Faatiha"),
                "uthmani": r.get("uthmani", ""),
                "uccharon_bn": r.get("uccharon_bn", ""),
                "meaning_bn": r.get("meaning_bn", ""),
                "words_bn": " | ".join(words) if isinstance(words, list) else str(words or ""),
                "qari_url": r.get("qari_url", ""),
                "min_duration_sec": r.get("min_duration_sec", ""),
                "allow_mid_pause": r.get("allow_mid_pause", False),
                "breath_guide_bn": r.get("breath_guide_bn", ""),
            }
        )

    EXCEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(formatted)
    df.to_excel(EXCEL_PATH, index=False)
    print(f"Exported {len(formatted)} rows to {EXCEL_PATH}")


if __name__ == "__main__":
    main()
