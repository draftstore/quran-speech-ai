import csv
import os
import re
import math
import shutil
import zipfile
import tempfile
import subprocess
import time
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
from tqdm import tqdm

# =====================================================
# CONFIGURATION
# =====================================================

PROJECT_ROOT = Path(r"D:\QuranAI")
REPORT_DIR = PROJECT_ROOT / "reports"
TEMP_DIR = PROJECT_ROOT / "processed"

INPUT_REPORT = REPORT_DIR / "audio_integrity_report.csv"
OUTPUT_REPORT = REPORT_DIR / "full_audio_revalidation_report.csv"

FFMPEG = shutil.which("ffmpeg")

MAX_WORKERS = 4
BATCH_SIZE = 100
TIMEOUT = 120
DURATION_THRESHOLD = 2.0

FIELDS = [
    "file_path",
    "original_status",
    "original_details",
    "original_duration",
    "original_difference_percent",
    "decoded_duration",
    "duration_difference_percent",
    "recovery_method",
    "metadata_bytes_removed",
    "final_status",
    "details",
]


# =====================================================
# ID3 METADATA REMOVAL
# =====================================================


def remove_id3_metadata(data):

    offset = 0

    while data[offset : offset + 3] == b"ID3":

        header = data[offset : offset + 10]

        if len(header) < 10:
            raise ValueError("Incomplete ID3 header")

        version = header[3]
        flags = header[5]
        size_bytes = header[6:10]

        if version not in (2, 3, 4):
            raise ValueError("Unsupported ID3 version")

        if any(value & 0x80 for value in size_bytes):
            raise ValueError("Invalid ID3 size")

        tag_size = (
            (size_bytes[0] << 21)
            | (size_bytes[1] << 14)
            | (size_bytes[2] << 7)
            | size_bytes[3]
        )

        footer_size = 10 if version == 4 and flags & 0x10 else 0

        next_offset = offset + 10 + tag_size + footer_size

        if next_offset >= len(data):
            raise ValueError("Invalid ID3 boundary")

        offset = next_offset

    audio_data = data[offset:]
    removed_bytes = offset

    if len(audio_data) >= 128 and audio_data[-128:-125] == b"TAG":

        audio_data = audio_data[:-128]
        removed_bytes += 128

    if not audio_data:
        raise ValueError("No audio data remains")

    return audio_data, removed_bytes


# =====================================================
# AUDIO DECODING
# =====================================================


def decode_audio(audio_path):

    command = [
        FFMPEG,
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-err_detect",
        "explode",
        "-threads",
        "1",
        "-i",
        str(audio_path),
        "-map",
        "0:a:0",
        "-vn",
        "-sn",
        "-dn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        "-f",
        "s16le",
        "pipe:1",
    ]

    with tempfile.TemporaryFile(dir=TEMP_DIR) as pcm:

        process = subprocess.run(
            command, stdout=pcm, stderr=subprocess.PIPE, timeout=TIMEOUT
        )

        errors = process.stderr.decode("utf-8", errors="replace").strip()

        if process.returncode != 0 or errors:

            raise RuntimeError(errors or "FFmpeg decoding failed")

        pcm.seek(0, 2)
        decoded_bytes = pcm.tell()

    if decoded_bytes <= 0:
        raise RuntimeError("No decoded audio")

    if decoded_bytes % 2:
        raise RuntimeError("Incomplete PCM frame")

    frames = decoded_bytes // 2

    return frames / 16000


# =====================================================
# DURATION UTILITIES
# =====================================================


def positive_number(value):

    try:

        number = float(value)

        if math.isfinite(number) and number > 0:
            return number

    except (TypeError, ValueError):
        pass

    return None


def original_warning_difference(details):

    match = re.search(r"Expected (\d+) frames; decoded (\d+)", str(details))

    if not match:
        return None

    expected = int(match.group(1))
    decoded = int(match.group(2))

    if expected <= 0:
        return None

    return abs(expected - decoded) / expected * 100


