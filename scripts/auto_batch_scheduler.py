import argparse
import subprocess
import sys
import time
from datetime import datetime
from math import ceil
from pathlib import Path

import pandas as pd
import yaml

from low_resource_audio_revalidation import verify_checkpoint

# =====================================================
# PROJECT PATHS (PORTABLE / RELATIVE)
# =====================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VALIDATION_SCRIPT = PROJECT_ROOT / "scripts" / "low_resource_audio_revalidation.py"
DEFAULT_CONFIG = PROJECT_ROOT / "configs" / "config.yaml"
INPUT_REPORT = PROJECT_ROOT / "reports" / "audio_integrity_report.csv"
OUTPUT_REPORT = PROJECT_ROOT / "reports" / "full_audio_revalidation_report.csv"
LOG_FILE = PROJECT_ROOT / "logs" / "auto_batch_scheduler.log"


# =====================================================
# CONFIG & CLI
# =====================================================


def load_scheduler_config(config_path: Path) -> dict:
    defaults = {
        "session_limit": 10000,
        "cooling_seconds_session": 300,
    }
    if not config_path.is_file():
        return defaults

    with config_path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file) or {}

    section = data.get("low_resource_scheduler", {})
    return {
        "session_limit": int(section.get("session_limit", defaults["session_limit"])),
        "cooling_seconds_session": int(
            section.get(
                "cooling_seconds_session",
                defaults["cooling_seconds_session"],
            )
        ),
    }


def parse_args(defaults: dict) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="QuranAI - Industry-Standard Automatic Batch Scheduler (v2)"
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help="Path to YAML configuration file.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=defaults["session_limit"],
        help="Number of audio files per session (default from config.yaml).",
    )
    parser.add_argument(
        "--cooling",
        type=int,
        default=defaults["cooling_seconds_session"],
        help="Cooling break in seconds between sessions (default from config.yaml).",
    )
    parser.add_argument(
        "--max-sessions",
        type=int,
        default=None,
        help="Optional cap on number of sessions to run in this invocation.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show remaining files and batch plan without running validation.",
    )
    return parser.parse_args()


# =====================================================
# SCHEDULER LOGGING
# =====================================================


def log(message: str) -> None:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"
    print(line, flush=True)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(line + "\n")


# =====================================================
# DATA & CHECKPOINT HELPERS
# =====================================================


def load_selected_audio() -> pd.DataFrame:
    df = pd.read_csv(INPUT_REPORT, low_memory=False)
    selected = df[df["status"].isin(["WARNING", "DECODE_ERROR"])].copy()
    selected = selected.drop_duplicates(subset=["file_path"])
    if selected.empty:
        raise RuntimeError("No selected audio found in integrity report.")
    return selected


def cooling_break(cooling_seconds: int) -> None:
    if cooling_seconds <= 0:
        return
    log(f"Cooling break started: {cooling_seconds} seconds.")
    for remaining in range(cooling_seconds, 0, -1):
        minutes, seconds = divmod(remaining, 60)
        print(
            f"\rNext session starts in {minutes:02d}:{seconds:02d}",
            end="",
            flush=True,
        )
        time.sleep(1)
    print()
    log("Cooling break completed.")


def run_validation_session(batch_size: int) -> int:
    cmd = [
        sys.executable,
        str(VALIDATION_SCRIPT),
        "--session-limit",
        str(batch_size),
    ]
    process = subprocess.Popen(cmd, cwd=str(PROJECT_ROOT))
    try:
        return process.wait()
    except KeyboardInterrupt:
        log("Stop requested. Waiting for validation checkpoint...")
        try:
            process.wait(timeout=180)
        except subprocess.TimeoutExpired:
            log(
                "Child process is still running. "
                "Do not restart validation until it has stopped."
            )
        raise


# =====================================================
# MAIN SCHEDULER
# =====================================================


