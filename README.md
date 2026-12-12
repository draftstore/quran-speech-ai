# QuranAI — Commercial-Grade Quranic Speech AI & Tajweed Coaching Engine

[![QuranAI CI](https://github.com/draftstore/quran-speech-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/draftstore/quran-speech-ai/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.13-blue.svg)
![Tests](https://img.shields.io/badge/pytest-54%20passed-brightgreen.svg)
![Code Style](https://img.shields.io/badge/code%20style-ruff-261230.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)

**QuranAI** is an end-to-end, production-grade **Arabic Speech Recognition, CTC Forced Alignment, and Real-Time Tajweed Verification Engine** built for large-scale Quranic recitation coaching. Engineered to commercial reliability standards, it combines a **1,845.47-hour verified audio data pipeline** with a **deterministic, 12-rule Tajweed acoustic evaluation engine** covering the entirety of **Juz 30 (Surahs 78–114)**.

---

## Executive Highlights

- **Massive Verified Speech Corpus (Phase 1 Complete):** Audited **326,333 raw Quranic audio files** across 9 sources into **326,226 ML-usable recordings (1,845.47 hours)** with **99.97% yield** and zero mutation of raw archives.
- **Production Audio Preflight Engine (`src/audio_preflight.py`):** Automated container header validation, two-tier `libsndfile` → `FFmpeg` 16 kHz mono WAV fallback, NaN/Inf detection, minimum duration, RMS silence, and digital clipping sanity checks — guaranteeing **zero crashes** on corrupted or malformed audio.
- **12-Rule Tajweed & Phoneme Alignment Engine:** Uthmani G2P mapping + `Wav2Vec2` CTC forced alignment (`src/ctc_forced_aligner.py`) + dynamic recitation-speed normalization (`t_short`) + acoustic mismatch gating (`makhraj_status`) calibrated across 4 world-renowned Qaris (`v1.2.0`).
- **Strict CI/CD & Quality Gates:** Automated GitHub Actions (`ci.yml`, `release.yml`) enforcing `ruff` linting/formatting, **54 deterministic `pytest` unit & integration tests**, and Docker container builds on every push and pull request.

---

## System Architecture

```mermaid
flowchart LR
    subgraph P1["Phase 1: Data Engineering (326,333 Files / 1,845.47 hrs)"]
        A[Raw Audio Archives<br/>326,333 Files] --> B[SoundFile Scan &<br/>ID3v2/v1 Binary Stripper]
        B --> C[FFmpeg 16kHz Mono<br/>Revalidation 99.91%]
        C --> D[Master ML Manifest<br/>326,226 Usable / 107 Quarantined]
    end

    subgraph P2["Phase 2: Production Tajweed Speech AI Engine"]
        E[Recitation Audio Input] --> F[Audio Preflight Engine<br/>Header + FFmpeg + RMS/Clip]
        F --> G[Wav2Vec2 Acoustic Model<br/>CTC Forced Alignment]
        G --> H[Dynamic Ratio Evaluator<br/>12 Tajweed Rules + t_short]
        H --> I[Acoustic Mismatch Gate<br/>& Makhraj Verification]
        I --> J[FastAPI Inference Server<br/>Structured Coaching JSON]
    end

    D --> G
```

---

## Juz 30 Benchmark Telemetry (Surahs 78–104)

Evaluated across **516 ayahs / 2,115 words per Qari** (2,064 audio files total) with zero decoding crashes via `src/audio_preflight.py`:

| Evaluation Tier       | Reciter / Control                           | Ayahs | Words | Recitation Pace (`t_short`) | Overall Score |
| :-------------------- | :------------------------------------------ | :---: | :---: | :-------------------------: | :-----------: |
| **Professional Qari** | **Al-Husary**                               |  516  | 2,115 |   `0.2432s` (SLOW_TARTIL)   |   **95.1%**   |
| **Professional Qari** | **Al-Afasy**                                |  516  | 2,115 |   `0.1538s` (SLOW_TARTIL)   |   **92.4%**   |
| **Professional Qari** | **As-Sudais**                               |  516  | 2,115 |   `0.1532s` (SLOW_TARTIL)   |   **92.3%**   |
| **Professional Qari** | **Al-Dosari**                               |  516  | 2,115 |   `0.1446s` (SLOW_TARTIL)   |   **92.2%**   |
| **Negative Control**  | Wrong Verse (`112:1` audio vs `113:1` text) |   1   |   —   |   Acoustic Mismatch Gate    |   **11.4%**   |

### Supported & Calibrated Tajweed Rules (`v1.2.0`)

`HARAKAAT_BASE` · `MADD_TABII` · `MADD_MUTTASIL_MUNFASIL` · `MADD_LAZIM_ARID` · `GHUNNAH_SHADDAH` · `IDGHAM_GHUNNAH` · `IDGHAM_NO_GHUNNAH` · `IDGHAM_SHAFAWI` · `IKHFA` · `IKHFA_SHAFAWI` · `IQLAB` · `QALQALAH`

---

## Phase 1: Large-Scale Data Validation Summary

| Stage / Disposition                     |    Files    |   Share    | Total Audio Duration / Notes                              |
| :-------------------------------------- | :---------: | :--------: | :-------------------------------------------------------- |
| **Initial Scan — PASS**                 |   209,184   |   64.10%   | Clean `soundfile` decode                                  |
| **Revalidated — FFmpeg + ID3 Recovery** |   117,042   |   35.87%   | 112,470 via FFmpeg + 4,572 via custom binary ID3 stripper |
| **Quarantined (`DECODE_FAILED`)**       |     107     |   0.03%    | Logical manifest quarantine (zero raw archive mutation)   |
| **Final Verified ML-Usable Corpus**     | **326,226** | **99.97%** | **1,845.47 hours** (see `docs/DATA_CARD.md`)              |

---

## Repository Structure

```text
QuranAI/
├── .github/workflows/       # CI/CD pipelines (ci.yml, release.yml)
├── configs/                 # Centralized YAML pipeline configuration
├── data/
│   ├── benchmarks/          # Auditable JSON benchmark reports
│   └── calibration/         # 12-rule empirical calibration (hujur_calibration.json)
├── docs/                    # Data Card & technical architecture docs
├── scripts/                 # Benchmarks, quality gate, manifest & recovery scripts
├── src/
│   ├── api_server.py        # Production FastAPI inference server
│   ├── audio_preflight.py   # Header, FFmpeg fallback, RMS & clipping validator
│   ├── ctc_forced_aligner.py# Wav2Vec2 CTC Viterbi forced aligner
│   ├── dynamic_ratio_evaluator.py # Speed-normalized Tajweed duration scorer
│   ├── juz30_coaching_pipeline.py # End-to-end Juz 30 evaluation pipeline
│   └── tajweed_grammar_mapper.py  # Uthmani text to 12-rule Tajweed mapper
├── tests/                   # 54 deterministic pytest unit & integration tests
├── pyproject.toml           # Ruff, Pytest & package metadata
└── requirements.txt         # Production dependencies
```

---

## Quick Start

### Prerequisites

- **Python 3.11+** (tested on Python 3.13)
- **FFmpeg & FFprobe** installed and available on system `PATH`

### Installation

```bash
git clone https://github.com/draftstore/quran-speech-ai.git
cd quran-speech-ai

python -m venv venv
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Linux / macOS:
# source venv/bin/activate

pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### Run Quality Gate (Lint + 54 Unit Tests)

```powershell
# Windows PowerShell
.\scripts\run_quality_gate.ps1

# Cross-platform
ruff check src/ scripts/ tests/
pytest -v
```

### Run Juz 30 Qari Benchmark

```bash
python -m scripts.benchmark_juz30_qaris --surahs 105 106 107 108 109 110 111 112 113 114
```

### Start FastAPI Inference Server

```bash
uvicorn src.api_server:app --host 0.0.0.0 --port 8000
```

---

## Roadmap

- [x] **Phase 1:** Full 326,333-file audio audit, binary ID3v2/v1 recovery, FFmpeg 16 kHz revalidation, and Master ML Manifest (`1,845.47 hours`).
- [x] **Phase 2:** Production Audio Preflight Engine, Uthmani 12-Rule Tajweed Mapper, Wav2Vec2 CTC Forced Aligner, FastAPI server, and Juz 30 4-Qari Benchmark.
- [ ] **Phase 3:** 3-Tier Investor Validation (Qari 95–99% / Learner 55–75% / Negative Control <35%) & GPU-accelerated full 30-Juz fine-tuning.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
