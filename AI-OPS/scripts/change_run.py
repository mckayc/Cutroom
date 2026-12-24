#!/usr/bin/env python3
r"""Changes (Cutroom panel, McKay 2026-12-16): carry out a request typed in plain words on the timeline that is
OPEN in Resolve, keeping every hand edit. Example: "in the first few minutes find a good place for a graphic
saying I received the webcam for free to review".

1. Read the open timeline: what he says when (transcripts mapped through the A-roll clips on V1, so his own
   edits count), what is on screen when, where graphics already are.
2. Plan with the local AI (Qwen) or Claude (Claude Code on this PC, headless): a JSON list of operations.
   The plan is written to the job file before anything changes, so Cutroom shows it.
3. Do it: graphics render in the project's style (scripts/gfx.py) and go in a free spot,
   top-left by default (clear corner otherwise, bottom-right never auto-chosen),
   on a free track above everything, pink clip color plus a pink marker "Change N".
4. Undo: --undo removes exactly the clips and markers this change added.

Job file: <project>/_ai/changes/<id>.json (Cutroom writes it, this script updates status, plan, steps, result).
Usage: change_run.py <project> <id>      |      change_run.py <project> <id> --undo
"""
import json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_OPS / "scripts"))
sys.path.insert(0, str(AI_OPS / "playbooks" / "resolve-execution" / "scripts"))
import gfx                                                     # noqa: E402
from resolve_build import connect, project_name, corner_scores  # noqa: E402
import graphics_placement  # noqa: E402
import sys as _sys
from pathlib import Path as _P
_sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "scripts"))
from product_files import product_files  # noqa: E402  (Product Info folder, or _ai/products in older projects)

ELEMENTS = {   # what the executor can render, with the fields the planner must fill
    "fact_card": "kicker (2-3 words), headline (max 22 characters), detail (max 60 characters, optional)",
    "badge": "b1 (max 16 characters), b2 (max 34 characters)",
    "title_card": "title (list of 1-2 lines, max 18 characters each), sub (max 34), sub_bold (max 24)",
    "section_title": "num (like '02 / 04', optional), name (max 22 characters)",
    "spec_list": "kicker, rows (2-4 pairs [label max 14, value max 26])",
    "name_tag": "t1 (product name), t2 (brand)",
}
PROMPT = """You plan an edit change for McKay's video (YouTube channel GoTechGeek). The change is applied by a script
to the timeline open in DaVinci Resolve. You only plan; reply with JSON only:
{{"summary":"one or two sentences: what will be done and where",
 "ops":[{{"op":"add_graphic","element":"one of {elements}","fields":{{...}},
         "when":{{"quote":"5-10 exact consecutive words he says"}} or {{"from":seconds,"to":seconds}},
         "hold_seconds":5,"why":"short"}},
        {{"op":"add_marker","when":{{"quote":"..."}} or {{"from":seconds,"to":seconds}},"note":"what McKay should do there"}}],
 "cannot":"empty, or what part of the request this script can't do (it can only add graphics and markers)"}}
Fields per element: {fields}
Rules:
- Timeline times are seconds on THIS timeline (the transcript below already uses them).
- For "somewhere in the first few minutes" give a from/to window; the script picks the calmest free spot in it.
  Use a quote when it belongs to something he says. Never overlap the GRAPHICS ALREADY ON THE TIMELINE.
- Graphic text: short, plain, true. Use only facts from the request, the transcript or the products. No prices.
  McKay is one person: write as him ("I", "me", "sent me"), never "we" or "us".
- An FTC disclosure: say plainly that he received the product for free (and from whom if known), e.g. a fact card
  with kicker "Disclosure", or a badge. Hold it at least 5 seconds.
- Anything you can't do with graphics or markers: add_marker with a note telling McKay what to do, and say so in "cannot".

REQUEST: {request}

VIDEO: {video} ({length:.0f} s). PRODUCTS: {products}
GRAPHICS ALREADY ON THE TIMELINE (seconds): {busy}
TRANSCRIPT ON THIS TIMELINE:
{transcript}"""


