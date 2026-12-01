# QuranAI

[![QuranAI CI](https://github.com/draftstore/quran-speech-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/draftstore/quran-speech-ai/actions/workflows/ci.yml)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Code Style: Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

An end-to-end, production-grade machine learning data engineering and audio processing pipeline for large-scale Quranic speech and recitation datasets (**326,333 audio files** across 9 sources).

---

## Architecture & Pipeline

```mermaid
flowchart LR
    A[Raw ZIP Archives<br/>326,333 Audio Files] --> B[ZIP & Structure Validation]
    B --> C[SoundFile Integrity Scan]
    C -->|209,184 PASS| D[Verified Audio Pool]
    C -->|98,208 WARNING<br/>18,941 DECODE_ERROR| E[FFmpeg 16kHz Mono<br/>Revalidation Pipeline]
    E -->|Header/Tag Corrupt| F[Binary ID3v2/ID3v1<br/>Metadata Stripper]
    F --> E
    E -->|Checkpoint & Resume| G[Revalidation Report<br/>99.86% Recovery Rate]
    D --> H[Unified Master Dataset<br/>Phase 2: ML Training]
    G --> H
```

---

## Key Engineering Highlights

- **Zero-Modification Read-Only Processing:** Streams and validates audio directly from nested ZIP archives without mutating raw source datasets.
- **Binary-Level MP3 Recovery:** Custom ID3v2/ID3v1 tag parser (`remove_id3_metadata`) strips malformed metadata headers to rescue MP3 files rejected by standard decoders.
- **Thermal-Safe Low-Resource Scheduler:** Fault-tolerant checkpointing (every 10 files), automatic resume, Windows `BELOW_NORMAL_PRIORITY_CLASS` execution, and configurable cooling intervals for sustained runs on consumer laptops.
- **Automated CI/CD & Testing:** Enforces code quality (`ruff`) and unit tests (`pytest`) on every push and pull request via GitHub Actions.

---

## Data Validation Progress

### Stage 1: Initial Integrity Scan (`soundfile`)

| Status                                    |       Files |       Share |
| :---------------------------------------- | ----------: | ----------: |
| `PASS`                                    |     209,184 |      64.10% |
| `WARNING` (Header frame mismatch)         |      98,208 |      30.09% |
| `DECODE_ERROR` (MP3 format/header issues) |      18,941 |       5.80% |
| **Total Audio Files Scanned**             | **326,333** | **100.00%** |

### Stage 2: FFmpeg + ID3 Recovery Revalidation (In Progress — 56.11%)

| Metric                                    |               Count | Notes                                                 |
| :---------------------------------------- | ------------------: | :---------------------------------------------------- |
| Target Files (`WARNING` + `DECODE_ERROR`) |             117,149 | Queued for 16 kHz mono PCM decode                     |
| Processed So Far                          |              65,729 | Zero duplicate checkpoint records                     |
| Successfully Decoded                      | 65,640 (**99.86%**) | 61,179 via FFmpeg + 4,463 via ID3 stripping           |
| Failed (`DECODE_FAILED`)                  |          89 (0.14%) | 62 transient Windows temp locks; 27 corrupted streams |

Detailed dataset breakdowns are documented in [`docs/DATA_CARD.md`](docs/DATA_CARD.md) and [`reports/audio_error_analysis.txt`](reports/audio_error_analysis.txt).

---

## Project Structure

```text
QuranAI/
├── .github/workflows/   # GitHub Actions CI pipeline (ruff + pytest)
├── configs/             # Centralized YAML pipeline configuration
├── docs/                # Data Card and technical documentation
├── models/              # Trained model artifacts (gitignored)
├── notebooks/           # Exploratory data analysis & experiments
├── reports/             # Validation summaries (large CSVs gitignored)
├── scripts/             # Integrity checks, FFmpeg recovery & batch schedulers
├── src/                 # Core reusable Python package modules
├── tests/               # Pytest unit test suite
├── .env.example         # Local environment path template
├── .pre-commit-config.yaml
├── pyproject.toml       # Project metadata, Ruff & Pytest config
├── requirements.txt     # Production dependencies
└── requirements-dev.txt # Development & CI dependencies
```

---

## Quick Start

### Prerequisites

- Python 3.11+ (tested on Python 3.13)
- [FFmpeg & FFprobe](https://ffmpeg.org/) installed and available on system `PATH`

### Installation

```bash
git clone [https://github.com/draftstore/quran-speech-ai.git](https://github.com/draftstore/quran-speech-ai.git)
cd quran-speech-ai

python -m venv venv
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1

pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### Environment Configuration

Copy `.env.example` to `.env` and set your local dataset directory:

```bash
cp .env.example .env
```

### Run Verification & Tests

```bash
# Check Python environment, libraries, and storage
python scripts/environment_check.py

# Run unit tests and linter
pytest -v
ruff check scripts/ tests/
```

---

## Roadmap

- [x] **Phase 1A:** Environment validation, ZIP integrity check, and full 326k audio scan
- [x] **Phase 1B:** FFmpeg pilot test, ID3v2/ID3v1 recovery logic, and low-resource batch scheduler
- [x] **Phase 1C:** Repository standardization, unit testing, and GitHub Actions CI
- [ ] **Phase 1D:** Complete remaining 51,420 audio revalidations & retry transient temp-lock files
- [ ] **Phase 2:** Unified master metadata manifest (Parquet) + DVC dataset versioning
- [ ] **Phase 3:** Acoustic modeling / ASR fine-tuning with experiment tracking (MLflow)

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
