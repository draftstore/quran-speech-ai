import json
import os
import re
import sys
import time
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from transformers import AutoModelForCTC, AutoProcessor

ROOT = Path(__file__).resolve().parent.parent
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

MODEL_ID = os.getenv("QURANAI_CTC_MODEL", "jonatasgrosman/wav2vec2-large-xlsr-53-arabic")
DIAC = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")


def clean_ctc(text, vocab):
    t = DIAC.sub("", text).replace("\u0671", "\u0627")
    out = []
    for c in t:
        if c == " " or c in vocab:
            out.append(c)
        elif c in ("\u0623", "\u0625", "\u0622") and "\u0627" in vocab:
            out.append("\u0627")
        elif c == "\u0649" and "\u064a" in vocab:
            out.append("\u064a")
        elif c == "\u0629" and "\u0647" in vocab:
            out.append("\u0647")
    return " ".join("".join(out).split())


def ctc_align(lp, tids, blank_id):
    T, U = lp.shape[0], 2 * len(tids) + 1
    st = np.full(U, blank_id, dtype=np.int32)
    st[1::2] = tids
    dp = np.full((T, U), -1e9, dtype=np.float32)
    bp = np.zeros((T, U), dtype=np.int32)
    dp[0, 0] = lp[0, st[0]]
    if U > 1:
        dp[0, 1] = lp[0, st[1]]
    skip = np.array([u >= 2 and st[u] != blank_id and st[u] != st[u - 2] for u in range(U)])
    idx = np.arange(U, dtype=np.int32)
    for t in range(1, T):
        p = dp[t - 1]
        c1 = np.concatenate(([-1e9], p[:-1]))
        c2 = np.concatenate(([-1e9, -1e9], np.where(skip[2:], p[:-2], -1e9)))
        m = np.argmax(np.stack([p, c1, c2]), axis=0)
        dp[t] = np.stack([p, c1, c2])[m, idx] + lp[t, st]
        bp[t] = idx - m
    u = U - 1 if dp[T - 1, U - 1] >= dp[T - 1, U - 2] else U - 2
    path = np.zeros(T, dtype=np.int32)
    for t in range(T - 1, -1, -1):
        path[t] = u
        u = int(bp[t, u])
    return path


def word_gop(lp, ref, vocab, id2t, blank_id, delim_id):
    words, tids, meta = ref.split(), [], []
    for wi, w in enumerate(words):
        if wi > 0 and delim_id >= 0:
            tids.append(delim_id)
            meta.append((-1, " "))
        for c in w:
            if c in vocab:
                tids.append(vocab[c])
                meta.append((wi, c))
    path = ctc_align(lp, tids, blank_id)
    nb = lp.copy()
    nb[:, blank_id] = -1e9
    if delim_id >= 0:
        nb[:, delim_id] = -1e9
    ws, ww = {i: [] for i in range(len(words))}, {i: [] for i in range(len(words))}
    for pos, (wi, c) in enumerate(meta):
        if wi < 0:
            continue
        fr = np.where(path == 2 * pos + 1)[0]
        if len(fr) == 0:
            sc, comp = 0.0, "?"
        else:
            b = np.argmax(nb[fr], axis=1)
            gop = min(0.0, float(np.mean(lp[fr, tids[pos]]) - np.mean(nb[fr, b])))
            sc = float(np.exp(gop * 0.5) * 100.0)
            v, cnt = np.unique(b, return_counts=True)
            comp = id2t.get(int(v[np.argmax(cnt)]), "?")
        ws[wi].append(sc)
        if sc < 75.0:
            ww[wi].append(f"{c}->{comp}({sc:.0f}%)")
    return [
        {"word": w, "gop": round(float(np.mean(ws[i])) if ws[i] else 0.0, 1), "weak": ww[i]}
        for i, w in enumerate(words)
    ]


rules = json.loads((ROOT / "configs/surah_fatiha_rules.json").read_text(encoding="utf-8"))
ayah7 = sorted(rules, key=lambda x: int(x.get("ayah", 0)))[6]
print(f"Loading {MODEL_ID} (first run downloads once)...")
proc = AutoProcessor.from_pretrained(MODEL_ID)
model = AutoModelForCTC.from_pretrained(MODEL_ID).eval()
vocab = proc.tokenizer.get_vocab()
id2t = {v: k for k, v in vocab.items()}
blank = int(getattr(proc.tokenizer, "pad_token_id", 0) or 0)
delim = vocab.get("|", vocab.get(" ", -1))
ref = clean_ctc(ayah7["uthmani"], vocab)
print(f"Reference Ayah 7: {ref}")

wavs = sorted((ROOT / "recordings").glob("turn_*.wav"), reverse=True)
targets = [w for w in wavs[:30] if sf.info(str(w)).duration >= 8.0][:5] or wavs[:5]
for wav in targets:
    a, sr = sf.read(str(wav), dtype="float32")
    if a.ndim > 1:
        a = a.mean(axis=1)
    if sr != 16000:
        a = np.interp(
            np.linspace(0, 1, int(len(a) * 16000 / sr)), np.linspace(0, 1, len(a)), a
        ).astype(np.float32)
    t0 = time.perf_counter()
    with torch.no_grad():
        logits = model(proc(a, sampling_rate=16000, return_tensors="pt").input_values).logits[0]
        lp = torch.log_softmax(logits, dim=-1).cpu().numpy()
        free = proc.decode(torch.argmax(logits, dim=-1))
    res = word_gop(lp, ref, vocab, id2t, blank, delim)
    avg = float(np.mean([r["gop"] for r in res]))
    print(
        f"\nFile: {wav.name} ({len(a) / 16000:.2f}s) | {time.perf_counter() - t0:.2f}s | Overall GOP: {avg:.1f}%"
    )
    print(f"  [Free CTC]: {free}")
    for r in res:
        wk = f" | weak: {', '.join(r['weak'])}" if r["weak"] else ""
        print(f"  - {r['word']:<12}: {r['gop']:5.1f}% [{'OK' if r['gop'] >= 75 else 'CHECK'}]{wk}")
