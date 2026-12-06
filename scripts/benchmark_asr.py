from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except Exception:
    pass

from src.asr_engine import EnterpriseASREngine


def main() -> None:
    rec_dir = ROOT / "recordings"
    wavs = sorted(
        rec_dir.glob("turn_*.wav"), key=lambda p: p.stat().st_mtime, reverse=True
    )[:5]
    if not wavs:
        print("recordings/ ফোল্ডারে কোনো turn_*.wav ফাইল পাওয়া যায়নি।")
        return

    engine = EnterpriseASREngine()
    if not engine.groq_api_key:
        print("⚠️ .env ফাইলে GROQ_API_KEY পাওয়া যায়নি।")
        print(
            "   ফ্রি কী পেতে: https://console.groq.com/keys → .env এ যোগ করুন: GROQ_API_KEY=gsk_..."
        )
        return

    print(f"=== QuranAI ASR Benchmark (Last {len(wavs)} Real Recordings) ===\n")
    for wav in wavs:
        print(f"🎙️ File: {wav.name}")
        loc = engine.transcribe_detailed(wav, force_backend="local")
        cld = engine.transcribe_detailed(wav, force_backend="cloud")

        print(f"  [OLD CPU int8 | {loc.latency_sec:.2f}s]: {loc.text or '(empty)'}")
        if cld.error:
            print(f"  [NEW GPU v3   | ERROR ]: {cld.error}")
        else:
            print(
                f"  [NEW GPU v3   | {cld.latency_sec:.2f}s | last_word={cld.last_word_duration_sec:.2f}s]: {cld.text}"
            )
        print("-" * 72)


if __name__ == "__main__":
    main()
