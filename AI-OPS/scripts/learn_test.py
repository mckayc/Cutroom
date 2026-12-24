"""Test an applied learning proposal: re-run the area's step on finished projects in a sandbox and score how many of
McKay's review rows it gets right, before (the saved result he reviewed) and after (the new instructions).

Usage: python learn_test.py <proposal id> [--max-projects 2]
The sandbox (learning/sandbox/<id>/<project>) holds a copy of the project's _ai folder and links (junctions) to its
A-Roll, B-Roll, Product Info and Assets, so nothing in the real project changes. Graphics are planned, not rendered.
Results go into the proposal file under "test".
"""
import json, os, re, shutil, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learning as L  # noqa: E402

CFG = json.loads((L.AI_OPS.parent / "Cutroom" / "cutroom.json").read_text(encoding="utf-8"))
PROJECTS = Path(CFG["projects_root"])
LINKS = ["A-Roll", "B-Roll", "Product Info", "Assets"]
SKIP_AI = {"broll-frames", "aroll-frames", "cache", "model-test", "cut-review-history", "_temp", "logs", "publishing"}


def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


# ---------- scoring ----------
def kept_at(cut, file, t):
    f = next((x for x in (cut or {}).get("files", []) if x["source_file"].replace("\\", "/") == file.replace("\\", "/")), None)
    if not f:
        return None
    return any(k["start"] <= t <= k["end"] for k in f["keep_ranges"])


def score_cuts(rows, ai_dir):
    cut = jload(ai_dir / "cut-list.json")
    res = []
    for r in rows:
        ai = r.get("ai") or {}
        marks = [p for p in r.get("pieces") or [] if p.get("should")]
        if marks:
            ok = all(kept_at(cut, ai.get("file", ""), (p["start"] + p["end"]) / 2) == (p["should"] == "keep") for p in marks)
            res.append((r, ok, f"{len(marks)} marked piece(s)"))
        elif r.get("verdict") == "good" and ai.get("words"):
            same = sum(kept_at(cut, ai["file"], (a + b) / 2) == k for a, b, k in ai["words"])
            res.append((r, same >= 0.9 * len(ai["words"]), f"{same}/{len(ai['words'])} words unchanged"))
    return res


def plan_items(ai_dir):
    return (jload(ai_dir / "broll-plan.json") or {}).get("items", [])


def score_broll(rows, ai_dir):
    items = plan_items(ai_dir); res = []
    for r in rows:
        a = r.get("ai") or {}
        if r.get("verdict") not in ("good", "bad") or "tl_start" not in a:
            continue
        ov = lambda it: min(it["tl_end"], a["tl_end"]) - max(it["tl_start"], a["tl_start"])
        best = max(items, key=ov, default=None)
        same = bool(best and ov(best) > 0.5 and best["clip"] == a.get("clip") and abs(best["src_start"] - a.get("src_start", 0)) < 1.5)
        res.append((r, same if r["verdict"] == "good" else not same, "same shot" if same else "different shot"))
    return res


def _t(s):
    return set(re.findall(r"[a-z0-9]+", str(s).lower()))


def graphic_texts(ai_dir):
    out = []
    gp = jload(ai_dir / "graphics-plan.json") or {}
    for p in gp.get("products", []):
        for f in p.get("facts", []):
            g = f.get("graphic")
            if g:
                out.append(" ".join(str(g.get(k, "")) for k in ("kicker", "headline", "detail")) + " " +
                           " ".join(" ".join(r) for r in g.get("rows") or []))
    out += [s.get("name", "") for s in gp.get("sections") or []]
    for c in (jload(ai_dir / "broll-graphics.json") or {}).get("cards", []):
        card = c.get("card") or {}
        out.append(" ".join(str(v) if not isinstance(v, list) else " ".join(map(str, v)) for v in card.values()))
    return out


def score_graphics(rows, ai_dir):
    texts = [_t(x) for x in graphic_texts(ai_dir)]; res = []
    for r in rows:
        want = _t((r.get("ai") or {}).get("text", ""))
        if r.get("verdict") not in ("good", "bad") or not want:
            continue
        present = any(len(want & t) >= 0.6 * len(want) for t in texts)
        res.append((r, present if r["verdict"] == "good" else not present, "still there" if present else "gone or changed"))
    return res


