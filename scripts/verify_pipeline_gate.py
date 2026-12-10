import json
from pathlib import Path

ROOT = Path(".")
MANIFEST_PATH = ROOT / "config" / "reciters_manifest.json"
MASTER_PATH = ROOT / "data" / "quran_unified_master.json"


def main() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    master = json.loads(MASTER_PATH.read_text(encoding="utf-8"))
    records = master.get("records", [])
    assert len(records) >= 571, f"Unexpected record count: {len(records)}"

    reciters = manifest.get("reciters", [])
    ids = [r.get("id", "").strip() for r in reciters if r.get("enabled", True)]
    assert len(ids) == len(set(ids)), f"Duplicate enabled reciter IDs: {ids}"

    for r in records:
        assert "bangla_pronunciation" not in r, f"Legacy field present in {r.get('id')}"
        assert str(r.get("uccharon_bn", "")).strip(), f"Empty uccharon_bn in {r.get('id')}"
        assert str(r.get("meaning_bn", "")).strip(), f"Empty meaning_bn in {r.get('id')}"
        assert (
            "qari_durations_sec" in r
            and "min" in r["qari_durations_sec"]
            and "max" in r["qari_durations_sec"]
        )

    print("GATE_PASS: manifest, master schema, and Bengali fields verified.")


if __name__ == "__main__":
    main()