# =====================================================
# INDIVIDUAL AUDIO VALIDATION
# =====================================================


def validate_audio(row, audio_data):

    original_duration = positive_number(row.get("duration_seconds"))

    original_difference = original_warning_difference(row.get("details", ""))

    result = {
        "file_path": row["file_path"],
        "original_status": row["status"],
        "original_details": row.get("details", ""),
        "original_duration": original_duration,
        "original_difference_percent": original_difference,
        "decoded_duration": "",
        "duration_difference_percent": "",
        "recovery_method": "NONE",
        "metadata_bytes_removed": 0,
        "final_status": "",
        "details": "",
    }

    if isinstance(audio_data, Exception):

        result["final_status"] = "EXTRACTION_FAILED"
        result["details"] = str(audio_data)

        return result

    try:

        with tempfile.TemporaryDirectory(dir=TEMP_DIR) as directory:

            audio_path = Path(directory) / "sample.mp3"

            audio_path.write_bytes(audio_data)

            try:

                duration = decode_audio(audio_path)

                result["recovery_method"] = "FFMPEG"

            except RuntimeError as first_error:

                cleaned_data, removed_bytes = remove_id3_metadata(audio_data)

                if removed_bytes <= 0:
                    raise first_error

                audio_path.write_bytes(cleaned_data)

                duration = decode_audio(audio_path)

                result["recovery_method"] = "ID3_RECOVERY"

                result["metadata_bytes_removed"] = removed_bytes

                result["details"] = "Initial error: " + str(first_error)

            result["decoded_duration"] = round(duration, 6)

            if original_duration is not None:

                difference = (
                    abs(duration - original_duration) / original_duration
                ) * 100

                result["duration_difference_percent"] = round(difference, 6)

                if difference > DURATION_THRESHOLD:

                    result["final_status"] = "DURATION_REVIEW"

                elif (
                    original_difference is not None
                    and original_difference > DURATION_THRESHOLD
                ):

                    result["final_status"] = "HEADER_DURATION_REVIEW"

                else:

                    result["final_status"] = "DECODE_PASS"

            else:

                result["final_status"] = "DECODED_UNVERIFIED"

    except subprocess.TimeoutExpired:

        result["final_status"] = "TIMEOUT"
        result["details"] = "FFmpeg exceeded timeout"

    except Exception as error:

        result["final_status"] = "DECODE_FAILED"
        result["details"] = str(error)

    return result


# =====================================================
# CHECKPOINT AND RESUME
# =====================================================


def load_checkpoint():

    completed = set()
    statistics = Counter()

    if OUTPUT_REPORT.exists():

        with open(OUTPUT_REPORT, "r", encoding="utf-8-sig", newline="") as file:

            reader = csv.DictReader(file)

            if reader.fieldnames != FIELDS:
                raise ValueError("Checkpoint report has unexpected columns")

            for row in reader:

                if (
                    row.get("file_path")
                    and row.get("final_status")
                    and row["file_path"] not in completed
                ):

                    completed.add(row["file_path"])

                    statistics[row["final_status"]] += 1

    return completed, statistics


def save_checkpoint(writer, report_file, results):

    writer.writerows(results)

    report_file.flush()
    os.fsync(report_file.fileno())


# =====================================================
# OPTIMIZED ARCHIVE PROCESSING
# =====================================================


