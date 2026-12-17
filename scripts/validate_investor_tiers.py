"""3-Tier Investor Benchmark Validation (Multi-Qari / Learner / Negative Control)."""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import torch  # type: ignore[import-untyped]
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor  # type: ignore[import-untyped]

from src.audio_preflight import AudioPreflightError, inspect_and_load_audio
from src.ctc_forced_aligner import align_ayah_words_from_log_probs
from src.juz30_coaching_pipeline import Juz30CoachingPipeline
from src.learner_perturbation import simulate_learner_errors
from src.tajweed_grammar_mapper import parse_uthmani_verses


def run_three_tier_validation(
    surahs: list[int],
    qaris: list[str],
    audio_root: Path,
    uthmani_path: Path,
    grammar_map_path: Path,
    calibration_path: Path,
    output_path: Path,
    model_id: str = "mdalaminsiam/wav2vec2-quran-reverb-v1",
) -> dict[str, Any]:
    start_time = time.perf_counter()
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
    flat_word_rules: dict[tuple[int, int, int], str] = {}
    for r in gmap_raw.get("rules", []):
        s, a, wi = int(r["surah"]), int(r["ayah"]), int(r["word_index"])
        rule_id = str(r["rule_id"])
        ayah_word_rules[(s, a)].setdefault(wi, rule_id)
        flat_word_rules.setdefault((s, a, wi), rule_id)

    per_qari: dict[str, dict[str, Any]] = {}
    tier1_scores: list[float] = []
    tier2_scores: list[float] = []
    total_ayahs = 0
    total_words = 0
    preflight_skipped = 0

    for qari in qaris:
        all_words: list[Any] = []
        all_short_vowels: list[float] = []
        ayahs_processed = 0

        for surah in surahs:
            surah_dir = audio_root / qari / f"{surah:03d}"
            if not surah_dir.exists():
                continue
            for audio_file in sorted(surah_dir.glob("*.mp3")):
                stem = audio_file.stem
                if len(stem) < 6 or not stem.isdigit():
                    continue
                ayah = int(stem[3:6])
                if (surah, ayah) not in verses:
                    continue
                try:
                    audio_res = inspect_and_load_audio(audio_file, target_sr=16000)
                except AudioPreflightError:
                    preflight_skipped += 1
                    continue

                waveform, sr = audio_res.waveform, audio_res.sample_rate
                inputs = processor(waveform, sampling_rate=sr, return_tensors="pt", padding=True)
                with torch.inference_mode():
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

        if not all_words:
            continue

        qari_report = pipeline.evaluate_aligned_recitation(
            aligned_words=all_words,
            short_vowel_durations_sec=all_short_vowels,
        )
        learner_words = simulate_learner_errors(
            all_words,
            word_rules=flat_word_rules,
            madd_compression_factor=0.15,
            makhraj_error_stride=6,
            makhraj_error_confidence=0.15,
        )
        learner_report = pipeline.evaluate_aligned_recitation(
            aligned_words=learner_words,
            short_vowel_durations_sec=all_short_vowels,
        )

        q_score = float(qari_report["session_score"])
        l_score = float(learner_report["session_score"])
        tier1_scores.append(q_score)
        tier2_scores.append(l_score)
        total_ayahs += ayahs_processed
        total_words += len(all_words)

        print(
            f"[DONE] qari={qari} ayahs={ayahs_processed} tier1={q_score}% tier2={l_score}%",
            flush=True,
        )
        per_qari[qari] = {
            "ayahs_processed": ayahs_processed,
            "total_words": len(all_words),
            "recitation_pace": qari_report["recitation_pace"],
            "tier1_qari_score": q_score,
            "tier2_learner_score": l_score,
            "learner_coaching_priority": learner_report["coaching_priority"],
        }

    # Tier 3: Negative Control (Wrong Verse: 112:1 audio vs 113:1 text)
    neg_audio = audio_root / "alafasy" / "112" / "112001.mp3"
    neg_score: float | None = None
    if neg_audio.exists() and (113, 1) in verses:
        neg_res = inspect_and_load_audio(neg_audio, target_sr=16000)
        wf, sr = neg_res.waveform, neg_res.sample_rate
        inp = processor(wf, sampling_rate=sr, return_tensors="pt", padding=True)
        with torch.inference_mode():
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
        neg_score = float(neg_report["session_score"])

    t1_mean = round(sum(tier1_scores) / len(tier1_scores), 2) if tier1_scores else 0.0
    t2_mean = round(sum(tier2_scores) / len(tier2_scores), 2) if tier2_scores else 0.0
    elapsed_sec = round(time.perf_counter() - start_time, 2)

    summary = {
        "model_id": model_id,
        "device": device,
        "elapsed_sec": elapsed_sec,
        "surahs": surahs,
        "qaris": list(per_qari.keys()),
        "total_ayahs_processed": total_ayahs,
        "total_words_evaluated": total_words,
        "preflight_skipped_files": preflight_skipped,
        "tiers": {
            "tier1_professional_qari": {
                "target_range": "92.0 - 99.5%",
                "mean_score": t1_mean,
                "passed_target": 92.0 <= t1_mean <= 99.5,
            },
            "tier2_learner_with_errors": {
                "target_range": "55.0 - 75.0%",
                "mean_score": t2_mean,
                "passed_target": 55.0 <= t2_mean <= 75.0,
            },
            "tier3_negative_control": {
                "target_range": "< 35.0%",
                "score": neg_score,
                "passed_target": neg_score is not None and neg_score < 35.0,
            },
        },
        "per_qari": per_qari,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Run Multi-Qari 3-Tier Investor Validation.")
    parser.add_argument(
        "--surahs",
        nargs="+",
        type=int,
        default=list(range(78, 115)),
    )
    parser.add_argument(
        "--qaris",
        nargs="+",
        type=str,
        default=["alafasy", "dosari", "husary", "sudais"],
    )
    parser.add_argument("--root", type=Path, default=default_root)
    parser.add_argument("--audio-root", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    root = args.root
    audio_root = args.audio_root or (root / "data" / "datasets" / "juz30_audio")
    output_path = args.output or (root / "data" / "benchmarks" / "investor_3tier_validation.json")

    summary = run_three_tier_validation(
        surahs=args.surahs,
        qaris=args.qaris,
        audio_root=audio_root,
        uthmani_path=root / "data" / "reference" / "quran-uthmani.txt",
        grammar_map_path=root / "data" / "juz30_grammar_map.json",
        calibration_path=root / "data" / "calibration" / "hujur_calibration.json",
        output_path=output_path,
    )

    print(
        f"\n=== 3-Tier Investor Validation ({len(summary['qaris'])} Qaris, "
        f"{len(summary['surahs'])} Surahs, {summary['device'].upper()}, {summary['elapsed_sec']}s) ==="
    )
    for name, info in summary["tiers"].items():
        score_val = info.get("mean_score", info.get("score"))
        status = "PASS" if info["passed_target"] else "TUNE"
        print(
            f"{name:28s} | Score={score_val}% | Target={info['target_range']:13s} | Status={status}"
        )


if __name__ == "__main__":
    main()
