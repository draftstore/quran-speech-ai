import argparse
import io
import json
import math
import shutil
import subprocess
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import soundfile as sf
import yaml

# =====================================================
# PROJECT PATHS (PORTABLE / RELATIVE)
# =====================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GOLD_MANIFEST = (
    PROJECT_ROOT / "processed" / "manifests" / "dataset_gold_asr_manifest.parquet"
)
CONFIG_YAML = PROJECT_ROOT / "configs" / "gold_shard_config.yaml"
SHARDS_BASE_DIR = PROJECT_ROOT / "processed" / "gold_shards"
REPORTS_DIR = PROJECT_ROOT / "reports"

FORMAT_SPECS = {
    "ogg_opus": {"sf_format": "OGG", "sf_subtype": "OPUS", "ext": "ogg"},
    "flac": {"sf_format": "FLAC", "sf_subtype": "PCM_16", "ext": "flac"},
}

PARQUET_SCHEMA = pa.schema(
    [
        ("audio_id", pa.string()),
        (
            "audio",
            pa.struct([("bytes", pa.binary()), ("path", pa.string())]),
        ),
        ("canonical_reciter_id", pa.string()),
        ("surah_number", pa.int16()),
        ("ayah_number", pa.int16()),
        ("text_uthmani", pa.string()),
        ("text_normalized", pa.string()),
        ("duration_seconds", pa.float32()),
        ("qiraah", pa.string()),
        ("split", pa.string()),
        ("source_dataset", pa.string()),
    ]
)


def load_config() -> dict:
    if not CONFIG_YAML.is_file():
        raise FileNotFoundError(f"Config missing: {CONFIG_YAML}")
    with CONFIG_YAML.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def strip_id3_tags(raw_bytes: bytes) -> bytes:
    """Strip leading ID3v2 and trailing ID3v1 tags in memory."""
    data = raw_bytes
    if len(data) >= 10 and data[:3] == b"ID3":
        size_bytes = data[6:10]
        tag_size = (
            ((size_bytes[0] & 0x7F) << 21)
            | ((size_bytes[1] & 0x7F) << 14)
            | ((size_bytes[2] & 0x7F) << 7)
            | (size_bytes[3] & 0x7F)
        )
        offset = 10 + tag_size
        if offset < len(data):
            data = data[offset:]
    if len(data) > 128 and data[-128:-125] == b"TAG":
        data = data[:-128]
    return data


class ThreadZipCache:
    """Thread-local read-only ZipFile handle cache."""

    def __init__(self) -> None:
        self._local = threading.local()
        self._lock = threading.Lock()
        self._all_handles: list[zipfile.ZipFile] = []

    def read_audio_bytes(self, file_path: str) -> bytes:
        if "::" not in file_path:
            return Path(file_path).read_bytes()

        archive_path, inner_path = file_path.split("::", 1)
        handles: dict[str, zipfile.ZipFile] = getattr(self._local, "handles", None)
        if handles is None:
            handles = {}
            self._local.handles = handles

        zf = handles.get(archive_path)
        if zf is None:
            zf = zipfile.ZipFile(archive_path, "r")
            handles[archive_path] = zf
            with self._lock:
                self._all_handles.append(zf)

        return zf.read(inner_path)

    def close_all(self) -> None:
        with self._lock:
            for zf in self._all_handles:
                try:
                    zf.close()
                except Exception:
                    pass
            self._all_handles.clear()


def transcode_audio_bytes(
    raw_bytes: bytes,
    ffmpeg_bin: str,
    sample_rate: int,
    channels: int,
    audio_format: str,
    timeout_s: int,
    recovery_method: str,
) -> bytes:
    """Decode via FFmpeg to raw PCM, then encode in a seekable BytesIO buffer."""
    payload = (
        strip_id3_tags(raw_bytes) if recovery_method == "ID3_RECOVERY" else raw_bytes
    )

    cmd = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        "pipe:0",
        "-vn",
        "-ar",
        str(sample_rate),
        "-ac",
        str(channels),
        "-f",
        "s16le",
        "pipe:1",
    ]
    proc = subprocess.run(
        cmd,
        input=payload,
        capture_output=True,
        timeout=timeout_s,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"FFmpeg decode error (code {proc.returncode}): {err}")

    pcm_bytes = proc.stdout
    if len(pcm_bytes) % 2 != 0:
        pcm_bytes = pcm_bytes[:-1]

    pcm = np.frombuffer(pcm_bytes, dtype=np.int16)
    if channels > 1:
        pcm = pcm.reshape(-1, channels)

    spec = FORMAT_SPECS[audio_format]
    buf = io.BytesIO()
    sf.write(
        buf,
        pcm,
        sample_rate,
        format=spec["sf_format"],
        subtype=spec["sf_subtype"],
    )
    return buf.getvalue()


