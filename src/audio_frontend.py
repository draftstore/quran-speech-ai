"""Layer 1 Audio Front-End: WPE Dereverberation & Silero VAD Non-Speech Immunity.

Industry-standard signal front-end (IEEE WPE + ONNX Silero VAD):
  1. WPE (Weighted Prediction Error, Nakatani et al.) suppresses late room/mosque
     reverberation while remaining transparent on dry studio recordings.
  2. Silero VAD (via faster_whisper ONNX) isolates true speech regions so coughs,
     throat-clearing, and non-speech bursts are never forced onto Arabic phonemes.
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np
from scipy.signal import stft, istft


@dataclass(frozen=True)
class FrontendResult:
    waveform: np.ndarray
    sample_rate: int
    dereverb_applied: bool
    speech_ratio: float


def wpe_dereverb(
    waveform: np.ndarray,
    sr: int = 16000,
    n_fft: int = 512,
    hop_length: int = 128,
    taps: int = 10,
    delay: int = 3,
    iterations: int = 2,
    eps: float = 1e-6,
) -> np.ndarray:
    """Single-channel Weighted Prediction Error (WPE) dereverberation in STFT domain."""
    x = np.asarray(waveform, dtype=np.float32)
    if x.size < n_fft * 4:
        return x

    _, _, Z = stft(x, fs=sr, nperseg=n_fft, noverlap=n_fft - hop_length, window="hann")
    # Z shape: (F, T)
    n_freq, n_frames = Z.shape
    if n_frames <= delay + taps + 2:
        return x

    # Build delayed STFT history tensor: Y_tilde shape (F, T, taps)
    Y_tilde = np.zeros((n_freq, n_frames, taps), dtype=np.complex64)
    for k in range(taps):
        shift = delay + k
        if shift < n_frames:
            Y_tilde[:, shift:, k] = Z[:, : n_frames - shift]

    X_hat = Z.copy()
    eye = np.eye(taps, dtype=np.complex64) * 1e-4

    for _ in range(iterations):
        # Time-varying variance lambda(f, t) = max(|X_hat|^2, eps)
        power = np.maximum(np.abs(X_hat) ** 2, eps)
        inv_power = (1.0 / power).astype(np.float32)  # (F, T)

        # Weighted covariance R(f) = sum_t inv_power(f,t) * y_tilde * y_tilde^H
        # Weighted cross-correlation P(f) = sum_t inv_power(f,t) * y_tilde * Z^*
        Y_w = Y_tilde * inv_power[:, :, None]  # (F, T, taps)
        R = np.einsum("ftk,ftl->fkl", np.conj(Y_tilde), Y_w) + eye[None, :, :]
        P = np.einsum("ftk,ft->fk", np.conj(Y_w), Z)

        # Solve R(f) * g(f) = P(f) for each frequency bin
        try:
            G = np.linalg.solve(R, P[:, :, None])[..., 0]  # (F, taps)
        except np.linalg.LinAlgError:
            break

        reverb_est = np.einsum("ftk,fk->ft", Y_tilde, G)
        X_hat = Z - reverb_est

    _, out = istft(X_hat, fs=sr, nperseg=n_fft, noverlap=n_fft - hop_length, window="hann")
    out = np.asarray(out[: x.size], dtype=np.float32)
    if out.size < x.size:
        out = np.pad(out, (0, x.size - out.size))

    # Match original RMS so downstream acoustic thresholds stay calibrated
    rms_in = float(np.sqrt(np.mean(x**2)) + 1e-9)
    rms_out = float(np.sqrt(np.mean(out**2)) + 1e-9)
    out = out * (rms_in / rms_out)
    return np.clip(out, -1.0, 1.0).astype(np.float32)


def get_speech_mask_silero(
    waveform: np.ndarray,
    sr: int = 16000,
    threshold: float = 0.35,
    min_speech_duration_ms: int = 150,
    min_silence_duration_ms: int = 200,
    speech_pad_ms: int = 80,
) -> tuple[list[dict[str, int]], float]:
    """Run ONNX Silero VAD via faster_whisper to locate speech timestamps."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    opts = VadOptions(
        threshold=threshold,
        min_speech_duration_ms=min_speech_duration_ms,
        min_silence_duration_ms=min_silence_duration_ms,
        speech_pad_ms=speech_pad_ms,
    )
    chunks = get_speech_timestamps(waveform, vad_options=opts, sampling_rate=sr)
    speech_samples = sum(max(0, c["end"] - c["start"]) for c in chunks)
    ratio = float(speech_samples) / float(max(len(waveform), 1))
    return chunks, ratio


def preprocess_recitation_audio(
    waveform: np.ndarray,
    sr: int = 16000,
    apply_dereverb: bool = True,
    apply_vad_gate: bool = False,
) -> FrontendResult:
    """Run Layer 1 front-end preprocessing."""
    x = np.asarray(waveform, dtype=np.float32)
    if apply_dereverb:
        x = wpe_dereverb(x, sr=sr)

    speech_ratio = 1.0
    if apply_vad_gate:
        chunks, speech_ratio = get_speech_mask_silero(x, sr=sr)
        if chunks:
            mask = np.zeros(len(x), dtype=np.float32)
            for c in chunks:
                mask[c["start"] : c["end"]] = 1.0
            x = x * mask

    return FrontendResult(
        waveform=x,
        sample_rate=sr,
        dereverb_applied=apply_dereverb,
        speech_ratio=round(speech_ratio, 4),
    )
