# QuranAI

[![QuranAI CI](https://github.com/draftstore/quran-speech-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/draftstore/quran-speech-ai/actions/workflows/ci.yml)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Code Style: Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

An end-to-end, production-grade machine learning data engineering and audio processing pipeline for large-scale Quranic speech and recitation datasets (**326,333 raw audio files** → **326,226 verified ML-usable files / 1,845.47 hours** across 9 sources).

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
    E -->|117,042 Recovered<br/>99.91% Recovery| D
    E -->|107 Corrupt Streams| Q[Logical Quarantine<br/>quarantined_audio.csv]
    D --> H[Master ML Manifest<br/>326,226 Usable / 1,845.47 hrs]
```

---

## Key Engineering Highlights

- **Zero-Modification Read-Only Processing:** Streams and validates audio directly from nested ZIP archives without mutating raw source datasets (Bronze layer immutability).
- **Binary-Level MP3 Recovery:** Custom ID3v2/ID3v1 tag parser (`remove_id3_metadata`) strips malformed metadata headers to rescue **4,572 MP3 files** rejected by standard decoders.
- **Thermal-Safe Low-Resource Scheduler (v2):** Orchestrator-worker architecture with CLI/YAML configuration, fault-tolerant checkpointing (every 10 files), automatic resume, Windows `BELOW_NORMAL_PRIORITY_CLASS` execution, and configurable cooling intervals.
- **Logical Quarantine & Master Manifest:** Separates 107 confirmed corrupt streams (`DECODE_FAILED`) via manifest-level quarantine (`ml_usable = False`) rather than mutating immutable raw archives.
- **Automated CI/CD & Testing:** Enforces code quality (`ruff`) and unit tests (`pytest`) on every push and pull request via GitHub Actions.

---

## Data Validation Results (Phase 1 Complete)

### Stage 1: Initial Integrity Scan (`soundfile`)

| Status                                    |       Files |       Share |
| :---------------------------------------- | ----------: | ----------: |
| `PASS`                                    |     209,184 |      64.10% |
| `WARNING` (Header frame mismatch)         |      98,208 |      30.09% |
| `DECODE_ERROR` (MP3 format/header issues) |      18,941 |       5.80% |
| **Total Audio Files Scanned**             | **326,333** | **100.00%** |

### Stage 2: FFmpeg + ID3 Recovery Revalidation (Completed — 100.00%)

| Metric                                    |                Count | Notes                                                            |
| :---------------------------------------- | -------------------: | :--------------------------------------------------------------- |
| Target Files (`WARNING` + `DECODE_ERROR`) |              117,149 | Queued for 16 kHz mono PCM decode                                |
| Processed                                 |   117,149 (**100%**) | Completed via v2 batch scheduler + transient lock retry          |
| Successfully Decoded                      | 117,042 (**99.91%**) | 112,470 via FFmpeg + 4,572 via ID3 stripping                     |
| Quarantined (`DECODE_FAILED`)             |          107 (0.09%) | Confirmed codec/stream corruption (0 transient permission locks) |

### Stage 3: Final Master ML Manifest

| Disposition       |       Files |       Share | Total Audio Duration |
| :---------------- | ----------: | ----------: | -------------------: |
| **`USABLE`**      |     326,226 |      99.97% |       1,845.47 hours |
| **`QUARANTINED`** |         107 |       0.03% |                  N/A |
| **Total Corpus**  | **326,333** | **100.00%** |   **1,845.47 hours** |

Detailed dataset breakdowns and audit metrics are documented in [`docs/DATA_CARD.md`](docs/DATA_CARD.md) and [`reports/manifest_summary.json`](reports/manifest_summary.json).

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
├── scripts/             # Integrity checks, FFmpeg recovery, scheduler & manifest builder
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

### Run Verification, Manifest Builder & Tests

```bash
# Check Python environment, libraries, and storage
python scripts/environment_check.py

# Preview batch scheduler plan without running sessions
python scripts/auto_batch_scheduler.py --batch-size 5000 --cooling 300 --dry-run

# Build unified master ML manifest & quarantine list
python scripts/build_master_manifest.py

# Run unit tests and linter
pytest -v
ruff check scripts/ tests/
```

---

## Roadmap

- [x] **Phase 1A:** Environment validation, ZIP integrity check, and full 326k audio scan
- [x] **Phase 1B:** FFmpeg pilot test, ID3v2/ID3v1 recovery logic, and low-resource batch scheduler
- [x] **Phase 1C:** Repository standardization, unit testing, and GitHub Actions CI
- [x] **Phase 1D:** Complete all 117,149 audio revalidations, retry transient locks, and build Master ML Manifest (`v0.2.0`)
- [ ] **Phase 2:** Audio extraction & 16 kHz mono WAV standardization + Parquet manifest / DVC versioning
- [ ] **Phase 3:** Acoustic modeling / ASR fine-tuning with experiment tracking (MLflow)

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
