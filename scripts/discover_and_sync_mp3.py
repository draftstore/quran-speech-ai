import hashlib
import json
import re
from pathlib import Path
import pandas as pd
from mutagen.mp3 import MP3

ROOT = Path(".")
AUDIO_SCAN_DIR = ROOT / "data"
MANIFEST_PATH = ROOT / "config" / "reciters_manifest.json"
MASTER_PATH = ROOT / "data" / "quran_unified_master.json"
EXCEL_PATH = ROOT / "artifacts" / "quran_reciters_review.xlsx"
JSON_OUT_PATH = ROOT / "artifacts" / "quran_reciters_staged.json"


def slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_") or "reciter"


def measure_mp3_fast(path: Path) -> float | None:
    try:
        audio = MP3(str(path))
        if audio.info and getattr(audio.info, "length", 0):
            return round(float(audio.info.length), 2)
    except Exception:
        return None
    return None


def parse_surah_ayah(stem: str) -> tuple[int, int] | None:
    m6 = re.search(r"(?:^|[^0-9])(\d{3})(\d{3})(?:$|[^0-9])", stem)
    if m6:
        s, a = int(m6.group(1)), int(m6.group(2))
        if 1 <= s <= 114 and 1 <= a <= 286:
            return s, a
    m_sep = re.search(r"(?:^|[^0-9])(\d{1,3})[_\-\s]+(\d{1,3})(?:$|[^0-9])", stem)
    if m_sep:
        s, a = int(m_sep.group(1)), int(m_sep.group(2))
        if 1 <= s <= 114 and 1 <= a <= 286:
            return s, a
    return None


def infer_reciter(mp3_path: Path) -> tuple[str, str]:
    generic = {
        "data",
        "audio",
        "mp3",
        "quran",
        "recitations",
        "reciters",
        "juz30",
        "raw",
    }
    rel_parts = list(mp3_path.relative_to(ROOT).parts[:-1])
    candidates = [
        p
        for p in rel_parts
        if p.lower() not in generic
        and not p.isdigit()
        and not re.fullmatch(r"sura[h]?_?\d+", p.lower())
    ]
    if candidates:
        raw = candidates[-1]
        return slugify(raw), raw.replace("_", " ").replace("-", " ").title()
    prefix = re.split(r"[_\-\s]+", mp3_path.stem)[0]
    if prefix and not prefix.isdigit():
        return slugify(prefix), prefix.replace("_", " ").replace("-", " ").title()
    return "default_reciter", "Default Reciter"


