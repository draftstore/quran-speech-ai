"""Production Kaggle T4 GPU runner for Juz 30 3-Tier Investor Validation.

Clones the target Git branch, auto-detects the attached Kaggle audio dataset,
and executes the canonical 3-tier validation benchmark with structured JSON telemetry.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_REPO_URL = "https://github.com/draftstore/quran-speech-ai.git"
DEFAULT_BRANCH = "main"
DEFAULT_WORK_DIR = Path("/kaggle/working/QuranAI")
DEFAULT_OUTPUT_JSON = Path("/kaggle/working/investor_3tier_validation.json")
DEFAULT_QARIS = ("alafasy", "dosari", "husary", "sudais")


def detect_audio_root(input_dir: Path = Path("/kaggle/input")) -> Path:
    """Locate the attached Juz 30 Qari audio dataset root inside Kaggle input."""
    matches = [m for m in input_dir.rglob("112001.mp3") if m.parent.name == "112"]
    if not matches:
        raise FileNotFoundError(f"Could not locate juz30_audio (112/112001.mp3) under {input_dir}")
    return matches[0].parent.parent.parent


def run_kaggle_validation(
    repo_url: str = DEFAULT_REPO_URL,
    branch: str = DEFAULT_BRANCH,
    work_dir: Path = DEFAULT_WORK_DIR,
    output_json: Path = DEFAULT_OUTPUT_JSON,
    qaris: tuple[str, ...] = DEFAULT_QARIS,
    start_surah: int = 78,
    end_surah: int = 114,
) -> Path:
    """Clone repository and execute the 3-tier Juz 30 validation suite."""
    if work_dir.exists():
        shutil.rmtree(work_dir)

    subprocess.run(
        ["git", "clone", "--depth", "1", "--branch", branch, repo_url, str(work_dir)],
        check=True,
    )

    audio_root = detect_audio_root()
    print(f"Detected audio_root: {audio_root}", flush=True)

    surahs = [str(s) for s in range(start_surah, end_surah + 1)]
    cmd = [
        sys.executable,
        "-m",
        "scripts.validate_investor_tiers",
        "--root",
        str(work_dir),
        "--audio-root",
        str(audio_root),
        "--output",
        str(output_json),
        "--qaris",
        *qaris,
        "--surahs",
        *surahs,
    ]
    subprocess.run(cmd, cwd=str(work_dir), check=True)
    print(f"Saved telemetry to: {output_json}", flush=True)
    return output_json


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for parameterized cloud benchmark runs."""
    parser = argparse.ArgumentParser(description="Kaggle Juz 30 3-Tier GPU Runner")
    parser.add_argument("--repo-url", default=DEFAULT_REPO_URL)
    parser.add_argument("--branch", default=DEFAULT_BRANCH)
    parser.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_JSON)
    parser.add_argument("--qaris", nargs="+", default=list(DEFAULT_QARIS))
    parser.add_argument("--start-surah", type=int, default=78)
    parser.add_argument("--end-surah", type=int, default=114)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_kaggle_validation(
        repo_url=args.repo_url,
        branch=args.branch,
        work_dir=args.work_dir,
        output_json=args.output,
        qaris=tuple(args.qaris),
        start_surah=args.start_surah,
        end_surah=args.end_surah,
    )


if __name__ == "__main__":
    main()
