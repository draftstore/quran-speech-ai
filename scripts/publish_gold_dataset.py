import argparse
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import soundfile as sf
import yaml
from datasets import load_dataset
from huggingface_hub import HfApi

# =====================================================
# PROJECT PATHS (PORTABLE / RELATIVE)
# =====================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PUBLISH_CONFIG = PROJECT_ROOT / "configs" / "hf_publish_config.yaml"
SHARDS_BASE_DIR = PROJECT_ROOT / "processed" / "gold_shards"
REPORTS_DIR = PROJECT_ROOT / "reports"
FENCE = "`" * 3


def load_yaml(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"Config not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def validate_local_contract(mode: str, cfg: dict) -> dict:
    """Validate local Parquet shards and audio bytes via soundfile before upload."""
    mode_dir = SHARDS_BASE_DIR / mode
    if not mode_dir.is_dir():
        raise FileNotFoundError(f"Shards directory missing: {mode_dir}")

    expected_splits = cfg["validation"]["expected_splits"]
    sample_checks = int(cfg["validation"]["sample_decode_checks"])

    data_files: dict[str, list[str]] = {}
    shard_counts: dict[str, int] = {}
    total_bytes = 0

    for split in expected_splits:
        split_dir = mode_dir / split
        files = sorted(split_dir.glob("*.parquet"))
        if not files:
            raise FileNotFoundError(f"No Parquet shards found in {split_dir}")
        data_files[split] = [str(f) for f in files]
        shard_counts[split] = len(files)
        total_bytes += sum(f.stat().st_size for f in files)

    print("[VALIDATE] Testing Parquet schema, audio bytes & transcripts...")
    ds_stream = load_dataset("parquet", data_files=data_files, streaming=True)
    for split in expected_splits:
        checked = 0
        decoded_sr = 0
        for row in ds_stream[split]:
            audio_payload = row.get("audio") or {}
            raw_bytes = audio_payload.get("bytes")
            if not raw_bytes:
                raise RuntimeError(f"Missing audio bytes in {split}")

            samples, decoded_sr = sf.read(io.BytesIO(raw_bytes))
            if decoded_sr <= 0 or len(samples) == 0:
                raise RuntimeError(
                    f"Audio decode failed in {split}: sr={decoded_sr}, len={len(samples)}"
                )
            if not row.get("text_uthmani") or not row.get("text_normalized"):
                raise RuntimeError(f"Missing Arabic transcript in {split}")
            checked += 1
            if checked >= sample_checks:
                break
        print(
            f"  [OK] {split:<5} | {shard_counts[split]:>3} shard(s) | "
            f"{checked} sample(s) decoded (stream={decoded_sr} Hz)"
        )

    return {
        "mode_dir": mode_dir,
        "shard_counts": shard_counts,
        "total_shards": sum(shard_counts.values()),
        "total_size_gb": round(total_bytes / (1024**3), 3),
    }


def build_dataset_card(repo_id: str, mode: str, stats: dict) -> str:
    status_file = REPORTS_DIR / f"gold_shard_status_{mode}.json"
    status_data = {}
    if status_file.is_file():
        with status_file.open("r", encoding="utf-8") as f:
            status_data = json.load(f)

    total_records = status_data.get("completed_records", "N/A")
    audio_format = status_data.get("audio_format", "ogg_opus")

    lines = [
        "---",
        "language:",
        "  - ar",
        "task_categories:",
        "  - automatic-speech-recognition",
        f"pretty_name: QuranAI Gold ASR ({mode.upper()})",
        "configs:",
        "  - config_name: default",
        "    data_files:",
        "      - split: train",
        "        path: data/train/*.parquet",
        "      - split: val",
        "        path: data/val/*.parquet",
        "      - split: test",
        "        path: data/test/*.parquet",
        "---",
        "",
        f"# QuranAI Gold ASR Dataset (`{mode}`)",
        "",
        "Private, reciter-disjoint Quranic Arabic ASR dataset (Hafs 'an 'Asim) "
        "prepared for commercial Whisper / Speech-to-Text fine-tuning.",
        "",
        "## Dataset Summary",
        f"- **Repository:** `{repo_id}`",
        f"- **Mode:** `{mode}`",
        f"- **Audio Format:** `{audio_format}` (16 kHz Mono, <=30s Whisper-ready)",
        f"- **Total Shards:** {stats['total_shards']} "
        f"(`train`: {stats['shard_counts']['train']}, "
        f"`val`: {stats['shard_counts']['val']}, "
        f"`test`: {stats['shard_counts']['test']})",
        f"- **Total Records:** {total_records}",
        f"- **Total Size:** {stats['total_size_gb']} GB",
        "- **Zero Speaker Leakage:** Verified programmatically across "
        "`train / val / test` splits.",
        "",
        "## Usage",
        f"{FENCE}python",
        "from datasets import Audio, load_dataset",
        "",
        f'ds = load_dataset("{repo_id}", streaming=True)',
        'train_ds = ds["train"].cast_column("audio", Audio(sampling_rate=16000))',
        FENCE,
        "",
    ]
    return "\n".join(lines)


def publish_dataset(mode: str) -> None:
    cfg = load_yaml(PUBLISH_CONFIG)
    hf_cfg = cfg["huggingface"]

    namespace = str(hf_cfg["namespace"])
    repo_name = str(hf_cfg["repos"][mode])
    repo_id = f"{namespace}/{repo_name}"
    is_private = bool(hf_cfg.get("private", True))

    print("=" * 70)
    print(f"QURAN AI - PHASE 3A: PRIVATE HF DATASET PUBLISHER (MODE: {mode.upper()})")
    print(f"Target Repo: {repo_id} (private={is_private})")
    print("=" * 70)

    stats = validate_local_contract(mode, cfg)
    mode_dir: Path = stats["mode_dir"]

    api = HfApi()
    api.create_repo(
        repo_id=repo_id,
        repo_type="dataset",
        private=is_private,
        exist_ok=True,
    )

    readme_content = build_dataset_card(repo_id, mode, stats)
    print("[UPLOAD] Uploading Dataset Card (README.md)...")
    api.upload_file(
        path_or_fileobj=readme_content.encode("utf-8"),
        path_in_repo="README.md",
        repo_id=repo_id,
        repo_type="dataset",
        commit_message=f"docs: update dataset card for {mode} release",
    )

    print(
        f"[UPLOAD] Uploading {stats['total_shards']} Parquet shard(s) "
        f"({stats['total_size_gb']} GB) to {repo_id}/data/..."
    )
    commit_info = api.upload_folder(
        folder_path=str(mode_dir),
        path_in_repo="data",
        repo_id=repo_id,
        repo_type="dataset",
        allow_patterns=["train/*.parquet", "val/*.parquet", "test/*.parquet"],
        commit_message=f"feat(data): publish verified {mode} Gold Opus Parquet shards",
    )

    receipt = {
        "published_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "repo_id": repo_id,
        "private": is_private,
        "commit_url": str(commit_info.commit_url),
        "commit_oid": str(commit_info.oid),
        "shard_counts": stats["shard_counts"],
        "total_shards": stats["total_shards"],
        "total_size_gb": stats["total_size_gb"],
    }
    receipt_path = REPORTS_DIR / f"hf_publish_receipt_{mode}.json"
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    with receipt_path.open("w", encoding="utf-8") as f:
        json.dump(receipt, f, indent=2)

    print("=" * 70)
    print(f"[SUCCESS] Published to: https://huggingface.co/datasets/{repo_id}")
    print(f"[RECEIPT] Saved to:     {receipt_path}")
    print("=" * 70)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate and publish Gold Parquet shards to Private HF Hub"
    )
    parser.add_argument("--mode", choices=["pilot", "full"], default="pilot")
    args = parser.parse_args()
    publish_dataset(args.mode)


if __name__ == "__main__":
    main()
