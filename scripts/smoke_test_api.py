import io
import json
import time
import warnings
import wave
from pathlib import Path
import numpy as np
from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", message=".*generation_config.*")
warnings.filterwarnings("ignore", message=".*max_new_tokens.*max_length.*")

import api.ai_bridge as ab


def _find_or_make_wav() -> tuple[str, bytes]:
    for folder in ("recordings", "audio_cache", "processed", "data", "artifacts"):
        p = Path(folder)
        if p.exists():
            for ext in ("*.wav", "*.mp3", "*.m4a", "*.ogg"):
                files = sorted(p.rglob(ext), key=lambda f: f.stat().st_size)
                # Prefer a short clip (< 500KB) for fast single-ayah smoke test
                short_files = [f for f in files if f.stat().st_size < 500_000]
                if short_files:
                    f = short_files[0]
                    return f.name, f.read_bytes()
                if files:
                    f = files[0]
                    return f.name, f.read_bytes()

    sr = 16000
    t = np.linspace(0, 1.5, int(sr * 1.5), endpoint=False)
    samples = (0.1 * np.sin(2 * np.pi * 220 * t) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())
    return "smoke_test.wav", buf.getvalue()


def main() -> None:
    app = getattr(ab, "app", None)
    assert app is not None, "FastAPI `app` not found in api/ai_bridge.py"

    eval_path = None
    for route in app.routes:
        methods = getattr(route, "methods", set()) or set()
        path = getattr(route, "path", "")
        if "POST" in methods and (
            "eval" in path.lower() or "recit" in path.lower() or "assess" in path.lower()
        ):
            eval_path = path
            break

    assert (
        eval_path is not None
    ), f"No POST evaluation route found. Routes: {[getattr(r, 'path', '') for r in app.routes]}"
    fname, payload = _find_or_make_wav()

    client = TestClient(app)

    # Request 1: Cold / First-call benchmark
    t0 = time.perf_counter()
    resp1 = client.post(
        eval_path,
        files={"audio": (fname, payload, "audio/wav")},
        data={"surah_id": "1", "ayah_id": "1"},
    )
    cold_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    # Request 2: Warm benchmark (models & runtime already resident)
    t1 = time.perf_counter()
    resp2 = client.post(
        eval_path,
        files={"audio": (fname, payload, "audio/wav")},
        data={"surah_id": "1", "ayah_id": "1"},
    )
    warm_ms = round((time.perf_counter() - t1) * 1000.0, 2)

    print(f"Endpoint: POST {eval_path} | Sample: {fname} ({len(payload)} bytes)")
    print(f"HTTP Status: {resp1.status_code} (cold) / {resp2.status_code} (warm)")
    print(f"Latency: Cold={cold_ms} ms | Warm={warm_ms} ms")
    try:
        body = resp2.json()
        print("Warm JSON Response:")
        print(json.dumps(body, indent=2, ensure_ascii=False))
    except Exception:
        print("Raw Response:", resp2.text[:1000])


if __name__ == "__main__":
    main()
