"""Commercial-grade Sequential Playwright Crawler for Bengali-Only Quran Data (Juz 1-30)."""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright

BENGALI_RE = re.compile(r"[\u0980-\u09FF]")
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
LATIN_ONLY_RE = re.compile(r"^[A-Za-z0-9\s\.,\?\!\'\"\-=:;\(\)\[\]]+$")

HEADER_NOISE_RE = re.compile(
    r"(Meaning:|Total Ayats:|Total Ruku:|Sijda:|Para:|According to Najil:|Released in Mecca|Released in Medina|Uccharon|Ayat & Ortho|English Meaning)",
    flags=re.I,
)

JUZ30_EXPECTED_AYAHS: dict[int, int] = {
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

JUZ30_SLUGS: dict[int, str] = {
    78: "an-naba.html",
    79: "an-naziat.html",
    80: "abasa.html",
    81: "at-takwir.html",
    82: "al-infitar.html",
    83: "al-mutaffifin.html",
    84: "al-inshiqaq.html",
    85: "al-buruj.html",
    86: "at-tariq.html",
    87: "al-ala.html",
    88: "al-ghashiyah.html",
    89: "al-fajr.html",
    90: "al-balad.html",
    91: "ash-shams.html",
    92: "al-layl.html",
    93: "ad-duha.html",
    94: "ash-sharh.html",
    95: "at-tin.html",
    96: "al-alaq.html",
    97: "al-qadr.html",
    98: "al-bayyinah.html",
    99: "az-zalzalah.html",
    100: "al-adiyat.html",
    101: "al-qariah.html",
    102: "at-takathur.html",
    103: "al-asr.html",
    104: "al-humazah.html",
    105: "al-fil.html",
    106: "quraysh.html",
    107: "al-maun.html",
    108: "al-kawthar.html",
    109: "al-kafirun.html",
    110: "an-nasr.html",
    111: "al-masad.html",
    112: "al-ikhlas.html",
    113: "al-falaq.html",
    114: "an-nas.html",
}

JUZ_TO_SURAHS: dict[int, tuple[int, int]] = {
    1: (1, 2),
    2: (2, 2),
    3: (2, 3),
    4: (3, 4),
    5: (4, 4),
    6: (4, 5),
    7: (5, 6),
    8: (6, 7),
    9: (7, 8),
    10: (8, 9),
    11: (9, 11),
    12: (11, 12),
    13: (12, 14),
    14: (15, 16),
    15: (17, 18),
    16: (18, 20),
    17: (21, 22),
    18: (23, 25),
    19: (25, 27),
    20: (27, 29),
    21: (29, 33),
    22: (33, 36),
    23: (36, 39),
    24: (39, 41),
    25: (41, 45),
    26: (46, 51),
    27: (51, 57),
    28: (58, 66),
    29: (67, 77),
    30: (78, 114),
}


def is_strictly_bengali(text: str) -> bool:
    """Return True ONLY if text contains Bengali script and NO Arabic or pure English."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return False
    if ARABIC_RE.search(cleaned):
        return False
    if LATIN_ONLY_RE.match(cleaned):
        return False
    if HEADER_NOISE_RE.search(cleaned):
        return False
    return bool(BENGALI_RE.search(cleaned))


def _is_banner_line(text: str, surah_no: int) -> bool:
    """Filter out surah header lines such as '78 An-Naba ??-????' or standalone '??-????'."""
    t = re.sub(r"\s+", " ", text).strip()
    if re.match(rf"^\b{surah_no}\b", t):
        return True
    # Standalone short title without ayah punctuation (., ?, !, ?, ,)
    if len(t) <= 22 and not re.search(r"[?\?!\.,]", t):
        return True
    return False


def parse_bengali_only_from_html(
    html: str, surah_no: int, expected_ayahs: int = 999
) -> list[dict[str, Any]]:
    """Extract strictly Bengali pronunciation & meaning pairs from page DOM."""
    soup = BeautifulSoup(html, "html.parser")
    bengali_lines: list[str] = []

    for el in soup.find_all(["td", "div", "p", "span"]):
        if el.find(["td", "tr", "table"]):
            continue
        txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
        if not is_strictly_bengali(txt):
            continue
        if _is_banner_line(txt, surah_no):
            continue
        if not bengali_lines or bengali_lines[-1] != txt:
            bengali_lines.append(txt)

    rows: list[dict[str, Any]] = []
    ayah_idx = 1
    i = 0
    while i + 1 < len(bengali_lines) and ayah_idx <= expected_ayahs:
        uccharon = bengali_lines[i]
        meaning = bengali_lines[i + 1]
        rows.append(
            {
                "surah": surah_no,
                "ayah": ayah_idx,
                "uccharon_bn": uccharon,
                "meaning_bn": meaning,
            }
        )
        ayah_idx += 1
        i += 2

    return rows


def discover_surah_urls(
    page: Any, start_surah: int, end_surah: int, base_url: str = "https://www.alqurans.com/"
) -> dict[int, str]:
    """Discover surah HTML links from homepage/index, falling back to Juz 30 canonical slugs."""
    urls: dict[int, str] = {}
    for s in range(start_surah, end_surah + 1):
        if s in JUZ30_SLUGS:
            urls[s] = urljoin(base_url, JUZ30_SLUGS[s])

    try:
        page.goto(base_url, wait_until="domcontentloaded", timeout=25000)
        links = page.eval_on_selector_all(
            "a[href]",
            "els => els.map(e => ({href: e.getAttribute('href'), text: (e.innerText || '').trim()}))",
        )
        for item in links:
            href = str(item.get("href") or "")
            text = str(item.get("text") or "")
            if not href.endswith(".html"):
                continue
            m = re.search(r"\b(\d{1,3})\b", text)
            if m:
                surah_num = int(m.group(1))
                if start_surah <= surah_num <= end_surah and surah_num not in urls:
                    urls[surah_num] = urljoin(base_url, href)
    except Exception:
        pass
    return urls


def export_to_excel(all_rows: list[dict[str, Any]], excel_path: Path) -> None:
    """Write clean Bengali-only dataset to Excel workbook."""
    excel_path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Bengali_Dataset"
    ws.append(["surah", "ayah", "uccharon_bn", "meaning_bn"])
    for r in all_rows:
        ws.append([r["surah"], r["ayah"], r["uccharon_bn"], r["meaning_bn"]])
    wb.save(excel_path)


def export_excel_to_json(excel_path: Path, json_path: Path) -> None:
    """Convert verified Excel workbook into structured production JSON."""
    wb = load_workbook(excel_path, read_only=True)
    ws = wb.active
    surahs: dict[str, list[dict[str, Any]]] = {}
    total = 0
    for idx, row in enumerate(ws.iter_rows(values_only=True)):
        if idx == 0 or not row or row[0] is None:
            continue
        surah_no = int(row[0])
        ayah_no = int(row[1])
        uccharon_bn = str(row[2] or "").strip()
        meaning_bn = str(row[3] or "").strip()
        surahs.setdefault(str(surah_no), []).append(
            {
                "ayah": ayah_no,
                "uccharon_bn": uccharon_bn,
                "meaning_bn": meaning_bn,
            }
        )
        total += 1

    payload = {
        "language": "bn",
        "total_ayahs": total,
        "surahs": surahs,
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def crawl_sequential(
    start_surah: int = 78,
    end_surah: int = 114,
    delay_sec: float = 0.8,
    checkpoint_path: Path = Path("artifacts/juz30_bn_checkpoint.json"),
    excel_path: Path = Path("artifacts/juz30_bengali_only.xlsx"),
) -> None:
    checkpoint: dict[str, list[dict[str, Any]]] = {}
    if checkpoint_path.exists():
        checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) QuranAI-Crawler/1.0"
        )
        context.route(
            "**/*",
            lambda route: (
                route.abort()
                if route.request.resource_type in {"image", "media", "font", "stylesheet"}
                else route.continue_()
            ),
        )
        page = context.new_page()
        surah_urls = discover_surah_urls(page, start_surah, end_surah)

        for surah_no in range(start_surah, end_surah + 1):
            key = str(surah_no)
            expected = JUZ30_EXPECTED_AYAHS.get(surah_no, 999)
            if key in checkpoint and len(checkpoint[key]) == expected and expected != 999:
                print(f"[SKIP] Surah {surah_no} already verified ({expected}/{expected} ayahs)")
                continue

            url = surah_urls.get(surah_no)
            if not url:
                print(f"[WARN] Surah {surah_no} URL not discovered yet; skipping")
                continue

            print(f"[FETCH] Surah {surah_no} -> {url}")
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            html = page.content()
            rows = parse_bengali_only_from_html(html, surah_no=surah_no, expected_ayahs=expected)
            checkpoint[key] = rows

            checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            checkpoint_path.write_text(
                json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            label = f"{len(rows)}/{expected}" if expected != 999 else f"{len(rows)}"
            print(f"[OK] Surah {surah_no}: extracted {label} Bengali ayahs")
            time.sleep(delay_sec)

        browser.close()

    flat_rows: list[dict[str, Any]] = []
    for s in range(start_surah, end_surah + 1):
        flat_rows.extend(checkpoint.get(str(s), []))

    export_to_excel(flat_rows, excel_path)
    print(f"Saved Excel output: {excel_path} (total rows: {len(flat_rows)})")


def _resolve_surah_bounds(args: argparse.Namespace) -> tuple[int, int]:
    if args.juz is not None:
        return JUZ_TO_SURAHS[args.juz]
    if args.juz_start is not None and args.juz_end is not None:
        s_start = JUZ_TO_SURAHS[args.juz_start][0]
        s_end = JUZ_TO_SURAHS[args.juz_end][1]
        return (s_start, s_end)
    return (args.start, args.end)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sequential Bengali-only crawler for Juz 1-30.")
    parser.add_argument("--start", type=int, default=78)
    parser.add_argument("--end", type=int, default=114)
    parser.add_argument("--juz", type=int, choices=range(1, 31), default=None)
    parser.add_argument("--juz-start", type=int, choices=range(1, 31), default=None)
    parser.add_argument("--juz-end", type=int, choices=range(1, 31), default=None)
    parser.add_argument("--delay", type=float, default=0.8)
    parser.add_argument("--to-json", action="store_true", help="Convert Excel output to JSON.")
    args = parser.parse_args()

    excel_path = Path("artifacts/juz30_bengali_only.xlsx")
    json_path = Path("artifacts/juz30_bengali_only.json")

    if args.to_json:
        export_excel_to_json(excel_path, json_path)
        print(f"Converted {excel_path} -> {json_path}")
        return

    s_start, s_end = _resolve_surah_bounds(args)
    crawl_sequential(
        start_surah=s_start, end_surah=s_end, delay_sec=args.delay, excel_path=excel_path
    )


if __name__ == "__main__":
    main()