SCORERS = {"cuts": score_cuts, "broll": score_broll, "graphics": score_graphics}


# ---------- sandbox ----------
def make_sandbox(project, box):
    if box.exists():
        drop_sandbox(box)
    (box / "_ai").mkdir(parents=True)
    for item in (project / "_ai").iterdir():
        if item.name in SKIP_AI:
            continue
        (shutil.copytree if item.is_dir() else shutil.copy2)(item, box / "_ai" / item.name)
    for name in LINKS:
        if (project / name).is_dir():
            subprocess.run(["cmd", "/c", "mklink", "/J", str(box / name), str(project / name)], capture_output=True)


def drop_sandbox(box):
    for name in LINKS:          # remove the links first (rmdir on a junction removes only the link)
        if (box / name).exists():
            subprocess.run(["cmd", "/c", "rmdir", str(box / name)], capture_output=True)
    if not any((box / n).exists() for n in LINKS):
        shutil.rmtree(box, ignore_errors=True)


def main():
    pid = sys.argv[1]
    maxp = int(sys.argv[sys.argv.index("--max-projects") + 1]) if "--max-projects" in sys.argv else 2
    doc = L.load_proposal(pid); area = doc["area"]
    test = {"status": "running", "started": L.NOW(), "steps": [], "projects": []}

    def step(t, **kw):
        test["steps"].append({"time": time.strftime("%H:%M:%S"), "text": t}); test.update(kw)
        doc["test"] = test; L.save_proposal(doc); print(t, flush=True)

    try:
        fb = [v for v in L.load_feedback().values() if v.get("area") == area]
        by_proj = {}
        for v in fb:
            by_proj.setdefault(v["project"], []).append(v)
        names = [n for n, _ in sorted(by_proj.items(), key=lambda kv: -len(kv[1])) if (PROJECTS / n / "_ai").is_dir()][:maxp]
        if not names:
            step("No reviewed project to test on.", status="done"); return 0
        tb, ta, tn = 0, 0, 0
        for name in names:
            project = PROJECTS / name
            box = L.ROOT / "sandbox" / pid / name
            step(f"{name}: copying the AI files into a sandbox (footage is linked, not copied)")
            make_sandbox(project, box)
            env = dict(os.environ, AIOPS_NO_RENDER="1")
            for st in L.AREAS[area]["steps"]:
                step(f"{name}: running {st} with the new instructions")
                rc = subprocess.call([sys.executable, str(L.AI_OPS / "scripts" / "aiops.py"), st, str(box)], env=env,
                                     stdout=open(box / "_ai" / f"learn-{st}.log", "w", encoding="utf-8"), stderr=subprocess.STDOUT,
                                     creationflags=0x08000000 if os.name == "nt" else 0)
                if rc:
                    raise RuntimeError(f"{st} failed on the sandbox copy of {name} (log: {box / '_ai' / f'learn-{st}.log'})")
            before = SCORERS[area](by_proj[name], project / "_ai")
            after = SCORERS[area](by_proj[name], box / "_ai")
            b, a = sum(ok for _, ok, _ in before), sum(ok for _, ok, _ in after)
            details = [{"key": r["key"], "verdict": r.get("verdict"), "chips": r.get("chips"), "note": r.get("note"),
                        "before": ok0, "after": ok1, "info": inf1}
                       for (r, ok0, _), (_, ok1, inf1) in zip(before, after)]
            test["projects"].append({"project": name, "testable": len(after), "before": b, "after": a, "details": details})
            tb, ta, tn = tb + b, ta + a, tn + len(after)
            drop_sandbox(box)
            step(f"{name}: {b} of {len(after)} right before, {a} of {len(after)} after")
        verdict = ("better" if ta > tb else "worse" if ta < tb else "same")
        step(f"Done: {tb} of {tn} right before, {ta} of {tn} after ({verdict}).", status="done",
             before=tb, after=ta, testable=tn, verdict=verdict, finished=L.NOW())
        return 0
    except Exception as e:
        step(f"Stopped: {e}", status="failed", error=str(e)); return 1


if __name__ == "__main__":
    sys.exit(main())