def build_shard_plan(df: pd.DataFrame, cfg: dict, mode: str) -> list[dict]:
    audio_cfg = cfg["audio"]
    shard_size = int(cfg["sharding"]["records_per_shard"])
    mode_limits = cfg["modes"][mode]["max_records_per_split"]

    eligible = df[df["split"].isin(["train", "val", "test"])].copy()
    if audio_cfg.get("only_within_30s", True):
        eligible = eligible[eligible["within_30s_limit"]].copy()

    # Deterministic ordering so shard boundaries never shift across resumes
    eligible = eligible.sort_values(
        ["split", "canonical_reciter_id", "surah_number", "ayah_number", "audio_id"]
    ).reset_index(drop=True)

    plan: list[dict] = []
    for split_name in ["train", "val", "test"]:
        sub = eligible[eligible["split"] == split_name].reset_index(drop=True)
        limit = mode_limits.get(split_name)
        if limit is not None:
            sub = sub.head(int(limit)).reset_index(drop=True)

        total_rows = len(sub)
        num_shards = math.ceil(total_rows / shard_size) if total_rows else 0
        for idx in range(num_shards):
            start = idx * shard_size
            end = min(start + shard_size, total_rows)
            shard_df = sub.iloc[start:end]
            out_path = (
                SHARDS_BASE_DIR / mode / split_name / f"{split_name}-{idx:05d}.parquet"
            )
            plan.append(
                {
                    "split": split_name,
                    "shard_idx": idx,
                    "shard_name": f"{split_name}-{idx:05d}",
                    "out_path": out_path,
                    "rows": shard_df,
                }
            )
    return plan


def process_single_shard(
    shard_spec: dict,
    cfg: dict,
    ffmpeg_bin: str,
    failures_log: Path,
) -> dict:
    audio_cfg = cfg["audio"]
    sched_cfg = cfg["scheduler"]
    audio_format = str(audio_cfg.get("format", "ogg_opus")).lower()
    if audio_format not in FORMAT_SPECS:
        raise ValueError(f"Unsupported audio format: {audio_format}")

    ext = FORMAT_SPECS[audio_format]["ext"]
    sample_rate = int(audio_cfg["sample_rate"])
    channels = int(audio_cfg["channels"])
    workers = int(sched_cfg["ffmpeg_workers"])
    timeout_s = int(sched_cfg["ffmpeg_timeout_seconds"])
    compression = str(cfg["sharding"].get("compression", "snappy"))

    out_path: Path = shard_spec["out_path"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".parquet.tmp")

    rows_df: pd.DataFrame = shard_spec["rows"]
    records = rows_df.to_dict(orient="records")
    zip_cache = ThreadZipCache()

    def _convert(rec: dict) -> tuple[dict | None, dict | None]:
        try:
            raw_bytes = zip_cache.read_audio_bytes(str(rec["file_path"]))
            encoded_bytes = transcode_audio_bytes(
                raw_bytes=raw_bytes,
                ffmpeg_bin=ffmpeg_bin,
                sample_rate=sample_rate,
                channels=channels,
                audio_format=audio_format,
                timeout_s=timeout_s,
                recovery_method=str(rec.get("recovery_method", "NONE")),
            )
            row_out = {
                "audio_id": str(rec["audio_id"]),
                "audio": {
                    "bytes": encoded_bytes,
                    "path": f"{rec['audio_id']}.{ext}",
                },
                "canonical_reciter_id": str(rec["canonical_reciter_id"]),
                "surah_number": int(rec["surah_number"]),
                "ayah_number": int(rec["ayah_number"]),
                "text_uthmani": str(rec["text_uthmani"]),
                "text_normalized": str(rec["text_normalized"]),
                "duration_seconds": float(rec["final_duration_seconds"]),
                "qiraah": str(rec["qiraah"]),
                "split": str(rec["split"]),
                "source_dataset": str(rec["source_dataset"]),
            }
            return row_out, None
        except Exception as exc:
            err_rec = {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "shard_name": shard_spec["shard_name"],
                "audio_id": str(rec["audio_id"]),
                "file_path": str(rec["file_path"]),
                "error": str(exc),
            }
            return None, err_rec

    t0 = time.perf_counter()
    ok_rows: list[dict] = []
    fail_rows: list[dict] = []

    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for ok, err in pool.map(_convert, records):
                if ok is not None:
                    ok_rows.append(ok)
                elif err is not None:
                    fail_rows.append(err)
    finally:
        zip_cache.close_all()

    if fail_rows:
        failures_log.parent.mkdir(parents=True, exist_ok=True)
        with failures_log.open("a", encoding="utf-8") as f:
            for item in fail_rows:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")

    if not ok_rows:
        raise RuntimeError(f"Shard {shard_spec['shard_name']} produced 0 valid rows!")

    table = pa.Table.from_pylist(ok_rows, schema=PARQUET_SCHEMA)
    pq.write_table(table, tmp_path, compression=compression)
    tmp_path.replace(out_path)

    elapsed = time.perf_counter() - t0
    size_mb = out_path.stat().st_size / (1024 * 1024)
    hours = sum(r["duration_seconds"] for r in ok_rows) / 3600.0

    return {
        "shard_name": shard_spec["shard_name"],
        "rows_written": len(ok_rows),
        "rows_failed": len(fail_rows),
        "hours": round(hours, 3),
        "size_mb": round(size_mb, 2),
        "elapsed_s": round(elapsed, 1),
    }


