import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

import pandas as pd

# =====================================================
# PROJECT PATHS (PORTABLE / RELATIVE)
# =====================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MASTER_MANIFEST = PROJECT_ROOT / "reports" / "dataset_master_manifest.csv"
SILVER_PARQUET = (
    PROJECT_ROOT / "processed" / "manifests" / "dataset_silver_manifest.parquet"
)
SILVER_SUMMARY_JSON = PROJECT_ROOT / "reports" / "silver_manifest_summary.json"

BITRATE_RE = re.compile(r"[_\-\s]*\d+kbps$", re.IGNORECASE)
STYLE_RE = re.compile(r"(Murattal|Mujawwad|Muallim)", re.IGNORECASE)
SIX_DIGIT_RE = re.compile(r"^(\d{3})(\d{3})$")
THREE_DIGIT_RE = re.compile(r"^(\d{3})$")
IKHLAS_RE = re.compile(r"^(ID\d+)V(\d+)([TF])$", re.IGNORECASE)
WORD_DS_RE = re.compile(r"^(\d{3})_(\d{3})_(\d{3})_(\d{3})$")


def make_audio_id(file_path: str) -> str:
    return hashlib.sha1(file_path.encode("utf-8")).hexdigest()[:16]


def extract_source_dataset(file_path: str) -> str:
    if "::" in file_path:
        return Path(file_path.split("::", 1)[0]).name
    if "Surah-Ikhlas-Labeled" in file_path:
        return "Surah-Ikhlas-Labeled"
    return Path(file_path).name


def clean_reciter_and_style(folder_name: str) -> tuple[str | None, str | None]:
    if not folder_name:
        return None, None
    style_match = STYLE_RE.search(folder_name)
    style = style_match.group(1).capitalize() if style_match else None

    cleaned = BITRATE_RE.sub("", folder_name)
    cleaned = STYLE_RE.sub("", cleaned)
    cleaned = re.sub(r"[_\s]+", "_", cleaned).strip("_- ")
    return (cleaned or None), style


def parse_metadata(file_path: str, source_dataset: str) -> dict:
    inner_raw = file_path.split("::")[-1].replace("\\", "/")
    inner_path = PurePosixPath(inner_raw)
    stem = inner_path.stem
    parent = inner_path.parent.name

    task_type = "unclassified"
    reciter_or_speaker: str | None = None
    recitation_style: str | None = None
    surah_number: int | None = None
    ayah_number: int | None = None
    pronunciation_label: bool | None = None
    extra_label: str | None = None

    if source_dataset in {
        "Quran Ayat Speech to text.zip",
        "Quran Reciters.zip",
    }:
        task_type = "ayah_asr"
        reciter_or_speaker, recitation_style = clean_reciter_and_style(parent)
        m = SIX_DIGIT_RE.match(stem)
        if m:
            surah_number = int(m.group(1))
            ayah_number = int(m.group(2))

    elif source_dataset == "Quran.com Audio.zip":
        task_type = "surah_recitation"
        reciter_or_speaker, recitation_style = clean_reciter_and_style(parent)
        m = THREE_DIGIT_RE.match(stem)
        if m:
            surah_number = int(m.group(1))

    elif source_dataset == "Quran Audio Dataset with Reciter Recordings.zip":
        task_type = "ayah_asr"
        m = SIX_DIGIT_RE.match(stem)
        if m:
            surah_number = int(m.group(1))
            ayah_number = int(m.group(2))

    elif source_dataset == "Quran recitations for audio classification.zip":
        task_type = "reciter_classification"
        reciter_or_speaker, recitation_style = clean_reciter_and_style(parent)

    elif source_dataset == "Labeled Quran Dataset.zip":
        task_type = "word_level_asr"
        m = WORD_DS_RE.match(stem)
        if m:
            surah_number = int(m.group(1))
            ayah_number = int(m.group(2))
            extra_label = f"word_{m.group(3)}_{m.group(4)}"

    elif source_dataset == "Surah-Ikhlas-Labeled":
        task_type = "pronunciation_assessment"
        surah_number = 112
        m = IKHLAS_RE.match(stem)
        if m:
            reciter_or_speaker = m.group(1).upper()
            ayah_number = int(m.group(2))
            pronunciation_label = m.group(3).upper() == "T"

    elif source_dataset == "Hijaiyah Letter Pronunciation Audio Dataset for Ar.zip":
        task_type = "hijaiyah_pronunciation"
        lower_path = file_path.lower()
        if "salah" in lower_path:
            pronunciation_label = False
        elif "benar" in lower_path:
            pronunciation_label = True
        if parent:
            extra_label = f"letter_{parent}"

    return {
        "audio_id": make_audio_id(file_path),
        "source_dataset": source_dataset,
        "task_type": task_type,
        "reciter_or_speaker": reciter_or_speaker,
        "recitation_style": recitation_style,
        "surah_number": surah_number,
        "ayah_number": ayah_number,
        "pronunciation_label": pronunciation_label,
        "extra_label": extra_label,
        "is_nested_zip": file_path.count("::") > 1,
    }


