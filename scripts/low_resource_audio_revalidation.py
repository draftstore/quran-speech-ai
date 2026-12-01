import csv
import os
import time
import zipfile
import subprocess
from collections import Counter
import argparse

import pandas as pd
from tqdm import tqdm

import full_audio_revalidation as base

# =====================================================
# LOW RESOURCE CONFIGURATION
# =====================================================

SESSION_LIMIT = 10000
CHECKPOINT_INTERVAL = 10
COOLING_INTERVAL = 50
COOLING_SECONDS = 5
FILE_DELAY = 0.25

base.MAX_WORKERS = 1
base.BATCH_SIZE = CHECKPOINT_INTERVAL


# =====================================================
# LOW CPU PRIORITY
# =====================================================

original_popen = subprocess.Popen


def low_priority_popen(*args, **kwargs):

    if os.name == "nt":

        kwargs["creationflags"] = (
            kwargs.get("creationflags", 0) | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        )

    return original_popen(*args, **kwargs)


# =====================================================
# CHECKPOINT VALIDATION
# =====================================================


def verify_checkpoint(selected):

    completed, statistics = base.load_checkpoint()

    selected_paths = set(selected["file_path"])

    unknown_paths = completed - selected_paths

    if unknown_paths:

        raise ValueError("Checkpoint contains unexpected file paths")

    if base.OUTPUT_REPORT.exists():

        with open(base.OUTPUT_REPORT, "r", encoding="utf-8-sig", newline="") as file:

            reader = csv.DictReader(file)

            records = list(reader)

        if len(records) != len(completed):

            raise ValueError("Checkpoint contains duplicate " "or incomplete records")

        valid_statuses = {
            "DECODE_PASS",
            "HEADER_DURATION_REVIEW",
            "DURATION_REVIEW",
            "DECODED_UNVERIFIED",
            "DECODE_FAILED",
            "EXTRACTION_FAILED",
            "TIMEOUT",
        }

        for record in records:

            if record.get("final_status") not in valid_statuses:

                raise ValueError("Invalid checkpoint status")

            if None in record or any(value is None for value in record.values()):

                raise ValueError("Incomplete checkpoint row")

    return completed, statistics


# =====================================================
# READ ONE AUDIO AT A TIME
# =====================================================


def read_audio(location, archive):

    try:

        if archive is not None:

            member = location.split("::", 1)[1]

            if "::" in member:

                raise ValueError("Nested archive requires separate review")

            return archive.read(member)

        return base.Path(location).read_bytes()

    except Exception as error:

        return error


# =====================================================
# MAIN PROGRAM
# =====================================================


