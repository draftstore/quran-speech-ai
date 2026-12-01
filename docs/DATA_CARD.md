# QuranAI Data Card

## Dataset Overview

The QuranAI audio corpus aggregates **326,333 audio files** (`.mp3` and `.wav`) across 9 raw dataset sources stored in read-only archives.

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

## Format Distribution

- **`.mp3`**: 290,313 files (all `WARNING` and `DECODE_ERROR` cases occurred exclusively in `.mp3` files).
- **`.wav`**: 36,020 files (100% `PASS` rate on initial `soundfile` scan).

## Standardization & Recovery Policy

1. **Standard Target Audio Spec:** 16,000 Hz sample rate, 1 channel (mono), 16-bit signed little-endian PCM (`pcm_s16le`).
2. **Duration Tolerance:** Decoded durations differing by `<= 2.0%` from reference durations are marked `DECODE_PASS`; higher deviations are flagged for review (`DURATION_REVIEW` / `HEADER_DURATION_REVIEW`).
3. **ID3 Recovery:** When FFmpeg strict decoding (`-xerror -err_detect explode`) fails on MP3 files, leading ID3v2 and trailing ID3v1 metadata tags are stripped in memory before re-decoding.
4. **Data Immutability:** Raw archives are never modified; all validation reports and derived artifacts are written to `reports/` and `processed/`.
