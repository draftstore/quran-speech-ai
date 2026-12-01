import csv
import io
import time
import zipfile
import tempfile
import shutil
from pathlib import Path
from collections import Counter

import numpy as np
import soundfile as sf
from tqdm import tqdm

DATASET_ROOT = Path(r"E:\Dataset")
PROJECT_ROOT = Path(r"D:\QuranAI")

REPORT_PATH = PROJECT_ROOT / "reports" / "audio_integrity_report.csv"
TEMP_DIR = PROJECT_ROOT / "processed"

AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".wma"}

MAX_DEPTH = 5
MAX_NESTED_SIZE = 2 * 1024**3
MAX_AUDIO_MEMORY = 32 * 1024**2
EXPECTED_AUDIO_FILES = 326333

stats = Counter()


def check_audio(source, location, size, writer, progress):

    result = {
        "file_path": location,
        "size_bytes": size,
        "format": "",
        "sample_rate": "",
        "channels": "",
        "frames": "",
        "duration_seconds": "",
        "status": "",
        "details": "",
    }

    try:
        if size == 0:
            result["status"] = "EMPTY"
            result["details"] = "Zero-byte file"

        else:
            with sf.SoundFile(source) as audio:

                result["format"] = audio.format
                result["sample_rate"] = audio.samplerate
                result["channels"] = audio.channels

                expected_frames = audio.frames
                decoded_frames = 0

                if audio.samplerate <= 0 or audio.channels <= 0:
                    raise ValueError("Invalid audio properties")

                while True:
                    block = audio.read(65536, dtype="float32", always_2d=True)

                    if len(block) == 0:
                        break

                    if not np.isfinite(block).all():
                        raise ValueError("Non-finite audio samples")

                    decoded_frames += len(block)

                result["frames"] = decoded_frames
                result["duration_seconds"] = round(decoded_frames / audio.samplerate, 6)

                if decoded_frames == 0:
                    result["status"] = "EMPTY"
                    result["details"] = "No decoded audio samples"

                elif expected_frames > 0 and decoded_frames != expected_frames:
                    result["status"] = "WARNING"
                    result["details"] = (
                        f"Expected {expected_frames} frames; "
                        f"decoded {decoded_frames}"
                    )

                else:
                    result["status"] = "PASS"

    except Exception as error:
        result["status"] = "DECODE_ERROR"
        result["details"] = str(error)

    writer.writerow(result)
    stats[result["status"]] += 1
    stats["Audio Checked"] += 1

    progress.update(1)


def scan_zip(source, archive_path, writer, progress, depth=0):

    try:
        with zipfile.ZipFile(source, "r") as archive:

            for member in archive.infolist():

                if member.is_dir():
                    continue

                location = f"{archive_path}::{member.filename}"
                extension = Path(member.filename).suffix.lower()

                if extension in AUDIO_EXTENSIONS:

                    try:
                        if member.file_size <= MAX_AUDIO_MEMORY:

                            with archive.open(member) as audio_file:
                                data = io.BytesIO(audio_file.read())

                            with data:
                                check_audio(
                                    data, location, member.file_size, writer, progress
                                )

                        else:
                            with tempfile.TemporaryFile(dir=TEMP_DIR) as temp_file:

                                with archive.open(member) as audio_file:
                                    shutil.copyfileobj(
                                        audio_file, temp_file, length=1024 * 1024
                                    )

                                temp_file.seek(0)

                                check_audio(
                                    temp_file,
                                    location,
                                    member.file_size,
                                    writer,
                                    progress,
                                )

                    except Exception as error:
                        stats["Archive Read Errors"] += 1
                        tqdm.write(f"[ERROR] {location}: {error}")

                elif extension == ".zip":

                    if depth >= MAX_DEPTH or member.file_size > MAX_NESTED_SIZE:
                        stats["Nested ZIP Skipped"] += 1
                        tqdm.write(f"[SKIPPED] {location}")
                        continue

                    try:
                        with tempfile.TemporaryFile(dir=TEMP_DIR) as temp_file:

                            with archive.open(member) as nested:
                                shutil.copyfileobj(
                                    nested, temp_file, length=1024 * 1024
                                )

                            temp_file.seek(0)

                            scan_zip(temp_file, location, writer, progress, depth + 1)

                    except Exception as error:
                        stats["Archive Read Errors"] += 1
                        tqdm.write(f"[ERROR] {location}: {error}")

    except Exception as error:
        stats["Archive Read Errors"] += 1
        tqdm.write(f"[ERROR] {archive_path}: {error}")


def main():

    start_time = time.time()

    print("=" * 65)
    print("QURAN AI - AUDIO INTEGRITY TEST")
    print("=" * 65)

    if not DATASET_ROOT.is_dir():
        print("[ERROR] Dataset folder not found.")
        return

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    files = sorted(file for file in DATASET_ROOT.rglob("*") if file.is_file())

    print(f"Physical Files: {len(files):,}")
    print(f"Expected Audio Files: {EXPECTED_AUDIO_FILES:,}")
    print("Starting full audio decoding...\n")

    with REPORT_PATH.open("w", newline="", encoding="utf-8-sig") as report:

        writer = csv.DictWriter(
            report,
            fieldnames=[
                "file_path",
                "size_bytes",
                "format",
                "sample_rate",
                "channels",
                "frames",
                "duration_seconds",
                "status",
                "details",
            ],
        )

        writer.writeheader()

        with tqdm(
            total=EXPECTED_AUDIO_FILES, desc="Checking Audio", unit="file"
        ) as progress:

            for file in files:

                extension = file.suffix.lower()

                try:
                    if extension in AUDIO_EXTENSIONS:

                        check_audio(
                            str(file), str(file), file.stat().st_size, writer, progress
                        )

                    elif extension == ".zip":

                        scan_zip(file, str(file), writer, progress)

                except Exception as error:
                    stats["File Errors"] += 1
                    tqdm.write(f"[ERROR] {file}: {error}")

                report.flush()

    elapsed = time.time() - start_time

    print("\n" + "=" * 65)
    print("AUDIO INTEGRITY SUMMARY")
    print("=" * 65)

    print(f"Expected Audio Files: {EXPECTED_AUDIO_FILES:,}")
    print(f"Audio Files Checked: {stats['Audio Checked']:,}")
    print(f"Passed: {stats['PASS']:,}")
    print(f"Warnings: {stats['WARNING']:,}")
    print(f"Empty Files: {stats['EMPTY']:,}")
    print(f"Decode Errors: {stats['DECODE_ERROR']:,}")
    print(f"Archive Read Errors: {stats['Archive Read Errors']:,}")
    print(f"File Errors: {stats['File Errors']:,}")
    print(f"Nested ZIP Skipped: {stats['Nested ZIP Skipped']:,}")
    print(f"Elapsed Time: {elapsed / 60:.2f} minutes")

    if stats["Audio Checked"]:
        pass_rate = (stats["PASS"] / stats["Audio Checked"]) * 100

        print(f"Pass Rate: {pass_rate:.2f}%")

    print(f"\nReport Saved: {REPORT_PATH}")

    issues = sum(
        stats[key]
        for key in [
            "WARNING",
            "EMPTY",
            "DECODE_ERROR",
            "Archive Read Errors",
            "File Errors",
            "Nested ZIP Skipped",
        ]
    )

    if issues == 0 and stats["Audio Checked"] == EXPECTED_AUDIO_FILES:
        print("AUDIO INTEGRITY TEST: PASSED")
    else:
        print("AUDIO INTEGRITY TEST: COMPLETED WITH WARNINGS")

    print("=" * 65)


if __name__ == "__main__":
    main()
