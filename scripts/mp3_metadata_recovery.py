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

INPUT_REPORT = REPORT_DIR / "ffmpeg_targeted_recovery_report.csv"
OUTPUT_REPORT = REPORT_DIR / "mp3_metadata_recovery_report.csv"

FFMPEG = shutil.which("ffmpeg")

TIMEOUT = 120
DURATION_THRESHOLD = 2.0


def remove_id3_metadata(data):

    offset = 0
    tags_removed = 0

    # Inspect and remove leading ID3v2 tags.
    while data[offset : offset + 3] == b"ID3":

        header = data[offset : offset + 10]

        if len(header) < 10:
            raise ValueError("Incomplete ID3 header")

        version = header[3]
        flags = header[5]
        size_bytes = header[6:10]

        if version not in (2, 3, 4):
            raise ValueError("Unsupported ID3 version")

        if any(value & 0x80 for value in size_bytes):
            raise ValueError("Invalid ID3 tag size")

        tag_size = (
            (size_bytes[0] << 21)
            | (size_bytes[1] << 14)
            | (size_bytes[2] << 7)
            | size_bytes[3]
        )

        footer_size = 10 if version == 4 and flags & 0x10 else 0

        next_offset = offset + 10 + tag_size + footer_size

        if next_offset >= len(data):
            raise ValueError("Invalid ID3 metadata boundary")

        offset = next_offset
        tags_removed += 1

    audio_data = data[offset:]
    removed_bytes = offset

    # Remove trailing ID3v1 tag, if present.
    if len(audio_data) >= 128 and audio_data[-128:-125] == b"TAG":

        audio_data = audio_data[:-128]
        removed_bytes += 128
        tags_removed += 1

    if not audio_data:
        raise ValueError("No audio data remains")

    return audio_data, tags_removed, removed_bytes


