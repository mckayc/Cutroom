r"""Forced alignment: exact word start/end times (about 20 ms) for a Whisper word list.

Whisper's word times drift 0.1-0.5 s, which put McKay's cuts inside words wherever he
restarts a sentence without pausing. This matches the known words to the audio with
wav2vec2 (facebook/wav2vec2-base-960h, local in D:\AI\LLMs) and a CTC Viterbi path.
CPU by default so it never fights the LLM for the GPU. Words it can't align (numbers,
symbols) keep their Whisper times, clamped between aligned neighbours.
"""
import os
import re
import subprocess
from pathlib import Path

import numpy as np

MODEL = "facebook/wav2vec2-base-960h"
_M = {}


def _model():
    if "m" not in _M:
        os.environ.setdefault("HF_HOME", r"D:\AI\LLMs")
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        _M["p"] = Wav2Vec2Processor.from_pretrained(MODEL)
        _M["m"] = Wav2Vec2ForCTC.from_pretrained(MODEL).eval()
    return _M["p"], _M["m"]


def load_audio(path):
    ff = r"D:\AI\ffmpeg\ffmpeg.exe"
    if not Path(ff).is_file():
        ff = "ffmpeg"
    raw = subprocess.run([ff, "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000",
                          "-f", "f32le", "-"], capture_output=True, timeout=900).stdout
    return np.frombuffer(raw, np.float32)


def _norm(word):
    return re.sub(r"[^A-Z']", "", word.upper())


def _viterbi(em, tokens, blank):
    T, N = em.shape[0], len(tokens)
    if N == 0 or T < N:
        return None
    tr = np.full((T, N), -np.inf)
    tr[0, 0] = 0.0
    tr[1:, 0] = np.cumsum(em[1:, blank])
    tr[-N + 1:, 0] = np.inf if N > 1 else tr[-N + 1:, 0]
    tok = np.array(tokens)
    for t in range(T - 1):
        tr[t + 1, 1:] = np.maximum(tr[t, 1:] + em[t, blank], tr[t, :-1] + em[t, tok[1:]])
    t, j = T - 1, N - 1
    path = [(j, t)]
    while j > 0:
        if t <= 0:
            return None
        stayed = tr[t - 1, j] + em[t - 1, blank]
        changed = tr[t - 1, j - 1] + em[t - 1, tok[j]]
        t -= 1
        if changed > stayed:
            j -= 1
        path.append((j, t))
    path.reverse()
    first, last = {}, {}
    for j, t in path:
        first.setdefault(j, t)
        last[j] = t
    return first, last


def align(words, audio, log=print, max_chunk=20.0):
    """Return a copy of words with start/end replaced by aligned times where possible."""
    import torch
    proc, model = _model()
    vocab = proc.tokenizer.get_vocab()
    blank = proc.tokenizer.pad_token_id
    sep = vocab.get("|")
    out = [dict(w) for w in words]
    # Chunks of words split at real gaps, at most max_chunk seconds.
    chunks, cur = [], []
    for i, w in enumerate(out):
        if cur and (w["start"] - out[cur[-1]]["end"] > 0.6 or w["end"] - out[cur[0]]["start"] > max_chunk):
            chunks.append(cur); cur = []
        cur.append(i)
    if cur:
        chunks.append(cur)
    done = 0
    for ch in chunks:
        a = max(0.0, out[ch[0]]["start"] - 0.35)
        b = min(len(audio) / 16000, out[ch[-1]]["end"] + 0.35)
        seg = audio[int(a * 16000):int(b * 16000)]
        if len(seg) < 1600:
            continue
        tokens, owner = [], []
        for i in ch:
            s = _norm(out[i]["word"])
            ids = [vocab[c] for c in s if c in vocab]
            if not ids:
                continue
            if tokens:
                tokens.append(sep); owner.append(None)
            for c in ids:
                tokens.append(c); owner.append(i)
        if not tokens:
            continue
        # Separators at both ends soak up the silence around the chunk.
        tokens = [sep] + tokens + [sep]; owner = [None] + owner + [None]
        with torch.inference_mode():
            x = proc(seg, sampling_rate=16000, return_tensors="pt").input_values
            em = torch.log_softmax(model(x).logits[0], -1).numpy()
        res = _viterbi(em, tokens, blank)
        if res is None:
            continue
        first, last = res
        fr = (len(seg) / 16000) / em.shape[0]
        span = {}
        for j, i in enumerate(owner):
            if i is None:
                continue
            s0, s1 = first[j], last[j] + 1
            if i in span:
                span[i] = (min(span[i][0], s0), max(span[i][1], s1))
            else:
                span[i] = (s0, s1)
        for i, (s0, s1) in span.items():
            out[i]["whisper_start"], out[i]["whisper_end"] = out[i]["start"], out[i]["end"]
            out[i]["start"], out[i]["end"] = round(a + s0 * fr, 3), round(a + s1 * fr, 3)
            out[i]["aligned"] = True
            done += 1
    # Unaligned words: clamp between aligned neighbours.
    for i, w in enumerate(out):
        if w.get("aligned"):
            continue
        lo = max([out[k]["end"] for k in range(i) if out[k].get("aligned")] or [0.0])
        hi = min([out[k]["start"] for k in range(i + 1, len(out)) if out[k].get("aligned")] or [1e9])
        w["start"] = min(max(w["start"], lo), hi)
        w["end"] = max(min(w["end"], hi), w["start"])
    log(f"aligned {done} of {len(out)} words (wav2vec2 forced alignment)")
    return out