def main() -> None:
    print(f"Scanning {AUDIO_SCAN_DIR} for .mp3 files...", flush=True)
    mp3_files = list(AUDIO_SCAN_DIR.rglob("*.mp3"))
    print(f"Found {len(mp3_files)} mp3 files. Measuring durations...", flush=True)

    discovered: dict[str, dict] = {}
    unmatched_samples: list[str] = []

    for idx, path in enumerate(mp3_files, 1):
        if idx % 500 == 0 or idx == len(mp3_files):
            print(f"  Processed {idx}/{len(mp3_files)} files...", flush=True)
        parsed = parse_surah_ayah(path.stem)
        if not parsed:
            if len(unmatched_samples) < 5:
                unmatched_samples.append(str(path.as_posix()))
            continue
        sid, ayah = parsed
        rid, rname = infer_reciter(path)
        dur = measure_mp3_fast(path)

        if rid not in discovered:
            discovered[rid] = {
                "id": rid,
                "name": rname,
                "local_dir": str(path.parent.as_posix()),
                "enabled": True,
                "tracks": {},
            }
        discovered[rid]["tracks"][f"{sid}:{ayah}"] = {
            "reciter_id": rid,
            "reciter_name": rname,
            "url": "",
            "local_path": str(path.as_posix()),
            "duration_sec": dur,
        }

    master = json.loads(MASTER_PATH.read_text(encoding="utf-8"))
    records = list(master.get("records", []))

    existing_manifest = (
        json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {}
    )
    existing_by_id = {r["id"]: r for r in existing_manifest.get("reciters", []) if "id" in r}

    merged_reciters = []
    for rid, info in sorted(discovered.items()):
        prev = existing_by_id.get(rid, {})
        merged_reciters.append(
            {
                "id": rid,
                "name": prev.get("name") or info["name"],
                "url_template": prev.get("url_template", ""),
                "local_dir": info["local_dir"],
                "enabled": prev.get("enabled", True),
            }
        )

    enabled_ids = [r["id"] for r in merged_reciters if r.get("enabled", True)]
    default_id = existing_manifest.get("default_reciter_id")
    if not default_id or default_id not in enabled_ids:
        default_id = enabled_ids[0] if enabled_ids else ""

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(
        json.dumps(
            {"default_reciter_id": default_id, "reciters": merged_reciters},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    updated_records = []
    matched_links = 0
    for rec in records:
        rec = dict(rec)
        rec.pop("bangla_pronunciation", None)
        sid, ayah_no = int(rec["surah"]), int(rec["ayah"])
        key = f"{sid}:{ayah_no}"
        rec["id"] = key
        rec.setdefault("tajweed_notes", [])

        q_audios = dict(rec.get("qari_audios") or {})
        durations = []
        for rid, info in discovered.items():
            if key in info["tracks"]:
                tr = dict(info["tracks"][key])
                prev_tr = dict(q_audios.get(rid) or {})
                if not tr["url"] and prev_tr.get("url"):
                    tr["url"] = prev_tr["url"]
                q_audios[rid] = tr
                matched_links += 1
                if tr["duration_sec"] is not None and tr["duration_sec"] > 0:
                    durations.append(float(tr["duration_sec"]))

        rec["qari_audios"] = q_audios
        if durations:
            q_min, q_max = round(min(durations), 2), round(max(durations), 2)
            if q_min == q_max:
                q_max = round(q_min + 1.5, 2)
            rec["qari_durations_sec"] = {"min": q_min, "max": q_max}

        updated_records.append(rec)

    updated_records.sort(key=lambda r: (int(r["surah"]), int(r["ayah"])))
    surahs_map: dict[str, list[dict]] = {}
    for r in updated_records:
        surahs_map.setdefault(str(int(r["surah"])), []).append(r)

    master["total_surahs"] = len(surahs_map)
    master["total_ayahs"] = len(updated_records)
    master["active_reciters"] = [
        {"id": r["id"], "name": r["name"]} for r in merged_reciters if r.get("enabled", True)
    ]
    master["records"] = updated_records
    master["surahs"] = surahs_map

    serialized = json.dumps(master, ensure_ascii=False, indent=2)
    MASTER_PATH.write_text(serialized, encoding="utf-8")
    JSON_OUT_PATH.write_text(
        json.dumps(updated_records, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    excel_rows = []
    for r in updated_records:
        q_map = r.get("qari_audios") or {}
        q_dur = r.get("qari_durations_sec") or {}
        words = r.get("words_bn") or []
        row = {
            "id": r["id"],
            "surah": int(r["surah"]),
            "ayah": int(r["ayah"]),
            "uthmani": r.get("uthmani", ""),
            "uccharon_bn": r.get("uccharon_bn", ""),
            "meaning_bn": r.get("meaning_bn", ""),
            "words_bn": " | ".join(words) if isinstance(words, list) else str(words),
            "min_duration_sec": r.get("min_duration_sec", ""),
            "qari_min_sec": q_dur.get("min", ""),
            "qari_max_sec": q_dur.get("max", ""),
            "allow_mid_pause": r.get("allow_mid_pause", False),
            "breath_guide_bn": r.get("breath_guide_bn", ""),
        }
        for rid in enabled_ids:
            tr = q_map.get(rid) or {}
            row[f"reciter_{rid}_path"] = tr.get("local_path", "")
            row[f"reciter_{rid}_dur_sec"] = tr.get("duration_sec", "")
        excel_rows.append(row)

    EXCEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(excel_rows).to_excel(EXCEL_PATH, index=False)

    print(
        json.dumps(
            {
                "status": "PASS",
                "detected_reciters": [
                    {
                        "id": rid,
                        "name": info["name"],
                        "local_dir": info["local_dir"],
                        "mp3_count": len(info["tracks"]),
                    }
                    for rid, info in sorted(discovered.items())
                ],
                "matched_ayah_reciter_links": matched_links,
                "unmatched_samples": unmatched_samples,
                "sha256": hashlib.sha256(serialized.encode("utf-8")).hexdigest(),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