def write_status_summary(plan: list[dict], mode: str, audio_format: str) -> dict:
    completed = [s for s in plan if s["out_path"].is_file()]
    total_size_mb = sum(s["out_path"].stat().st_size / (1024 * 1024) for s in completed)
    total_records = sum(len(s["rows"]) for s in plan)
    done_records = sum(len(s["rows"]) for s in completed)

    status = {
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "audio_format": audio_format,
        "total_planned_shards": len(plan),
        "completed_shards": len(completed),
        "remaining_shards": len(plan) - len(completed),
        "total_planned_records": int(total_records),
        "completed_records": int(done_records),
        "completion_percent": round(
            (len(completed) / len(plan) * 100.0) if plan else 100.0, 2
        ),
        "total_disk_gb": round(total_size_mb / 1024.0, 3),
        "is_complete": len(completed) == len(plan),
    }
    status_path = REPORTS_DIR / f"gold_shard_status_{mode}.json"
    status_path.parent.mkdir(parents=True, exist_ok=True)
    with status_path.open("w", encoding="utf-8") as f:
        json.dump(status, f, indent=2)
    return status


def main() -> None:
    parser = argparse.ArgumentParser(
        description="QuranAI Phase 2C: Gold Audio Parquet Shard Worker"
    )
    parser.add_argument("--mode", choices=["pilot", "full"], default="pilot")
    parser.add_argument(
        "--max-shards",
        type=int,
        default=4,
        help="Max shards to build in this worker cycle",
    )
    args = parser.parse_args()

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg executable not found in PATH.")

    cfg = load_config()
    audio_format = str(cfg["audio"].get("format", "ogg_opus")).lower()
    if not GOLD_MANIFEST.is_file():
        raise FileNotFoundError(f"Gold manifest missing: {GOLD_MANIFEST}")

    df = pd.read_parquet(GOLD_MANIFEST)
    plan = build_shard_plan(df, cfg, args.mode)
    pending = [s for s in plan if not s["out_path"].is_file()]

    if not pending:
        status = write_status_summary(plan, args.mode, audio_format)
        print(
            f"[DONE] Mode '{args.mode}' is 100% complete "
            f"({status['completed_shards']} shards, {status['total_disk_gb']} GB)."
        )
        return

    batch = pending[: args.max_shards]
    failures_log = REPORTS_DIR / f"gold_shard_failures_{args.mode}.jsonl"

    print(
        f"[WORKER] Mode={args.mode} | Format={audio_format} | "
        f"Pending={len(pending)}/{len(plan)} | Processing {len(batch)} shard(s)..."
    )
    for spec in batch:
        res = process_single_shard(spec, cfg, ffmpeg_bin, failures_log)
        print(
            f"  [OK] {res['shard_name']} | "
            f"{res['rows_written']:,} rows ({res['rows_failed']} err) | "
            f"{res['hours']:.2f} hrs | {res['size_mb']:.1f} MB | "
            f"{res['elapsed_s']:.1f}s"
        )

    status = write_status_summary(plan, args.mode, audio_format)
    print(
        f"[PROGRESS] {status['completed_shards']}/{status['total_planned_shards']} "
        f"shards ({status['completion_percent']}%) | "
        f"Disk used: {status['total_disk_gb']} GB"
    )


if __name__ == "__main__":
    main()
