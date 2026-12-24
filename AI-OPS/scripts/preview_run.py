#!/usr/bin/env python3
"""Quick preview on a stretch of the video (McKay 2026-12-18): try new rules in minutes, not an hour.

Usage: python preview_run.py <project> <start seconds> <end seconds> [--steps a,b,c]
start / end are times on the AI's current timeline (the Rendered timeline in Resolve).

How: the project's AI files are copied into a sandbox (footage linked, not copied; learning/sandbox/preview/<project>),
the A-roll there is trimmed to that stretch, and the steps that are out of date (or --steps) run on it with the
current rules. The result is a new timeline in the same Resolve project: "<project> - Preview 2:00-4:00".
Nothing in the real project changes, and none of its steps are marked done; run them for real when you like it.

Status for Cutroom: <project>/_ai/preview.json (status, steps, last line, timeline).
"""
import json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
AI_OPS = HERE.parent
sys.path.insert(0, str(HERE))
ORDER = ["cutlist", "graphics-plan", "render-graphics", "broll-plan", "resolve-build"]
LINKS = ["A-Roll", "B-Roll", "Product Info"]           # Assets is NOT linked: the preview renders its own graphics
SKIP_AI = {"aroll-frames", "cache", "model-test", "cut-review-history", "_temp", "logs", "publishing"}
LOCK = AI_OPS / "logs" / "edit-run.lock"
NOWIN = 0x08000000 if os.name == "nt" else 0


def mmss(t):
    return f"{int(t // 60)}:{int(t % 60):02d}"


def ranges_for(project, a, b):
    """{source file: [(start, end)]} that play between a and b on the current timeline, including the banana slot
    that holds an inserted stretch (Setup / Mic Test footage goes in at a banana marker in another file)."""
    import assembly
    cut = json.loads((project / "_ai" / "cut-list.json").read_text(encoding="utf-8"))
    by_file = {f["source_file"]: f for f in cut["files"]}
    out = {}
    for pc in assembly.build(project, cut):
        x, y = max(a, pc["tl_start"]), min(b, pc["tl_end"])
        if y - x <= 0.05:
            continue
        s0 = pc["start"] + (x - pc["tl_start"]); s1 = pc["start"] + (y - pc["tl_start"])
        out.setdefault(pc["file"], []).append((s0, s1))
        if pc["kind"] == "insert" and pc.get("insert_of") in by_file:
            holds = sorted(by_file[pc["insert_of"]].get("broll_inserts", []), key=lambda h: h["source_time"])
            hi = pc.get("hold_index")
            if hi is not None and hi < len(holds):
                h = holds[hi]
                out.setdefault(pc["insert_of"], []).append((h["source_time"], h.get("source_end", h["source_time"])))
    merged = {}
    for f, rr in out.items():   # one range per stretch: a banana slot is added once per inserted piece
        m = []
        for x, y in sorted(rr):
            if m and x <= m[-1][1] + 0.05:
                m[-1] = (m[-1][0], max(m[-1][1], y))
            else:
                m.append((x, y))
        merged[f] = m
    return merged


def inside(t, R, pad=0.0):
    return any(x - pad <= t <= y + pad for x, y in R)


def trim_words(ai, R):
    """Transcripts and aligned words only inside the stretch, so the cut list only works on it."""
    for folder in ("transcripts", "aligned"):
        for f in (ai / folder).glob("*.json") if (ai / folder).is_dir() else []:
            src = next((k for k in R if Path(k).stem == f.stem), None)
            if src is None:
                f.unlink(); continue   # a file with nothing in the stretch: the cut list leaves it out entirely
            rr = R[src]
            d = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(d, dict) and "words" in d:
                d["words"] = [w for w in d["words"] if inside((w["start"] + w["end"]) / 2, rr, 0.5)]
                f.write_text(json.dumps(d), encoding="utf-8")


def trim_cut(ai, R):
    """Keep ranges cut down to the stretch: the preview timeline is only that part."""
    p = ai / "cut-list.json"
    c = json.loads(p.read_text(encoding="utf-8"))
    for f in c["files"]:
        rr = R.get(f["source_file"], [])
        keep = []
        for k in f["keep_ranges"]:
            for x, y in rr:
                a, b = max(k["start"], x), min(k["end"], y)
                if b - a > 0.05:
                    keep.append({"start": round(a, 3), "end": round(b, 3), "duration": round(b - a, 3)})
        f["keep_ranges"] = sorted(keep, key=lambda k: k["start"])
        f["broll_inserts"] = [h for h in f.get("broll_inserts", []) if inside(h["source_time"], rr, 0.2)]
        f["kept_seconds"] = round(sum(k["duration"] for k in keep), 2)
    c["total_kept_seconds"] = round(sum(f["kept_seconds"] for f in c["files"]), 2)
    p.write_text(json.dumps(c, indent=1), encoding="utf-8")


def make_box(project, box):
    import shutil
    drop_box(box)
    (box / "_ai").mkdir(parents=True)
    for item in (project / "_ai").iterdir():
        if item.name in SKIP_AI or item.name in ("preview.json", "progress.json"):
            continue
        (shutil.copytree if item.is_dir() else shutil.copy2)(item, box / "_ai" / item.name)
    for name in LINKS:
        if (project / name).is_dir():
            if os.name == "nt":
                subprocess.run(["cmd", "/c", "mklink", "/J", str(box / name), str(project / name)], capture_output=True)
            else:
                os.symlink(project / name, box / name)
    cut = project / "Assets" / "graphics" / "cutouts"
    if cut.is_dir():
        shutil.copytree(cut, box / "Assets" / "graphics" / "cutouts")


