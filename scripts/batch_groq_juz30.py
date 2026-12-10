import json
import os
import time
from pathlib import Path
import httpx
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("GROQ_API_KEY")
if not API_KEY:
    raise RuntimeError("GROQ_API_KEY not found in .env")

MANIFEST = Path("data/manifests/juz30_surahs.jsonl")
OUT_PATH = Path("artifacts/groq_juz30_surahs.jsonl")
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

done = set()
if OUT_PATH.exists():
    with OUT_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                done.add((rec["qari"], int(rec["surah"])))

tasks = [
    json.loads(line) for line in MANIFEST.read_text(encoding="utf-8").splitlines() if line.strip()
]
total = len(tasks)
print(f"Starting Groq batch: {len(done)}/{total} already cached.", flush=True)

client = httpx.Client(timeout=120.0)

with OUT_PATH.open("a", encoding="utf-8") as out_f:
    for idx, task in enumerate(tasks, 1):
        qari = task["qari"]
        surah = int(task["surah"])
        mp3_path = Path(task["path"])

        if (qari, surah) in done:
            continue

        for attempt in range(1, 7):
            try:
                with mp3_path.open("rb") as audio_f:
                    resp = client.post(
                        "https://api.groq.com/openai/v1/audio/transcriptions",
                        headers={"Authorization": f"Bearer {API_KEY}"},
                        files={"file": (mp3_path.name, audio_f, "audio/mpeg")},
                        data={
                            "model": "whisper-large-v3",
                            "language": "ar",
                            "response_format": "verbose_json",
                            "timestamp_granularities[]": ["word", "segment"],
                            "temperature": "0",
                        },
                    )
                if resp.status_code == 429:
                    wait = int(resp.headers.get("retry-after", 15 * attempt))
                    print(f"  [429 Rate Limit] {qari} {surah} -> waiting {wait}s...", flush=True)
                    time.sleep(wait)
                    continue

                resp.raise_for_status()
                data = resp.json()

                record = {
                    "qari": qari,
                    "surah": surah,
                    "path": task["path"],
                    "duration": data.get("duration", 0.0),
                    "text": data.get("text", "").strip(),
                    "segments": data.get("segments", []),
                    "words": data.get("words", []),
                }
                out_f.write(json.dumps(record, ensure_ascii=False) + "\n")
                out_f.flush()
                done.add((qari, surah))
                print(
                    f"[{len(done)}/{total}] {qari} surah={surah} | dur={record['duration']:.1f}s | words={len(record['words'])}",
                    flush=True,
                )
                time.sleep(1.0)
                break
            except Exception as e:
                wait = 10 * attempt
                print(
                    f"  [RETRY {attempt}/6] {qari} {surah} error: {e} -> waiting {wait}s",
                    flush=True,
                )
                time.sleep(wait)
        else:
            print(f"  [FAILED] {qari} {surah} after 6 attempts.", flush=True)

client.close()
print(f"\nDONE! Total cached: {len(done)}/{total} -> {OUT_PATH}", flush=True)
