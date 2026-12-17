from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import torch
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

from src.audio_preflight import inspect_and_load_audio
from src.ctc_surah_segmenter import segment_surah_ctc
from src.makhraj_gop_scorer import evaluate_makhraj_gop
from src.tajweed_grammar_mapper import parse_uthmani_verses

MODEL_ID = "mdalaminsiam/wav2vec2-quran-reverb-v1"
SURAHS = list(range(78, 86))
QARIS = [
    ("Qari 1", "004_abu-bakr-al-shatri"),
    ("Qari 2", "160_bandar-baleela-beta"),
    ("Qari 3", "175_abdullah-hamad-abu-sharida-beta"),
]
PASS_THRESHOLD_PCT = 97.0
LPR_THRESHOLD = -6.0
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".flac", ".ogg")


def find_surah_audio(data_root: Path, qari_slug: str, surah: int) -> Path | None:
    qari_dirs = [p for p in data_root.rglob(qari_slug) if p.is_dir()]
    if not qari_dirs:
        return None
    qdir = qari_dirs[0]
    candidates = [f"{surah:03d}", f"s{surah:03d}", f"surah_{surah:03d}", str(surah)]
    for ext in AUDIO_EXTS:
        for stem in candidates:
            p = qdir / f"{stem}{ext}"
            if p.exists():
                return p
    for p in qdir.rglob("*"):
        if p.is_file() and p.suffix.lower() in AUDIO_EXTS and f"{surah:03d}" in p.stem:
            return p
    return None


def main() -> None:
    root = Path(".").resolve()
    data_root = root / "data"
    out_dir = root / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(MODEL_ID)
    model = Wav2Vec2ForCTC.from_pretrained(MODEL_ID).to(device)
    model.eval()
    vocab = processor.tokenizer.get_vocab()
    blank_id = int(processor.tokenizer.pad_token_id)

    verses = parse_uthmani_verses(
        root / "data" / "reference" / "quran-uthmani.txt", juz30_only=True
    )

    results: dict[str, dict[int, dict[str, Any]]] = {}

    for label, slug in QARIS:
        results[slug] = {}
        for surah in SURAHS:
            audio_path = find_surah_audio(data_root, slug, surah)
            if audio_path is None:
                results[slug][surah] = {"status": "MISSING"}
                continue

            lr = inspect_and_load_audio(audio_path, target_sr=16000)
            wav_full = np.asarray(lr.waveform, dtype=np.float32)

            ayah_nums = sorted(k[1] for k in verses if k[0] == surah)
            ayah_texts = [verses[(surah, a)] for a in ayah_nums]
            segs = segment_surah_ctc(
                waveform_16k=wav_full,
                surah=surah,
                ayah_numbers=ayah_nums,
                ayah_texts=ayah_texts,
                model=model,
                processor=processor,
                sr=16000,
                include_bismillah=True,
            )

            total_checked = 0
            total_errors = 0
            ayah_passed = 0
            ayah_total = 0

            for seg, txt in zip(segs, ayah_texts):
                if seg.audio_16k.size == 0:
                    continue
                inputs = processor(
                    seg.audio_16k, sampling_rate=16000, return_tensors="pt", padding=True
                )
                with torch.no_grad():
                    logits = model(inputs.input_values.to(device)).logits[0]
                    lp = torch.log_softmax(logits, dim=-1).cpu().numpy()
                frame_sec = (len(seg.audio_16k) / 16000.0) / max(lp.shape[0], 1)
                words = [w for w in txt.split() if w.strip()]
                res = evaluate_makhraj_gop(
                    lp, words, vocab, blank_id, frame_sec, lpr_threshold=LPR_THRESHOLD
                )
                checked = int(res["checked_phonemes"])
                errs = int(res["error_count"])
                total_checked += checked
                total_errors += errs
                if checked > 0:
                    ayah_total += 1
                    ayah_score = (1.0 - errs / checked) * 100.0
                    if ayah_score >= PASS_THRESHOLD_PCT:
                        ayah_passed += 1

            score_pct = (
                round((1.0 - total_errors / total_checked) * 100.0, 2) if total_checked > 0 else 0.0
            )
            results[slug][surah] = {
                "status": "OK",
                "file": str(audio_path.relative_to(root)),
                "score_pct": score_pct,
                "passed": score_pct >= PASS_THRESHOLD_PCT,
                "checked_phonemes": total_checked,
                "errors": total_errors,
                "ayah_pass_rate_pct": round(
                    (ayah_passed / ayah_total * 100.0) if ayah_total else 0.0, 2
                ),
            }

    # Print Markdown breakdown
    print("\n## Surah 78–85 Recitation Scores & Pass Rates (>= 97%)\n")
    header = "| Surah | " + " | ".join(f"{lbl} (`{slug}`)" for lbl, slug in QARIS) + " |"
    sep = "| :--- | " + " | ".join("---:" for _ in QARIS) + " |"
    print(header)
    print(sep)

    for surah in SURAHS:
        cells = []
        for _, slug in QARIS:
            r = results[slug][surah]
            if r["status"] == "MISSING":
                cells.append("MISSING")
            else:
                tag = "PASS" if r["passed"] else "FAIL"
                cells.append(f"{r['score_pct']:.2f}% ({tag})")
        print(f"| Surah {surah} | " + " | ".join(cells) + " |")

    print("\n### Per-Qari Summary\n")
    print("| Qari | Evaluated Surahs | Avg Score | Pass Rate (>=97%) |")
    print("| :--- | ---: | ---: | ---: |")
    for lbl, slug in QARIS:
        ok = [r for r in results[slug].values() if r["status"] == "OK"]
        if not ok:
            print(f"| {lbl} (`{slug}`) | 0 | N/A | N/A |")
            continue
        avg_score = sum(r["score_pct"] for r in ok) / len(ok)
        pass_rate = sum(1 for r in ok if r["passed"]) / len(ok) * 100.0
        print(
            f"| {lbl} (`{slug}`) | {len(ok)}/{len(SURAHS)} | {avg_score:.2f}% | {pass_rate:.2f}% |"
        )

    out_json = out_dir / "tier1_qari_eval_78_85.json"
    out_json.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved detailed results -> {out_json}")


if __name__ == "__main__":
    main()
