import json
import shutil
import zipfile
import tempfile
import subprocess
import time
from pathlib import Path
from collections import Counter

import pandas as pd
from tqdm import tqdm

PROJECT_ROOT = Path(r"D:\QuranAI")
REPORT_DIR = PROJECT_ROOT / "reports"
TEMP_DIR = PROJECT_ROOT / "processed"

INPUT_REPORT = REPORT_DIR / "audio_integrity_report.csv"
OUTPUT_REPORT = REPORT_DIR / "ffmpeg_pilot_report.csv"

SAMPLE_SIZE = 100
RANDOM_SEED = 42
WARNING_THRESHOLD = 2.0
TIMEOUT = 120

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")

stats = Counter()


def select_samples():

    df = pd.read_csv(INPUT_REPORT, low_memory=False)

    errors = df[df["status"] == "DECODE_ERROR"].copy()
    warnings = df[df["status"] == "WARNING"].copy()

    frames = (
        warnings["details"]
        .str.extract(r"Expected (\d+) frames; decoded (\d+)")
        .astype(float)
    )

    warnings["difference_percent"] = (
        (frames[0] - frames[1]).abs() / frames[0].replace(0, float("nan"))
    ) * 100

    minor = warnings[warnings["difference_percent"] <= WARNING_THRESHOLD].copy()

    major = warnings[warnings["difference_percent"] > WARNING_THRESHOLD].copy()

    groups = [
        ("DECODE_ERROR", errors),
        ("MINOR_WARNING", minor),
        ("MAJOR_WARNING", major),
    ]

    samples = []

    for category, group in groups:

        selected = group.sample(
            n=min(SAMPLE_SIZE, len(group)), random_state=RANDOM_SEED
        ).copy()

        selected["sample_category"] = category
        samples.append(selected)

        print(f"{category}: {len(selected)} samples")

    return pd.concat(samples, ignore_index=True)


def extract_audio(location, destination):

    parts = location.split("::")

    if len(parts) == 1:
        shutil.copyfile(parts[0], destination)
        return

    with tempfile.TemporaryDirectory(dir=TEMP_DIR) as nested_dir:

        current_archive = Path(parts[0])

        for index, member in enumerate(parts[1:]):

            is_last = index == len(parts[1:]) - 1

            target = (
                destination if is_last else Path(nested_dir) / f"nested_{index}.zip"
            )

            with zipfile.ZipFile(current_archive) as archive:

                with archive.open(member) as source:

                    with open(target, "wb") as output:

                        shutil.copyfileobj(source, output, length=1024 * 1024)

            current_archive = target


def probe_audio(audio_path):

    command = [
        FFPROBE,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(audio_path),
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIMEOUT,
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "FFprobe failed")

    metadata = json.loads(result.stdout)

    streams = metadata.get("streams", [])

    if not streams:
        raise RuntimeError("No audio stream found")

    stream = streams[0]
    file_format = metadata.get("format", {})

    return {
        "codec": stream.get("codec_name", ""),
        "detected_format": file_format.get("format_name", ""),
        "sample_rate": int(stream.get("sample_rate", 0)),
        "channels": int(stream.get("channels", 0)),
        "probe_duration": file_format.get("duration", ""),
    }


