"""Test McKay's rules and settings for one step on one video, in a sandbox (2026-12-17).

Usage: python directions_test.py <step> <project folder> <test id>
Copies the project's _ai folder into learning/sandbox/dir-<id>/<project> (footage is linked, not copied), runs the
step there with the current rules, and compares the result with the project's saved result. Nothing in the real
project changes. Result: learning/direction-tests/<id>.json (status, steps, summary, changes).
"""
import difflib, json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import learning as L          # noqa: E402
import learn_test as LT       # noqa: E402  (sandbox helpers)

OUT = L.ROOT / "direction-tests"
TESTABLE = {"cutlist": ["cutlist"], "broll-plan": ["broll-plan"], "graphics-plan": ["graphics-plan"],
            "publish-info": ["publish-info"], "project-plan": ["project-plan"]}
MAIN_MD = {"graphics-plan": "_ai/graphics-plan.md", "publish-info": "Publishing Info.md", "project-plan": "_ai/project-plan.md"}


def mmss(t):
    return f"{int(t // 60)}:{int(t % 60):02d}"


def words_of(ai, src):
    t = LT.jload(ai / "transcripts" / f"{Path(src).stem}.json") or {}
    return t.get("words") or []


def cut_changes(before_ai, after_ai):
    cb, ca = LT.jload(before_ai / "cut-list.json") or {}, LT.jload(after_ai / "cut-list.json") or {}
    out = []
    for f in ca.get("files", []):
        src = f["source_file"]; ws = words_of(after_ai, src)
        kb = [LT.kept_at(cb, src, (w["start"] + w["end"]) / 2) for w in ws]
        ka = [LT.kept_at(ca, src, (w["start"] + w["end"]) / 2) for w in ws]
        diff = [i for i in range(len(ws)) if kb[i] is not None and kb[i] != ka[i]]
        groups = []
        for i in diff:
            if groups and i - groups[-1][-1] <= 3 and ka[i] == ka[groups[-1][0]]:
                groups[-1].append(i)
            else:
                groups.append([i])
        for g in groups:
            a, b = g[0], g[-1]
            say = lambda r: " ".join(ws[k]["word"].strip() for k in r)
            out.append({"file": Path(src).stem, "time": mmss(ws[a]["start"]), "t": ws[a]["start"],
                        "now": "kept" if ka[a] else "cut",
                        "before": say(range(max(0, a - 6), a)), "words": say(range(a, b + 1)),
                        "after": say(range(b + 1, min(len(ws), b + 7)))})
    kb_s, ka_s = cb.get("total_kept_seconds", 0), ca.get("total_kept_seconds", 0)
    nb = sum(1 for c in out if c["now"] == "cut"); nk = len(out) - nb
    summary = (f"Kept {mmss(kb_s)} before, {mmss(ka_s)} now. {nb} place(s) now cut, {nk} place(s) now kept."
               if out else f"Same cuts as before (kept {mmss(ka_s)}).")
    return summary, out


def broll_changes(before_ai, after_ai):
    pb, pa = LT.jload(before_ai / "broll-plan.json") or {}, LT.jload(after_ai / "broll-plan.json") or {}
    ib, ia = pb.get("items", []), pa.get("items", [])
    same = lambda x, y: x["clip"] == y["clip"] and min(x["tl_end"], y["tl_end"]) - max(x["tl_start"], y["tl_start"]) > 0.5
    out = []
    for y in ia:
        if not any(same(x, y) for x in ib):
            out.append({"time": mmss(y["tl_start"]), "t": y["tl_start"], "now": "added",
                        "words": f"{y['tl_end'] - y['tl_start']:.1f}s {Path(y['clip']).name}: {y.get('desc', '')}",
                        "before": y.get("line", "")[:90], "after": y.get("why", "")})
    for x in ib:
        if not any(same(x, y) for y in ia):
            out.append({"time": mmss(x["tl_start"]), "t": x["tl_start"], "now": "removed",
                        "words": f"{x['tl_end'] - x['tl_start']:.1f}s {Path(x['clip']).name}: {x.get('desc', '')}",
                        "before": x.get("line", "")[:90], "after": ""})
    out.sort(key=lambda c: c["t"])
    summary = (f"B-roll covers {pb.get('coverage_percent', '?')}% before, {pa.get('coverage_percent', '?')}% now; "
               f"{len(ib)} shots before, {len(ia)} now; {len(out)} change(s).")
    return summary, out


