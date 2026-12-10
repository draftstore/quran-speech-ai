import json
from pathlib import Path
import librosa
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor

MODEL_ID = "tarteel-ai/whisper-base-ar-quran"
print(f"Loading {MODEL_ID} on CPU...", flush=True)
processor = WhisperProcessor.from_pretrained(MODEL_ID)
model = WhisperForConditionalGeneration.from_pretrained(MODEL_ID)
model.eval()

# Find timestamps of the 4 Groq-misheard words in husary surah 78
target_words = ["شذادا", "وسويرت", "للمتكين", "ليتني"]
surah78 = None
for line in Path("artifacts/groq_juz30_surahs.jsonl").read_text(encoding="utf-8").splitlines():
    rec = json.loads(line)
    if rec["qari"] == "husary" and int(rec["surah"]) == 78:
        surah78 = rec
        break

assert surah78 is not None, "husary surah 78 not found in cache!"
mp3_path = surah78["path"]
print(f"Testing clips from {mp3_path}:\n", flush=True)

for target in target_words:
    hit = next((w for w in surah78["words"] if target in w.get("word", "")), None)
    if not hit:
        print(f"  [SKIP] '{target}' not found in words")
        continue
    start = max(0.0, float(hit["start"]) - 1.5)
    dur = (float(hit["end"]) - float(hit["start"])) + 3.0
    audio, _ = librosa.load(mp3_path, sr=16000, offset=start, duration=dur)
    inputs = processor(audio, sampling_rate=16000, return_tensors="pt")
    with torch.no_grad():
        pred_ids = model.generate(inputs.input_features)
    text = processor.batch_decode(pred_ids, skip_special_tokens=True)[0].strip()
    print(f"  Groq='{hit['word']}' [{start:.1f}s]  -->  Tarteel='{text}'", flush=True)
