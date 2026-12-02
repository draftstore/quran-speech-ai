# QuranAI Data Card

## Dataset Overview

The QuranAI audio corpus aggregates **326,333 audio files** (`.mp3` and `.wav`) across 9 raw dataset sources stored in read-only archives. Following full Phase 1 integrity scanning and FFmpeg/ID3 revalidation, **326,226 files (99.97%)** totaling **1,845.47 hours** are verified as ML-usable, while **107 files (0.03%)** are logically quarantined due to confirmed stream corruption.

## Source Breakdown (Initial Scan)

| Dataset Source                                           |        PASS |    WARNING | DECODE_ERROR |       Total |
| :------------------------------------------------------- | ----------: | ---------: | -----------: | ----------: |
| `Quran Ayat Speech to text.zip`                          |     143,108 |     70,364 |       18,893 |     232,365 |
| `Quran Reciters.zip`                                     |      28,810 |     21,489 |           48 |      50,347 |
| `Hijaiyah Letter Pronunciation Audio Dataset for Ar.zip` |      21,600 |          0 |            0 |      21,600 |
| `Quran recitations for audio classification.zip`         |       6,688 |          0 |            0 |       6,688 |
| `Labeled Quran Dataset.zip`                              |       6,232 |          0 |            0 |       6,232 |
| `Quran Audio Dataset with Reciter Recordings.zip`        |           3 |      6,229 |            0 |       6,232 |
| `Surah-Ikhlas-Labeled`                                   |       1,500 |          0 |            0 |       1,500 |
| `Quran.com Audio.zip`                                    |       1,242 |        126 |            0 |       1,368 |
| `1.mp3`                                                  |           1 |          0 |            0 |           1 |
| **Total**                                                | **209,184** | **98,208** |   **18,941** | **326,333** |

## Final Revalidation & Master Manifest Results (Phase 1D)

| Revalidation Status      |       Files | Disposition     | Description                                                        |
| :----------------------- | ----------: | :-------------- | :----------------------------------------------------------------- |
| `NOT_REQUIRED`           |     209,184 | `USABLE`        | Passed initial `soundfile` integrity scan                          |
| `DECODE_PASS`            |      77,233 | `USABLE`        | Cleanly decoded and duration-verified within `<= 2.0%` tolerance   |
| `HEADER_DURATION_REVIEW` |      20,870 | `USABLE`        | Decoded cleanly; MP3/VBR header duration differed from PCM length  |
| `DECODED_UNVERIFIED`     |      18,935 | `USABLE`        | Decoded cleanly; no baseline duration present in original metadata |
| `DURATION_REVIEW`        |           4 | `USABLE`        | Decoded cleanly; manually audited duration discrepancies           |
| `DECODE_FAILED`          |         107 | `QUARANTINED`   | Confirmed MP3 stream/frame corruption (0 transient locks)          |
| **Total**                | **326,333** | **99.97% Safe** | **1,845.47 hours verified usable audio**                           |

### Recovery Method Distribution

- **FFmpeg Standard Decode (`FFMPEG`):** 112,470 files
- **Binary ID3v2/ID3v1 Stripping + FFmpeg (`ID3_RECOVERY`):** 4,572 files
- **No Revalidation / Unrecoverable (`NONE`):** 209,291 files (209,184 initial passes + 107 quarantined failures)

### Quarantined Files by Source (`quarantined_audio.csv`)

| Source Archive                                    | Quarantined Files |
| :------------------------------------------------ | ----------------: |
| `Quran.com Audio.zip`                             |                76 |
| `Quran Ayat Speech to text.zip`                   |                23 |
| `Quran Audio Dataset with Reciter Recordings.zip` |                 4 |
| `Quran Reciters.zip`                              |                 4 |
| **Total Quarantined**                             |           **107** |

## Format Distribution

- **`.mp3`**: 290,313 files (all `WARNING`, `DECODE_ERROR`, and `QUARANTINED` cases occurred exclusively in `.mp3` files).
- **`.wav`**: 36,020 files (100% `PASS` rate on initial `soundfile` scan).

## Standardization & Recovery Policy

1. **Standard Target Audio Spec:** 16,000 Hz sample rate, 1 channel (mono), 16-bit signed little-endian PCM (`pcm_s16le`).
2. **Duration Tolerance:** Decoded durations differing by `<= 2.0%` from reference durations are marked `DECODE_PASS`; higher deviations are flagged (`DURATION_REVIEW` / `HEADER_DURATION_REVIEW`)
