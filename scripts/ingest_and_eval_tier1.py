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
from src.ml_security import (
    PINNED_WAV2VEC2_REVISION,
    validate_audio_file,
    verify_quran_reference_integrity,
)
from src.coaching_feedback_mapper import YELLOW_THRESHOLD, map_makhraj_to_coaching
from src.makhraj_gop_scorer import evaluate_makhraj_gop
from src.tajweed_grammar_mapper import parse_uthmani_verses
from src.whisper_surah_segmenter import segment_surah_whisper

MODEL_ID = "mdalaminsiam/wav2vec2-quran-reverb-v1"
TAAWUDH_TEXT = "أَعُوذُ بِٱللَّهِ مِنَ ٱلشَّيْطَـٰنِ ٱلرَّجِيمِ"
SADAQALLAH_TEXT = "صَدَقَ ٱللَّهُ ٱلْعَظِيمُ"
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".flac", ".ogg")
JUZ30_SURAHS = list(range(78, 115))

# Fast filename keyword map (English + Bengali) for Juz 30 (78-114)
SURAH_KEYWORDS: dict[int, tuple[str, ...]] = {
    78: ("naba", "নাবা"),
    79: ("naziat", "nazi'at", "নাযিয়াত", "নাজিয়াত"),
    80: ("abasa", "আবাসা"),
    81: ("takwir", "তাকভীর", "তাকবীর"),
    82: ("infitar", "ইনফিতার"),
    83: ("mutaffifin", "মুতাফফিফীন"),
    84: ("inshiqaq", "ইনশিকাক"),
    85: ("buruj", "বুরুজ"),
    86: ("tariq", "তারিক"),
    87: ("ala", "a'la", "আলা"),
    88: ("ghashiyah", "গাশিয়া"),
    89: ("fajr", "ফজর"),
    90: ("balad", "বালাদ"),
    91: ("shams", "শামস"),
    92: ("layl", "lail", "লাইল"),
    93: ("duha", "দুহা"),
    94: ("sharh", "inshirah", "ইনশিরাহ", "শারহ"),
    95: ("tin", "তীন"),
    96: ("alaq", "আলাক"),
    97: ("qadr", "কদর"),
    98: ("bayyinah", "বাইয়্যিনাহ"),
    99: ("zalzalah", "যিলযাল"),
    100: ("adiyat", "আদিয়াত"),
    101: ("qariah", "কারিয়া"),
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

# Pure-ASCII Unicode tables (Windows/Linux encoding-safe)
_ARABIC_TO_PHONETIC = str.maketrans(
    {
        "\u0621": "",
        "\u0622": "a",
        "\u0623": "a",
        "\u0624": "w",
        "\u0625": "a",
        "\u0626": "y",
        "\u0627": "a",
        "\u0628": "b",
        "\u0629": "t",
        "\u062a": "t",
        "\u062b": "s",
        "\u062c": "j",
        "\u062d": "h",
        "\u062e": "k",
        "\u062f": "d",
        "\u0630": "z",
        "\u0631": "r",
        "\u0632": "z",
        "\u0633": "s",
        "\u0634": "s",
        "\u0635": "s",
        "\u0636": "d",
        "\u0637": "t",
        "\u0638": "z",
        "\u0639": "a",
        "\u063a": "g",
        "\u0640": "",
        "\u0641": "f",
        "\u0642": "q",
        "\u0643": "k",
        "\u0644": "l",
        "\u0645": "m",
        "\u0646": "n",
        "\u0647": "h",
        "\u0648": "w",
        "\u0649": "a",
        "\u064a": "y",
        "\u0671": "a",
    }
)

_LATIN_FOLD = str.maketrans(
    {
        "\u0101": "a",
        "\u012b": "i",
        "\u016b": "u",
        "\u0113": "e",
        "\u014d": "o",
        "\u1e63": "s",
        "\u1e0d": "d",
        "\u1e6d": "t",
        "\u1e93": "z",
        "\u1e25": "h",
        "\u02bf": "a",
        "\u02be": "",
        "\u03b8": "s",
        "\u00f0": "z",
        "\u0283": "s",
        "\u0263": "g",
        "\u03c7": "k",
        "\u0127": "h",
        "\u0295": "a",
        "\u0294": "",
    }
)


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
        for kw in kws:
            if kw.isascii():
                if re.search(rf"(?<![a-z]){re.escape(kw)}(?![a-z])", low):
                    return surah
            elif kw in low:
                return surah
    # Match explicit surah number patterns like s067, surah_67, 067 (1-114)
    m = re.search(
        r"(?:^|[^0-9])(?:(?:s|surah[_\-\s]?)0*([1-9]|[1-9][0-9]|10[0-9]|11[0-4])|0([0-9][1-9]|[1-9][0-9])|(10[0-9]|11[0-4]))(?:[^0-9]|$)",
        low,
    )
    if m:
        val = next(g for g in m.groups() if g is not None)
        return int(val)
    return None


def strip_arabic_diacritics(text: str) -> str:
    return re.sub(r"[\u064B-\u065F\u0670\u06D6-\u06ED\s]+", "", text)


def _norm_phonetic_skeleton(text: str) -> str:
    """Map both Arabic Uthmani script and Wav2Vec2 phonetic Latin output to a shared consonant skeleton."""
    t = strip_arabic_diacritics(text).lower()
    t = t.translate(_ARABIC_TO_PHONETIC).translate(_LATIN_FOLD)
    t = re.sub(r"[^a-z]+", "", t)
    t = re.sub(r"[aeiou]+", "", t)
    return t


def _char_ngrams(s: str, n: int = 3) -> set[str]:
    if len(s) < n:
        return {s} if s else set()
    return {s[i : i + n] for i in range(len(s) - n + 1)}


_WHISPER_CACHE = {}


def _get_whisper_model(device: str):
    """Load Faster-Whisper once per process (Singleton cache)."""
    w_device = "cuda" if device == "cuda" else "cpu"
    w_compute = "float16" if device == "cuda" else "int8"
    key = (w_device, w_compute)
    if key not in _WHISPER_CACHE:
        from faster_whisper import WhisperModel

        _WHISPER_CACHE[key] = WhisperModel("small", device=w_device, compute_type=w_compute)
    return _WHISPER_CACHE[key]


def _local_alignment_score(ref: str, hyp: str) -> float:
    """
    True bidirectional local-alignment score:
    Slides equal-length windows across BOTH ref (ayahs 1-8) and hyp so even if
    Ayah 1 is skipped/heavy-reverb (e.g. Huroof-e-Muqatta'at), Ayahs 2-8 match cleanly.
    """
    if not ref or not hyp:
        return 0.0

    win = min(55, len(ref), len(hyp))
    if win < 10:
        r_ng = _char_ngrams(ref, 3)
        h_ng = _char_ngrams(hyp, 3)
        return (2.0 * len(r_ng & h_ng)) / max(1, len(r_ng) + len(h_ng))

    # Pre-slice hyp windows (typically 1-3 windows)
    hyp_step = max(8, win // 3)
    hyp_windows = [
        (hyp[h : h + win], _char_ngrams(hyp[h : h + win], 3))
        for h in range(0, max(1, len(hyp) - win + 1), hyp_step)
    ]

    ref_step = max(8, win // 4)
    best_score = 0.0
    for r_start in range(0, max(1, len(ref) - win + 1), ref_step):
        ref_chunk = ref[r_start : r_start + win]
        r_ng = _char_ngrams(ref_chunk, 3)
        for hyp_chunk, h_ng in hyp_windows:
            dice = (2.0 * len(r_ng & h_ng)) / max(1, len(r_ng) + len(h_ng))
            if dice < 0.15 and best_score > 0.30:
                continue
            seq = difflib.SequenceMatcher(None, ref_chunk, hyp_chunk).ratio()
            sc = 0.45 * dice + 0.55 * seq
            if sc > best_score:
                best_score = sc

    return best_score


def _norm_arabic_text(text: str) -> str:
    """Pure-ASCII Unicode Arabic normalizer for Whisper <-> Uthmani matching."""
    t = strip_arabic_diacritics(text)
    t = t.translate(
        str.maketrans(
            {
                "\u0671": "\u0627",
                "\u0623": "\u0627",
                "\u0625": "\u0627",
                "\u0622": "\u0627",
                "\u0649": "\u064a",
                "\u0629": "\u0647",
                "\u0640": "",
            }
        )
    )
    return re.sub(r"[^\u0621-\u064a]+", "", t)


_BISMILLAH_NORM = "\u0628\u0633\u0645\u0627\u0644\u0644\u0647\u0627\u0644\u0631\u062d\u0645\u0646\u0627\u0644\u0631\u062d\u064a\u0645"
_TAAWUDH_NORM = "\u0627\u0639\u0648\u0630\u0628\u0627\u0644\u0644\u0647\u0645\u0646\u0627\u0644\u0634\u064a\u0637\u0627\u0646\u0627\u0644\u0631\u062c\u064a\u0645"


def detect_surah_from_audio(
    wav_16k: np.ndarray,
    verses: dict[tuple[int, int], str],
    model: Wav2Vec2ForCTC,
    processor: Wav2Vec2Processor,
    device: str,
    min_confidence: float = 0.55,
    min_margin: float = 0.10,
) -> int:
    """
    Production-grade 114-Surah Acoustic ID:
    - Cached Faster-Whisper (Arabic LM) on first 45s
    - Strips Ta'awwudh & Bismillah so they never hijack matching
    - Bidirectional sliding-window alignment across Ayahs 1-8 of all 114 surahs
    - Strict Confidence + Top-2 Margin Gate
    """
    w_model = _get_whisper_model(device)
    clip = wav_16k[: 16000 * 45]
    segments, _ = w_model.transcribe(clip, language="ar", beam_size=3, vad_filter=True)
    hyp = _norm_arabic_text(" ".join(seg.text for seg in segments))
    hyp = hyp.replace(_TAAWUDH_NORM, "").replace(_BISMILLAH_NORM, "")

    if not hyp:
        raise ValueError("Empty Whisper Arabic transcript after stripping Bismillah.")

    scores: list[tuple[float, int]] = []
    for s in range(1, 115):
        ayah_range = (2, 3, 4, 5, 6, 7) if s == 1 else (1, 2, 3, 4, 5, 6, 7, 8)
        opening = " ".join(verses[(s, a)] for a in ayah_range if (s, a) in verses)
        ref = _norm_arabic_text(opening).replace(_BISMILLAH_NORM, "")
        if not ref:
            continue
        sc = _local_alignment_score(ref, hyp)
        scores.append((sc, s))

    scores.sort(reverse=True)
    best_score, best_surah = scores[0]
    second_score, second_surah = scores[1] if len(scores) > 1 else (0.0, -1)
    margin = best_score - second_score

    print(
        f"  -> Acoustic ID (Whisper-AR): Surah {best_surah} (conf={best_score:.3f}, "
        f"2nd=Surah {second_surah} @{second_score:.3f}, margin={margin:.3f})",
        flush=True,
    )
    if best_score < min_confidence or margin < min_margin:
        raise ValueError(
            f"Low acoustic confidence/margin (conf={best_score:.3f} < {min_confidence} "
            f"or margin={margin:.3f} < {min_margin}). Refusing to guess; please pass --surah manually."
        )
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

    for s in sorted(set(JUZ30_SURAHS) | set(grouped.keys())):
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
    processor = Wav2Vec2Processor.from_pretrained(MODEL_ID, revision=PINNED_WAV2VEC2_REVISION)
    model = (
        Wav2Vec2ForCTC.from_pretrained(
            MODEL_ID, revision=PINNED_WAV2VEC2_REVISION, use_safetensors=True
        )
        .to(device)
        .eval()
    )
    verify_quran_reference_integrity(root / "data" / "reference" / "quran-uthmani.txt")
    verses = parse_uthmani_verses(
        root / "data" / "reference" / "quran-uthmani.txt", juz30_only=False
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

        validate_audio_file(raw_file)
        lr = inspect_and_load_audio(raw_file, target_sr=16000)
        wav_full = np.asarray(lr.waveform, dtype=np.float32)

        surah = args.surah or detect_surah_from_filename(raw_file.name)
        detect_src = "manual/filename"
        if surah is None:
            try:
                surah = detect_surah_from_audio(wav_full, verses, model, processor, device)
                detect_src = "acoustic-AI"
            except ValueError as e:
                print(f"  -> [SKIP / LOW_CONFIDENCE] {e}", flush=True)
                continue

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
