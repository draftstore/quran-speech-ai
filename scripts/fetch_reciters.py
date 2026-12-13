from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from src.ingestion.downloader import ingest_reciter_url


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Automated Playwright reciter ingestion pipeline for QuranAI Tier-1 datasets."
    )
    parser.add_argument(
        "--urls",
        nargs="+",
        required=True,
        help="One or more reciter page URLs (e.g. https://quran.com/bn/reciters/4).",
    )
    parser.add_argument("--start-surah", type=int, default=78)
    parser.add_argument("--end-surah", type=int, default=114)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path.home() / "Downloads" / "QuranAI_Reciters",
    )
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--headed", action="store_true", help="Run browser visibly.")
    return parser.parse_args()


async def _run() -> int:
    args = parse_args()
    failed_total = 0
    for url in args.urls:
        print(f"\n==> Ingesting: {url} (Surahs {args.start_surah}..{args.end_surah})")
        manifest = await ingest_reciter_url(
            url=url,
            output_root=args.output_dir,
            start_surah=args.start_surah,
            end_surah=args.end_surah,
            concurrency=args.concurrency,
            headless=not args.headed,
        )
        ok_count = sum(1 for a in manifest.assets if a.status in {"downloaded", "skipped_existing"})
        fail_count = sum(1 for a in manifest.assets if a.status == "failed")
        failed_total += fail_count
        print(
            f"    Reciter: {manifest.reciter_name} -> "
            f"{args.output_dir / (manifest.reciter_id.zfill(3) + '_' + manifest.reciter_slug)}"
        )
        print(f"    Result : {ok_count}/{len(manifest.assets)} ready ({fail_count} failed)")
    return 1 if failed_total > 0 else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_run()))
