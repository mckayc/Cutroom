r"""Word-level A-roll comparison: the AI build (_ai/build-manifest.json) vs McKay's edited timeline
(_ai/his_final.json, read from Resolve). Uses exact word times from _ai/aligned/ (else transcripts/).
Prints: content he cut that the AI kept, content he kept that the AI cut, file order, and the
buffers before/after speech and pauses inside clips (audio level, -45 dB).
Usage: python compare_aroll_words.py <project folder> [--fps 30]"""
import json, subprocess, sys
from pathlib import Path
import numpy as np
proj = Path(sys.argv[1]); ai = proj / "_ai"; FPS = 30.0
man = json.loads((ai / "build-manifest.json").read_text(encoding="utf-8"))
his = json.loads((ai / "his_final.json").read_text(encoding="utf-8"))
AI, HIS = {}, {}
if "--cutlist" in sys.argv:   # compare the current cut list instead of the built timeline
    for k, f in enumerate(json.loads((ai / "cut-list.json").read_text(encoding="utf-8"))["files"]):
        for r in f["keep_ranges"]:
            AI.setdefault(Path(f["source_file"]).name, []).append((r["start"], r["end"], k * 10000 + r["start"]))
else:
    for p in man["aroll"]:
        if p.get("kind", "aroll") in ("aroll", "keep", "insert"):
            AI.setdefault(Path(p["file"]).name, []).append((p["src_in"] / FPS, p["src_out"] / FPS, p["record"] / FPS))
for r in his["tracks"]["video1"]["items"]:
    if r[5]:
        f = float(r[6] or FPS)
        HIS.setdefault(r[5].replace("\\", "/").split("/")[-1], []).append((r[2] / f, r[3] / f, r[0] / FPS))
def words(name):
    for d in ("aligned", "transcripts"):
        f = next(iter((ai / d).rglob(Path(name).stem + ".json")), None)
        if f: return json.loads(f.read_text(encoding="utf-8"))["words"]
    return []
def level(name):
    src = next(iter(proj.rglob(name)), None)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768; n = len(a) // 160
    return 20 * np.log10(np.sqrt((a[:n * 160].reshape(n, 160) ** 2).mean(1)) + 1e-9)
inr = lambda t, R: any(a <= t <= b for a, b, _ in R)
print(f"AI build: {sum(b-a for R in AI.values() for a,b,_ in R):.1f} s in {sum(map(len,AI.values()))} clips | "
      f"McKay: {sum(b-a for R in HIS.values() for a,b,_ in R):.1f} s in {sum(map(len,HIS.values()))} clips")
order = lambda D: [n for n, _ in sorted(((n, min(r[2] for r in R)) for n, R in D.items()), key=lambda x: x[1])]
print("File order  AI:", order(AI), "\n            McKay:", order(HIS))
cut_rows, kept_rows = [], []
for name in sorted(set(AI) | set(HIS)):
    ws = words(name); A, H = AI.get(name, []), HIS.get(name, [])
    ak = [inr((w["start"] + w["end"]) / 2, A) for w in ws]; hk = [inr((w["start"] + w["end"]) / 2, H) for w in ws]
    def groups(c):
        g, cur = [], []
        for i in range(len(ws)):
            if c(i): cur.append(i)
            elif cur: g.append(cur); cur = []
        return g + ([cur] if cur else [])
    ctx = lambda g: " ".join(("[" + ws[i]["word"].strip() + "]" if i in set(g) else ws[i]["word"].strip()) for i in range(max(0, g[0] - 4), min(len(ws), g[-1] + 5)))
    for g in groups(lambda i: ak[i] and not hk[i]): cut_rows.append((name, ws[g[0]]["start"], len(g), ctx(g)))
    for g in groups(lambda i: hk[i] and not ak[i]): kept_rows.append((name, ws[g[0]]["start"], len(g), ctx(g)))
print(f"\n== McKay CUT, AI kept ({len(cut_rows)} spots, {sum(r[2] for r in cut_rows)} words):")
for n, t, k, c in cut_rows: print(f"  {n:11s} {t:6.1f}s ({k:2d}w)  {c}")
print(f"\n== McKay KEPT, AI cut ({len(kept_rows)} spots, {sum(r[2] for r in kept_rows)} words):")
for n, t, k, c in kept_rows: print(f"  {n:11s} {t:6.1f}s ({k:2d}w)  {c}")
# timing
H_b, T_b, P_in = [], [], []
for nm, R, out in (("AI", AI, None), ("McKay", HIS, None)):
    hb, tb, pin = [], [], []
    for name, rr in R.items():
        db = level(name)
        for a, b, _ in rr:
            i, j = int(a * 100), int(b * 100)
            s = db[i:j] > -45
            if not s.any(): continue
            hb.append(np.argmax(s) / 100); tb.append(np.argmax(s[::-1]) / 100)
            k0, k1 = np.argmax(s), len(s) - np.argmax(s[::-1]); run = 0
            for v in s[k0:k1]:
                if not v: run += 1
                else:
                    if run >= 15: pin.append(run / 100)
                    run = 0
    f = lambda x: f"median {np.median(x):.2f} (10% {np.percentile(x,10):.2f}, 90% {np.percentile(x,90):.2f})" if len(x) else "-"
    print(f"\n{nm}: before speech {f(hb)} | after speech {f(tb)} | pauses kept inside clips {f(pin)}, max {max(pin) if pin else 0:.2f}")