def text_changes(step, project, box):
    rel = MAIN_MD.get(step)
    if not rel:
        return "Finished.", []
    a = (project / rel).read_text(encoding="utf-8").splitlines() if (project / rel).is_file() else []
    b = (box / rel).read_text(encoding="utf-8").splitlines() if (box / rel).is_file() else []
    out = []
    for ln in difflib.unified_diff(a, b, lineterm="", n=0):
        if ln.startswith(("+++", "---", "@@")) or not ln[1:].strip():
            continue
        out.append({"time": "", "now": "added" if ln[0] == "+" else "removed", "words": ln[1:].strip()[:200],
                    "before": "", "after": ""})
    return (f"{sum(c['now'] == 'added' for c in out)} line(s) new, {sum(c['now'] == 'removed' for c in out)} gone in {Path(rel).name}."
            if out else "Same result as before."), out[:80]


def main():
    step, project, tid = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{tid}.json"
    doc = {"id": tid, "step": step, "project": project.name, "status": "running", "started": L.NOW(), "steps": []}

    def say(t, **kw):
        doc["steps"].append({"time": time.strftime("%H:%M:%S"), "text": t}); doc.update(kw)
        f.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8"); print(t, flush=True)

    box = L.ROOT / "sandbox" / f"dir-{tid}" / project.name
    try:
        if step not in TESTABLE:
            raise RuntimeError("This step can't be tested in a sandbox. Run it for real; the result can be undone with Start this step over.")
        say("Copying this video's AI files into a sandbox (footage is linked, not copied)")
        LT.make_sandbox(project, box)
        env = dict(os.environ, AIOPS_NO_RENDER="1", AIOPS_PROJECT_NAME=project.name)
        for st in TESTABLE[step]:
            say(f"Running {st} with your rules (a cut list takes a few minutes)")
            log = box / "_ai" / f"test-{st}.log"
            rc = subprocess.call([sys.executable, str(L.AI_OPS / "scripts" / "aiops.py"), st, str(box)], env=env,
                                 stdout=open(log, "w", encoding="utf-8"), stderr=subprocess.STDOUT,
                                 creationflags=0x08000000 if os.name == "nt" else 0)
            if rc:
                tail = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-6:]
                raise RuntimeError(f"{st} failed in the sandbox: " + " | ".join(tail))
        if step == "cutlist":
            summary, changes = cut_changes(project / "_ai", box / "_ai")
        elif step == "broll-plan":
            summary, changes = broll_changes(project / "_ai", box / "_ai")
        else:
            summary, changes = text_changes(step, project, box)
        logs = ""
        for st in TESTABLE[step]:
            lf = box / "_ai" / f"test-{st}.log"
            if lf.is_file():
                txt = lf.read_text(encoding="utf-8", errors="replace"); logs += txt
                (OUT / f"{tid}.{st}.log").write_text(txt, encoding="utf-8")   # kept after the sandbox is gone
        import re as _re
        m = _re.findall(r"visible jump cuts left (\d+)", logs)
        if m:
            summary += f" Jump cuts still showing his face: {m[-1]}."
        LT.drop_sandbox(box)
        say("Done: " + summary, status="done", summary=summary, changes=changes, finished=L.NOW())
        return 0
    except Exception as e:  # noqa: BLE001
        try:
            LT.drop_sandbox(box)
        except Exception:  # noqa: BLE001
            pass
        say(f"Stopped: {e}", status="failed", error=str(e)); return 1


if __name__ == "__main__":
    sys.exit(main())
