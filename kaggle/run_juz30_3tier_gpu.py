"""Headless Kaggle GPU runner for 4-Qari x 37-Surah 3-Tier Investor Validation."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

REPO_URL = "https://github.com/draftstore/quran-speech-ai.git"
BRANCH = "feat/investor-3tier-validation"
WORK_DIR = Path("/kaggle/working/QuranAI")
OUTPUT_JSON = Path("/kaggle/working/investor_3tier_validation.json")


def find_audio_root() -> Path:
    for match in Path("/kaggle/input").rglob("112001.mp3"):
        if match.parent.name == "112":
            return match.parent.parent.parent
    raise FileNotFoundError("Could not locate juz30_audio (112001.mp3) under /kaggle/input")


def main() -> None:
    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR)

    subprocess.run(
        ["git", "clone", "--depth", "1", "--branch", BRANCH, REPO_URL, str(WORK_DIR)],
        check=True,
    )

    audio_root = find_audio_root()
    print(f"Detected Kaggle audio_root: {audio_root}", flush=True)

    cmd = [
        sys.executable,
        "-m",
        "scripts.validate_investor_tiers",
        "--root",
        str(WORK_DIR),
        "--audio-root",
        str(audio_root),
        "--output",
        str(OUTPUT_JSON),
        "--qaris",
        "alafasy",
        "dosari",
        "husary",
        "sudais",
        "--surahs",
        *[str(s) for s in range(78, 115)],
    ]
    subprocess.run(cmd, cwd=str(WORK_DIR), check=True)
    print(f"\nSaved investor telemetry to: {OUTPUT_JSON}", flush=True)


if __name__ == "__main__":
    main()
