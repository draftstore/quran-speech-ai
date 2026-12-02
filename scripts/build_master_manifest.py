import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

# =====================================================
# PROJECT PATHS (PORTABLE / RELATIVE)
# =====================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INTEGRITY_REPORT = PROJECT_ROOT / "reports" / "audio_integrity_report.csv"
REVALIDATION_REPORT = PROJECT_ROOT / "reports" / "full_audio_revalidation_report.csv"
MASTER_MANIFEST = PROJECT_ROOT / "reports" / "dataset_master_manifest.csv"
QUARANTINE_REPORT = PROJECT_ROOT / "reports" / "quarantined_audio.csv"
SUMMARY_JSON = PROJECT_ROOT / "reports" / "manifest_summary.json"

USABLE_REVAL_STATUSES = {
    "DECODE_PASS",
    "HEADER_DURATION_REVIEW",
    "DECODED_UNVERIFIED",
    "DURATION_REVIEW",
}


def extract_source_name(file_path: str) -> str:
    root_part = str(file_path).split("::", 1)[0]
    return Path(root_part).name


def build_manifest() -> dict:
    for path in [INTEGRITY_REPORT, REVALIDATION_REPORT]:
        if not path.is_file():
            raise FileNotFoundError(f"Required report missing: {path}")

    integrity = pd.read_csv(INTEGRITY_REPORT, low_memory=False)
    reval = pd.read_csv(REVALIDATION_REPORT, low_memory=False)

    reval_subset = reval[
        [
            "file_path",
            "decoded_duration",
            "duration_difference_percent",
            "recovery_method",
            "metadata_bytes_removed",
            "final_status",
            "details",
        ]
    ].rename(
        columns={
            "final_status": "revalidation_status",
            "details": "revalidation_details",
        }
    )

    merged = integrity.merge(
        reval_subset,
        on="file_path",
        how="left",
        validate="one_to_one",
    )

    if len(merged) != len(integrity):
        raise RuntimeError(
            f"Row count mismatch after merge: {len(merged)} vs {len(integrity)}"
        )

    merged["source_archive"] = merged["file_path"].apply(extract_source_name)
    merged["revalidation_status"] = merged["revalidation_status"].fillna("NOT_REQUIRED")
    merged["recovery_method"] = merged["recovery_method"].fillna("NONE")

    # Prefer decoded_duration from FFmpeg revalidation when available
    merged["final_duration_seconds"] = merged["decoded_duration"].where(
        merged["decoded_duration"].notna() & (merged["decoded_duration"] > 0),
        merged["duration_seconds"],
    )

    merged["ml_usable"] = (merged["status"] == "PASS") | (
        merged["revalidation_status"].isin(USABLE_REVAL_STATUSES)
    )
    merged["final_disposition"] = merged["ml_usable"].map(
        {True: "USABLE", False: "QUARANTINED"}
    )
    merged["final_details"] = merged["revalidation_details"].where(
        merged["revalidation_status"] != "NOT_REQUIRED",
        merged["details"],
    )

    manifest_cols = [
        "file_path",
        "source_archive",
        "format",
        "size_bytes",
        "sample_rate",
        "channels",
        "status",
        "revalidation_status",
        "recovery_method",
        "final_duration_seconds",
        "ml_usable",
        "final_disposition",
        "final_details",
    ]
    manifest = merged[manifest_cols].rename(columns={"status": "initial_status"})

    quarantined = manifest[~manifest["ml_usable"]].copy()

    MASTER_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    manifest.to_csv(MASTER_MANIFEST, index=False)
    quarantined.to_csv(QUARANTINE_REPORT, index=False)

    usable_df = manifest[manifest["ml_usable"]]
    total_files = len(manifest)
    usable_files = len(usable_df)
    quarantined_files = len(quarantined)
    total_hours = float(usable_df["final_duration_seconds"].fillna(0).sum()) / 3600

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_audio_files": total_files,
        "usable_audio_files": usable_files,
        "quarantined_audio_files": quarantined_files,
        "usable_percentage": round(usable_files / total_files * 100, 4),
        "usable_total_duration_hours": round(total_hours, 2),
        "initial_status_counts": (manifest["initial_status"].value_counts().to_dict()),
        "revalidation_status_counts": (
            manifest["revalidation_status"].value_counts().to_dict()
        ),
        "recovery_method_counts": (
            manifest["recovery_method"].value_counts().to_dict()
        ),
        "quarantined_by_source": (
            quarantined["source_archive"].value_counts().to_dict()
        ),
    }

    with SUMMARY_JSON.open("w", encoding="utf-8") as file:
        json.dump(summary, file, indent=2)

    return summary


def main() -> None:
    print("=" * 70)
    print("QURAN AI - MASTER ML MANIFEST BUILDER")
    print("=" * 70)

    summary = build_manifest()

    print(f"Total Audio Files:       {summary['total_audio_files']:,}")
    print(f"ML Usable Files:         {summary['usable_audio_files']:,}")
    print(f"Quarantined Files:       {summary['quarantined_audio_files']:,}")
    print(f"Usable Rate:             {summary['usable_percentage']:.4f}%")
    print(
        f"Total Usable Audio:      "
        f"{summary['usable_total_duration_hours']:,.2f} hours"
    )
    print("-" * 70)
    print(f"Master Manifest:  {MASTER_MANIFEST}")
    print(f"Quarantine List:  {QUARANTINE_REPORT}")
    print(f"Summary JSON:     {SUMMARY_JSON}")
    print("=" * 70)


if __name__ == "__main__":
    main()
