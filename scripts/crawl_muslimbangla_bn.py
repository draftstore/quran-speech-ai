"""Commercial-grade Sequential Playwright Crawler for MuslimBangla.com (Strictly Bengali Only, Juz 1-30)."""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright

BENGALI_RE = re.compile(r"[\u0980-\u09FF]")
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")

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

UCCHARON_SELECTOR = "div.text-lg.text-justify.text-gray-600.italic"
MEANING_SELECTOR = "div.text-justify.leading-relaxed.text-gray-700"


def _clean_bn(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if not cleaned or ARABIC_RE.search(cleaned) or not BENGALI_RE.search(cleaned):
        return ""
    return cleaned


def extract_surah_from_page(page: Any, surah_no: int) -> list[dict[str, Any]]:
    """Wait for ayah DOM elements and extract strictly Bengali pronunciation & meaning."""
    page.wait_for_selector(MEANING_SELECTOR, timeout=25000)

    uccharon_list = page.eval_on_selector_all(
        UCCHARON_SELECTOR, "els => els.map(e => (e.innerText || '').trim())"
    )
    meaning_list = page.eval_on_selector_all(
        MEANING_SELECTOR, "els => els.map(e => (e.innerText || '').trim())"
    )

    uccharon_clean = [_clean_bn(x) for x in uccharon_list if _clean_bn(x)]
    meaning_clean = [_clean_bn(x) for x in meaning_list if _clean_bn(x)]

    count = min(len(uccharon_clean), len(meaning_clean))
    rows: list[dict[str, Any]] = []
    for idx in range(count):
        rows.append(
            {
                "surah": surah_no,
                "ayah": idx + 1,
                "uccharon_bn": uccharon_clean[idx],
                "meaning_bn": meaning_clean[idx],
            }
        )
    return rows


def export_to_excel(all_rows: list[dict[str, Any]], excel_path: Path) -> None:
    excel_path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Bengali_Dataset"
    ws.append(["surah", "ayah", "uccharon_bn", "meaning_bn"])
    for r in all_rows:
        ws.append([r["surah"], r["ayah"], r["uccharon_bn"], r["meaning_bn"]])
    wb.save(excel_path)


def export_excel_to_json(excel_path: Path, json_path: Path) -> None:
    wb = load_workbook(excel_path, read_only=True)
    ws = wb.active
    surahs: dict[str, list[dict[str, Any]]] = {}
    total = 0
    for idx, row in enumerate(ws.iter_rows(values_only=True)):
        if idx == 0 or not row or row[0] is None:
            continue
        surah_no = int(row[0])
        surahs.setdefault(str(surah_no), []).append(
            {
                "ayah": int(row[1]),
                "uccharon_bn": str(row[2] or "").strip(),
                "meaning_bn": str(row[3] or "").strip(),
            }
        )
        total += 1

    payload = {
        "source": "muslimbangla.com",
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
    checkpoint_path: Path = Path("artifacts/muslimbangla_bn_checkpoint.json"),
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
                if route.request.resource_type in {"image", "media", "font"}
                else route.continue_()
            ),
        )
        page = context.new_page()

        for surah_no in range(start_surah, end_surah + 1):
            key = str(surah_no)
            expected = JUZ30_EXPECTED_AYAHS.get(surah_no)
            if key in checkpoint and (expected is None or len(checkpoint[key]) == expected):
                print(f"[SKIP] Surah {surah_no} already cached ({len(checkpoint[key])} ayahs)")
                continue

            url = f"https://muslimbangla.com/quran/sura/{surah_no}"
            print(f"[FETCH] Surah {surah_no} -> {url}")
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            rows = extract_surah_from_page(page, surah_no)
            checkpoint[key] = rows

            checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            checkpoint_path.write_text(
                json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            label = f"{len(rows)}/{expected}" if expected else f"{len(rows)}"
            print(f"[OK] Surah {surah_no}: extracted {label} Bengali ayahs")
            time.sleep(delay_sec)

        browser.close()

    flat_rows: list[dict[str, Any]] = []
    for s in range(start_surah, end_surah + 1):
        flat_rows.extend(checkpoint.get(str(s), []))

    export_to_excel(flat_rows, excel_path)
    print(f"Saved Excel output: {excel_path} (total rows: {len(flat_rows)})")


def _resolve_bounds(args: argparse.Namespace) -> tuple[int, int]:
    if args.juz is not None:
        return JUZ_TO_SURAHS[args.juz]
    if args.juz_start is not None and args.juz_end is not None:
        return (JUZ_TO_SURAHS[args.juz_start][0], JUZ_TO_SURAHS[args.juz_end][1])
    return (args.start, args.end)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sequential Bengali-only crawler for MuslimBangla (Juz 1-30)."
    )
    parser.add_argument("--start", type=int, default=78)
    parser.add_argument("--end", type=int, default=114)
    parser.add_argument("--juz", type=int, choices=range(1, 31), default=None)
    parser.add_argument("--juz-start", type=int, choices=range(1, 31), default=None)
    parser.add_argument("--juz-end", type=int, choices=range(1, 31), default=None)
    parser.add_argument("--delay", type=float, default=0.8)
    parser.add_argument("--to-json", action="store_true")
    args = parser.parse_args()

    excel_path = Path("artifacts/juz30_bengali_only.xlsx")
    json_path = Path("artifacts/juz30_bengali_only.json")

    if args.to_json:
        export_excel_to_json(excel_path, json_path)
        print(f"Converted {excel_path} -> {json_path}")
        return

    s_start, s_end = _resolve_bounds(args)
    crawl_sequential(
        start_surah=s_start, end_surah=s_end, delay_sec=args.delay, excel_path=excel_path
    )


if __name__ == "__main__":
    main()