def main():

    start_time = time.time()

    print("=" * 70)
    print("QURAN AI - LOW RESOURCE AUDIO REVALIDATION")
    print("=" * 70)

    if not base.FFMPEG:

        print("[ERROR] FFmpeg not found in PATH.")
        return

    if not base.INPUT_REPORT.is_file():

        print("[ERROR] Audio integrity report not found.")
        return

    base.TEMP_DIR.mkdir(parents=True, exist_ok=True)

    base.REPORT_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(base.INPUT_REPORT, low_memory=False)

    selected = df[df["status"].isin(["WARNING", "DECODE_ERROR"])].copy()

    selected = selected.drop_duplicates(subset=["file_path"])

    completed, statistics = verify_checkpoint(selected)

    pending = selected[~selected["file_path"].isin(completed)].copy()

    session = pending.head(SESSION_LIMIT).copy()

    session["archive_path"] = session["file_path"].apply(
        lambda value: (value.split("::", 1)[0] if "::" in value else "")
    )

    print(f"Total Selected Audio: {len(selected):,}")
    print(f"Previously Completed: {len(completed):,}")
    print(f"Remaining Before Session: {len(pending):,}")
    print(f"Current Session Limit: {SESSION_LIMIT}")
    print(f"Current Session Audio: {len(session)}")
    print("Parallel Workers: 1")
    print("FFmpeg CPU Priority: Below Normal")
    print(f"Checkpoint Interval: {CHECKPOINT_INTERVAL}")
    print(f"Cooling Interval: {COOLING_INTERVAL}")
    print(f"Cooling Break: {COOLING_SECONDS} seconds")
    print("Automatic Stop: Enabled")
    print("Automatic Resume: Enabled")
    print("Original Dataset: Read Only")
    print()

    if session.empty:

        print("All selected audio already processed.")
        return

    write_header = (
        not base.OUTPUT_REPORT.exists() or base.OUTPUT_REPORT.stat().st_size == 0
    )

    session_stats = Counter()
    processed = 0
    buffer = []
    interrupted = False

    subprocess.Popen = low_priority_popen

    try:

        with open(
            base.OUTPUT_REPORT, "a", encoding="utf-8-sig", newline=""
        ) as report_file:

            writer = csv.DictWriter(report_file, fieldnames=base.FIELDS)

            if write_header:

                writer.writeheader()
                report_file.flush()

            try:

                with tqdm(
                    total=len(session), desc="Low Resource Validation", unit="file"
                ) as progress:

                    for archive_path, group in session.groupby(
                        "archive_path", sort=False
                    ):

                        archive = None

                        try:

                            if archive_path:

                                archive = zipfile.ZipFile(archive_path)

                            for row in group.to_dict("records"):

                                audio_data = read_audio(row["file_path"], archive)

                                result = base.validate_audio(row, audio_data)

                                del audio_data

                                buffer.append(result)

                                status = result["final_status"]

                                session_stats[status] += 1
                                statistics[status] += 1

                                processed += 1

                                if len(buffer) >= CHECKPOINT_INTERVAL:

                                    base.save_checkpoint(writer, report_file, buffer)

                                    buffer.clear()

                                progress.update(1)

                                progress.set_postfix(
                                    {
                                        "pass": session_stats["DECODE_PASS"],
                                        "review": (
                                            session_stats["DURATION_REVIEW"]
                                            + session_stats["HEADER_DURATION_REVIEW"]
                                            + session_stats["DECODED_UNVERIFIED"]
                                        ),
                                        "failed": (
                                            session_stats["DECODE_FAILED"]
                                            + session_stats["EXTRACTION_FAILED"]
                                            + session_stats["TIMEOUT"]
                                        ),
                                    }
                                )

                                time.sleep(FILE_DELAY)

                                if (
                                    processed % COOLING_INTERVAL == 0
                                    and processed < len(session)
                                ):

                                    time.sleep(COOLING_SECONDS)

                        finally:

                            if archive is not None:

                                archive.close()

            except KeyboardInterrupt:

                interrupted = True

                print("\nSession stopped by user.")

            finally:

                if buffer:

                    base.save_checkpoint(writer, report_file, buffer)

                    buffer.clear()

    finally:

        subprocess.Popen = original_popen

    total_completed = len(completed) + processed

    remaining = len(selected) - total_completed

    overall_progress = total_completed / len(selected) * 100

    print("\n" + "=" * 70)
    print("LOW RESOURCE VALIDATION SUMMARY")
    print("=" * 70)

    print(f"Session Audio Processed: {processed:,}")

    for status, count in sorted(session_stats.items()):

        print(f"{status}: {count:,}")

    print("-" * 70)

    print(f"Total Selected Audio: {len(selected):,}")
    print(f"Total Completed: {total_completed:,}")
    print(f"Total Remaining: {remaining:,}")
    print(f"Overall Progress: {overall_progress:.2f}%")

    print("\nCUMULATIVE RESULTS")

    for status, count in sorted(statistics.items()):

        print(f"{status}: {count:,}")

    print(f"\nSession Elapsed Time: " f"{(time.time() - start_time) / 60:.2f} minutes")

    print(f"Report Saved: {base.OUTPUT_REPORT}")

    if interrupted:

        print("SESSION STOPPED - CHECKPOINT SAVED")

    else:

        print("SESSION COMPLETED - AUTOMATIC STOP")

    print("=" * 70)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Run a single low-resource audio revalidation session."
    )
    parser.add_argument(
        "--session-limit",
        type=int,
        default=SESSION_LIMIT,
        help="Maximum number of audio files to process in this session.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    SESSION_LIMIT = args.session_limit
    main()
