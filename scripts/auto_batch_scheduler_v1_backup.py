import ast
import sys
import time
import subprocess
from pathlib import Path
from datetime import datetime

import pandas as pd

from low_resource_audio_revalidation import verify_checkpoint

# =====================================================
# SCHEDULER CONFIGURATION
# =====================================================

PROJECT_ROOT = Path(r"D:\QuranAI")

PYTHON_EXE = PROJECT_ROOT / "venv" / "Scripts" / "python.exe"

VALIDATION_SCRIPT = PROJECT_ROOT / "scripts" / "low_resource_audio_revalidation.py"

INPUT_REPORT = PROJECT_ROOT / "reports" / "audio_integrity_report.csv"

OUTPUT_REPORT = PROJECT_ROOT / "reports" / "full_audio_revalidation_report.csv"

LOG_FILE = PROJECT_ROOT / "logs" / "auto_batch_scheduler.log"

COOLING_SECONDS = 300
EXPECTED_SESSION_LIMIT = 10000


# =====================================================
# SCHEDULER LOGGING
# =====================================================


def log(message):

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    line = f"[{timestamp}] {message}"

    print(line, flush=True)

    with LOG_FILE.open("a", encoding="utf-8") as file:

        file.write(line + "\n")


# =====================================================
# VERIFY SESSION LIMIT
# =====================================================


def verify_session_limit():

    source = VALIDATION_SCRIPT.read_text(encoding="utf-8-sig")

    tree = ast.parse(source)

    for node in tree.body:

        if isinstance(node, ast.Assign):

            for target in node.targets:

                if isinstance(target, ast.Name) and target.id == "SESSION_LIMIT":

                    limit = ast.literal_eval(node.value)

                    if limit != EXPECTED_SESSION_LIMIT:

                        raise RuntimeError(
                            f"SESSION_LIMIT is {limit}. "
                            f"Expected {EXPECTED_SESSION_LIMIT}."
                        )

                    return

    raise RuntimeError("SESSION_LIMIT not found.")


# =====================================================
# LOAD SELECTED AUDIO
# =====================================================


def load_selected_audio():

    df = pd.read_csv(INPUT_REPORT, low_memory=False)

    selected = df[df["status"].isin(["WARNING", "DECODE_ERROR"])].copy()

    selected = selected.drop_duplicates(subset=["file_path"])

    if selected.empty:

        raise RuntimeError("No selected audio found.")

    return selected


# =====================================================
# CHECKPOINT VERIFICATION
# =====================================================


def get_progress(selected):

    completed, statistics = verify_checkpoint(selected)

    return completed, statistics


# =====================================================
# COOLING BREAK
# =====================================================


def cooling_break():

    log("Cooling break started: 5 minutes.")

    for remaining in range(COOLING_SECONDS, 0, -1):

        minutes, seconds = divmod(remaining, 60)

        print(
            f"\rNext session starts in " f"{minutes:02d}:{seconds:02d}",
            end="",
            flush=True,
        )

        time.sleep(1)

    print()

    log("Cooling break completed.")


# =====================================================
# RUN VALIDATION SESSION
# =====================================================


def run_validation_session():

    process = subprocess.Popen(
        [str(PYTHON_EXE), str(VALIDATION_SCRIPT)], cwd=str(PROJECT_ROOT)
    )

    try:

        return process.wait()

    except KeyboardInterrupt:

        log("Stop requested. Waiting for " "validation checkpoint.")

        try:

            process.wait(timeout=180)

        except subprocess.TimeoutExpired:

            log(
                "Child process is still running. "
                "Do not restart validation until "
                "it has stopped."
            )

        raise


# =====================================================
# MAIN SCHEDULER
# =====================================================


def main():

    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    start_time = time.time()

    session_number = 0

    print("=" * 70)
    print("QURAN AI - AUTOMATIC BATCH SCHEDULER")
    print("=" * 70)

    for path in [PYTHON_EXE, VALIDATION_SCRIPT, INPUT_REPORT, OUTPUT_REPORT]:

        if not path.is_file():

            raise FileNotFoundError(f"Required file missing: {path}")

    verify_session_limit()

    selected = load_selected_audio()

    total = len(selected)

    completed, statistics = get_progress(selected)

    log(f"Total Selected Audio: {total:,}")
    log(f"Previously Completed: {len(completed):,}")
    log(f"Remaining Audio: {total - len(completed):,}")
    log(f"Audio Per Session: {EXPECTED_SESSION_LIMIT:,}")
    log("Cooling Between Sessions: 5 minutes")
    log("Automatic Resume: Enabled")
    log("Original Dataset: Read Only")

    while True:

        completed_before, _ = get_progress(selected)

        before = len(completed_before)

        remaining = total - before

        if remaining == 0:

            break

        session_number += 1

        expected = min(EXPECTED_SESSION_LIMIT, remaining)

        print("\n" + "=" * 70)

        log(f"STARTING SESSION {session_number}")
        log(f"Previously Completed: {before:,}")
        log(f"Remaining Audio: {remaining:,}")
        log(f"Expected Session Audio: {expected:,}")

        print("=" * 70 + "\n")

        verify_session_limit()

        return_code = run_validation_session()

        if return_code != 0:

            raise RuntimeError(
                f"Validation exited with code " f"{return_code}. Scheduler stopped."
            )

        completed_after, statistics = get_progress(selected)

        after = len(completed_after)

        if not completed_before.issubset(completed_after):

            raise RuntimeError("Previous checkpoint records missing.")

        processed = after - before

        if processed <= 0:

            raise RuntimeError("No new progress detected. " "Scheduler stopped.")

        if processed != expected:

            raise RuntimeError(
                f"Expected {expected} new records, "
                f"but found {processed}. "
                "Scheduler stopped for safety."
            )

        remaining = total - after

        progress = after / total * 100

        print("\n" + "=" * 70)

        log(f"SESSION {session_number} COMPLETED")
        log(f"New Audio Processed: {processed:,}")
        log(f"Total Completed: {after:,}")
        log(f"Total Remaining: {remaining:,}")
        log(f"Overall Progress: {progress:.2f}%")

        print("=" * 70)

        if remaining == 0:

            break

        cooling_break()

    completed, statistics = get_progress(selected)

    elapsed = (time.time() - start_time) / 3600

    print("\n" + "=" * 70)
    print("FINAL AUDIO REVALIDATION SUMMARY")
    print("=" * 70)

    log(f"Total Selected Audio: {total:,}")
    log(f"Total Completed: {len(completed):,}")
    log(f"Total Remaining: {total - len(completed):,}")
    log(f"Scheduler Sessions: {session_number}")
    log(f"Scheduler Elapsed Time: {elapsed:.2f} hours")

    print("\nCUMULATIVE RESULTS")

    for status, count in sorted(statistics.items()):

        log(f"{status}: {count:,}")

    log(f"Report Saved: {OUTPUT_REPORT}")
    log(f"Scheduler Log: {LOG_FILE}")

    log("OVERALL REVALIDATION PROGRESS: 100%")
    log("ALL SELECTED AUDIO PROCESSED")
    log("SCHEDULER COMPLETED - AUTOMATIC STOP")

    print("=" * 70)


if __name__ == "__main__":

    try:

        main()

    except KeyboardInterrupt:

        log("SCHEDULER STOPPED BY USER")
        log("Saved checkpoints will be reused.")
        sys.exit(130)

    except Exception as error:

        log(f"ERROR: {error}")
        log("SCHEDULER STOPPED FOR SAFETY")
        sys.exit(1)
