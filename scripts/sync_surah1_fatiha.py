import hashlib
import json
import re
from pathlib import Path
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

ROOT = Path(".")
MASTER_PATH = ROOT / "data" / "quran_unified_master.json"
FATIHA_CLEAN_PATH = ROOT / "artifacts" / "surah1_fatiha_bn.json"


def clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def fetch_surah1_verses() -> dict[int, dict[str, str]]:
    url = "https://muslimbangla.com/quran/sura/1"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)
        soup = BeautifulSoup(page.content(), "html.parser")
        browser.close()

    # Collect verse-like containers that contain Arabic text and Bengali script
    blocks = []
    for el in soup.find_all(["div", "article", "section", "li", "tr", "p"]):
        txt = clean_text(el.get_text(" | ", strip=True))
        if not txt or len(txt) < 15 or len(txt) > 2000:
            continue
        has_arabic = bool(re.search(r"[\u0600-\u06FF]", txt))
        has_bangla = bool(re.search(r"[\u0980-\u09FF]", txt))
        # Skip sidebar surah menu
        if "৭৪. আল মুদ্দাস্‌সির" in txt or ("১. আল ফাতিহা" in txt and "২. আল বাকারা" in txt):
            continue
        if has_arabic and has_bangla:
            blocks.append(txt)

    # Deduplicate while preserving order
    unique_blocks: list[str] = []
    seen = set()
    for b in blocks:
        if b not in seen:
            seen.add(b)
            unique_blocks.append(b)

    verses: dict[int, dict[str, str]] = {}
    ayah_idx = 0
    for b in unique_blocks:
        # Look for explicit ayah marker 1:1..1:7 or ayah number
        m = re.search(r"\b1\s*[:.]\s*([1-7])\b", b)
        if m:
            num = int(m.group(1))
        else:
            ayah_idx += 1
            if ayah_idx > 7:
                break
            num = ayah_idx

        parts = [clean_text(x) for x in b.split("|") if clean_text(x)]
        bn_parts = [
            pt
            for pt in parts
            if re.search(r"[\u0980-\u09FF]", pt) and not re.search(r"[\u0600-\u06FF]", pt)
        ]
        # Filter out pure labels
        filtered = [
            pt for pt in bn_parts if pt not in {"উচ্চারণ", "অনুবাদ", "অর্থ", "বাংলা উচ্চারণ", "বাংলা অনুবাদ"}
        ]

        uccharon = ""
        meaning = ""
        for i, pt in enumerate(parts):
            if "উচ্চারণ" in pt and i + 1 < len(parts):
                uccharon = parts[i + 1]
            if ("অনুবাদ" in pt or "অর্থ" in pt) and i + 1 < len(parts):
                meaning = parts[i + 1]

        if not uccharon and len(filtered) >= 1:
            uccharon = filtered[0]
        if not meaning and len(filtered) >= 2:
            meaning = filtered[-1]

        if num not in verses:
            verses[num] = {"uccharon_bn": uccharon, "meaning_bn": meaning}

    return verses


def main() -> None:
    master = json.loads(MASTER_PATH.read_text(encoding="utf-8"))
    records = master.get("records", [])
    web_verses = fetch_surah1_verses()

    for rec in records:
        if int(rec.get("surah", 0)) == 1:
            ayah_no = int(rec["ayah"])
            rec["surah_name_ar"] = "سُورَةُ ٱلْفَاتِحَةِ"
            rec["surah_name_en"] = "Al-Faatiha"
            rec["id"] = f"1:{ayah_no}"
            w = web_verses.get(ayah_no, {})
            if clean_text(w.get("uccharon_bn", "")):
                rec["uccharon_bn"] = clean_text(w["uccharon_bn"])
            if clean_text(w.get("meaning_bn", "")):
                rec["meaning_bn"] = clean_text(w["meaning_bn"])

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

    surah1_records = [r for r in records if int(r["surah"]) == 1]
    FATIHA_CLEAN_PATH.write_text(
        json.dumps(surah1_records, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    sha256 = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    print(
        json.dumps(
            {
                "status": "PASS",
                "detected_verses": list(web_verses.keys()),
                "surah_1_verses": [
                    {
                        "ayah": r["ayah"],
                        "uccharon_bn": r["uccharon_bn"],
                        "meaning_bn": r["meaning_bn"],
                    }
                    for r in surah1_records
                ],
                "sha256": sha256,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
