from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from huggingface_hub import CommitOperationAdd, HfApi

REPO_ID = "mdalaminsiam/quran-speech-ai-benchmarks"
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac"}
ALLOWED_TIERS = {
    "tier1_bengali_hujurs": Path("data/tier1_bengali_hujurs"),
    "tier1_qaris": Path("data/datasets/tier1_qaris"),
    "tier2_learner": Path("data/tier2_learner"),
}
TIER_META_FILES = {
    "tier1_bengali_hujurs": {"surah_tracker.csv", "metadata.csv"},
    "tier1_qaris": {"surah_tracker.csv", "metadata.csv"},
    "tier2_learner": {"ground_truth.csv", "tier2_manifest.json"},
}


def load_hf_token(env_path: Path = Path(".env")) -> str:
    if not env_path.exists():
        raise FileNotFoundError(".env file not found")
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        if "HF_TOKEN=" in line and not line.strip().startswith("#"):
            return line.split("=", 1)[1].strip().strip("\"'")
    raise ValueError("HF_TOKEN not found in .env")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_tier2_manifest(tier_dir: Path, local_files: dict[str, Path]) -> None:
    manifest_path = tier_dir / "tier2_manifest.json"
    if not manifest_path.exists():
        return
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    listed_names: set[str] = set()
    for entry in data.get("files", []):
        fname = str(entry.get("filename", "")).strip()
        expected_sha = str(entry.get("sha256", "")).strip().lower()
        if not fname:
            continue
        listed_names.add(fname)
        matches = [p for p in local_files.values() if p.name == Path(fname).name]
        if not matches:
            raise FileNotFoundError(f"Manifest entry missing locally: {fname}")
        actual_sha = sha256_file(matches[0])
        if expected_sha and actual_sha != expected_sha:
            raise ValueError(
                f"SHA-256 mismatch for {fname}: expected {expected_sha}, got {actual_sha}"
            )
    unlisted = sorted(
        rel
        for rel, p in local_files.items()
        if p.suffix.lower() in AUDIO_EXTS and p.name not in {Path(n).name for n in listed_names}
    )
    if unlisted:
        print(f"[Warn] Audio file(s) not yet registered in tier2_manifest.json: {unlisted}")


def collect_local_files(tier_name: str, tier_dir: Path) -> dict[str, Path]:
    if not tier_dir.exists():
        raise FileNotFoundError(f"Local directory for tier '{tier_name}' not found: {tier_dir}")
    meta_names = TIER_META_FILES[tier_name]
    files: dict[str, Path] = {}
    for p in sorted(tier_dir.rglob("*")):
        if not p.is_file() or "inbox" in p.relative_to(tier_dir).parts:
            continue
        if p.suffix.lower() in AUDIO_EXTS or p.name in meta_names:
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

    local_tier = collect_local_files(tier_name, local_dir)
    if tier_name == "tier2_learner":
        verify_tier2_manifest(local_dir, local_tier)

    token = load_hf_token()
    api = HfApi(token=token)
    remote_all = api.list_repo_files(repo_id=REPO_ID, repo_type="dataset")
    remote_tier = {f[len(prefix) :] for f in remote_all if f.startswith(prefix)}

    synced = sorted(k for k in local_tier if k in remote_tier)
    missing = sorted(k for k in local_tier if k not in remote_tier)

    print(f"\n=== HF DATASET SYNC CHECK | Tier: {tier_name} ===")
    print(f"  Local Dir       : {local_dir}")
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
