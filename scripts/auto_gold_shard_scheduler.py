import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

# =====================================================
# PROJECT PATHS (PORTABLE / RELATIVE)
# =====================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_YAML = PROJECT_ROOT / "configs" / "gold_shard_config.yaml"
WORKER_SCRIPT = PROJECT_ROOT / "scripts" / "gold_shard_worker.py"
REPORTS_DIR = PROJECT_ROOT / "reports"
SHARDS_BASE_DIR = PROJECT_ROOT / "processed" / "gold_shards"


def load_config() -> dict:
    with CONFIG_YAML.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_free_disk_gb(path: Path) -> float:
    path.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(path)
    return usage.free / (1024**3)


def read_status(mode: str) -> dict | None:
    status_file = REPORTS_DIR / f"gold_shard_status_{mode}.json"
    if not status_file.is_file():
        return None
    with status_file.open("r", encoding="utf-8") as f:
        return json.load(f)


def run_scheduler(mode: str) -> None:
    cfg = load_config()
    sched = cfg["scheduler"]
    shards_per_cycle = int(sched["shards_per_cycle"])
    cooldown_s = int(sched["cooldown_seconds"])
    min_free_gb = float(sched["min_free_disk_gb"])
    low_priority = bool(sched.get("below_normal_priority", True))

    creationflags = 0
    if os.name == "nt" and low_priority:
        creationflags = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)

    print("=" * 70)
    print(f"QURAN AI - PHASE 2C AUTOMATED GOLD SHARD SCHEDULER (MODE: {mode.upper()})")
    print(
        f"Shards/Cycle: {shards_per_cycle} | Cooldown: {cooldown_s}s | "
        f"Min Free Disk: {min_free_gb} GB"
    )
    print("Press Ctrl+C to stop safely after current shard.")
    print("=" * 70)

    cycle = 0
    try:
        while True:
            free_gb = get_free_disk_gb(SHARDS_BASE_DIR)
            if free_gb < min_free_gb:
                print(
                    f"[GUARD] Free disk ({free_gb:.2f} GB) is below "
                    f"safety threshold ({min_free_gb} GB). Stopping safely."
                )
                sys.exit(2)

            cycle += 1
            now_str = datetime.now().strftime("%H:%M:%S")
            print(
                f"\n--- Cycle {cycle} [{now_str}] | " f"Free Disk: {free_gb:.2f} GB ---"
            )

            cmd = [
                sys.executable,
                str(WORKER_SCRIPT),
                "--mode",
                mode,
                "--max-shards",
                str(shards_per_cycle),
            ]
            proc = subprocess.run(cmd, creationflags=creationflags, check=False)
            if proc.returncode != 0:
                print(
                    f"[ERROR] Worker exited with code {proc.returncode}. "
                    "Stopping scheduler."
                )
                sys.exit(proc.returncode)

            status = read_status(mode)
            if status and status.get("is_complete"):
                print("\n" + "=" * 70)
                print(
                    f"[COMPLETE] All {status['completed_shards']} shards "
                    f"built for mode '{mode}'! "
                    f"Total size: {status['total_disk_gb']} GB."
                )
                print("=" * 70)
                break

            print(f"[COOLDOWN] Sleeping {cooldown_s}s before next cycle...")
            time.sleep(cooldown_s)

    except KeyboardInterrupt:
        print(
            "\n[STOPPED] Scheduler interrupted safely by user. "
            "Run again anytime to auto-resume from last completed shard."
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Automated batch scheduler for Phase 2C Gold FLAC Shards"
    )
    parser.add_argument("--mode", choices=["pilot", "full"], default="pilot")
    args = parser.parse_args()
    run_scheduler(args.mode)


if __name__ == "__main__":
    main()
