import json
from pathlib import Path
import glob
import numpy as np
import torch
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

from src.audio_preflight import inspect_and_load_audio
from src.ctc_forced_aligner import align_ayah_words_from_log_probs
from src.ctc_surah_segmenter import segment_surah_ctc
from src.juz30_coaching_pipeline import Juz30CoachingPipeline
from src.tajweed_grammar_mapper import parse_uthmani_verses


def main() -> None:
    root = Path(".").resolve()
    model_id = "TBOGamer22/wav2vec2-quran-phonetics"
    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(model_id)
    model = Wav2Vec2ForCTC.from_pretrained(model_id).to(device)
    model.eval()
    vocab = processor.tokenizer.get_vocab()
    blank_id = int(processor.tokenizer.pad_token_id)

    verses = parse_uthmani_verses(
        root / "data" / "reference" / "quran-uthmani.txt", juz30_only=True
    )
    pipe = Juz30CoachingPipeline(
        root / "data" / "juz30_grammar_map.json",
        root / "data" / "calibration" / "hujur_calibration.json",
    )
    raw_gmap = json.loads((root / "data" / "juz30_grammar_map.json").read_text(encoding="utf-8"))
    g_entries = (
        raw_gmap
        if isinstance(raw_gmap, list)
        else (raw_gmap.get("entries") or raw_gmap.get("words") or raw_gmap.get("rules") or [])
    )
    rules_by_ayah: dict[tuple[int, int], dict[int, str]] = {}
    for item in g_entries:
        if isinstance(item, dict) and "surah" in item and "ayah" in item and "word_index" in item:
            key = (int(item["surah"]), int(item["ayah"]))
            rules_by_ayah.setdefault(key, {})[int(item["word_index"])] = str(
                item.get("rule_id", "")
            )

    qaris = [
        ("Qari 1", "004_abu-bakr-al-shatri"),
        ("Qari 2", "160_bandar-baleela-beta"),
        ("Qari 3", "158_abdullah-ali-jabir-beta"),
    ]
    base_dir = Path(r"C:\Users\HP\Downloads\QuranAI_Reciters")
    surahs = list(range(78, 86))
    threshold = 95.0

    for q_label, qari in qaris:
        q_scores: list[float] = []
        q_pass = 0
        for s_num in surahs:
            ayah_nums = sorted(k[1] for k in verses if k[0] == s_num)
            ayah_texts = [verses[(s_num, a)] for a in ayah_nums]
            matches = sorted(glob.glob(str(base_dir / qari / f"{s_num:03d}_*.mp3")))
            if not matches:
                continue
            lr = inspect_and_load_audio(Path(matches[0]), target_sr=16000)
            wav_full = np.asarray(lr.waveform, dtype=np.float32)
            dur_full = len(wav_full) / 16000.0
            if dur_full < len(ayah_nums) * 1.2:
                print(
                    f"Surah {s_num} {q_label} ({qari}): [SKIPPED - TRUNCATED AUDIO {dur_full:.1f}s for {len(ayah_nums)} ayahs]"
                )
                continue

            segs = segment_surah_ctc(
                waveform_16k=wav_full,
                surah=s_num,
                ayah_numbers=ayah_nums,
                ayah_texts=ayah_texts,
                model=model,
                processor=processor,
                sr=16000,
                include_bismillah=None,
            )

            aligned_cache = []
            surah_short_vowels: list[float] = []
            for seg, txt in zip(segs, ayah_texts):
                if seg.audio_16k.size == 0:
                    continue
                inputs = processor(
                    seg.audio_16k, sampling_rate=16000, return_tensors="pt", padding=True
                )
                with torch.no_grad():
                    logits = model(inputs.input_values.to(device)).logits[0]
                    lp = torch.log_softmax(logits, dim=-1).cpu().tolist()
                frame_sec = (len(seg.audio_16k) / 16000.0) / max(len(lp), 1)
                words = [w for w in txt.split() if w.strip()]
                w_rules = rules_by_ayah.get((s_num, seg.ayah), {})
                al = align_ayah_words_from_log_probs(
                    log_probs=lp,
                    uthmani_words=words,
                    vocab=vocab,
                    blank_id=blank_id,
                    frame_duration_sec=frame_sec,
                    surah=s_num,
                    ayah=seg.ayah,
                    word_rules=w_rules,
                )
                aligned_cache.append(al)
                surah_short_vowels.extend(al["short_vowel_durations_sec"])

            s_scores: list[float] = []
            for al in aligned_cache:
                rep = pipe.evaluate_aligned_recitation(al["aligned_words"], surah_short_vowels)
                sc = float(rep["session_score"])
                s_scores.append(sc)
                q_scores.append(sc)
                if sc >= threshold:
                    q_pass += 1

            s_avg = sum(s_scores) / len(s_scores) if s_scores else 0.0
            s_p = sum(1 for x in s_scores if x >= threshold)
            print(
                f"Surah {s_num} {q_label} ({qari}): avg={s_avg:.2f} | pass(>={threshold:.0f}%)={s_p}/{len(s_scores)}"
            )

        q_avg = sum(q_scores) / len(q_scores) if q_scores else 0.0
        q_rate = (q_pass / len(q_scores) * 100.0) if q_scores else 0.0
        print(
            f"TOTAL {q_label} ({qari}) | Pass(>={threshold:.0f}%)={q_pass}/{len(q_scores)} ({q_rate:.2f}%) | AvgScore={q_avg:.2f}"
        )


if __name__ == "__main__":
    main()
