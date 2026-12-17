from __future__ import annotations

import argparse
from pathlib import Path

from huggingface_hub import CommitOperationAdd, HfApi

REPO_ID = "mdalaminsiam/quran-speech-ai-benchmarks"
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac"}
ALLOWED_TIERS = {
    "tier1_bengali_hujurs": Path("data/tier1_bengali_hujurs"),
    "tier1_qaris": Path("data/tier1_qaris"),
    "tier2_students": Path("data/tier2_students"),
}


def load_hf_token(env_path: Path = Path(".env")) -> str:
    if not env_path.exists():
        raise FileNotFoundError(".env file not found")
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        if "HF_TOKEN=" in line and not line.strip().startswith("#"):
            return line.split("=", 1)[1].strip().strip("\"'")
    raise ValueError("HF_TOKEN not found in .env")


def collect_local_files(tier_dir: Path, include_tracker: bool = True) -> dict[str, Path]:
    files: dict[str, Path] = {}
    if not tier_dir.exists():
        return files
    for p in sorted(tier_dir.rglob("*")):
        if not p.is_file():
            continue
        is_audio = p.suffix.lower() in AUDIO_EXTS
        is_tracker = include_tracker and p.name == "surah_tracker.csv"
        if is_audio or is_tracker:
            rel = p.relative_to(tier_dir).as_posix()
            files[rel] = p
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description="Strict Tier-Isolated HF Dataset Sync")
    parser.add_argument(
        "--tier",
        required=True,
        choices=sorted(ALLOWED_TIERS.keys()),
        help="Strict tier name (prevents cross-tier contamination)",
    )
    parser.add_argument(
        "--upload",
        action="store_true",
        help="Upload missing files in one atomic commit (default is dry-run check only)",
    )
    args = parser.parse_args()

    tier_name = args.tier
    local_dir = ALLOWED_TIERS[tier_name]
    prefix = f"{tier_name}/"

    token = load_hf_token()
    api = HfApi(token=token)

    remote_all = api.list_repo_files(repo_id=REPO_ID, repo_type="dataset")
    remote_tier = {f[len(prefix) :] for f in remote_all if f.startswith(prefix)}
    local_tier = collect_local_files(local_dir)

    synced = sorted(k for k in local_tier if k in remote_tier)
    missing = sorted(k for k in local_tier if k not in remote_tier)

    print(f"\n=== HF DATASET SYNC CHECK | Tier: {tier_name} ===")
    print(f"  Repo            : {REPO_ID}/{tier_name}")
    print(f"  Already on HF   : {len(synced)}")
    print(f"  Missing on HF   : {len(missing)}")

    if missing:
        print("\n[Pending Upload]")
        for rel in missing:
            print(f"  + {prefix}{rel}")
    else:
        print("\n[OK] All local files for this tier are already synced on Hugging Face.")
        return

    if not args.upload:
        print("\n[Dry-Run] No files uploaded. Re-run with -Upload to push missing files.")
        return

    ops = [
        CommitOperationAdd(
            path_in_repo=f"{prefix}{rel}",
            path_or_fileobj=str(local_tier[rel]),
        )
        for rel in missing
    ]
    api.create_commit(
        repo_id=REPO_ID,
        repo_type="dataset",
        operations=ops,
        commit_message=f"data({tier_name}): sync {len(ops)} new file(s) via CI/CD",
    )
    print(f"\n[Uploaded] {len(ops)} file(s) pushed atomically to {REPO_ID}/{tier_name}!")


if __name__ == "__main__":
    main()
