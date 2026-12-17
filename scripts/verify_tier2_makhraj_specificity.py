import glob
from pathlib import Path
import numpy as np
import torch
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

from src.audio_preflight import inspect_and_load_audio
from src.acoustic_gateway import segment_surah_gateway
from src.makhraj_gop_scorer import evaluate_makhraj_gop
from src.tajweed_grammar_mapper import parse_uthmani_verses


def main() -> None:
    root = Path(".").resolve()
    model_id = "mdalaminsiam/wav2vec2-quran-reverb-v1"
    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = Wav2Vec2Processor.from_pretrained(model_id)
    model = Wav2Vec2ForCTC.from_pretrained(model_id).to(device)
    model.eval()
    vocab = processor.tokenizer.get_vocab()
    blank_id = int(processor.tokenizer.pad_token_id)

    verses = parse_uthmani_verses(
        root / "data" / "reference" / "quran-uthmani.txt", juz30_only=True
    )
    s_num = 78
    qari = "158_abdullah-ali-jabir-beta"
    base_dir = Path("data/datasets/tier1_qaris")
    mp3_path = Path(sorted(glob.glob(str(base_dir / qari / f"{s_num:03d}_*.mp3")))[0])

    ayah_nums = sorted(k[1] for k in verses if k[0] == s_num)
    ayah_texts = [verses[(s_num, a)] for a in ayah_nums]
    lr = inspect_and_load_audio(mp3_path, target_sr=16000)
    wav_full = np.asarray(lr.waveform, dtype=np.float32)

    segs = segment_surah_gateway(
        waveform_16k=wav_full,
        surah=s_num,
        ayah_numbers=ayah_nums,
        ayah_texts=ayah_texts,
        sr=16000,
        device=device,
        compute_type="float16" if device == "cuda" else "int8",
    )

    # Cache per-ayah log_probs once
    ayah_cache = []
    for seg, txt in zip(segs, ayah_texts):
        if seg.audio_16k.size == 0:
            continue
        inputs = processor(seg.audio_16k, sampling_rate=16000, return_tensors="pt", padding=True)
        with torch.no_grad():
            logits = model(inputs.input_values.to(device)).logits[0]
            lp = torch.log_softmax(logits, dim=-1).cpu().numpy()
        frame_sec = (len(seg.audio_16k) / 16000.0) / max(lp.shape[0], 1)
        words = [w for w in txt.split() if w.strip()]
        ayah_cache.append((seg.ayah, words, lp, frame_sec))

    print(
        f"=== TIER-2 MAKHRAJ SPECIFICITY SWEEP: Surah {s_num} | {qari} ({len(ayah_cache)} ayahs) ==="
    )
    for thr in (-0.75, -1.5, -2.0, -2.5, -3.0):
        total_checked = 0
        total_errors = 0
        scores = []
        sample_findings = []
        for ayah_no, words, lp, frame_sec in ayah_cache:
            res = evaluate_makhraj_gop(lp, words, vocab, blank_id, frame_sec, lpr_threshold=thr)
            total_checked += res["checked_phonemes"]
            total_errors += res["error_count"]
            scores.append(res["makhraj_score"])
            if thr == -1.5 and res["findings"]:
                for f in res["findings"]:
                    sample_findings.append(
                        (ayah_no, f["word_uthmani"], f["arabic_pair"], f["lpr_margin"])
                    )

        fpr = (total_errors / total_checked * 100.0) if total_checked else 0.0
        spec = 100.0 - fpr
        avg_sc = sum(scores) / len(scores) if scores else 0.0
        print(
            f"Threshold={thr:5.2f} | Checked={total_checked} | FalseAlarms={total_errors:2d} "
            f"| FPR={fpr:5.2f}% | Specificity={spec:6.2f}% | AvgMakhrajScore={avg_sc:6.2f}%"
        )
        if thr == -1.5 and sample_findings:
            print("  Sample findings @ -1.5:", sample_findings[:8])


if __name__ == "__main__":
    main()
