import json
import os
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

# =====================================================
# PROJECT PATHS (PORTABLE / RELATIVE)
# =====================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SILVER_PARQUET = (
    PROJECT_ROOT / "processed" / "manifests" / "dataset_silver_manifest.parquet"
)
RECITER_MAP_YAML = PROJECT_ROOT / "configs" / "reciter_canonical_map.yaml"
GOLD_ASR_PARQUET = (
    PROJECT_ROOT / "processed" / "manifests" / "dataset_gold_asr_manifest.parquet"
)
GOLD_SUMMARY_JSON = PROJECT_ROOT / "reports" / "gold_manifest_summary.json"

DATASET_DIR = Path(os.environ.get("QURANAI_DATASET_DIR", r"E:\Dataset"))
AYAT_ZIP = DATASET_DIR / "Quran Ayat Speech to text.zip"
AYAT_JSON_INNER = "Quran_Ayat_public/all_ayat.json"

# Arabic text normalization (Unicode escapes for encoding safety)
DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
ALEF_RE = re.compile(r"[\u0622\u0623\u0625\u0671]")
MULTI_SPACE_RE = re.compile(r"\s+")

VAL_TARGET_RATIO = 0.10
TEST_TARGET_RATIO = 0.10
WHISPER_MAX_SECONDS = 30.0


def normalize_arabic_text(text: str | None) -> str | None:
    if not text:
        return None
    cleaned = DIACRITICS_RE.sub("", text)
    cleaned = ALEF_RE.sub("\u0627", cleaned)
    cleaned = MULTI_SPACE_RE.sub(" ", cleaned).strip()
    return cleaned or None


def load_quran_text_map() -> dict[str, str]:
    if not AYAT_ZIP.is_file():
        raise FileNotFoundError(f"Source ZIP not found: {AYAT_ZIP}")
    with zipfile.ZipFile(AYAT_ZIP, "r") as zf:
        raw = json.loads(zf.read(AYAT_JSON_INNER).decode("utf-8"))
    tafsir = raw.get("tafsir", {})
    if not tafsir:
        raise RuntimeError("No 'tafsir' entries found in all_ayat.json")
    return {key: str(val["text"]).strip() for key, val in tafsir.items()}


def load_reciter_map() -> dict[str, dict]:
    if not RECITER_MAP_YAML.is_file():
        raise FileNotFoundError(f"Reciter map missing: {RECITER_MAP_YAML}")
    with RECITER_MAP_YAML.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data.get("reciters", {})


def assign_reciter_disjoint_splits(df: pd.DataFrame) -> dict[str, str]:
    """Assign each known eligible reciter strictly to train, val, or test."""
    eligible = df[
        df["gold_asr_eligible"] & (df["canonical_reciter_id"] != "unknown_reciter")
    ]
    reciter_hours = (
        eligible.groupby("canonical_reciter_id")["final_duration_seconds"]
        .sum()
        .div(3600.0)
        .reset_index(name="hours")
        .sort_values(["hours", "canonical_reciter_id"], ascending=[True, True])
    )

    total_hours = float(reciter_hours["hours"].sum())
    val_target = total_hours * VAL_TARGET_RATIO
    test_target = total_hours * TEST_TARGET_RATIO

    split_map: dict[str, str] = {}
    val_hours = 0.0
    test_hours = 0.0

    # Pick medium/standard single-edition reciters for val & test first
    # so train keeps multi-edition reciters and total split stays ~80/10/10.
    candidates = reciter_hours.sort_values(
        ["hours", "canonical_reciter_id"], ascending=[False, True]
    )
    for row in candidates.itertuples(index=False):
        rid = str(row.canonical_reciter_id)
        hrs = float(row.hours)

        # Keep very large multi-edition reciters (>60h) in train
        if hrs > 60.0:
            split_map[rid] = "train"
            continue

        if test_hours + hrs <= test_target * 1.15:
            split_map[rid] = "test"
            test_hours += hrs
        elif val_hours + hrs <= val_target * 1.15:
            split_map[rid] = "val"
            val_hours += hrs
        else:
            split_map[rid] = "train"

    return split_map


