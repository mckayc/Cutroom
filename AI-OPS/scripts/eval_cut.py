"""Score a cut list against McKay's edit saved in a comparison (_ai/compare/<name>.json).
Usage: python eval_cut.py <project> <comparison name> [cut-list file]"""
import json, sys
from pathlib import Path

proj = Path(sys.argv[1]); cmpn = sys.argv[2]
cl = Path(sys.argv[3]) if len(sys.argv) > 3 else proj / "_ai" / "cut-list.json"
r = json.loads((proj / "_ai" / "compare" / f"{cmpn}.json").read_text(encoding="utf-8"))
cut = json.loads(cl.read_text(encoding="utf-8"))
ins = lambda t, R: any(a <= t <= b for a, b in R)
tot = {"agree": 0, "ai_cut_you_kept": 0, "you_cut_ai_kept": 0}
heads, tails, gaps = [], [], []
for f in r["files"]:
    if not f.get("his_ranges"):
        continue
    ent = next(x for x in cut["files"] if Path(x["source_file"]).name.lower() == f["file"])
    A = [(k["start"], k["end"]) for k in ent["keep_ranges"]]; H = f["his_ranges"]
    w = json.loads(next((proj / "_ai" / "transcripts").rglob(Path(ent["source_file"]).stem + ".json")).read_text(encoding="utf-8"))["words"]
    for x in w:
        m = (x["start"] + x["end"]) / 2; a, h = ins(m, A), ins(m, H)
        tot["agree" if a == h else "ai_cut_you_kept" if h else "you_cut_ai_kept"] += 1
    for a, b in A:
        ws = [x for x in w if a <= (x["start"] + x["end"]) / 2 <= b]
        if ws:
            heads.append(ws[0]["start"] - a); tails.append(b - ws[-1]["end"])
            gaps += [y["start"] - x["end"] for x, y in zip(ws, ws[1:])]
med = lambda L: round(sorted(L)[len(L) // 2], 3) if L else None
print(json.dumps({"cut_list": cl.name, "kept_s": cut["total_kept_seconds"], "his_s": r["runtime"]["his"], **tot,
                  "head_median": med(heads), "tail_median": med(tails), "max_pause": round(max(gaps), 2) if gaps else None}))
