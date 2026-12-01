import csv
import zipfile
import tempfile
import shutil
import time
from pathlib import Path
from collections import Counter

DATASET_ROOT = Path(r"E:\Dataset")
PROJECT_ROOT = Path(r"D:\QuranAI")

REPORT_PATH = PROJECT_ROOT / "reports" / "zip_integrity_report.csv"
TEMP_DIR = PROJECT_ROOT / "processed"

MAX_DEPTH = 5
MAX_NESTED_SIZE = 2 * 1024**3

stats = Counter()


def record(writer, path, status, details=""):
    writer.writerow({"archive_path": path, "status": status, "details": details})

    stats[status] += 1
    print(f"[{status}] {path}", flush=True)

    if details:
        print(f"Details: {details}", flush=True)


def check_zip(source, archive_path, writer, depth=0):

    print(f"\nChecking: {archive_path}", flush=True)

    try:
        with zipfile.ZipFile(source, "r") as archive:

            # Check CRC integrity of all archive members
            bad_file = archive.testzip()

            if bad_file is not None:
                record(writer, archive_path, "FAIL", f"Corrupted member: {bad_file}")
                return

            record(
                writer,
                archive_path,
                "PASS",
                f"{len(archive.infolist()):,} archive entries",
            )

            # Check nested ZIP archives
            for member in archive.infolist():

                if member.is_dir():
                    continue

                if not member.filename.lower().endswith(".zip"):
                    continue

                nested_path = f"{archive_path}::{member.filename}"

                if depth >= MAX_DEPTH or member.file_size > MAX_NESTED_SIZE:
                    record(
                        writer, nested_path, "SKIPPED", "Nested archive safety limit"
                    )
                    continue

                try:
                    with tempfile.TemporaryFile(dir=TEMP_DIR) as temp_file:

                        with archive.open(member) as nested:
                            shutil.copyfileobj(nested, temp_file, length=1024 * 1024)

                        temp_file.seek(0)

                        check_zip(temp_file, nested_path, writer, depth + 1)

                except Exception as error:
                    record(writer, nested_path, "FAIL", str(error))

    except Exception as error:
        record(writer, archive_path, "FAIL", str(error))


def main():

    start_time = time.time()

    print("=" * 65)
    print("QURAN AI - ZIP INTEGRITY TEST")
    print("=" * 65)

    if not DATASET_ROOT.is_dir():
        print("[ERROR] Dataset folder not found.")
        return

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    zip_files = sorted(
        file
        for file in DATASET_ROOT.rglob("*")
        if file.is_file() and file.suffix.lower() == ".zip"
    )

    print(f"\nPhysical ZIP Files: {len(zip_files)}")

    with REPORT_PATH.open("w", newline="", encoding="utf-8-sig") as report:

        writer = csv.DictWriter(
            report, fieldnames=["archive_path", "status", "details"]
        )

        writer.writeheader()

        for index, zip_file in enumerate(zip_files, 1):

            print(f"\nArchive {index}/{len(zip_files)}", flush=True)

            check_zip(zip_file, str(zip_file), writer)

            report.flush()

    elapsed = time.time() - start_time

    print("\n" + "=" * 65)
    print("ZIP INTEGRITY SUMMARY")
    print("=" * 65)

    print(f"Physical ZIP Files: {len(zip_files)}")
    print(f"Total Archives Checked: {stats['PASS'] + stats['FAIL']}")
    print(f"Passed: {stats['PASS']}")
    print(f"Failed: {stats['FAIL']}")
    print(f"Skipped: {stats['SKIPPED']}")
    print(f"Elapsed Time: {elapsed / 60:.2f} minutes")

    print(f"\nReport Saved: {REPORT_PATH}")

    if not zip_files:
        print("ZIP INTEGRITY TEST: NO ARCHIVES FOUND")

    elif stats["FAIL"] or stats["SKIPPED"]:
        print("ZIP INTEGRITY TEST: COMPLETED WITH WARNINGS")

    else:
        print("ZIP INTEGRITY TEST: PASSED")

    print("=" * 65)


if __name__ == "__main__":
    main()
