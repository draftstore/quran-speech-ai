"""Interactive Live-Mic Quran Coach CLI for Surah 1 + Juz 30 with Multi-Qari support."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

import speech_recognition as sr
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.ai_bridge import app  # noqa: E402
from src.quran_data_loader import (
    DEFAULT_QARI_ID,
    QARI_REGISTRY,
    QuranRuleRepository,
)  # noqa: E402

DATASET_ROOT = ROOT / "data" / "datasets" / "juz30_audio"
CACHE_DIR = ROOT / "data" / "audio_cache" / "qari"


def _resolve_qari_clip(url: str, qari_id: str, surah_id: int, ayah_id: int) -> Path:
    golden = (
        DATASET_ROOT / qari_id / f"{surah_id:03d}" / f"{surah_id:03d}{ayah_id:03d}.mp3"
    )
    if golden.exists() and golden.stat().st_size > 1000:
        return golden

    out_dir = CACHE_DIR / qari_id
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{surah_id:03d}{ayah_id:03d}.mp3"
    if not path.exists() or path.stat().st_size < 1000:
        req = urllib.request.Request(url, headers={"User-Agent": "QuranAI-Coach/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            path.write_bytes(resp.read())
    return path


def _record_mic_wav(timeout_sec: int = 8, phrase_limit_sec: int = 18) -> bytes:
    recognizer = sr.Recognizer()
    with sr.Microphone(sample_rate=16000) as source:
        print("  [MIC] Adjusting for room noise (1s)...")
        recognizer.adjust_for_ambient_noise(source, duration=0.8)
        print("  [MIC] Recite NOW...")
        audio = recognizer.listen(
            source, timeout=timeout_sec, phrase_time_limit=phrase_limit_sec
        )
    return audio.get_wav_data()


def main() -> None:
    parser = argparse.ArgumentParser(description="Live Mic Coach for Surah 1 + Juz 30")
    parser.add_argument(
        "--surah", type=int, default=112, help="Surah ID (1 or 78-114, default: 112)"
    )
    parser.add_argument(
        "--qari",
        default=DEFAULT_QARI_ID,
        choices=sorted(QARI_REGISTRY.keys()),
        help="Qari ID (husary, alafasy, sudais, dosari)",
    )
    parser.add_argument(
        "--play", action="store_true", help="Open Qari reference MP3 before recording"
    )
    args = parser.parse_args()

    repo = QuranRuleRepository()
    rules = repo.get_surah_rules(args.surah, qari_id=args.qari)
    if not rules:
        raise SystemExit(f"Surah {args.surah} is not bundled. Choose 1 or 78-114.")

    client = TestClient(app)
    qari_name = QARI_REGISTRY[args.qari]["name"]
    print(
        f"\n=== QuranAI Live Coach | Surah {args.surah} ({rules[0].get('surah_name_en', '')}) | Qari: {qari_name} ==="
    )

    for rule in rules:
        aid = int(rule["ayah"])
        print(
            f"\n--- Ayah {aid}/{len(rules)} (min_dur={rule.get('min_duration_sec')}s) ---"
        )
        print(f"Arabic: {rule['uthmani']}")
        print(f"Qari Audio: {rule['qari_url']}")

        if args.play:
            clip = _resolve_qari_clip(rule["qari_url"], args.qari, args.surah, aid)
            if hasattr(os, "startfile"):
                os.startfile(str(clip))

        cmd = (
            input("Press [Enter] to record, 's' to skip ayah, or 'q' to quit: ")
            .strip()
            .lower()
        )
        if cmd == "q":
            break
        if cmd == "s":
            continue

        wav_bytes = _record_mic_wav()
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(wav_bytes)
            tmp_path = Path(tmp.name)

        try:
            with tmp_path.open("rb") as f:
                resp = client.post(
                    "/api/v1/evaluate",
                    data={"surah_id": str(args.surah), "ayah_id": str(aid)},
                    files={"audio": (tmp_path.name, f, "audio/wav")},
                )
            data = resp.json()
            print(
                f"  [RESULT] HTTP {resp.status_code} | Passed: {data.get('passed')} | "
                f"Score: {data.get('score', data.get('overall_score'))}"
            )
            if data.get("feedback_bn"):
                print(f"  [FEEDBACK] {data['feedback_bn']}")
            elif data.get("detail"):
                print(f"  [DETAIL] {data['detail']}")
        finally:
            tmp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
