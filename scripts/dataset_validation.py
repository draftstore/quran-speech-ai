import csv
import zipfile
import tempfile
import shutil
from pathlib import Path
from collections import Counter
from tqdm import tqdm

DATASET_ROOT = Path(r"E:\Dataset")
PROJECT_ROOT = Path(r"D:\QuranAI")
REPORT_PATH = PROJECT_ROOT / "reports" / "dataset_structure_report.csv"

AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".wma"}

METADATA_EXTENSIONS = {
    ".csv",
    ".json",
    ".jsonl",
    ".parquet",
    ".xlsx",
    ".xls",
    ".xml",
    ".tsv",
}

TEXT_EXTENSIONS = {".txt", ".md", ".pdf", ".docx"}

stats = Counter()
MAX_NESTED_DEPTH = 5
MAX_NESTED_SIZE = 2 * 1024**3


def classify(filename):
    extension = Path(filename).suffix.lower()

    if extension in AUDIO_EXTENSIONS:
        return "Audio"

    if extension in METADATA_EXTENSIONS:
        return "Metadata"

    if extension in TEXT_EXTENSIONS:
        return "Text/Documentation"

    if extension == ".zip":
        return "ZIP Archive"

    return "Other"


def write_record(writer, location, size, status):
    category = classify(location)

    writer.writerow(
        {
            "file_path": location,
            "category": category,
            "extension": Path(location).suffix.lower(),
            "size_bytes": size,
            "status": status,
        }
    )

    stats[category] += 1
    stats[status] += 1


def scan_zip(source, archive_path, writer, depth=0):
    try:
        with zipfile.ZipFile(source, "r") as archive:

            for member in archive.infolist():

                if member.is_dir():
                    continue

                member_path = f"{archive_path}::{member.filename}"

                write_record(writer, member_path, member.file_size, "LISTED")

                if member.filename.lower().endswith(".zip"):

                    if depth >= MAX_NESTED_DEPTH or member.file_size > MAX_NESTED_SIZE:
                        stats["Nested ZIP Skipped"] += 1
                        print(f"[SKIPPED] {member_path}")
                        continue

                    try:
                        with tempfile.TemporaryFile(
                            dir=PROJECT_ROOT / "processed"
                        ) as temporary_file:

                            with archive.open(member) as nested:
                                shutil.copyfileobj(
                                    nested, temporary_file, length=1024 * 1024
                                )

                            temporary_file.seek(0)

                            scan_zip(temporary_file, member_path, writer, depth + 1)

                    except Exception as error:
                        stats["ZIP Errors"] += 1
                        print(f"[ERROR] {member_path}: {error}")

    except Exception as error:
        stats["ZIP Errors"] += 1
        print(f"[ERROR] {archive_path}: {error}")


def main():
    print("=" * 65)
    print("QURAN AI - DATASET STRUCTURE VALIDATION")
    print("=" * 65)

    if not DATASET_ROOT.is_dir():
        print("[ERROR] Dataset folder not found.")
        return

    files = [file for file in DATASET_ROOT.rglob("*") if file.is_file()]

    print(f"\nPhysical files found: {len(files):,}")
    print("Scanning datasets and nested ZIP archives...\n")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with REPORT_PATH.open("w", newline="", encoding="utf-8-sig") as report:

        writer = csv.DictWriter(
            report,
            fieldnames=["file_path", "category", "extension", "size_bytes", "status"],
        )

        writer.writeheader()

        for file in tqdm(files, desc="Scanning"):

            try:
                write_record(writer, str(file), file.stat().st_size, "LISTED")

                if file.suffix.lower() == ".zip":
                    scan_zip(file, str(file), writer)

            except Exception as error:
                stats["File Errors"] += 1
                print(f"[ERROR] {file}: {error}")

    print("\n" + "=" * 65)
    print("DATASET STRUCTURE SUMMARY")
    print("=" * 65)

    print(f"Physical Files: {len(files):,}")
    print(f"Audio Files: {stats['Audio']:,}")
    print(f"Metadata Files: {stats['Metadata']:,}")
    print(f"Documentation Files: {stats['Text/Documentation']:,}")
    print(f"ZIP Archives: {stats['ZIP Archive']:,}")
    print(f"Other Files: {stats['Other']:,}")
    print(f"ZIP Errors: {stats['ZIP Errors']:,}")
    print(f"File Errors: {stats['File Errors']:,}")
    print(f"Nested ZIP Skipped: {stats['Nested ZIP Skipped']:,}")

    print(f"\nReport Saved: {REPORT_PATH}")

    if stats["ZIP Errors"] or stats["File Errors"] or stats["Nested ZIP Skipped"]:
        print("\nSTRUCTURE SCAN COMPLETED WITH WARNINGS")
    else:
        print("\nSTRUCTURE SCAN COMPLETED")

    print("=" * 65)


if __name__ == "__main__":
    main()
