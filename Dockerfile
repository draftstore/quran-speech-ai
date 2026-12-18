# Production Dockerfile for QuranAI Speech Evaluation API
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# System audio dependencies (ffmpeg for browser WebM/M4A, libsndfile1 for WAV/FLAC)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Non-root user for production security
RUN useradd -m -u 1000 quranai
WORKDIR /app

COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY --chown=quranai:quranai api ./api
COPY --chown=quranai:quranai src ./src
COPY --chown=quranai:quranai scripts ./scripts
COPY --chown=quranai:quranai data ./data
COPY --chown=quranai:quranai configs ./configs

USER quranai
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/health || exit 1

# Single worker prevents duplicate PyTorch/ONNX model loads (OOM protection)
CMD ["uvicorn", "api.ai_bridge:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-proxy-headers"]
