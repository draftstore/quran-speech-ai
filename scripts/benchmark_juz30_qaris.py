from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import librosa  # type: ignore[import-untyped]
import torch  # type: ignore[import-untyped]
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor  # type: ignore[import-untyped]

from src.ctc_forced_aligner import align_ayah_words_from_log_probs
from src.juz30_coaching_pipeline import Juz30CoachingPipeline
from src.tajweed_grammar_mapper import parse_uthmani_verses

import subprocess
import tempfile
from src.audio_preflight import AudioPreflightError, inspect_and_load_audio


def _load_audio_16k(audio_file: Path):
    try:
        return librosa.load(str(audio_file), sr=16000)
    except Exception:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_wav = Path(tmp.name)
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(audio_file),
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-f",
                    "wav",
                    str(tmp_wav),
                ],
                check=True,
            )
            return librosa.load(str(tmp_wav), sr=16000)
        finally:
            if tmp_wav.exists():
                tmp_wav.unlink()


def run_benchmark(
    surahs: list[int],
    qaris: list[str],
    audio_root: Path,
    uthmani_path: Path,
    grammar_map_path: Path,
    calibration_path: Path,
    output_path: Path,
    model_id: str = "TBOGamer22/wav2vec2-quran-phonetics",
) -> dict[str, Any]:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(model_id)
    model = Wav2Vec2ForCTC.from_pretrained(model_id).to(device)
    model.eval()

    vocab = processor.tokenizer.get_vocab()
    blank_id = int(processor.tokenizer.pad_token_id)
    verses = parse_uthmani_verses(uthmani_path, juz30_only=True)
    pipeline = Juz30CoachingPipeline(grammar_map_path, calibration_path)
    gmap_raw = json.loads(grammar_map_path.read_text(encoding="utf-8-sig"))
    ayah_word_rules: dict[tuple[int, int], dict[int, str]] = defaultdict(dict)
    for r in gmap_raw.get("rules", []):
        ayah_word_rules[(int(r["surah"]), int(r["ayah"]))].setdefault(
            int(r["word_index"]), str(r["rule_id"])
        )

    qari_reports: dict[str, Any] = {}
    rule_ratios: dict[str, list[float]] = defaultdict(list)

    for qari in qaris:
        all_words = []
        all_short_vowels = []
        ayahs_processed = 0

        for surah in surahs:
            surah_dir = audio_root / qari / f"{surah:03d}"
            if not surah_dir.exists():
                continue
            for audio_file in sorted(surah_dir.glob("*.mp3")):
                ayah = int(audio_file.stem[-3:])
                if (surah, ayah) not in verses:
                    continue
                try:
                    audio_res = inspect_and_load_audio(audio_file, target_sr=16000)
                except AudioPreflightError:
                    continue
                waveform, sr = audio_res.waveform, audio_res.sample_rate
                inputs = processor(waveform, sampling_rate=sr, return_tensors="pt", padding=True)
                with torch.no_grad():
                    logits = model(inputs.input_values.to(device)).logits[0]
                    log_probs = torch.log_softmax(logits, dim=-1).cpu().tolist()

                frame_sec = (len(waveform) / sr) / max(len(log_probs), 1)
                words = [w for w in verses[(surah, ayah)].split() if w.strip()]
                aligned = align_ayah_words_from_log_probs(
                    log_probs=log_probs,
                    uthmani_words=words,
                    vocab=vocab,
                    blank_id=blank_id,
                    frame_duration_sec=frame_sec,
                    surah=surah,
                    ayah=ayah,
                    word_rules=ayah_word_rules.get((surah, ayah)),
                )
                all_words.extend(aligned["aligned_words"])
                all_short_vowels.extend(aligned["short_vowel_durations_sec"])
                ayahs_processed += 1

        report = pipeline.evaluate_aligned_recitation(
            aligned_words=all_words,
            short_vowel_durations_sec=all_short_vowels,
        )
        for seg in report["segments"]:
            rule_ratios[seg["rule_id"]].append(float(seg["observed_ratio"]))

        qari_reports[qari] = {
            "ayahs_processed": ayahs_processed,
            "total_words": len(all_words),
            "estimated_t_short_sec": report["estimated_t_short_sec"],
            "recitation_pace": report["recitation_pace"],
            "session_score": report["session_score"],
            "coaching_priority": report["coaching_priority"],
        }

    # Negative Control: Align Alafasy's 112:1 audio against wrong ayah text (113:1)
    neg_audio = audio_root / "alafasy" / "112" / "112001.mp3"
    neg_score = None
    if neg_audio.exists() and (113, 1) in verses:
        wf, sr = librosa.load(str(neg_audio), sr=16000)
        inp = processor(wf, sampling_rate=sr, return_tensors="pt", padding=True)
        with torch.no_grad():
            lp = (
                torch.log_softmax(model(inp.input_values.to(device)).logits[0], dim=-1)
                .cpu()
                .tolist()
            )
        fsec = (len(wf) / sr) / max(len(lp), 1)
        wrong_words = [w for w in verses[(113, 1)].split() if w.strip()]
        neg_aligned = align_ayah_words_from_log_probs(
            log_probs=lp,
            uthmani_words=wrong_words,
            vocab=vocab,
            blank_id=blank_id,
            frame_duration_sec=fsec,
            surah=113,
            ayah=1,
        )
        neg_report = pipeline.evaluate_aligned_recitation(
            aligned_words=neg_aligned["aligned_words"],
            short_vowel_durations_sec=neg_aligned["short_vowel_durations_sec"],
        )
        neg_score = neg_report["session_score"]

    empirical_rule_stats = {
        rid: {
            "count": len(vals),
            "mean_ratio": round(sum(vals) / len(vals), 3),
            "min_ratio": round(min(vals), 3),
            "max_ratio": round(max(vals), 3),
        }
        for rid, vals in sorted(rule_ratios.items())
    }

    summary = {
        "model_id": model_id,
        "device": device,
        "surahs": surahs,
        "qari_reports": qari_reports,
        "negative_control_wrong_ayah_score": neg_score,
        "empirical_rule_ratios": empirical_rule_stats,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark Juz 30 Coaching Pipeline across Qaris.")
    parser.add_argument("--surahs", nargs="+", type=int, default=[112, 113, 114])
    args = parser.parse_args()

    root = Path("D:/QuranAI")
    summary = run_benchmark(
        surahs=args.surahs,
        qaris=["alafasy", "dosari", "husary", "sudais"],
        audio_root=root / "data" / "datasets" / "juz30_audio",
        uthmani_path=root / "data" / "reference" / "quran-uthmani.txt",
        grammar_map_path=root / "data" / "juz30_grammar_map.json",
        calibration_path=root / "data" / "calibration" / "hujur_calibration.json",
        output_path=root / "data" / "benchmarks" / "qari_benchmark_report.json",
    )

    print(f"\n=== Juz 30 Benchmark Report (Surahs {args.surahs}) ===")
    for qari, rep in summary["qari_reports"].items():
        print(
            f"{qari:8s} | Ayahs={rep['ayahs_processed']:2d} | Words={rep['total_words']:3d} "
            f"| t_short={rep['estimated_t_short_sec']}s ({rep['recitation_pace']}) "
            f"| Score={rep['session_score']}"
        )
    print(
        f"\nNegative Control (Wrong Ayah 112:1 audio vs 113:1 text): Score={summary['negative_control_wrong_ayah_score']}"
    )
    print("\nEmpirical Rule Ratios across 4 Qaris:")
    for rid, st in summary["empirical_rule_ratios"].items():
        print(
            f"  - {rid:18s}: n={st['count']:3d} | mean={st['mean_ratio']}x (range {st['min_ratio']}x - {st['max_ratio']}x)"
        )


if __name__ == "__main__":
    main()
