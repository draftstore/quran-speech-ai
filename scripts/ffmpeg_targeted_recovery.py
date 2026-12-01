import shutil
import zipfile
import tempfile
import subprocess
import time
from pathlib import Path

import pandas as pd
from tqdm import tqdm

PROJECT_ROOT = Path(r"D:\QuranAI")
REPORT_DIR = PROJECT_ROOT / "reports"
TEMP_DIR = PROJECT_ROOT / "processed"

INPUT_REPORT = REPORT_DIR / "ffmpeg_pilot_report.csv"
OUTPUT_REPORT = REPORT_DIR / "ffmpeg_targeted_recovery_report.csv"

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")

TIMEOUT = 120
DURATION_THRESHOLD = 2.0


def decode_audio_only(audio_path, sample_rate, channels):

    command = [
        FFMPEG,
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-vn",
        "-sn",
        "-dn",
        "-i",
        str(audio_path),
        "-map",
        "0:a:0",
        "-vn",
        "-sn",
        "-dn",
        "-map_metadata",
        "-1",
        "-ac",
        str(channels),
        "-ar",
        str(sample_rate),
        "-c:a",
        "pcm_s16le",
        "-f",
        "s16le",
        "pipe:1",
    ]

    with tempfile.TemporaryFile(dir=TEMP_DIR) as pcm:

        result = subprocess.run(
            command, stdout=pcm, stderr=subprocess.PIPE, timeout=TIMEOUT
        )

        error_message = result.stderr.decode("utf-8", errors="replace").strip()

        if result.returncode != 0 or error_message:

            raise RuntimeError(error_message or "Audio decoding failed")

        pcm.seek(0, 2)
        decoded_bytes = pcm.tell()

    if decoded_bytes <= 0:
        raise RuntimeError("No decoded audio samples")

    bytes_per_frame = channels * 2

    if decoded_bytes % bytes_per_frame:
        raise RuntimeError("Incomplete PCM frame")

    frames = decoded_bytes // bytes_per_frame
    duration = frames / sample_rate

    return frames, duration


def recover_sample(row, archive, temp_directory):

    result = {
        "file_path": row["file_path"],
        "sample_category": row["sample_category"],
        "previous_status": row["new_status"],
        "previous_error": row["details"],
        "sample_rate": row["sample_rate"],
        "channels": row["channels"],
        "soundfile_duration": row["soundfile_duration"],
        "decoded_frames": "",
        "recovered_duration": "",
        "duration_difference_percent": "",
        "recovery_status": "",
        "details": "",
    }

    audio_path = temp_directory / "sample.mp3"

    try:

        member = row["file_path"].split("::", 1)[1]

        with archive.open(member) as source:
            with open(audio_path, "wb") as destination:
                shutil.copyfileobj(source, destination)

        sample_rate = int(row["sample_rate"])
        channels = int(row["channels"])

        if sample_rate <= 0 or channels <= 0:
            raise ValueError("Invalid audio properties")

        frames, duration = decode_audio_only(audio_path, sample_rate, channels)

        result["decoded_frames"] = frames
        result["recovered_duration"] = round(duration, 6)

        original_duration = row["soundfile_duration"]

        if pd.notna(original_duration) and float(original_duration) > 0:

            difference = (
                abs(duration - float(original_duration)) / float(original_duration)
            ) * 100

            result["duration_difference_percent"] = round(difference, 6)

            if difference > DURATION_THRESHOLD:
                result["recovery_status"] = "DURATION_REVIEW"
            else:
                result["recovery_status"] = "RECOVERED"

        else:

            result["recovery_status"] = "DECODED_UNVERIFIED"

    except subprocess.TimeoutExpired:

        result["recovery_status"] = "TIMEOUT"
        result["details"] = "FFmpeg exceeded timeout"

    except Exception as error:

        result["recovery_status"] = "FAILED"
        result["details"] = str(error)

    finally:

        audio_path.unlink(missing_ok=True)

    return result


def main():

    start_time = time.time()

    print("=" * 65)
    print("QURAN AI - TARGETED AUDIO RECOVERY TEST")
    print("=" * 65)

    if not FFMPEG or not FFPROBE:
        print("[ERROR] FFmpeg or FFprobe not found.")
        return

    if not INPUT_REPORT.is_file():
        print("[ERROR] Pilot report not found.")
        return

    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(INPUT_REPORT, low_memory=False)

    failed = df[df["new_status"] == "DECODE_FAILED"].copy()

    if failed.empty:
        print("No failed audio found.")
        return

    failed["archive_path"] = failed["file_path"].apply(
        lambda value: value.split("::", 1)[0]
    )

    print(f"Failed Audio Selected: {len(failed)}")
    print(f"Affected Archives: {failed['archive_path'].nunique()}")
    print("Recovery Mode: Audio Stream Only")
    print()

    results = []

    with tempfile.TemporaryDirectory(dir=TEMP_DIR) as directory:

        temp_directory = Path(directory)

        with tqdm(total=len(failed), desc="Targeted Recovery", unit="file") as progress:

            for archive_path, group in failed.groupby("archive_path"):

                with zipfile.ZipFile(archive_path) as archive:

                    for _, row in group.iterrows():

                        results.append(recover_sample(row, archive, temp_directory))

                        progress.update(1)

    report = pd.DataFrame(results)

    report.to_csv(OUTPUT_REPORT, index=False, encoding="utf-8-sig")

    stats = report["recovery_status"].value_counts()

    recovered = int(stats.get("RECOVERED", 0))

    print("\n" + "=" * 65)
    print("TARGETED AUDIO RECOVERY SUMMARY")
    print("=" * 65)

    print(f"Total Audio Tested: {len(report)}")
    print(f"Recovered: {recovered}")
    print(f"Duration Review: {stats.get('DURATION_REVIEW', 0)}")
    print(f"Decoded Unverified: {stats.get('DECODED_UNVERIFIED', 0)}")
    print(f"Failed: {stats.get('FAILED', 0)}")
    print(f"Timeout: {stats.get('TIMEOUT', 0)}")

    print(f"Recovery Rate: " f"{recovered / len(report) * 100:.2f}%")

    remaining = report[report["recovery_status"] == "FAILED"]

    if not remaining.empty:

        print("\nREMAINING ERROR DETAILS")

        print(remaining[["file_path", "details"]].to_string(index=False))

    print(f"\nElapsed Time: " f"{(time.time() - start_time) / 60:.2f} minutes")

    print(f"Report Saved: {OUTPUT_REPORT}")
    print("TARGETED RECOVERY TEST COMPLETED")
    print("=" * 65)


if __name__ == "__main__":
    main()