def decode_audio(audio_path, sample_rate, channels):

    command = [
        FFMPEG,
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-err_detect",
        "explode",
        "-f",
        "mp3",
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

        process = subprocess.run(
            command, stdout=pcm, stderr=subprocess.PIPE, timeout=TIMEOUT
        )

        errors = process.stderr.decode("utf-8", errors="replace").strip()

        if process.returncode != 0 or errors:
            raise RuntimeError(errors or "FFmpeg decoding failed")

        pcm.seek(0, 2)
        decoded_bytes = pcm.tell()

    bytes_per_frame = channels * 2

    if decoded_bytes <= 0:
        raise RuntimeError("No decoded audio samples")

    if decoded_bytes % bytes_per_frame:
        raise RuntimeError("Incomplete PCM frame")

    frames = decoded_bytes // bytes_per_frame
    duration = frames / sample_rate

    return frames, duration


def test_audio(row, archive, temp_directory):

    result = {
        "file_path": row["file_path"],
        "previous_error": row["details"],
        "original_size_bytes": "",
        "cleaned_size_bytes": "",
        "id3_tags_removed": "",
        "metadata_bytes_removed": "",
        "sample_rate": row["sample_rate"],
        "channels": row["channels"],
        "soundfile_duration": row["soundfile_duration"],
        "decoded_frames": "",
        "decoded_duration": "",
        "duration_difference_percent": "",
        "status": "",
        "details": "",
    }

    temporary_audio = temp_directory / "cleaned_audio.mp3"

    try:

        member = row["file_path"].split("::", 1)[1]

        original_data = archive.read(member)

        result["original_size_bytes"] = len(original_data)

        cleaned_data, tags, removed_bytes = remove_id3_metadata(original_data)

        result["cleaned_size_bytes"] = len(cleaned_data)
        result["id3_tags_removed"] = tags
        result["metadata_bytes_removed"] = removed_bytes

        temporary_audio.write_bytes(cleaned_data)

        sample_rate = int(row["sample_rate"])
        channels = int(row["channels"])

        if sample_rate <= 0 or channels <= 0:
            raise ValueError("Invalid audio properties")

        frames, duration = decode_audio(temporary_audio, sample_rate, channels)

        result["decoded_frames"] = frames
        result["decoded_duration"] = round(duration, 6)

        original_duration = row["soundfile_duration"]

        if pd.notna(original_duration) and float(original_duration) > 0:

            difference = (
                abs(duration - float(original_duration)) / float(original_duration)
            ) * 100

            result["duration_difference_percent"] = round(difference, 6)

            if difference > DURATION_THRESHOLD:

                result["status"] = "DURATION_REVIEW"

            elif tags > 0:

                result["status"] = "RECOVERED"

            else:

                result["status"] = "DECODED_WITHOUT_ID3"

        else:

            result["status"] = "DECODED_UNVERIFIED"

    except subprocess.TimeoutExpired:

        result["status"] = "TIMEOUT"
        result["details"] = "FFmpeg exceeded timeout"

    except Exception as error:

        result["status"] = "FAILED"
        result["details"] = str(error)

    finally:

        temporary_audio.unlink(missing_ok=True)

    return result


def main():

    start_time = time.time()

    print("=" * 65)
    print("QURAN AI - MP3 ID3 METADATA RECOVERY TEST")
    print("=" * 65)

    if not FFMPEG:
        print("[ERROR] FFmpeg not found in PATH.")
        return

    if not INPUT_REPORT.is_file():
        print("[ERROR] Targeted recovery report not found.")
        return

    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(INPUT_REPORT, low_memory=False)

    failed = df[df["recovery_status"] == "FAILED"].copy()

    if failed.empty:
        print("No failed audio found.")
        return

    failed["archive_path"] = failed["file_path"].apply(
        lambda value: value.split("::", 1)[0]
    )

    print(f"Audio Selected: {len(failed)}")
    print(f"Affected Archives: {failed['archive_path'].nunique()}")
    print("Recovery Mode: ID3 Metadata Removal")
    print("Original Files: Read Only")
    print()

    results = []

    with tempfile.TemporaryDirectory(dir=TEMP_DIR) as directory:

        temp_directory = Path(directory)

        with tqdm(total=len(failed), desc="ID3 Recovery", unit="file") as progress:

            for archive_path, group in failed.groupby("archive_path"):

                with zipfile.ZipFile(archive_path) as archive:

                    for _, row in group.iterrows():

                        results.append(test_audio(row, archive, temp_directory))

                        progress.update(1)

    report = pd.DataFrame(results)

    report.to_csv(OUTPUT_REPORT, index=False, encoding="utf-8-sig")

    stats = report["status"].value_counts()

    recovered = int(stats.get("RECOVERED", 0))

    print("\n" + "=" * 65)
    print("MP3 METADATA RECOVERY SUMMARY")
    print("=" * 65)

    print(f"Total Audio Tested: {len(report)}")

    print(
        "Files With ID3 Metadata Removed:",
        (
            pd.to_numeric(report["id3_tags_removed"], errors="coerce").fillna(0) > 0
        ).sum(),
    )

    print(f"Recovered: {recovered}")
    print(f"Duration Review: {stats.get('DURATION_REVIEW', 0)}")
    print(f"Decoded Without ID3: {stats.get('DECODED_WITHOUT_ID3', 0)}")
    print(f"Decoded Unverified: {stats.get('DECODED_UNVERIFIED', 0)}")
    print(f"Failed: {stats.get('FAILED', 0)}")
    print(f"Timeout: {stats.get('TIMEOUT', 0)}")

    print(f"Recovery Rate: " f"{recovered / len(report) * 100:.2f}%")

    remaining = report[report["status"] == "FAILED"]

    if not remaining.empty:

        print("\nREMAINING ERROR DETAILS")

        print(remaining[["file_path", "details"]].to_string(index=False))

    print(f"\nElapsed Time: " f"{(time.time() - start_time) / 60:.2f} minutes")

    print(f"Report Saved: {OUTPUT_REPORT}")
    print("MP3 METADATA RECOVERY TEST COMPLETED")
    print("=" * 65)


if __name__ == "__main__":
    main()