def edit_log(project, text, detail=None):
    try:
        import progress
        progress.event(project, text, "change", detail=detail)
    except Exception:
        pass


class Job:
    def __init__(self, project, jid):
        self.f = Path(project) / "_ai" / "changes" / f"{jid}.json"
        self.d = json.loads(self.f.read_text(encoding="utf-8"))

    def save(self, **kw):
        self.d.update(kw); self.d["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        tmp = self.f.with_suffix(".tmp"); tmp.write_text(json.dumps(self.d, indent=1), encoding="utf-8"); os.replace(tmp, self.f)

    def step(self, text, status="running"):
        st = self.d.setdefault("steps", [])
        if st and st[-1]["status"] == "running":
            st[-1]["status"] = "done"
        st.append({"text": text, "status": status, "time": time.strftime("%H:%M:%S")})
        self.save(); print(text, flush=True)


def norm(t):
    return re.sub(r"[^a-z0-9 ]", "", (t or "").lower()).split()


def read_timeline(project, pr, tl):
    """Words with timeline times, what is on screen, and graphics windows of the OPEN timeline."""
    fps = float(tl.GetSetting("timelineFrameRate") or 30); st = tl.GetStartFrame()
    tdir = Path(project) / "_ai" / "transcripts"
    cache, words, shots = {}, [], []
    for tr in range(1, tl.GetTrackCount("video") + 1):
        for it in tl.GetItemListInTrack("video", tr) or []:
            m = it.GetMediaPoolItem()
            path = m.GetClipProperty("File Path") if m else ""
            cf = float((m.GetClipProperty("FPS") if m else 0) or fps)
            a, b = (it.GetStart() - st) / fps, (it.GetEnd() - st) / fps
            src0 = it.GetLeftOffset() / cf
            shots.append({"track": tr, "a": a, "b": b, "path": path, "src0": src0, "name": it.GetName()})
            if tr == 1 and path and "a-roll" in path.lower().replace("\\", "/"):
                stem = Path(path).stem
                if stem not in cache:
                    c = list(tdir.rglob(stem + ".json"))
                    cache[stem] = json.loads(c[0].read_text(encoding="utf-8"))["words"] if c else []
                for w in cache[stem]:
                    t = a + (w["start"] - src0)
                    if a <= t < b:
                        words.append({"t": round(t, 2), "w": w["word"].strip()})
    words.sort(key=lambda w: w["t"])
    length = (tl.GetEndFrame() - st) / fps
    gwins = [(s["a"], s["b"], s["track"]) for s in shots if s["track"] >= 4]
    return fps, st, words, shots, gwins, length


def transcript_lines(words):
    out, cur, t0 = [], [], None
    for w in words:
        if t0 is None:
            t0 = w["t"]
        cur.append(w["w"])
        if w["t"] - t0 > 7 or re.search(r"[.!?]$", w["w"]):
            out.append(f"[{t0:.1f}] " + " ".join(cur)); cur, t0 = [], None
    if cur:
        out.append(f"[{t0:.1f}] " + " ".join(cur))
    return "\n".join(out)[:14000]


def find_quote(words, quote):
    q = norm(quote)
    if not q:
        return None
    toks = [(norm(w["w"]) or [""])[0] for w in words]
    for n in (min(6, len(q)), 4, 3):
        for i in range(len(toks) - n + 1):
            if toks[i:i + n] == q[:n]:
                return words[i]["t"]
    best, bi = 0, None   # fuzzy: most shared words in a sliding window
    for i in range(len(toks)):
        sc = len(set(toks[i:i + len(q)]) & set(q))
        if sc > best:
            best, bi = sc, i
    return words[bi]["t"] if bi is not None and best >= max(2, len(q) // 2) else None


def plan_local(prompt):
    base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1")
    try:
        urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5)
    except Exception:
        subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "start"])
    payload = {"model": os.environ.get("AIOPS_LLM_MODEL", "qwen4"), "temperature": 0.2, "max_tokens": 2500,
               "chat_template_kwargs": {"enable_thinking": False}, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        text = json.loads(r.read())["choices"][0]["message"]["content"]
    subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "stop"])
    return text


