import json
from pathlib import Path

base = Path("data/raw/audio/juz30")
out = Path("data/manifests/juz30_surahs.jsonl")
out.parent.mkdir(parents=True, exist_ok=True)

qaris = ["husary", "alafasy", "sudais", "dosari"]
expected_surahs = list(range(78, 115))
records, missing = [], []

for q in qaris:
    for s in expected_surahs:
        p = base / q / f"{s}.mp3"
        if not p.exists():
            missing.append((q, s))
            continue
        records.append(
            {
                "qari": q,
                "surah": s,
                "path": str(p.as_posix()),
                "size_bytes": p.stat().st_size,
            }
        )

with out.open("w", encoding="utf-8") as f:
    for r in records:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

print(f"Manifest written: {len(records)}/148 -> {out}")
if missing:
    print(f"MISSING ({len(missing)}): {missing[:10]}")
else:
    print("ALL 4 QARIS x 37 SURAHS (78-114) VERIFIED 100%!")