def decode_audio(audio_path, channels, sample_rate):

    command = [
        FFMPEG,
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-i",
        str(audio_path),
        "-map",
        "0:a:0",
        "-vn",
        "-sn",
        "-dn",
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

    # Temporary decoded PCM is automatically removed.
    with tempfile.TemporaryFile(dir=TEMP_DIR) as pcm:

        result = subprocess.run(
            command, stdout=pcm, stderr=subprocess.PIPE, timeout=TIMEOUT
        )

        if result.returncode != 0 or result.stderr.strip():
            raise RuntimeError(
                result.stderr.decode("utf-8", errors="replace").strip()
                or "FFmpeg decoding failed"
            )

        pcm.seek(0, 2)
        decoded_bytes = pcm.tell()

    if decoded_bytes == 0:
        raise RuntimeError("No decoded audio samples")

    bytes_per_frame = channels * 2

    if decoded_bytes % bytes_per_frame:
        raise RuntimeError("Incomplete PCM frame")

    frames = decoded_bytes // bytes_per_frame

    return frames / sample_rate


def test_sample(row):

    result = {
        "file_path": row["file_path"],
        "sample_category": row["sample_category"],
        "original_status": row["status"],
        "original_details": row.get("details", ""),
        "soundfile_duration": row.get("duration_seconds", ""),
        "original_difference_percent": row.get("difference_percent", ""),
        "codec": "",
        "detected_format": "",
        "sample_rate": "",
        "channels": "",
        "probe_duration": "",
        "ffmpeg_duration": "",
        "decoder_difference_percent": "",
        "new_status": "",
        "details": "",
    }

    stage = "EXTRACTION"

    try:

        with tempfile.TemporaryDirectory(dir=TEMP_DIR) as directory:

            extension = Path(row["file_path"]).suffix

            audio_path = Path(directory) / f"sample{extension}"

            extract_audio(row["file_path"], audio_path)

            stage = "PROBE"

            metadata = probe_audio(audio_path)
            result.update(metadata)

            sample_rate = metadata["sample_rate"]
            channels = metadata["channels"]

            if sample_rate <= 0 or channels <= 0:
                raise ValueError("Invalid audio properties")

            stage = "DECODE"

            duration = decode_audio(audio_path, channels, sample_rate)

            result["ffmpeg_duration"] = round(duration, 6)

            original_duration = row.get("duration_seconds")

            if pd.notna(original_duration) and float(original_duration) > 0:

                difference = (
                    abs(duration - float(original_duration)) / float(original_duration)
                ) * 100

                result["decoder_difference_percent"] = round(difference, 6)

                if difference > WARNING_THRESHOLD:

                    result["new_status"] = "DURATION_REVIEW"

                else:

                    result["new_status"] = "DECODE_PASS"

            else:

                result["new_status"] = "DECODE_PASS"

    except subprocess.TimeoutExpired:

        result["new_status"] = "TIMEOUT"
        result["details"] = f"{stage}: exceeded {TIMEOUT}s"

    except Exception as error:

        result["new_status"] = f"{stage}_FAILED"
        result["details"] = str(error)

    stats[result["new_status"]] += 1

    return result


def main():

    start_time = time.time()

    print("=" * 65)
    print("QURAN AI - FFMPEG AUDIO RECOVERY PILOT TEST")
    print("=" * 65)

    if not FFMPEG or not FFPROBE:

        print("[ERROR] FFmpeg or FFprobe not found in PATH.")
        return

    if not INPUT_REPORT.is_file():

        print("[ERROR] Audio integrity report not found.")
        return

    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    print(f"FFmpeg: {FFMPEG}")
    print(f"FFprobe: {FFPROBE}\n")

    samples = select_samples()

    if samples.empty:
        print("No eligible samples found.")
        return

    results = []

    for _, row in tqdm(
        samples.iterrows(), total=len(samples), desc="FFmpeg Pilot Test", unit="file"
    ):

        results.append(test_sample(row))

    report = pd.DataFrame(results)

    report.to_csv(OUTPUT_REPORT, index=False, encoding="utf-8-sig")

    print("\n" + "=" * 65)
    print("FFMPEG PILOT TEST SUMMARY")
    print("=" * 65)

    print(f"Total Samples Tested: {len(report)}")
    print(f"Decode Passed: {stats['DECODE_PASS']}")
    print(f"Duration Review: {stats['DURATION_REVIEW']}")
    print(f"Probe Failed: {stats['PROBE_FAILED']}")
    print(f"Decode Failed: {stats['DECODE_FAILED']}")
    print(f"Extraction Failed: {stats['EXTRACTION_FAILED']}")
    print(f"Timeout: {stats['TIMEOUT']}")

    print("\nCATEGORY-WISE RESULTS")

    print(pd.crosstab(report["sample_category"], report["new_status"]).to_string())

    print("\nDETECTED CODECS")

    print(report["codec"].value_counts().to_string())

    print(f"\nElapsed Time: " f"{(time.time() - start_time) / 60:.2f} minutes")

    print(f"Report Saved: {OUTPUT_REPORT}")
    print("FFMPEG PILOT TEST COMPLETED")
    print("=" * 65)


if __name__ == "__main__":
    main()
