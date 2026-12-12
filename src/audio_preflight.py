from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import subprocess
import tempfile
from typing import Any

import librosa
import numpy as np

TARGET_SR = 16000
MIN_DURATION_SEC = 0.15
SILENCE_RMS_THRESHOLD = 1e-5
CLIPPING_AMPLITUDE_THRESHOLD = 0.999
MAX_CLIPPING_RATIO = 0.05


class AudioPreflightError(RuntimeError):
    """Raised when an audio file fails mandatory preflight validation."""


@dataclass(frozen=True)
class AudioLoadResult:
    waveform: np.ndarray
    sample_rate: int
    loader_used: str
    duration_sec: float
    rms: float
    clipping_ratio: float
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_rate": self.sample_rate,
            "loader_used": self.loader_used,
            "duration_sec": round(self.duration_sec, 4),
            "rms": round(self.rms, 6),
            "clipping_ratio": round(self.clipping_ratio, 6),
            "warnings": list(self.warnings),
        }


def _has_known_audio_header(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            header = fh.read(16)
    except OSError:
        return False

    if len(header) < 4:
        return False
    if header.startswith((b"ID3", b"RIFF", b"fLaC", b"OggS")):
        return True
    if header[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"\xff\xe3"):
        return True
    if b"ftyp" in header[4:12]:
        return True
    # Allow MP3 frames preceded by padding/tags within first 16 bytes
    for idx in range(len(header) - 1):
        if header[idx] == 0xFF and (header[idx + 1] & 0xE0) == 0xE0:
            return True
    return False


def _decode_with_ffmpeg_wav(audio_file: Path, target_sr: int = TARGET_SR) -> tuple[np.ndarray, int]:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_wav = Path(tmp.name)

    try:
        completed = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(audio_file),
                "-ac",
                "1",
                "-ar",
                str(target_sr),
                "-f",
                "wav",
                str(tmp_wav),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode != 0 or not tmp_wav.exists() or tmp_wav.stat().st_size == 0:
            stderr_msg = (completed.stderr or "").strip()
            raise AudioPreflightError(f"ffmpeg decode failed for {audio_file.name}: {stderr_msg}")
        waveform, sr = librosa.load(str(tmp_wav), sr=target_sr, mono=True)
        return np.asarray(waveform, dtype=np.float32), int(sr)
    finally:
        if tmp_wav.exists():
            try:
                tmp_wav.unlink()
            except OSError:
                pass


def inspect_and_load_audio(audio_file: Path, target_sr: int = TARGET_SR) -> AudioLoadResult:
    """Validate, decode (with ffmpeg fallback), and run signal sanity checks on audio."""
    if not audio_file.exists() or not audio_file.is_file():
        raise AudioPreflightError(f"Audio file not found: {audio_file}")

    size_bytes = audio_file.stat().st_size
    if size_bytes < 128:
        raise AudioPreflightError(f"Audio file too small ({size_bytes} bytes): {audio_file}")

    if not _has_known_audio_header(audio_file):
        raise AudioPreflightError(f"Unrecognized or corrupted audio container header: {audio_file}")

    loader_used = "ffmpeg_pipe"
    if audio_file.suffix.lower() == ".mp3":
        try:
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-i",
                    str(audio_file),
                    "-f",
                    "f32le",
                    "-acodec",
                    "pcm_f32le",
                    "-ar",
                    str(target_sr),
                    "-ac",
                    "1",
                    "pipe:1",
                ],
                capture_output=True,
                check=False,
            )
            if proc.returncode != 0 or not proc.stdout:
                raise AudioPreflightError(proc.stderr.decode("utf-8", errors="ignore").strip())
            waveform = np.frombuffer(proc.stdout, dtype=np.float32).copy()
            sr = int(target_sr)
        except Exception:
            loader_used = "librosa_sndfile"
            waveform, sr = librosa.load(str(audio_file), sr=target_sr, mono=True)
            waveform = np.asarray(waveform, dtype=np.float32)
            sr = int(sr)
    else:
        loader_used = "librosa_sndfile"
        try:
            waveform, sr = librosa.load(str(audio_file), sr=target_sr, mono=True)
            waveform = np.asarray(waveform, dtype=np.float32)
            sr = int(sr)
        except Exception as primary_exc:
            try:
                waveform, sr = _decode_with_ffmpeg_wav(audio_file, target_sr=target_sr)
                loader_used = "ffmpeg_wav_fallback"
            except Exception as fallback_exc:
                raise AudioPreflightError(
                    f"Both primary and ffmpeg loaders failed for {audio_file.name}: "
                    f"{type(primary_exc).__name__}: {primary_exc} | {fallback_exc}"
                ) from fallback_exc

    if waveform.ndim != 1 or waveform.size == 0:
        raise AudioPreflightError(f"Empty waveform decoded for {audio_file}")

    if not np.isfinite(waveform).all():
        raise AudioPreflightError(f"Non-finite (NaN/Inf) samples detected in {audio_file}")

    duration_sec = float(waveform.size) / float(sr)
    if duration_sec < MIN_DURATION_SEC:
        raise AudioPreflightError(
            f"Audio duration ({duration_sec:.3f}s) below minimum threshold ({MIN_DURATION_SEC}s): {audio_file}"
        )

    rms = float(np.sqrt(np.mean(np.square(waveform, dtype=np.float64))))
    if math.isnan(rms) or math.isinf(rms):
        raise AudioPreflightError(f"Invalid RMS energy computed for {audio_file}")

    clipping_ratio = float(np.mean(np.abs(waveform) >= CLIPPING_AMPLITUDE_THRESHOLD))

    warnings_list: list[str] = []
    if rms < SILENCE_RMS_THRESHOLD:
        warnings_list.append(f"LOW_ENERGY_SILENCE(rms={rms:.2e})")
    if clipping_ratio > MAX_CLIPPING_RATIO:
        warnings_list.append(f"HIGH_CLIPPING(ratio={clipping_ratio:.4f})")

    return AudioLoadResult(
        waveform=waveform,
        sample_rate=sr,
        loader_used=loader_used,
        duration_sec=duration_sec,
        rms=rms,
        clipping_ratio=clipping_ratio,
        warnings=tuple(warnings_list),
    )
