"""Commercial-grade Idempotent Dataset Mapper (Arabic Canonical + Bengali Localization).

Supports Juz 30 today and Juz 1-29 in the future with zero hardcoding via (surah, ayah) composite keys.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
BENGALI_RE = re.compile(r"[\u0980-\u09FF]")
TRAILING_BN_FOOTNOTE_RE = re.compile(r"\s*[?-?]+\s*$")


def normalize_text(text: str, clean_footnotes: bool = False) -> str:
    cleaned = unicodedata.normalize("NFC", re.sub(r"\s+", " ", str(text or "")).strip())
    if clean_footnotes:
        cleaned = TRAILING_BN_FOOTNOTE_RE.sub("", cleaned).strip()
    return cleaned


def load_bengali_index(
    bn_paths: list[Path], clean_footnotes: bool = True
) -> dict[str, dict[str, str]]:
    """Load one or more Bengali JSON files into a canonical 'surah:ayah' lookup index."""
    index: dict[str, dict[str, str]] = {}
    for path in bn_paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        surahs = data.get("surahs", {})
        for surah_str, ayahs in surahs.items():
            surah_no = int(surah_str)
            for item in ayahs:
                ayah_no = int(item["ayah"])
                key = f"{surah_no}:{ayah_no}"
                index[key] = {
                    "uccharon_bn": normalize_text(
                        item.get("uccharon_bn", ""), clean_footnotes=False
                    ),
                    "meaning_bn": normalize_text(
                        item.get("meaning_bn", ""), clean_footnotes=clean_footnotes
                    ),
                }
    return index


def load_arabic_records(arabic_path: Path) -> list[dict[str, Any]]:
    """Load Arabic dataset flexibly from JSON (list or dict) or JSONL."""
    text = arabic_path.read_text(encoding="utf-8").strip()
    if arabic_path.suffix.lower() == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    raw = json.loads(text)
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        if "ayahs" in raw and isinstance(raw["ayahs"], list):
            return raw["ayahs"]
        if "records" in raw and isinstance(raw["records"], list):
            return raw["records"]
        if "surahs" in raw and isinstance(raw["surahs"], dict):
            flat: list[dict[str, Any]] = []
            for s_key, items in raw["surahs"].items():
                for it in items:
                    row = dict(it)
                    row.setdefault("surah", int(s_key))
                    flat.append(row)
            return flat
    raise ValueError(f"Unsupported Arabic dataset structure in {arabic_path}")


def extract_surah_ayah(rec: dict[str, Any]) -> tuple[int, int]:
    """Resolve (surah, ayah) across common field naming conventions."""
    surah = rec.get("surah") or rec.get("surah_number") or rec.get("surah_no") or rec.get("chapter")
    ayah = rec.get("ayah") or rec.get("ayah_number") or rec.get("ayah_no") or rec.get("verse")
    if surah is None or ayah is None:
        raise KeyError(f"Missing surah/ayah keys in record: {list(rec.keys())}")
    return int(surah), int(ayah)


def build_unified_master(
    arabic_path: Path,
    bengali_paths: list[Path],
    output_path: Path,
    qa_report_path: Path,
    clean_footnotes: bool = True,
    strict: bool = False,
) -> dict[str, Any]:
    bn_index = load_bengali_index(bengali_paths, clean_footnotes=clean_footnotes)
    ar_records = load_arabic_records(arabic_path)

    # Preserve existing master records for idempotent upserts (Juz 30 + future Juz 1-29)
    master_map: dict[str, dict[str, Any]] = {}
    if output_path.exists():
        existing = json.loads(output_path.read_text(encoding="utf-8"))
        for rec in existing.get("records", []):
            master_map[rec["id"]] = rec

    matched = 0
    missing_bn: list[str] = []
    qa_violations: list[str] = []

    for rec in ar_records:
        surah_no, ayah_no = extract_surah_ayah(rec)
        key = f"{surah_no}:{ayah_no}"
        merged = dict(rec)
        merged.pop("bangla_pronunciation", None)
        merged["id"] = key
        merged["surah"] = surah_no
        merged["ayah"] = ayah_no

        bn = bn_index.get(key)
        if bn:
            if ARABIC_RE.search(bn["uccharon_bn"]) or ARABIC_RE.search(bn["meaning_bn"]):
                qa_violations.append(f"{key}: Arabic script leaked into Bengali field")
            if not BENGALI_RE.search(bn["uccharon_bn"]) or not BENGALI_RE.search(bn["meaning_bn"]):
                qa_violations.append(f"{key}: Missing Bengali script in localized fields")
            merged["uccharon_bn"] = bn["uccharon_bn"]
            merged["meaning_bn"] = bn["meaning_bn"]
            matched += 1
        else:
            missing_bn.append(key)

        master_map[key] = merged

    sorted_records = sorted(master_map.values(), key=lambda r: (int(r["surah"]), int(r["ayah"])))
    payload = {
        "schema_version": "1.0.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_records": len(sorted_records),
        "records": sorted_records,
    }

    serialized = json.dumps(payload, ensure_ascii=False, indent=2)
    checksum = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    payload["sha256"] = checksum

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    coverage_pct = round((matched / len(ar_records)) * 100, 2) if ar_records else 0.0
    qa_report = {
        "status": "PASS" if (not qa_violations and (not strict or not missing_bn)) else "FAIL",
        "arabic_records_processed": len(ar_records),
        "bengali_matched": matched,
        "coverage_percent": coverage_pct,
        "missing_bengali_count": len(missing_bn),
        "missing_bengali_sample": missing_bn[:10],
        "qa_violations_count": len(qa_violations),
        "qa_violations_sample": qa_violations[:10],
        "output_path": str(output_path),
        "sha256": checksum,
    }
    qa_report_path.parent.mkdir(parents=True, exist_ok=True)
    qa_report_path.write_text(json.dumps(qa_report, ensure_ascii=False, indent=2), encoding="utf-8")

    if strict and qa_report["status"] != "PASS":
        raise SystemExit(f"QA Gate FAILED: {qa_report}")
    return qa_report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Map Bengali JSON onto canonical Arabic Quran dataset."
    )
    parser.add_argument(
        "--arabic", required=True, type=Path, help="Path to Arabic JSON/JSONL dataset."
    )
    parser.add_argument(
        "--bengali", required=True, nargs="+", type=Path, help="One or more Bengali JSON files."
    )
    parser.add_argument("--output", default=Path("data/quran_unified_master.json"), type=Path)
    parser.add_argument("--qa-report", default=Path("artifacts/mapping_qa_report.json"), type=Path)
    parser.add_argument(
        "--keep-footnotes", action="store_true", help="Keep trailing Bengali footnote digits."
    )
    parser.add_argument(
        "--strict", action="store_true", help="Fail if any ayah is missing Bengali mapping."
    )
    args = parser.parse_args()

    report = build_unified_master(
        arabic_path=args.arabic,
        bengali_paths=args.bengali,
        output_path=args.output,
        qa_report_path=args.qa_report,
        clean_footnotes=not args.keep_footnotes,
        strict=args.strict,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