def build_silver_manifest() -> dict:
    if not MASTER_MANIFEST.is_file():
        raise FileNotFoundError(f"Master manifest missing: {MASTER_MANIFEST}")

    df = pd.read_csv(MASTER_MANIFEST, low_memory=False)
    usable = df[df["ml_usable"]].copy().reset_index(drop=True)

    sources = usable["file_path"].map(extract_source_dataset)
    parsed_rows = [
        parse_metadata(fp, src)
        for fp, src in zip(usable["file_path"], sources, strict=True)
    ]
    meta_df = pd.DataFrame(parsed_rows)

    silver = pd.concat(
        [
            meta_df,
            usable[
                [
                    "file_path",
                    "format",
                    "size_bytes",
                    "sample_rate",
                    "channels",
                    "final_duration_seconds",
                    "initial_status",
                    "revalidation_status",
                    "recovery_method",
                ]
            ],
        ],
        axis=1,
    )

    # Enforce strict nullable Parquet-friendly schema
    silver["surah_number"] = silver["surah_number"].astype("Int16")
    silver["ayah_number"] = silver["ayah_number"].astype("Int16")
    silver["pronunciation_label"] = silver["pronunciation_label"].astype("boolean")
    silver["is_nested_zip"] = silver["is_nested_zip"].astype("bool")
    silver["size_bytes"] = silver["size_bytes"].astype("Int64")
    silver["final_duration_seconds"] = silver["final_duration_seconds"].astype(
        "float64"
    )

    if silver["audio_id"].nunique() != len(silver):
        raise RuntimeError("Duplicate audio_id detected in silver manifest.")

    SILVER_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    silver.to_parquet(SILVER_PARQUET, index=False, engine="pyarrow")

    by_source = (
        silver.groupby("source_dataset")
        .agg(
            files=("audio_id", "count"),
            hours=("final_duration_seconds", lambda s: round(s.sum() / 3600, 2)),
        )
        .sort_values("files", ascending=False)
        .to_dict(orient="index")
    )
    by_task = (
        silver.groupby("task_type")
        .agg(
            files=("audio_id", "count"),
            hours=("final_duration_seconds", lambda s: round(s.sum() / 3600, 2)),
        )
        .sort_values("files", ascending=False)
        .to_dict(orient="index")
    )

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_usable_records": len(silver),
        "total_hours": round(float(silver["final_duration_seconds"].sum()) / 3600, 2),
        "parquet_size_mb": round(SILVER_PARQUET.stat().st_size / (1024 * 1024), 2),
        "unique_sources": int(silver["source_dataset"].nunique()),
        "unique_reciters_or_speakers": int(
            silver["reciter_or_speaker"].nunique(dropna=True)
        ),
        "surah_parsed_records": int(silver["surah_number"].notna().sum()),
        "ayah_parsed_records": int(silver["ayah_number"].notna().sum()),
        "pronunciation_labeled_records": int(
            silver["pronunciation_label"].notna().sum()
        ),
        "nested_zip_records": int(silver["is_nested_zip"].sum()),
        "by_source": by_source,
        "by_task": by_task,
    }

    with SILVER_SUMMARY_JSON.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    return summary


def main() -> None:
    print("=" * 70)
    print("QURAN AI - PHASE 2A: SILVER PARQUET MANIFEST BUILDER")
    print("=" * 70)

    summary = build_silver_manifest()

    print(f"Total Usable Records:    {summary['total_usable_records']:,}")
    print(f"Total Audio Hours:       {summary['total_hours']:,.2f} hours")
    print(f"Unique Sources:          {summary['unique_sources']}")
    print(f"Unique Reciters/Spkrs:   {summary['unique_reciters_or_speakers']}")
    print(f"Surah Parsed:            {summary['surah_parsed_records']:,}")
    print(f"Ayah Parsed:             {summary['ayah_parsed_records']:,}")
    print(f"Pronunciation Labeled:   {summary['pronunciation_labeled_records']:,}")
    print(f"Nested ZIP Records:      {summary['nested_zip_records']:,}")
    print(f"Parquet File Size:       {summary['parquet_size_mb']} MB")
    print("-" * 70)
    print("BREAKDOWN BY TASK TYPE:")
    for task, stats in summary["by_task"].items():
        print(
            f"  - {task:<26} {stats['files']:>9,} files | "
            f"{stats['hours']:>8.2f} hrs"
        )
    print("-" * 70)
    print(f"Silver Parquet: {SILVER_PARQUET}")
    print(f"Summary JSON:   {SILVER_SUMMARY_JSON}")
    print("=" * 70)


if __name__ == "__main__":
    main()