def process_group(
    archive_path, rows, executor, writer, report_file, progress, statistics
):

    archive = None

    try:

        if archive_path:

            archive = zipfile.ZipFile(archive_path)

        for start in range(0, len(rows), BATCH_SIZE):

            batch = rows[start : start + BATCH_SIZE]

            futures = []

            for row in batch:

                try:

                    location = row["file_path"]

                    if archive is not None:

                        member = location.split("::", 1)[1]

                        if "::" in member:

                            raise ValueError("Nested archive requires separate review")

                        audio_data = archive.read(member)

                    else:

                        audio_data = Path(location).read_bytes()

                except Exception as error:

                    audio_data = error

                future = executor.submit(validate_audio, row, audio_data)

                futures.append(future)

            results = []

            for future in futures:

                result = future.result()

                results.append(result)

            save_checkpoint(writer, report_file, results)

            for result in results:

                statistics[result["final_status"]] += 1

            progress.update(len(results))

            progress.set_postfix(
                {
                    "pass": statistics["DECODE_PASS"],
                    "review": (
                        statistics["DURATION_REVIEW"]
                        + statistics["HEADER_DURATION_REVIEW"]
                        + statistics["DECODED_UNVERIFIED"]
                    ),
                    "failed": (
                        statistics["DECODE_FAILED"]
                        + statistics["EXTRACTION_FAILED"]
                        + statistics["TIMEOUT"]
                    ),
                }
            )

    finally:

        if archive is not None:
            archive.close()


# =====================================================
# MAIN PROGRAM
# =====================================================


def main():

    start_time = time.time()

    print("=" * 70)
    print("QURAN AI - FULL AUDIO REVALIDATION")
    print("=" * 70)

    if not FFMPEG:

        print("[ERROR] FFmpeg not found in PATH.")
        return

    if not INPUT_REPORT.is_file():

        print("[ERROR] Audio integrity report not found.")
        return

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(INPUT_REPORT, low_memory=False)

    selected = df[df["status"].isin(["WARNING", "DECODE_ERROR"])].copy()

    selected = selected.drop_duplicates(subset=["file_path"])

    completed, statistics = load_checkpoint()

    pending = selected[~selected["file_path"].isin(completed)].copy()

    pending["archive_path"] = pending["file_path"].apply(
        lambda value: (value.split("::", 1)[0] if "::" in value else "")
    )

    print(f"FFmpeg: {FFMPEG}")
    print(f"Parallel Workers: {MAX_WORKERS}")
    print(f"Checkpoint Batch Size: {BATCH_SIZE}")
    print(f"Total Selected Audio: {len(selected):,}")
    print(f"Previously Completed: {len(completed):,}")
    print(f"Remaining Audio: {len(pending):,}")
    print("Original Dataset: Read Only")
    print("Automatic ID3 Recovery: Enabled")
    print("Checkpoint Resume: Enabled")
    print()

    if pending.empty:

        print("All selected audio already processed.")
        print(dict(statistics))
        return

    write_header = not OUTPUT_REPORT.exists() or OUTPUT_REPORT.stat().st_size == 0

    try:

        with open(OUTPUT_REPORT, "a", encoding="utf-8-sig", newline="") as report_file:

            writer = csv.DictWriter(report_file, fieldnames=FIELDS)

            if write_header:

                writer.writeheader()
                report_file.flush()

            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:

                with tqdm(
                    total=len(pending), desc="Audio Revalidation", unit="file"
                ) as progress:

                    for archive_path, group in pending.groupby(
                        "archive_path", sort=False
                    ):

                        rows = group.to_dict("records")

                        process_group(
                            archive_path,
                            rows,
                            executor,
                            writer,
                            report_file,
                            progress,
                            statistics,
                        )

    except KeyboardInterrupt:

        print("\nRevalidation interrupted by user.")
        print("Saved checkpoints are preserved.")
        print("Run the same command to resume.")
        return

    print("\n" + "=" * 70)
    print("FULL AUDIO REVALIDATION SUMMARY")
    print("=" * 70)

    print(f"Total Selected: {len(selected):,}")
    print(f"Total Processed: {sum(statistics.values()):,}")

    for status, count in sorted(statistics.items()):

        print(f"{status}: {count:,}")

    print(
        f"\nElapsed Time This Session: "
        f"{(time.time() - start_time) / 60:.2f} minutes"
    )

    print(f"Report Saved: {OUTPUT_REPORT}")
    print("FULL AUDIO REVALIDATION COMPLETED")
    print("=" * 70)


if __name__ == "__main__":
    main()
