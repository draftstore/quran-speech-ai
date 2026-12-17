from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import re
import shutil
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

from src.audio_preflight import inspect_and_load_audio
from src.coaching_feedback_mapper import YELLOW_THRESHOLD, map_makhraj_to_coaching
from src.whisper_surah_segmenter import segment_surah_whisper
from src.makhraj_gop_scorer import evaluate_makhraj_gop
from src.tajweed_grammar_mapper import parse_uthmani_verses

MODEL_ID = "mdalaminsiam/wav2vec2-quran-reverb-v1"
TAAWUDH_TEXT = "أَعُوذُ بِٱللَّهِ مِنَ ٱلشَّيْطَـٰنِ ٱلرَّجِيمِ"
SADAQALLAH_TEXT = "صَدَقَ ٱللَّهُ ٱلْعَظِيمُ"
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".flac", ".ogg")
JUZ30_SURAHS = list(range(78, 115))

# Fast filename keyword map (English + Bengali) for Juz 30 (78-114)
SURAH_KEYWORDS: dict[int, tuple[str, ...]] = {
    78: ("naba", "নাবা"),
    79: ("naziat", "nazi'at", "নাযিয়াত", "নাজিয়াত"),
    80: ("abasa", "আবাসা"),
    81: ("takwir", "তাকভীর", "তাকবীর"),
    82: ("infitar", "ইনফিতার"),
    83: ("mutaffifin", "মুতাফফিফীন"),
    84: ("inshiqaq", "ইনশিকাক"),
    85: ("buruj", "বুরুজ"),
    86: ("tariq", "তারিক"),
    87: ("ala", "a'la", "আলা"),
    88: ("ghashiyah", "গাশিয়া"),
    89: ("fajr", "ফজর"),
    90: ("balad", "বালাদ"),
    91: ("shams", "শামস"),
    92: ("layl", "lail", "লাইল"),
    93: ("duha", "দুহা"),
    94: ("sharh", "inshirah", "ইনশিরাহ", "শারহ"),
    95: ("tin", "তীন"),
    96: ("alaq", "আলাক"),
    97: ("qadr", "কদর"),
    98: ("bayyinah", "বাইয়্যিনাহ"),
    99: ("zalzalah", "যিলযাল"),
    100: ("adiyat", "আদিয়াত"),
    101: ("qariah", "কারিয়া"),
    102: ("takathur", "তাকাসুর"),
    103: ("asr", "আসর"),
    104: ("humazah", "হুমাযাহ"),
    105: ("fil", "ফীল"),
    106: ("quraysh", "quraish", "কুরাইশ"),
    107: ("maun", "মাউন"),
    108: ("kawthar", "kausar", "কাউসার"),
    109: ("kafirun", "কাফিরুন"),
    110: ("nasr", "নাসর"),
    111: ("masad", "lahab", "লাহাব", "মাসাদ"),
    112: ("ikhlas", "ইখলাস"),
    113: ("falaq", "ফালাক"),
    114: ("nas", "নাস"),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def make_ascii_slug(stem: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", stem).strip("_").lower()
    return cleaned[:28] if cleaned else "qari"


def next_qari_index(surah_dir: Path, surah: int) -> int:
    pat = re.compile(rf"^t1_s{surah:03d}_q(\d{{3}})_")
    max_idx = 0
    if surah_dir.exists():
        for p in surah_dir.iterdir():
            m = pat.match(p.name)
            if m:
                max_idx = max(max_idx, int(m.group(1)))
    return max_idx + 1


def load_metadata(csv_path: Path) -> list[dict[str, str]]:
    if not csv_path.exists():
        return []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def detect_surah_from_filename(filename: str) -> int | None:
    low = filename.lower()
    for surah, kws in SURAH_KEYWORDS.items():
        if any(kw in low for kw in kws):
            return surah
    # Match explicit surah number patterns like s078, surah_78, 078
    m = re.search(r"(?:^|[^0-9])s?0?(7[89]|8[0-9]|9[0-9]|10[0-9]|11[0-4])(?:[^0-9]|$)", low)
    if m:
        return int(m.group(1))
    return None


def strip_arabic_diacritics(text: str) -> str:
    return re.sub(r"[\u064B-\u065F\u0670\u06D6-\u06ED\s]+", "", text)


def detect_surah_from_audio(
    wav_16k: np.ndarray,
    verses: dict[tuple[int, int], str],
    model: Wav2Vec2ForCTC,
    processor: Wav2Vec2Processor,
    device: str,
) -> int:
    """Acoustic fallback: transcribe first 30s and match against Juz 30 opening ayahs."""
    clip = wav_16k[: 16000 * 30]
    inp = processor(clip, sampling_rate=16000, return_tensors="pt", padding=True)
    with torch.no_grad():
        pred_ids = torch.argmax(model(inp.input_values.to(device)).logits, dim=-1)
    hyp = strip_arabic_diacritics(processor.batch_decode(pred_ids)[0])

    best_surah = 78
    best_ratio = -1.0
    for s in JUZ30_SURAHS:
        opening = " ".join(verses[(s, a)] for a in (1, 2, 3) if (s, a) in verses)
        ref = strip_arabic_diacritics(opening)
        if not ref:
            continue
        ratio = difflib.SequenceMatcher(None, ref, hyp).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_surah = s
    return best_surah


def evaluate_audio(
    wav_full: np.ndarray,
    surah: int,
    verses: dict[tuple[int, int], str],
    model: Wav2Vec2ForCTC,
    processor: Wav2Vec2Processor,
    device: str,
) -> tuple[float, int, int, int]:
    vocab = processor.tokenizer.get_vocab()
    blank_id = int(processor.tokenizer.pad_token_id)

    main_ayah_nums = sorted(k[1] for k in verses if k[0] == surah)
    ayah_nums = [0, *main_ayah_nums, 999]
    ayah_texts = [
        TAAWUDH_TEXT,
        *[verses[(surah, a)] for a in main_ayah_nums],
        SADAQALLAH_TEXT,
    ]

    segs = segment_surah_whisper(
        waveform_16k=wav_full,
        surah=surah,
        ayah_numbers=ayah_nums,
        ayah_texts=ayah_texts,
        sr=16000,
        model_size="small",
        device="cuda" if device == "cuda" else "cpu",
        compute_type="float16" if device == "cuda" else "int8",
    )

    total_checked = 0
    total_red = 0
    total_yellow = 0

    for seg, txt in zip(segs, ayah_texts):
        if seg.ayah in (0, 999) or seg.audio_16k.size == 0:
            continue
        inp = processor(seg.audio_16k, sampling_rate=16000, return_tensors="pt", padding=True)
        with torch.no_grad():
            lp = (
                torch.log_softmax(model(inp.input_values.to(device)).logits[0], dim=-1)
                .cpu()
                .numpy()
            )
        fsec = (len(seg.audio_16k) / 16000.0) / max(lp.shape[0], 1)
        words = [w for w in txt.split() if w.strip()]
        gop = evaluate_makhraj_gop(lp, words, vocab, blank_id, fsec, lpr_threshold=YELLOW_THRESHOLD)
        coach = map_makhraj_to_coaching(gop, max_tips=5)

        total_checked += int(gop["checked_phonemes"])
        total_red += int(coach["red_errors"])
        total_yellow += int(coach["yellow_tips"])

    score_pct = round((1.0 - total_red / total_checked) * 100.0, 2) if total_checked > 0 else 100.0
    return score_pct, total_checked, total_red, total_yellow


def update_surah_tracker(
    base_dir: Path, all_rows: list[dict[str, str]], target_per_surah: int = 50
) -> None:
    grouped: dict[int, list[dict[str, str]]] = defaultdict(list)
    for r in all_rows:
        try:
            grouped[int(r["surah"])].append(r)
        except (KeyError, ValueError):
            continue

    tracker_path = base_dir / "surah_tracker.csv"
    fieldnames = [
        "surah",
        "tested_count",
        "target_count",
        "pass_count",
        "avg_score_pct",
        "status",
    ]
    tracker_rows = []
    tested_surahs = []
    pending_surahs = []

    for s in JUZ30_SURAHS:
        items = grouped.get(s, [])
        cnt = len(items)
        if cnt == 0:
            status = "PENDING"
            pass_cnt = 0
            avg_score = 0.0
            pending_surahs.append(s)
        else:
            pass_cnt = sum(1 for x in items if x.get("status") == "PASS")
            avg_score = round(sum(float(x.get("score_pct", 0.0)) for x in items) / cnt, 2)
            status = "DONE" if cnt >= target_per_surah else "IN_PROGRESS"
            tested_surahs.append((s, cnt, pass_cnt, avg_score, status))

        tracker_rows.append(
            {
                "surah": s,
                "tested_count": cnt,
                "target_count": target_per_surah,
                "pass_count": pass_cnt,
                "avg_score_pct": avg_score,
                "status": status,
            }
        )

    with tracker_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(tracker_rows)

    print("\n================ TIER-1 SURAH COVERAGE TRACKER ================")
    if tested_surahs:
        for s, cnt, pcnt, avg, st in tested_surahs:
            print(
                f"  Surah {s:3d} | Tested: {cnt:2d}/{target_per_surah} | Pass: {pcnt:2d}/{cnt:2d} | Avg: {avg:6.2f}% | [{st}]"
            )
    else:
        print("  No surahs evaluated yet.")
    print(
        f"  Remaining Pending Surahs ({len(pending_surahs)}): {pending_surahs[:12]}{' ...' if len(pending_surahs) > 12 else ''}"
    )
    print(f"  Full tracker saved -> {tracker_path}")
    print("===============================================================")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Zero-touch Tier-1 auto-detect, rename, sequential eval & Surah tracker."
    )
    parser.add_argument(
        "--surah",
        type=int,
        default=None,
        help="Optional override Surah number; auto-detected if omitted",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Optional max files to process this run (0 = all in inbox)",
    )
    args = parser.parse_args()

    root = Path(".").resolve()
    base_dir = root / "data" / "tier1_bengali_hujurs"
    inbox_dir = base_dir / "inbox"
    inbox_dir.mkdir(parents=True, exist_ok=True)
    csv_path = base_dir / "metadata.csv"

    all_rows = load_metadata(csv_path)
    existing_hashes = {r.get("sha256", "") for r in all_rows if r.get("sha256")}

    inbox_files = sorted(
        [f for f in inbox_dir.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS]
    )
    if args.limit > 0:
        inbox_files = inbox_files[: args.limit]

    if not inbox_files:
        print(f"Inbox is empty: {inbox_dir}")
        update_surah_tracker(base_dir, all_rows)
        return

    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(MODEL_ID)
    model = Wav2Vec2ForCTC.from_pretrained(MODEL_ID).to(device).eval()
    verses = parse_uthmani_verses(
        root / "data" / "reference" / "quran-uthmani.txt", juz30_only=True
    )

    fieldnames = [
        "sample_id",
        "surah",
        "renamed_file",
        "original_name",
        "sha256",
        "checked_phonemes",
        "red_errors",
        "yellow_tips",
        "score_pct",
        "status",
    ]
    write_header = not csv_path.exists() or csv_path.stat().st_size == 0

    for idx_in_batch, raw_file in enumerate(inbox_files, start=1):
        print(
            f"\n[{idx_in_batch}/{len(inbox_files)}] Processing: {raw_file.name}",
            flush=True,
        )
        file_hash = sha256_file(raw_file)
        if file_hash in existing_hashes:
            print("  -> [SKIP] Already evaluated (duplicate SHA-256).", flush=True)
            continue

        lr = inspect_and_load_audio(raw_file, target_sr=16000)
        wav_full = np.asarray(lr.waveform, dtype=np.float32)

        surah = args.surah or detect_surah_from_filename(raw_file.name)
        detect_src = "manual/filename"
        if surah is None:
            surah = detect_surah_from_audio(wav_full, verses, model, processor, device)
            detect_src = "acoustic-AI"

        surah_dir = base_dir / f"s{surah:03d}"
        surah_dir.mkdir(parents=True, exist_ok=True)
        q_idx = next_qari_index(surah_dir, surah)
        slug = make_ascii_slug(raw_file.stem)
        sample_id = f"t1_s{surah:03d}_q{q_idx:03d}"
        new_name = f"{sample_id}_{slug}{raw_file.suffix.lower()}"
        dest_path = surah_dir / new_name

        shutil.move(str(raw_file), str(dest_path))
        print(
            f"  -> Detected Surah {surah} ({detect_src}) | Moved -> s{surah:03d}/{new_name}",
            flush=True,
        )

        score_pct, checked, red, yellow = evaluate_audio(
            wav_full, surah, verses, model, processor, device
        )
        status = "PASS" if score_pct >= 97.0 else "REVIEW"
        print(
            f"  -> RESULT: {score_pct:.2f}% ({status}) | Red={red}, Yellow={yellow}, Checked={checked}",
            flush=True,
        )

        row = {
            "sample_id": sample_id,
            "surah": str(surah),
            "renamed_file": f"s{surah:03d}/{new_name}",
            "original_name": raw_file.name,
            "sha256": file_hash,
            "checked_phonemes": str(checked),
            "red_errors": str(red),
            "yellow_tips": str(yellow),
            "score_pct": str(score_pct),
            "status": status,
        }
        # Save immediately after each file so progress is never lost
        with csv_path.open("a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            if write_header:
                writer.writeheader()
                write_header = False
            writer.writerow(row)

        all_rows.append(row)
        existing_hashes.add(file_hash)

    update_surah_tracker(base_dir, all_rows)


if __name__ == "__main__":
    main()