def main() -> None:
    pre_parser = argparse.ArgumentParser(add_help=False)
    pre_parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    pre_args, _ = pre_parser.parse_known_args()

    defaults = load_scheduler_config(pre_args.config)
    args = parse_args(defaults)

    if args.batch_size <= 0:
        raise ValueError("--batch-size must be a positive integer.")
    if args.cooling < 0:
        raise ValueError("--cooling cannot be negative.")
    if args.max_sessions is not None and args.max_sessions <= 0:
        raise ValueError("--max-sessions must be a positive integer.")

    for path in [VALIDATION_SCRIPT, INPUT_REPORT, OUTPUT_REPORT]:
        if not path.is_file():
            raise FileNotFoundError(f"Required file missing: {path}")

    start_time = time.time()
    session_number = 0

    print("=" * 70)
    print("QURAN AI - AUTOMATIC BATCH SCHEDULER (v2)")
    print("=" * 70)

    selected = load_selected_audio()
    total = len(selected)
    completed, statistics = verify_checkpoint(selected)
    remaining = total - len(completed)
    est_sessions = ceil(remaining / args.batch_size) if remaining > 0 else 0

    log(f"Total Selected Audio: {total:,}")
    log(f"Previously Completed: {len(completed):,}")
    log(f"Remaining Audio: {remaining:,}")
    log(f"Batch Size: {args.batch_size:,}")
    log(f"Estimated Sessions Remaining: {est_sessions}")
    log(f"Cooling Between Sessions: {args.cooling} seconds")
    log(f"Max Sessions Cap: {args.max_sessions or 'Unlimited (until 100%)'}")
    log("Automatic Resume: Enabled | Original Dataset: Read Only")

    if args.dry_run:
        log("DRY RUN COMPLETE - No validation sessions were started.")
        return

    while True:
        completed_before, _ = verify_checkpoint(selected)
        before = len(completed_before)
        remaining = total - before

        if remaining == 0:
            break

        if args.max_sessions is not None and session_number >= args.max_sessions:
            log(f"Reached --max-sessions limit ({args.max_sessions}). Stopping.")
            break

        session_number += 1
        expected = min(args.batch_size, remaining)

        print("\n" + "=" * 70)
        log(f"STARTING SESSION {session_number}")
        log(f"Previously Completed: {before:,}")
        log(f"Remaining Audio: {remaining:,}")
        log(f"Expected Session Audio: {expected:,}")
        print("=" * 70 + "\n")

        return_code = run_validation_session(args.batch_size)
        if return_code != 0:
            raise RuntimeError(
                f"Validation exited with code {return_code}. Scheduler stopped."
            )

        completed_after, statistics = verify_checkpoint(selected)
        after = len(completed_after)

        if not completed_before.issubset(completed_after):
            raise RuntimeError("Previous checkpoint records missing.")

        processed = after - before
        if processed <= 0:
            raise RuntimeError("No new progress detected. Scheduler stopped.")
        if processed != expected:
            raise RuntimeError(
                f"Expected {expected} new records, but found {processed}. "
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
        if args.max_sessions is not None and session_number >= args.max_sessions:
            log(f"Reached --max-sessions limit ({args.max_sessions}). Stopping.")
            break

        cooling_break(args.cooling)

    completed, statistics = verify_checkpoint(selected)
    elapsed_hours = (time.time() - start_time) / 3600

    print("\n" + "=" * 70)
    print("BATCH SCHEDULER SUMMARY")
    print("=" * 70)
    log(f"Total Selected Audio: {total:,}")
    log(f"Total Completed: {len(completed):,}")
    log(f"Total Remaining: {total - len(completed):,}")
    log(f"Sessions Run: {session_number}")
    log(f"Elapsed Time: {elapsed_hours:.2f} hours")

    print("\nCUMULATIVE RESULTS")
    for status, count in sorted(statistics.items()):
        log(f"{status}: {count:,}")

    log(f"Report Saved: {OUTPUT_REPORT}")
    log(f"Scheduler Log: {LOG_FILE}")

    if len(completed) == total:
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