def drop_box(box):
    import shutil
    for name in LINKS:
        p = box / name
        if p.is_symlink():
            p.unlink()
        elif p.exists() and os.name == "nt":
            subprocess.run(["cmd", "/c", "rmdir", str(p)], capture_output=True)   # removes only the link
    if not any((box / n).exists() for n in LINKS):
        shutil.rmtree(box, ignore_errors=True)


def main():
    args = sys.argv[1:]
    steps = None
    if "--steps" in args:
        i = args.index("--steps"); steps = [s for s in args[i + 1].split(",") if s]; del args[i:i + 2]
    project, a, b = Path(args[0]), float(args[1]), float(args[2])
    status_f = project / "_ai" / "preview.json"
    doc = {"status": "running", "start": a, "end": b, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "steps": [], "lines": []}

    def say(t, **kw):
        doc["lines"].append(f"{time.strftime('%H:%M:%S')} {t}"); doc["lines"] = doc["lines"][-40:]; doc.update(kw)
        status_f.write_text(json.dumps(doc, indent=1), encoding="utf-8"); print(t, flush=True)

    if LOCK.is_file() and time.time() - LOCK.stat().st_mtime < 90:
        say("Another run is going. Try the preview when it is done.", status="failed"); return 3
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(json.dumps({"pid": os.getpid(), "project": str(project), "agent": "preview", "started": doc["started"]}), encoding="utf-8")
    import threading
    def keep_lock():
        while LOCK.is_file() and doc["status"] == "running":
            try:
                os.utime(LOCK, None)
            except OSError:
                pass
            time.sleep(20)
    threading.Thread(target=keep_lock, daemon=True).start()
    llm_was_up = False
    try:
        import urllib.request
        urllib.request.urlopen("http://127.0.0.1:8080/v1/models", timeout=3); llm_was_up = True
    except Exception:
        pass
    box = AI_OPS / "learning" / "sandbox" / "preview" / project.name
    try:
        if steps is None:
            import fingerprint
            fr = fingerprint.status(project)
            steps = [k for k in ORDER if (fr.get(k) or {}).get("state") in ("out of date", "affected", "forced", "not run")]
            if not steps:
                steps = ["graphics-plan", "render-graphics", "broll-plan", "resolve-build"]
                say("Nothing is out of date, so the preview runs the graphics and b-roll steps.")
        if "resolve-build" not in steps:
            steps.append("resolve-build")
        steps = [k for k in ORDER if k in steps]
        doc["steps"] = steps
        R = ranges_for(project, a, b)
        if not R:
            raise RuntimeError(f"Nothing plays between {mmss(a)} and {mmss(b)} on the current timeline.")
        say(f"Preview of {mmss(a)}-{mmss(b)}: " + ", ".join(f"{Path(k).stem} {mmss(min(x for x, _ in v))}-{mmss(max(y for _, y in v))}" for k, v in R.items()))
        say("Copying the AI files into a sandbox (footage is linked, not copied)")
        make_box(project, box)
        if "cutlist" in steps:
            trim_words(box / "_ai", R)
        else:
            trim_cut(box / "_ai", R)
        env = dict(os.environ, AIOPS_PROJECT_NAME=project.name, PYTHONIOENCODING="utf-8")
        tl_name = None
        for st in steps:
            say(f"Running {st}")
            extra = []
            if st == "resolve-build":
                pn = None
                try:
                    sys.path.insert(0, str(AI_OPS / "playbooks" / "resolve-execution" / "scripts"))
                    import resolve_build
                    pn = resolve_build.project_name(project)
                except Exception:
                    pn = project.name.split(" - ", 1)[-1]
                tl_name = f"{pn} - Preview {mmss(a)}-{mmss(b)}"
                extra = ["--go", "--fresh", "--open", "--name", tl_name]
            log = box / "_ai" / f"preview-{st}.log"
            rc = subprocess.call([sys.executable, str(AI_OPS / "scripts" / "aiops.py"), st, str(box), *extra], env=env,
                                 stdout=open(log, "w", encoding="utf-8"), stderr=subprocess.STDOUT, creationflags=NOWIN)
            lines = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            if rc:
                if st == "resolve-build" and rc == 2:
                    raise RuntimeError("Resolve looks busy (you are editing or rendering). The preview's plans are ready; "
                                       "press Preview again when Resolve is free.")
                raise RuntimeError(f"{st} failed: " + " | ".join(lines[-4:]))
            if st == "cutlist":
                trim_cut(box / "_ai", R)   # the cut list only had words in the stretch; keep the timeline to it too
            say(f"{st} done: {lines[-1][:160] if lines else ''}")
        say(f"Done. In Resolve: {tl_name}", status="done", timeline=tl_name, finished=time.strftime("%Y-%m-%d %H:%M:%S"))
        return 0
    except Exception as e:  # noqa: BLE001
        say(f"Preview stopped: {e}", status="failed")
        return 1
    finally:
        if not llm_was_up:
            subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "stop"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NOWIN)
        try:
            LOCK.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
