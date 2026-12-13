from __future__ import annotations

import argparse
import time
from pathlib import Path

from src.ingestion.scheduler import run_surah_first_schedule


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fault-tolerant Surah-first (Qari 1..4) Tier-1 evaluation scheduler."
    )
    parser.add_argument(
        "--reciters-dir",
        type=Path,
        default=Path.home() / "Downloads" / "QuranAI_Reciters",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path.home() / "Downloads" / "QuranAI_Scheduler_Reports",
    )
    parser.add_argument("--api-base", default="http://127.0.0.1:8000")
    parser.add_argument("--start-surah", type=int, default=78)
    parser.add_argument("--end-surah", type=int, default=114)
    parser.add_argument("--max-slots", type=int, default=4)
    parser.add_argument("--consent-for-training", action="store_true")
    parser.add_argument("--reset-checkpoint", action="store_true")
    parser.add_argument(
        "--repeat-every-minutes",
        type=int,
        default=0,
        help="If > 0, keep running in a continuous schedule loop every N minutes.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    while True:
        print(
            f"\n=== Starting Tier-1 Scheduler (Surahs {args.start_surah}..{args.end_surah}, "
            f"up to {args.max_slots} Qari slots) ==="
        )
        stats = run_surah_first_schedule(
            reciters_root=args.reciters_dir,
            output_dir=args.output_dir,
            api_base=args.api_base,
            start_surah=args.start_surah,
            end_surah=args.end_surah,
            max_slots=args.max_slots,
            consent_for_training=args.consent_for_training,
            reset_checkpoint=args.reset_checkpoint,
        )
        print(f"=== Cycle Summary: {stats} ===")
        if args.repeat_every_minutes <= 0:
            break
        print(f"Sleeping {args.repeat_every_minutes} minutes until next scheduled cycle...")
        time.sleep(args.repeat_every_minutes * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
