import os
from pathlib import Path
import httpx
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GROQ_API_KEY")
mp3_path = Path("data/raw/audio/juz30/husary/112.mp3")

with mp3_path.open("rb") as f:
    resp = httpx.post(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        headers={"Authorization": f"Bearer {api_key}"},
        files={"file": (mp3_path.name, f, "audio/mpeg")},
        data={
            "model": "whisper-large-v3",
            "language": "ar",
            "response_format": "verbose_json",
            "timestamp_granularities[]": ["word", "segment"],
            "temperature": "0",
        },
        timeout=60.0,
    )

resp.raise_for_status()
data = resp.json()
print("\n=== GROQ SMOKE TEST (husary 112.mp3) ===")
print("Text:", data.get("text"))
print("Segments:", len(data.get("segments", [])), "| Words:", len(data.get("words", [])))
for seg in data.get("segments", [])[:5]:
    print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s] {seg['text'].strip()}")
