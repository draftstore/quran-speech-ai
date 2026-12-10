"""Fetch & validate Juz 30 (Surahs 78-114) Uthmani text into data/juz30_rules.json."""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.quran_data_loader import JUZ30_CANONICAL_AYAH_COUNTS, build_ayah_rule  # noqa: E402

API_TEMPLATE = "https://api.alquran.cloud/v1/surah/{surah_id}/quran-uthmani"
OUTPUT_PATH = ROOT / "data" / "juz30_rules.json"
OVERRIDES_PATH = ROOT / "data" / "scholar_overrides.json"


def _fetch_surah(surah_id: int, retries: int = 3) -> Dict[str, Any]:
    url = API_TEMPLATE.format(surah_id=surah_id)
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "QuranAI-DataLoader/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            if payload.get("code") == 200 and "data" in payload:
                return payload["data"]
            raise RuntimeError(
                f"Unexpected API response for Surah {surah_id}: {payload.get('status')}"
            )
        except Exception as exc:
            last_err = exc
            time.sleep(0.8 * attempt)
    raise RuntimeError(f"Failed to fetch Surah {surah_id} after {retries} tries: {last_err}")


def main() -> None:
    surahs_out: Dict[str, List[Dict[str, Any]]] = {}
    total_ayahs = 0

    for surah_id, expected_count in JUZ30_CANONICAL_AYAH_COUNTS.items():
        data = _fetch_surah(surah_id)
        name_ar = str(data.get("name", "")).strip()
        name_en = str(data.get("englishName", f"Surah {surah_id}")).strip()
        ayahs = data.get("ayahs", [])

        if len(ayahs) != expected_count:
            raise ValueError(
                f"Surah {surah_id} ({name_en}) ayah mismatch: got {len(ayahs)}, expected {expected_count}"
            )

        rules = [
            build_ayah_rule(
                surah_id=surah_id,
                ayah_id=int(a["numberInSurah"]),
                uthmani=str(a["text"]),
                surah_name_ar=name_ar,
                surah_name_en=name_en,
            )
            for a in ayahs
        ]
        surahs_out[str(surah_id)] = rules
        total_ayahs += len(rules)
        print(f"  [OK] Surah {surah_id:3d} ({name_en:<16}) -> {len(rules):2d} ayahs")

    dataset = {
        "schema_version": "1.0.0",
        "source": "api.alquran.cloud/v1/surah/{id}/quran-uthmani",
        "juz": 30,
        "total_surahs": len(surahs_out),
        "total_ayahs": total_ayahs,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "surahs": surahs_out,
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")

    if not OVERRIDES_PATH.exists():
        template = {
            "description": "Scholar-verified Tajweed/duration overrides keyed by 'surah:ayah'",
            "overrides": {},
        }
        OVERRIDES_PATH.write_text(
            json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    print()
    print(f"[DONE] Saved {len(surahs_out)} Surahs / {total_ayahs} Ayahs to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