def plan_claude(prompt, project):
    import shutil
    exe = next((str(c) for c in (shutil.which("claude"), Path.home() / ".local" / "bin" / "claude.exe",
                                 Path(os.environ.get("APPDATA", "")) / "npm" / "claude.cmd") if c and Path(c).is_file()), None)
    if not exe:
        raise RuntimeError("Claude Code is not installed on this PC. Pick Local AI, or install Claude Code.")
    r = subprocess.run([exe, "-p", prompt + "\n\nReply with the JSON only. Do not use any tools.", "--output-format", "json",
                        "--max-turns", "2"], cwd=str(project), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=600, creationflags=0x08000000 if os.name == "nt" else 0)
    try:
        return json.loads(r.stdout).get("result", "")
    except ValueError:
        return r.stdout


def parse(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("the planner did not return a plan")
    raw = m.group(0)
    try:
        return json.loads(raw)
    except ValueError:
        return json.loads(re.sub(r",\s*([}\]])", r"\1", raw))


def on_screen(shots, t):
    """Top-most video (tracks 1-3) at time t: (file, source time)."""
    c = [s for s in shots if s["track"] <= 3 and s["a"] <= t < s["b"] and s["path"]]
    if not c:
        return None, 0
    s = max(c, key=lambda s: s["track"])
    return s["path"], s["src0"] + (t - s["a"])


def best_spot(shots, gwins, a, b, hold, length):
    """Free moment and corner in [a, b]: no other graphic overlapping, top-left
    by default, clear corner otherwise, bottom-right never auto-chosen."""
    a, b = max(0.5, a), min(b, length - hold - 0.5)
    best = None
    step = max(1.0, (b - a) / 40)
    t = a
    while t <= b + 1e-6:
        if not any(x < t + hold + 0.5 and y > t - 0.5 for x, y, tr in gwins if tr >= 5):
            path, src = on_screen(shots, t + hold / 2)
            tags = {"tl", "tr", "bl", "br"} & {s["name"].rsplit(".", 1)[0].split("_")[-2] for s in shots
                                                if s["track"] == 4 and s["a"] < t + hold and s["b"] > t and "_" in s["name"]}
            sc = corner_scores(path, src) if path else {"tl": 50}
            c, _reason, adj = graphics_placement.choose_corner(sc, occupied=tags)
            if best is None or adj[c] < best[0] - 0.5:
                best = (adj[c], t, c)
        t += step
    return (best[1], best[2]) if best else (None, None)


def free_track(tl, fps, st, t, hold):
    for tr in range(5, tl.GetTrackCount("video") + 1):
        if not any(it.GetStart() < st + (t + hold) * fps and it.GetEnd() > st + t * fps
                   for it in tl.GetItemListInTrack("video", tr) or []):
            return tr
    tl.AddTrack("video")
    return tl.GetTrackCount("video")


def clean_fields(el, f):
    cut = lambda s, n: (s or "")[:n].rsplit(" ", 1)[0] if len(s or "") > n else (s or "")
    if el == "fact_card":
        return {"kicker": cut(f.get("kicker"), 24), "headline": cut(f.get("headline"), 24), "detail": cut(f.get("detail"), 64)}
    if el == "badge":
        return {"b1": cut(f.get("b1"), 18), "b2": cut(f.get("b2"), 36)}
    if el == "title_card":
        t = f.get("title") or []
        return {"title": [cut(x, 20) for x in (t if isinstance(t, list) else [t])[:2]], "sub": cut(f.get("sub"), 36),
                "sub_bold": cut(f.get("sub_bold"), 26)}
    if el == "section_title":
        return {"num": cut(f.get("num"), 12), "name": cut(f.get("name"), 24)}
    if el == "spec_list":
        return {"kicker": cut(f.get("kicker"), 24), "rows": [[cut(str(k), 14), cut(str(v), 28)] for k, v in (f.get("rows") or [])[:4]]}
    if el == "name_tag":
        return {"t1": cut(f.get("t1"), 28), "t2": cut(f.get("t2"), 24)}
    raise ValueError(el)


def run(project, jid):
    job = Job(project, jid)
    job.save(status="running", started=time.strftime("%Y-%m-%d %H:%M:%S"))
    job.step("Reading the timeline open in Resolve")
    resolve = connect(); pm = resolve.GetProjectManager(); pr = pm.GetCurrentProject(); tl = pr.GetCurrentTimeline() if pr else None
    want = project_name(project)
    if not pr or pr.GetName() != want or not tl:
        raise RuntimeError(f"Resolve must have this video's project '{want}' open with the timeline you want changed "
                           f"(it has '{pr.GetName() if pr else 'nothing'}' open). Open it and press the play button again.")
    fps, st, words, shots, gwins, length = read_timeline(project, pr, tl)
    job.save(timeline=tl.GetName())
    busy = ", ".join(f"{a:.0f}-{b:.0f}" for a, b, tr in gwins if tr >= 5) or "none"
    prods = ", ".join(sorted({re.split(r"[,.(]", re.sub(r"^[A-Z0-9]{10} - ", "", f.stem))[0][:40]
                              for f in product_files(project)})) or "unknown"
    import destinations as _dest
    prompt = _dest.append_layers(PROMPT.format(elements=", ".join(ELEMENTS), fields="; ".join(f"{k}: {v}" for k, v in ELEMENTS.items()),
                           request=job.d["text"], video=re.sub(r"^\d{4}-\d{2}-\d{2} - ", "", Path(project).name),
                           length=length, products=prods, busy=busy, transcript=transcript_lines(words) or "(no transcript)"), project=project)
    eng = job.d.get("engine", "local")
    job.step(f"Planning with {'Claude (Claude Code on this PC)' if eng == 'claude' else 'the local AI (Qwen)'}")
    plan = parse(plan_claude(prompt, project) if eng == "claude" else plan_local(prompt))
    ops = [o for o in plan.get("ops", []) if o.get("op") in ("add_graphic", "add_marker")]
    job.save(plan={"summary": plan.get("summary", ""), "cannot": plan.get("cannot", ""),
                   "ops": [{"op": o["op"], "element": o.get("element"), "fields": o.get("fields"), "when": o.get("when"),
                            "why": o.get("why", ""), "note": o.get("note", "")} for o in ops]})
    if not ops:
        job.step("Nothing to do: " + (plan.get("cannot") or "the planner found no change to make"), "done")
        job.save(status="done")
        edit_log(project, f"Change {jid} ({eng}): nothing changed. Request: {job.d['text']}",
                 [f"Planner: {plan.get('summary', '')}", f"Can't do: {plan.get('cannot', '')}"]); return 0
    style, orient = gfx.look(project)
    added, results = [], []
    mp = pr.GetMediaPool(); root = mp.GetRootFolder()
    bin_ = next((f for f in root.GetSubFolderList() if f.GetName() == "Changes"), None) or mp.AddSubFolder(root, "Changes")
    for n, o in enumerate(ops, 1):
        w = o.get("when") or {}
        if "quote" in w:
            q = find_quote(words, w["quote"])
            win = (q - 0.5, q + 2.0) if q is not None else None
            if win is None:
                results.append(f"Skipped {n}: could not find \"{w['quote'][:50]}\" in what he says"); continue
        else:
            win = (float(w.get("from", 0)), float(w.get("to", min(length, 180))))
        if o["op"] == "add_marker":
            t = win[0] + 0.5
            tl.AddMarker(round(t * fps), "Pink", f"Change {jid}", (o.get("note") or job.d["text"])[:250], 1)
            added.append({"kind": "marker", "frame": round(t * fps)})
            results.append(f"Marker at {int(t // 60)}:{t % 60:04.1f}: {o.get('note', '')[:80]}")
            continue
        el = o.get("element") if o.get("element") in ELEMENTS else "fact_card"
        fields = clean_fields(el, o.get("fields") or {})
        hold = max(3.0, min(12.0, float(o.get("hold_seconds") or 5)))
        job.step(f"Rendering graphic {n} ({el.replace('_', ' ')}, style {style})")
        mdir = Path(project) / "Assets" / "graphics" / "changes"
        master = mdir / f"change{jid}_{n}.master.mov"
        meta, _ = gfx.render_master(project, el, fields, master, style, orient)
        job.step(f"Finding a free spot for graphic {n} (top-left by default)")
        t, corner = best_spot(shots, gwins, win[0], win[1], hold, length)
        if t is None:
            results.append(f"Skipped graphic {n}: no free moment between {win[0]:.0f}s and {win[1]:.0f}s"); continue
        frames = round(hold * fps)
        clipf = Path(project) / "Assets" / "graphics" / "placed" / f"change{jid}_{n}_{meta['key']}_{corner}_{frames}.mov"
        if not clipf.is_file():
            gfx.make_clip(master, hold, clipf, "tl" if el == "end_card" else corner)
        mp.SetCurrentFolder(bin_)
        c = (mp.ImportMedia([str(clipf)]) or [None])[0]
        if not c:
            results.append(f"Skipped graphic {n}: Resolve could not import it"); continue
        tr = free_track(tl, fps, st, t, hold)
        v = mp.AppendToTimeline([{"mediaPoolItem": c, "startFrame": 0, "endFrame": frames - 1, "trackIndex": tr,
                                  "recordFrame": st + round(t * fps), "mediaType": 1}]) or []
        if not v:
            results.append(f"Skipped graphic {n}: Resolve would not place it on V{tr}"); continue
        v[0].SetClipColor("Pink")
        tl.AddMarker(round(t * fps), "Pink", f"Change {jid}", job.d["text"][:250], 1)
        gwins.append((t, t + hold, tr))
        added.append({"kind": "clip", "track": tr, "frame": st + round(t * fps), "name": clipf.name, "marker": round(t * fps)})
        label = " / ".join(x if isinstance(x, str) else " ".join(map(str, x)) for x in fields.values() if x)[:90]
        results.append(f"{el.replace('_', ' ').capitalize()} at {int(t // 60)}:{t % 60:04.1f} for {hold:.0f}s on V{tr}, {corner}: {label}")
        job.save(added=added)
    pm.SaveProject()
    job.step("Done. Saved the project.", "done")
    job.save(status="done", result=results, added=added)
    edit_log(project, f"Change {jid} ({eng}) applied to timeline '{tl.GetName()}'. Request: {job.d['text']}",
             [f"Plan: {plan.get('summary', '')}"] + results + ([f"Can't do: {plan['cannot']}"] if plan.get("cannot") else []))
    return 0


def undo(project, jid):
    job = Job(project, jid)
    resolve = connect(); pr = resolve.GetProjectManager().GetCurrentProject(); tl = pr.GetCurrentTimeline()
    if tl.GetName() != job.d.get("timeline"):
        raise RuntimeError(f"Open the timeline '{job.d.get('timeline')}' in Resolve first (this change was made there).")
    gone = 0
    for a in job.d.get("added", []):
        if a["kind"] == "clip":
            its = [i for i in tl.GetItemListInTrack("video", a["track"]) or [] if i.GetStart() == a["frame"]]
            if its and tl.DeleteClips(its, False):
                gone += 1
        tl.DeleteMarkerAtFrame(a.get("marker", a.get("frame")))
    resolve.GetProjectManager().SaveProject()
    job.save(status="undone", undone=time.strftime("%Y-%m-%d %H:%M:%S"))
    job.step(f"Undone: removed {gone} graphic(s) and the markers.", "done")
    edit_log(project, f"Change {jid} undone: removed {gone} graphic(s) and its markers. It was: {job.d.get('text', '')}")
    return 0


if __name__ == "__main__":
    proj, jid = Path(sys.argv[1]), sys.argv[2]
    try:
        sys.exit(undo(proj, jid) if "--undo" in sys.argv else run(proj, jid))
    except Exception as e:
        try:
            j = Job(proj, jid); j.step(f"Stopped: {e}", "failed"); j.save(status="failed", error=str(e))
            edit_log(proj, f"PROBLEM: change {jid} stopped: {e}. Request: {j.d.get('text', '')}. Log: _ai/changes/{jid}.log")
        except Exception:
            pass
        print(f"FAILED: {e}"); sys.exit(1)