def build_gold_manifest() -> dict:
    if not SILVER_PARQUET.is_file():
        raise FileNotFoundError(f"Silver manifest missing: {SILVER_PARQUET}")

    silver = pd.read_parquet(SILVER_PARQUET)
    asr = silver[silver["task_type"] == "ayah_asr"].copy().reset_index(drop=True)

    reciter_cfg = load_reciter_map()
    quran_text = load_quran_text_map()

    canonical_ids: list[str] = []
    qiraah_list: list[str] = []
    teacher_flags: list[bool] = []
    echo_flags: list[bool] = []

    for raw_reciter in asr["reciter_or_speaker"]:
        if pd.isna(raw_reciter) or not str(raw_reciter).strip():
            canonical_ids.append("unknown_reciter")
            qiraah_list.append("hafs")
            teacher_flags.append(False)
            echo_flags.append(False)
            continue

        key = str(raw_reciter).strip()
        if key not in reciter_cfg:
            raise KeyError(f"Unmapped reciter '{key}' — add it to {RECITER_MAP_YAML}")
        entry = reciter_cfg[key]
        canonical_ids.append(str(entry["canonical_id"]))
        qiraah_list.append(str(entry.get("qiraah", "hafs")))
        teacher_flags.append(bool(entry.get("is_teacher_edition", False)))
        echo_flags.append(bool(entry.get("has_children_echo", False)))

    asr["canonical_reciter_id"] = canonical_ids
    asr["qiraah"] = qiraah_list
    asr["is_teacher_edition"] = teacher_flags
    asr["has_children_echo"] = echo_flags

    # Map official Arabic transcript via (surah_number, ayah_number)
    text_uthmani: list[str | None] = []
    text_normalized: list[str | None] = []

    for surah, ayah in zip(asr["surah_number"], asr["ayah_number"], strict=True):
        if pd.isna(surah) or pd.isna(ayah) or int(ayah) < 1:
            text_uthmani.append(None)
            text_normalized.append(None)
        else:
            key = f"{int(surah)}_{int(ayah)}"
            uth = quran_text.get(key)
            text_uthmani.append(uth)
            text_normalized.append(normalize_arabic_text(uth))

    asr["text_uthmani"] = text_uthmani
    asr["text_normalized"] = text_normalized
    asr["within_30s_limit"] = (
        asr["final_duration_seconds"].notna()
        & (asr["final_duration_seconds"] > 0.3)
        & (asr["final_duration_seconds"] <= WHISPER_MAX_SECONDS)
    )

    # Gold Hafs ASR eligibility criteria
    asr["gold_asr_eligible"] = (
        (asr["qiraah"] == "hafs")
        & (~asr["has_children_echo"])
        & asr["text_uthmani"].notna()
        & (asr["final_duration_seconds"] > 0.3)
    )

    split_map = assign_reciter_disjoint_splits(asr)

    def resolve_split(row: pd.Series) -> str:
        if not row["gold_asr_eligible"]:
            return "excluded"
        rid = str(row["canonical_reciter_id"])
        if rid == "unknown_reciter":
            return "train"
        return split_map.get(rid, "train")

    asr["split"] = asr.apply(resolve_split, axis=1)

    # Programmatic Zero-Leakage Verification
    known_eval = asr[
        (asr["split"].isin(["train", "val", "test"]))
        & (asr["canonical_reciter_id"] != "unknown_reciter")
    ]
    train_r = set(known_eval[known_eval["split"] == "train"]["canonical_reciter_id"])
    val_r = set(known_eval[known_eval["split"] == "val"]["canonical_reciter_id"])
    test_r = set(known_eval[known_eval["split"] == "test"]["canonical_reciter_id"])

    if not (
        train_r.isdisjoint(val_r)
        and train_r.isdisjoint(test_r)
        and val_r.isdisjoint(test_r)
    ):
        raise RuntimeError("SPEAKER LEAKAGE DETECTED across train/val/test!")

    GOLD_ASR_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    asr.to_parquet(GOLD_ASR_PARQUET, index=False, engine="pyarrow")

    split_stats = {}
    for split_name in ["train", "val", "test", "excluded"]:
        sub = asr[asr["split"] == split_name]
        split_stats[split_name] = {
            "files": int(len(sub)),
            "hours": round(
                float(sub["final_duration_seconds"].fillna(0).sum()) / 3600, 2
            ),
            "unique_canonical_reciters": int(sub["canonical_reciter_id"].nunique()),
            "within_30s_files": int(sub["within_30s_limit"].sum()),
        }

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_ayah_asr_records": int(len(asr)),
        "gold_eligible_records": int(asr["gold_asr_eligible"].sum()),
        "gold_eligible_hours": round(
            float(asr[asr["gold_asr_eligible"]]["final_duration_seconds"].sum()) / 3600,
            2,
        ),
        "excluded_records": int((~asr["gold_asr_eligible"]).sum()),
        "excluded_reasons": {
            "warsh_qiraah": int((asr["qiraah"] == "warsh").sum()),
            "children_echo_edition": int(asr["has_children_echo"].sum()),
            "non_ayah_or_missing_text": int(asr["text_uthmani"].isna().sum()),
        },
        "zero_speaker_leakage_verified": True,
        "val_reciters": sorted(val_r),
        "test_reciters": sorted(test_r),
        "splits": split_stats,
        "parquet_size_mb": round(GOLD_ASR_PARQUET.stat().st_size / (1024 * 1024), 2),
    }

    with GOLD_SUMMARY_JSON.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    return summary


def main() -> None:
    print("=" * 70)
    print("QURAN AI - PHASE 2B: GOLD ASR MANIFEST & LEAKAGE-FREE SPLIT")
    print("=" * 70)

    summary = build_gold_manifest()

    print(f"Total Ayah ASR Records:  {summary['total_ayah_asr_records']:,}")
    print(f"Gold Eligible Records:   {summary['gold_eligible_records']:,}")
    print(f"Gold Eligible Hours:     {summary['gold_eligible_hours']:,.2f} hrs")
    print(f"Excluded Records:        {summary['excluded_records']:,}")
    print(f"Zero Speaker Leakage:    " f"{summary['zero_speaker_leakage_verified']}")
    print(f"Parquet File Size:       {summary['parquet_size_mb']} MB")
    print("-" * 70)
    print("SPLIT BREAKDOWN (RECITER-DISJOINT):")
    for name, st in summary["splits"].items():
        print(
            f"  - {name:<10} {st['files']:>9,} files | "
            f"{st['hours']:>8.2f} hrs | "
            f"{st['unique_canonical_reciters']:>2} reciters | "
            f"<=30s: {st['within_30s_files']:,}"
        )
    print("-" * 70)
    print(f"Val Reciters:  {summary['val_reciters']}")
    print(f"Test Reciters: {summary['test_reciters']}")
    print("-" * 70)
    print(f"Gold Parquet:  {GOLD_ASR_PARQUET}")
    print(f"Summary JSON:  {GOLD_SUMMARY_JSON}")
    print("=" * 70)


if __name__ == "__main__":
    main()
