"""Cutroom: McKay's control room for AI-OPS video edits.

Runs a small local web app at http://127.0.0.1:47865 (stdlib only, no installs).
Pick a project folder and a template, press Start, and watch every step live:
status, elapsed time, live output, Qwen tokens, GPU memory, questions.
Controls: Start / Continue, Pause after this step, Stop now, and per step Run, Skip, Reset.

Start it from the Start menu ("Cutroom"). Launching again just opens the browser tab.
The page reads the same files the scripts write (_ai/progress.json, _ai/logs/*.log),
and Edit Log.md in the project folder stays the plain-text copy.
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "cutroom.json").read_text(encoding="utf-8"))
PORT = CONFIG.get("port", 47865)
PROJECTS_ROOT = Path(CONFIG["projects_root"])
AI_OPS = Path(CONFIG["ai_ops"])
PYTHON = CONFIG["python"]
AIOPS = AI_OPS / "scripts" / "aiops.py"
LOCK = AI_OPS / "logs" / "edit-run.lock"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
NEW_GROUP = 0x00000200 if os.name == "nt" else 0
sys.path.insert(0, str(AI_OPS / "scripts"))
import progress  # noqa: E402  (AI-OPS edit log)
import engines  # noqa: E402  (local / claude / muse per step)
_CC = {"t": 0, "v": None}


def claude_code():
    """Claude Code on this PC: path and version, or None (cached 60 s)."""
    import shutil as _sh
    if time.time() - _CC["t"] < 60:
        return _CC["v"]
    exe = next((str(c) for c in (_sh.which("claude"), Path.home() / ".local" / "bin" / "claude.exe",
                                 Path(os.environ.get("APPDATA", "")) / "npm" / "claude.cmd") if c and Path(c).is_file()), None)
    v = None
    if exe:
        try:
            out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20, creationflags=0x08000000).stdout.strip()
            v = {"path": exe, "version": out.split()[0] if out else "?"}
        except Exception:
            v = {"path": exe, "version": "?"}
    _CC.update(t=time.time(), v=v)
    return v
import style  # noqa: E402  (McKay's style profile)
import directions as DIRS  # noqa: E402  (Direct the AI: McKay's rules and settings per step)
sys.path.insert(0, str(AI_OPS / "playbooks" / "aroll-transcript" / "scripts"))
FFMPEG = CONFIG.get("ffmpeg", r"D:\AI\ffmpeg\ffmpeg.exe")
FFPROBE = CONFIG.get("ffprobe", r"D:\AI\ffmpeg\ffprobe.exe")
VIDEO = {".mkv", ".mp4", ".mov", ".avi", ".mts", ".m2ts", ".webm"}
# steps whose results depend on McKay's instructions/answers/cut edits: redone on Continue after a change
PLAN_DEPENDENT = ["publish-info", "project-plan", "broll-plan", "resolve-build"]
CUT_DEPENDENT = ["publish-info", "broll-plan", "resolve-build"]
# rough seconds per unit before Cutroom has its own history (unit: minutes of A-roll / B-roll, A-roll files, or fixed)
EST_BASIS = {"organize": (None, 2), "publish-info": (None, 90), "transcribe": ("aroll", 3), "project-plan": (None, 45), "broll": ("broll", 150),
             "aroll-eval": ("aroll_files", 40), "cutlist": ("aroll", 25), "graphics-plan": (None, 150),
             "render-graphics": (None, 200), "broll-plan": (None, 150), "resolve-build": (None, 120),
             "publish-final": (None, 120)}

STEP_CMDS = ["organize", "publish-info", "transcribe", "project-plan", "broll", "aroll-eval", "cutlist", "graphics-plan",
             "render-graphics", "broll-plan", "resolve-build"]
def _aiops_steps():
    """Step keys of aiops.py EDIT_STEPS (read fresh), so new pipeline steps show up and run without Cutroom edits."""
    import ast as _ast
    try:
        tree = _ast.parse((AI_OPS / "scripts" / "aiops.py").read_text(encoding="utf-8"))
        for n in tree.body:
            if isinstance(n, _ast.Assign) and getattr(n.targets[0], "id", "") == "EDIT_STEPS":
                return [e.elts[0].value for e in n.value.elts]
    except Exception:
        pass
    return []


for _k in _aiops_steps():
    if _k not in STEP_CMDS:
        STEP_CMDS.append(_k)
STATE = {"proc": None, "project": None, "cmd": None, "started": None, "queue_item": None}
LOG_FILE = HERE / "cutroom.log"
QUEUE_FILE = HERE / "queue.json"
QLOCK = threading.Lock()

# Muse engine (2026-12-18): steps set to Muse are reviewed by McKay's agent over SSH.
# Starting a run that includes Muse steps does not fire from here. Cutroom writes a run
# request and copies paste text; McKay pastes it to Muse in chat, and Muse starts the
# run through this API with via="muse-paste". Review jobs land in inbox/muse-jobs.
MUSE_JOBS = AI_OPS / "inbox" / "muse-jobs"
MUSE_RUNS = AI_OPS / "inbox" / "muse-runs"


def muse_steps_for(steps):
    return [k for k in steps if engines.engine(k) == "muse"]


def muse_heartbeat_age():
    """Seconds since Muse's overnight watcher last checked in, or None."""
    try:
        return max(0, int(time.time() - (MUSE_JOBS / "heartbeat.txt").stat().st_mtime))
    except Exception:
        return None


def muse_run_request(name, body, steps, mode):
    """Write a run request and return the paste text for McKay to give Muse in chat."""
    import re as _re
    muse_steps = muse_steps_for(steps)
    slug = _re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "project"
    run_id = time.strftime("%Y%m%d-%H%M") + "-" + slug
    MUSE_RUNS.mkdir(parents=True, exist_ok=True)
    MUSE_JOBS.mkdir(parents=True, exist_ok=True)
    req = {"run_id": run_id, "mode": mode, "project": name, "steps": steps,
           "muse_steps": muse_steps, "template": body.get("template", ""),
           "model": body.get("model"), "go": bool(body.get("go")),
           "wait_graphics": bool(body.get("wait_graphics")) if mode == "start" else False,
           "created": time.strftime("%Y-%m-%d %H:%M:%S"), "status": "awaiting-paste"}
    (MUSE_RUNS / f"{run_id}.json").write_text(json.dumps(req, indent=2), encoding="utf-8")
    others = sorted({engines.engine(k) for k in steps if k not in muse_steps})
    mode_text = {"start": "start now", "queue": "add to queue", "run-step": "run one step"}.get(mode, mode)
    lines = ["Start this Cutroom run.",
             f"Run ID: {run_id}",
             f"Project: {name}",
             f"Mode: {mode_text}",
             f"Steps: {', '.join(steps)}",
             f"Muse steps: {', '.join(muse_steps)}"]
    if others:
        lines.append(f"Other engines: {', '.join(others)}")
    if req["template"]:
        lines.append(f"Template: {req['template']}")
    lines.append("Rules: no overnight messages, morning report, 90 minute timeout per Muse step, "
                 "then keep the local result and continue.")
    text = "\n".join(lines)
    return {"ok": True,
            "msg": "Copied. Paste it to Muse in chat to start the run. Nothing has started yet.",
            "text": text, "paste": text, "run_id": run_id}

CLAUDE_PROMPTS = {
    "claude-review": "Do the Claude review step for {project}: read Edit Log.md, _ai/cut-list.md, _ai/broll-plan.md and _ai/mckay-answers.md, check the Resolve timeline, fix what is wrong, and write _ai/agent-report.md. Log your tokens when done.",
    "compare-edit": "Run compare-edit for {project} and propose rule updates from _ai/edit-diff.md.",
    "export": "Export {project}: MP4 - Quality preset with the timeline name, plus the .drp, into the project folder.",
    "_inspect": "Inspect this Cutroom run for {project}. Here is the log:\n\n{log}",
}


def load_queue():
    try:
        return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"items": [], "auto": True}


def save_queue(q):
    QUEUE_FILE.write_text(json.dumps(q, indent=1), encoding="utf-8")


def models():
    """Configured models plus whether their files are ready (a .part file means still downloading)."""
    out = []
    for m in CONFIG.get("models", []):
        p = Path(m["gguf"])
        folder = p.parent
        part = list(folder.glob("*.part")) if folder.is_dir() else []
        mmproj = Path(m["mmproj"]) if m.get("mmproj") else None
        ready = p.is_file() and not part and (mmproj is None or mmproj.is_file())
        status = "ready" if ready else ("downloading" if part else "missing")
        if not ready and not part and m.get("download") and (folder / "download.log").is_file():
            tail = (folder / "download.log").read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:]
            if tail and "FAILED" in tail[0]:
                status = "download failed"
        if part:
            try:
                total = m.get("size_gb", 0) * 1e9
                names = set(m.get("download", {}).get("files", [])) or {p.name}
                have = sum(f.stat().st_size for f in folder.iterdir()
                           if any(f.name.startswith(n) for n in names) and ".joining." not in f.name)
                if total:
                    status = f"downloading {min(99, 100 * have / total):.0f}%"
            except OSError:
                pass
        out.append({**m, "ready": ready, "status": status, "can_download": bool(m.get("download")) and not ready and not part,
                    "default": m["id"] == CONFIG.get("default_model")})
    return out


AUTO_FILE = HERE / "auto-steps.json"
# Which steps Start/Continue runs by itself (McKay 2026-12-16). Off = runs only when he presses its play button.
AUTO_DEFAULT = {"organize": True, "publish-info": True, "transcribe": True, "project-plan": True, "broll": True,
                "aroll-eval": True, "cutlist": True, "graphics-plan": True, "render-graphics": True, "broll-plan": True,
                "resolve-build": True, "export-video": False, "publish-final": False, "export-project": False}


def auto_steps():
    try:
        saved = json.loads(AUTO_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {k: bool(saved.get(k, v)) for k, v in AUTO_DEFAULT.items()}


def model_env(env, model_id):
    """Point llm_server.py at the chosen model: its gguf, its own vision module and extra server args."""
    m = next((m for m in models() if m["id"] == model_id), None)
    if m and m["ready"]:
        env["AIOPS_LLM_GGUF"] = m["gguf"]; env["AIOPS_LLM_ARGS"] = m.get("args", "")
        if m.get("mmproj"):
            env["AIOPS_LLM_MMPROJ"] = m["mmproj"]
    return env


def log(msg):
    with open(LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


def pid_alive(pid):
    if not pid:
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                             timeout=10, creationflags=NO_WINDOW).stdout
        return str(pid) in out
    except Exception:
        return False


def lock_info():
    """The active run, if any. The lock file is touched every 20 s by the run; a fresh lock counts as
    alive even when the run belongs to another Windows account (Muse) whose pid we cannot see."""
    try:
        info = json.loads(LOCK.read_text(encoding="utf-8"))
        fresh = time.time() - LOCK.stat().st_mtime < 90
        return info if (fresh or pid_alive(info.get("pid"))) else None
    except Exception:
        return None


def llm_up():
    try:
        urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=1)
        return True
    except Exception:
        return False


GPU_CACHE = {"t": 0, "v": None}


def gpu():
    if time.time() - GPU_CACHE["t"] < 4:
        return GPU_CACHE["v"]
    v = None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5,
                             creationflags=NO_WINDOW).stdout.strip().splitlines()[0]
        used, total, util = [int(float(x)) for x in out.split(",")]
        v = {"used": used, "total": total, "util": util}
    except Exception:
        pass
    GPU_CACHE.update(t=time.time(), v=v)
    return v


def list_projects():
    out = []
    for d in sorted(PROJECTS_ROOT.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not d.is_dir() or d.name.startswith((".", "_")) or d.name in CONFIG.get("hide_folders", []):
            continue
        st = ""
        pj = d / "_ai" / "progress.json"
        if pj.is_file():
            try:
                k, label, who, s = progress.next_step(json.loads(pj.read_text(encoding="utf-8")))
                st = "finished" if k is None else f"next: {k} ({s or 'not started'})"
            except Exception:
                st = "log unreadable"
        out.append({"name": d.name, "status": st})
    return out


def tail(path, n=120):
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - 60000))
            lines = fh.read().decode("utf-8", errors="replace").splitlines()
        return lines[-n:]
    except OSError:
        return []


VIDEO_STYLES = ["GoTechGeek", "McKay C", "McKay C - Podcast", "TutorialGeek"]   # destinations (channels)
STYLES_ROOT = Path(CONFIG.get("styles_root", r"D:\AI\styles"))   # one folder per graphics style, with examples
DEFAULT_GRAPHICS_STYLE = {"GoTechGeek": "glass", "McKay C": "editorial", "McKay C - Podcast": "editorial",
                          "TutorialGeek": "showroom"}
ORIENTATIONS = ["landscape", "portrait"]


def graphics_styles():
    """The styles in D:\AI\styles (folders with a style.md), with title and 'made for' line."""
    out = []
    for d in sorted(STYLES_ROOT.iterdir()) if STYLES_ROOT.is_dir() else []:
        f = d / "style.md"
        if d.name.startswith("_") or not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        title = next((l[2:].strip() for l in text.splitlines() if l.startswith("# ")), d.name)
        fit = next((l.split("**Made for:**", 1)[1].strip() for l in text.splitlines() if "**Made for:**" in l), "")
        out.append({"id": d.name, "title": title, "fit": fit})
    return out


def graphics_look(project):
    """The project's graphics style and orientation: _ai/graphics-style.json, else the destination's default."""
    ids = [s["id"] for s in graphics_styles()]
    default = DEFAULT_GRAPHICS_STYLE.get(video_style(project), "graphite")
    try:
        d = json.loads((project / "_ai" / "graphics-style.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    style = d.get("style") if d.get("style") in ids else (default if default in ids or not ids else ids[0])
    orient = d.get("orientation") if d.get("orientation") in ORIENTATIONS else "landscape"
    return {"style": style, "orientation": orient, "style_is_default": "style" not in d or d.get("style") not in ids,
            "default_style": default}


def style_examples(style, orientation):
    d = STYLES_ROOT / style
    if style not in [s["id"] for s in graphics_styles()] or orientation not in ORIENTATIONS:
        return {"ok": False, "msg": "Unknown style or orientation."}
    imgs = sorted(p.name for p in (d / orientation).glob("*.png")) if (d / orientation).is_dir() else []
    md = (d / "style.md").read_text(encoding="utf-8", errors="replace") if (d / "style.md").is_file() else ""
    return {"ok": True, "style": style, "orientation": orientation, "images": imgs, "style_md": md, "folder": str(d)}


def video_style(project):
    """The project's video style (channel). Saved in _ai/video-style.json; GoTechGeek if not set."""
    f = project / "_ai" / "video-style.json"
    try:
        s = json.loads(f.read_text(encoding="utf-8")).get("style")
        return s if s in VIDEO_STYLES else VIDEO_STYLES[0]
    except (OSError, ValueError, AttributeError):
        return VIDEO_STYLES[0]


# ---------- help when a step fails (McKay 2026-12-16: a failure must come with instructions) ----------
# FAIL_RULES moved to AI-OPS/scripts/failhelp.py (shared with the Edit Log)

def failure_help(project, key, note):
    """What went wrong in plain words, what to do (numbered), which buttons to offer, and the log's last lines."""
    import failhelp
    log = project / "_ai" / "logs" / f"{key}.log"
    tail = []
    try:
        tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
    except OSError:
        pass
    what, steps, actions = failhelp.explain((note or "") + "\n" + "\n".join(tail))
    if key in ("aroll-eval", "broll", "graphics-plan", "broll-plan", "project-plan", "publish-info", "publish-final") and "continue" not in actions \
            and (project / "_ai").is_dir():
        actions = actions + ["continue"]
    return {"what": what, "steps": steps, "actions": actions, "log_tail": tail[-25:]}


# ---------- built-in graphics browser ----------
def _removed_set(project):
    f = project / "_ai" / "graphics-removed.json"
    try:
        return set(json.loads(f.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


def graphics_gallery(project):
    """Every rendered graphic of the project with its text, time, corner and a preview of the settled frame."""
    ai = project / "_ai"
    items, removed = [], _removed_set(project)
    gr = ai / "graphics-rendered.json"
    if gr.is_file():
        d = json.loads(gr.read_text(encoding="utf-8"))
        for g in d.get("graphics", []):
            f = g.get("fields", {})
            text = " · ".join(c[0] + " " + c[1] for c in f.get("cells", [])) if g["kind"] == "end" else \
                   " / ".join(x for x in (f.get("kicker"), f.get("headline"), f.get("detail")) if x)
            items.append({"master": g["master"], "kind": {"quote": "Fact card (said on camera)", "end": "End card",
                                                         "unplaced": "Fact card (not placed)"}.get(g["kind"], g["kind"]),
                          "text": text, "when": "at the end" if g["kind"] == "end" else f"when he says \"{g.get('anchor_quote', '')[:60]}\"",
                          "corner": "bottom band" if g["kind"] == "end" else "calmest corner", "removed": g["master"] in removed})
    bg = ai / "broll-graphics.json"
    if bg.is_file():
        for c in json.loads(bg.read_text(encoding="utf-8")).get("cards", []):
            if not c.get("master"):
                continue
            card = c.get("card", {})
            text = (" / ".join(card.get("title", [])) + " · " + card.get("sub", "") + " " + card.get("sub_bold", "")
                    if c.get("element") == "title_card" else
                    "; ".join(f"{k}: {v}" for k, v in card.get("rows", [])) if c.get("element") == "spec_list" else
                    " / ".join(x for x in (card.get("kicker"), card.get("headline"), card.get("detail")) if x))
            m, s = divmod(c["tl_start"], 60)
            items.append({"master": c["master"], "kind": {"title": "Title card", "spec": "Spec list", "topic": "Fact card (topic)",
                                                         "fact": "Fact card"}.get(c.get("kind"), c.get("element", "")),
                          "text": text, "when": f"{int(m)}:{s:04.1f} for {c['hold']}s over b-roll" + (f" ({c['product']})" if c.get("product") else ""),
                          "corner": c.get("corner", ""), "removed": c["master"] in removed})
    style = graphics_look(project)
    return {"items": items, "style": style["style"], "orientation": style["orientation"],
            "built": (ai / "build-manifest.json").is_file()}


def graphic_preview(project, master):
    """PNG of the settled frame (frame 15) of a master, cached next to it."""
    m = (project / master).resolve()
    if project.resolve() not in m.parents or not m.name.endswith(".master.mov") or not m.is_file():
        return None
    png = m.with_name(m.name.replace(".master.mov", ".preview.png"))
    if not png.is_file() or png.stat().st_mtime < m.stat().st_mtime:
        ff = r"D:\AI\ffmpeg\ffmpeg.exe" if Path(r"D:\AI\ffmpeg\ffmpeg.exe").is_file() else "ffmpeg"
        crop = ""
        try:   # crop to the graphic itself (box saved by gfx.py), with a little margin
            meta = json.loads(m.with_suffix(".json").read_text(encoding="utf-8"))
            x0, y0, x1, y1 = meta["bbox"]; W, H = meta["size"]; pad = 24
            x0, y0, x1, y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
            crop = f"crop={x1 - x0}:{y1 - y0}:{x0}:{y0},"
        except (OSError, ValueError, KeyError):
            pass
        subprocess.run([ff, "-v", "error", "-y", "-i", str(m), "-vf", f"select=eq(n\\,15),{crop}scale='min(960,iw)':-1",
                        "-frames:v", "1", str(png)], capture_output=True, creationflags=NO_WINDOW)
    return png.read_bytes() if png.is_file() else None


# ---------- what "Open in Resolve" will do ----------
def resolve_plan(project, name):
    """Resolve state and what Open in Resolve / Build timeline will do: which project, new or existing, which timeline."""
    st = resolve_status(name)
    target = st.get("mapped") or project_name_for(project)
    man = {}
    try:
        man = json.loads((project / "_ai" / "build-manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    exists = target in (st.get("projects") or [])
    tl = man.get("timeline") or f"{target} - Rendered"
    return {"running": st.get("running", False), "open_project": st.get("project"), "open_timeline": st.get("timeline"),
            "target_project": target, "project_exists": exists, "built": bool(man), "timeline": tl,
            "built_at": man.get("built", ""), "error": st.get("error", "")}


def project_name_for(project):
    try:
        n = json.loads((project / "_ai" / "resolve-project.json").read_text(encoding="utf-8")).get("name")
        if n:
            return n
    except (OSError, ValueError):
        pass
    return project.name.split(" - ", 1)[-1] if " - " in project.name else project.name


# ---------- Changes: requests in plain words, applied to the timeline open in Resolve (AI-OPS/scripts/change_run.py) ----------
CHANGES = {}   # (project, id) -> Popen


def changes_list(project):
    d = project / "_ai" / "changes"
    out = []
    for f in sorted(d.glob("*.json"), key=lambda p: int(p.stem) if p.stem.isdigit() else 0, reverse=True) if d.is_dir() else []:
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        p = CHANGES.get((project.name, j.get("id")))
        if j.get("status") in ("queued", "running") and p is not None and p.poll() is not None and p.returncode != 0:
            j["status"] = "failed"; j["error"] = j.get("error") or "stopped unexpectedly; see _ai/changes/" + f.stem + ".log"
        out.append(j)
    return out


def changes_start(project, name, text, engine, model_id=None, undo_id=None):
    d = project / "_ai" / "changes"; d.mkdir(parents=True, exist_ok=True)
    if undo_id:
        jid = str(undo_id)
    else:
        jid = str(max([int(p.stem) for p in d.glob("*.json") if p.stem.isdigit()] + [0]) + 1)
        (d / f"{jid}.json").write_text(json.dumps({"id": jid, "text": text, "engine": engine, "status": "queued",
                                                    "created": time.strftime("%Y-%m-%d %H:%M:%S"), "steps": []}, indent=1), encoding="utf-8")
    env = model_env(dict(os.environ), model_id)
    args = [PYTHON, str(AI_OPS / "scripts" / "change_run.py"), str(project), jid] + (["--undo"] if undo_id else [])
    CHANGES[(name, jid)] = subprocess.Popen(args, cwd=str(AI_OPS), stdin=subprocess.DEVNULL, env=env,
                                            stdout=open(d / f"{jid}.log", "a", encoding="utf-8"), stderr=subprocess.STDOUT,
                                            creationflags=NO_WINDOW | NEW_GROUP)
    log(f"change {jid} {'undo' if undo_id else 'start'} for {name}: {text[:80] if text else ''}")
    return jid


_FRESH = {}   # project -> (time, key, status): the up-to-date check reads files, so not on every poll


def freshness(project):
    """fingerprint.status for Cutroom: which steps are up to date, out of date (and why), affected, kept, forced.
    Cached for 20 s, and redone at once when progress.json or Direct the AI changed."""
    try:
        import fingerprint
        key = tuple((p.stat().st_mtime if p.exists() else 0) for p in
                    (project / "_ai" / "progress.json", AI_OPS / "config" / "directions.json", project / "_ai"))
        hit = _FRESH.get(str(project))
        if hit and hit[1] == key and time.time() - hit[0] < 20:
            return hit[2]
        st = fingerprint.status(project)
        _FRESH[str(project)] = (time.time(), key, st)
        return st
    except Exception as e:  # noqa: BLE001
        log(f"freshness check failed: {e!r}")
        return {}


REDO = ("out of date", "affected", "forced")


def preview_state(project):
    """_ai/preview.json; a preview still marked running while nothing runs was stopped (or crashed)."""
    f = project / "_ai" / "preview.json"
    try:
        p = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if p.get("status") == "running" and not busy():
        try:
            age = time.time() - f.stat().st_mtime
        except OSError:
            age = 999
        if age > 30:
            p["status"] = "failed"; p.setdefault("lines", []).append(time.strftime("%H:%M:%S") + " Stopped.")
            f.write_text(json.dumps(p, indent=1), encoding="utf-8")
    return p


def project_state(name):
    project = PROJECTS_ROOT / name
    d = progress.load(project) if (project / "_ai" / "progress.json").is_file() else {
        "project": name, "stages": {}, "history": [], "blockers": []}
    now = d.get("now")
    run = lock_info()
    running_here = bool(run and Path(run.get("project", "")).name == name)
    own = STATE["proc"] is not None and STATE["proc"].poll() is None and STATE["project"] == name
    if now and not running_here and not own:
        now = dict(now, dead=True)
    logname = (now or {}).get("log")
    lines = tail(project / logname) if logname else []
    if not lines:
        lines = tail(project / "_ai" / "logs" / "edit-run.log")
    last_mod = None
    for p in [project / "_ai" / "progress.json"] + ([project / logname] if logname else []):
        try:
            last_mod = max(last_mod or 0, p.stat().st_mtime)
        except OSError:
            pass
    stages = []
    run_total = 0
    for key, label, who in progress.STAGES:
        v = d["stages"].get(key, {})
        t = (v.get("llm_in") or 0) + (v.get("llm_out") or 0)
        run_total += t
        stages.append({"key": key, "label": label, "who": who, "status": v.get("status", "not started"),
                       "by": v.get("by", ""), "seconds": v.get("seconds"), "tokens": t, "running_tokens": run_total,
                       "note": v.get("note", ""), "started": v.get("started"), "ended": v.get("ended"), "runnable": key in STEP_CMDS,
                       "help": failure_help(project, key, v.get("note", "")) if v.get("status") == "failed" else None})
    notes_f, plan_f = project / "_ai" / "mckay-notes.md", project / "_ai" / "project-plan.md"
    return {"notes": notes_f.read_text(encoding="utf-8") if notes_f.is_file() else "",
            "video_style": video_style(project),
            "graphics": graphics_look(project),
            "plan": plan_f.read_text(encoding="utf-8") if plan_f.is_file() else "",
            "built": (project / "_ai" / "build-manifest.json").is_file(),
            "raw": (json.loads((project / "_ai" / "raw-manifest.json").read_text(encoding="utf-8")).get("timeline")
                    if (project / "_ai" / "raw-manifest.json").is_file() else None),
            "compares": comparisons(project),
            "aicut": (json.loads((project / "_ai" / "aroll-cut-manifest.json").read_text(encoding="utf-8")).get("timeline")
                      if (project / "_ai" / "aroll-cut-manifest.json").is_file() else None),
            "lessons_applied": (json.loads((project / "_ai" / "lessons-applied.json").read_text(encoding="utf-8"))
                                if (project / "_ai" / "lessons-applied.json").is_file() else []),
            "project": name, "stages": stages, "now": now, "fresh": freshness(project),
            "preview": preview_state(project), "questions": d.get("questions", []), "answers": d.get("answers", {}),
            "blockers": d.get("blockers", []), "history": list(reversed(d.get("history", [])[-60:])),
            "agent_tokens": d.get("agent_tokens", {}), "log": lines, "idle_seconds": time.time() - last_mod if last_mod else None,
            "run": run, "busy_elsewhere": bool(run and not running_here), "running_here": running_here or own,
            "llm": llm_up(), "gpu": gpu(), "edit_log": str(project / "Edit Log.md")}


def spawn(args, name, model_id=None):
    env = model_env(dict(os.environ), model_id)
    proc = subprocess.Popen([PYTHON, str(AIOPS), *args], cwd=str(AI_OPS), stdin=subprocess.DEVNULL, env=env,
                            stdout=open(PROJECTS_ROOT / name / "_ai" / "logs" / "cutroom-run.log", "a", encoding="utf-8"),
                            stderr=subprocess.STDOUT, creationflags=NO_WINDOW | NEW_GROUP)
    STATE.update(proc=proc, project=name, cmd=" ".join(args), started=time.time())
    log(f"started pid {proc.pid}: {' '.join(args)}")
    return proc.pid


def reset_stages(project, keys, why):
    d = progress.load(project)
    hit = [k for k in keys if d["stages"].get(k, {}).get("status") in ("done", "failed", "waiting", "skipped")]
    for k in hit:
        d["stages"].pop(k, None)
    if hit:
        d["history"].append({"time": progress._now(), "by": "McKay", "text": f"{why}: will redo {', '.join(hit)} on Continue"})
        progress.save(project, d)
    return hit


def media_sizes(project):
    """Minutes of A-roll and B-roll (ffprobe, cached in _ai/media-sizes.json)."""
    project = Path(project)
    cache_f = project / "_ai" / "media-sizes.json"
    try:
        cache = json.loads(cache_f.read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    out = {"aroll": 0.0, "broll": 0.0, "aroll_files": 0}
    changed = False
    for kind, folder in (("aroll", "A-Roll"), ("broll", "B-Roll")):
        base = project / folder
        files = [p for p in base.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO] if base.is_dir() else []
        if kind == "aroll" and not files:  # not organized yet: named files in the root count as A-roll
            files = [p for p in project.iterdir() if p.is_file() and p.suffix.lower() in VIDEO]
        for f in files:
            key = f"{f.name}:{f.stat().st_size}"
            if key not in cache:
                try:
                    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                                       capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
                    cache[key] = float(r.stdout.strip() or 0)
                except Exception:
                    cache[key] = 0.0
                changed = True
            out[kind] += cache[key] / 60
            if kind == "aroll":
                out["aroll_files"] += 1
    if changed and (project / "_ai").is_dir():
        cache_f.write_text(json.dumps(cache), encoding="utf-8")
    return out


HIST = {"t": 0, "rates": {}}


def rates():
    """Median seconds per unit for each step, learned from every project's finished steps."""
    if time.time() - HIST["t"] < 120:
        return HIST["rates"]
    samples = {}
    for d in PROJECTS_ROOT.iterdir():
        pj = d / "_ai" / "progress.json"
        if not pj.is_file():
            continue
        try:
            stages = json.loads(pj.read_text(encoding="utf-8")).get("stages", {})
            sizes = media_sizes(d) if (d / "_ai" / "media-sizes.json").is_file() else None
        except Exception:
            continue
        for k, v in stages.items():
            if v.get("status") != "done" or not v.get("seconds") or k not in EST_BASIS or "McKay" in str(v.get("note", "")):
                continue
            unit = EST_BASIS[k][0]
            n = sizes.get(unit) if (unit and sizes) else (1 if not unit else None)
            if n:
                samples.setdefault(k, []).append(v["seconds"] / n)
    out = {}
    for k, xs in samples.items():
        xs.sort()
        out[k] = xs[len(xs) // 2]
    HIST.update(t=time.time(), rates=out)
    return out


def estimate(project, steps=None):
    project = Path(project)
    sizes = media_sizes(project)
    r = rates()
    d = progress.load(project) if (project / "_ai" / "progress.json").is_file() else {"stages": {}}
    per, left = {}, 0.0
    fr = freshness(project)
    for k in steps or STEP_CMDS:
        unit, default = EST_BASIS.get(k, (None, 60))
        rate = r.get(k, default)
        est = rate * (sizes.get(unit, 1) if unit else 1)
        per[k] = round(est)
        if d["stages"].get(k, {}).get("status") not in ("done", "skipped") or (fr.get(k) or {}).get("state") in REDO:
            left += est
    return {"per_step": per, "left": round(left), "learned": sorted(r), "sizes": {k: round(v, 1) for k, v in sizes.items()}}


def preflight(name, body):
    project = PROJECTS_ROOT / name
    tpl = CONFIG["templates"].get(body.get("template", ""), {})
    steps = tpl.get("steps") or STEP_CMDS
    checks = []

    def add(label, level, detail=""):
        checks.append({"label": label, "level": level, "detail": detail})
    add("ffmpeg", "ok" if Path(FFMPEG).is_file() else "fail", FFMPEG)
    add("GPU Python", "ok" if Path(PYTHON).is_file() else "fail", PYTHON)
    on_claude = [k for k in steps if engines.engine(k) == "claude"]
    if on_claude:
        cc = claude_code()
        add("Claude Code", "ok" if cc else "warn",
            (f"{cc['version']} for {', '.join(on_claude)}" if cc else
             f"not installed: {', '.join(on_claude)} will stop after the local part (PowerShell: irm https://claude.ai/install.ps1 | iex, then run 'claude' once to sign in)"))
    on_muse = muse_steps_for(steps)
    if on_muse:
        age = muse_heartbeat_age()
        add("Muse", "ok",
            f"{', '.join(on_muse)} reviewed by Muse overnight. Start copies text to paste to Muse in chat."
            + (f" Watcher checked in {age // 60} min ago." if age is not None and age < 3600
               else " Watcher arms when you paste the start text."))
    m = next((m for m in models() if m["id"] == body.get("model")), None)
    if m:
        add("Model", "ok" if m["ready"] else "fail", f"{m['name']}: {m['status']}")
    vids = [p for p in project.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO and "_ai" not in p.parts]
    add("Footage", "ok" if vids else "fail", f"{len(vids)} video files" if vids else "no video files in this folder")
    named = [p for p in vids if p.parent == project or p.parent.name == "A-Roll"]
    if vids and not (project / "A-Roll").is_dir():
        import re as _re
        defaults = _re.compile(r"^(PXL_|\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2}|\d{8}_\d{6}|GX|GH|GOPR|DJI_|IMG|VID|screen)", _re.I)
        if not any(not defaults.match(p.stem) for p in named):
            add("A-roll", "warn", "no file you named yourself, so nothing will be treated as A-roll")
    import shutil as _sh
    free = _sh.disk_usage(str(PROJECTS_ROOT)).free / 1e9
    add("Disk space", "ok" if free > 20 else ("warn" if free > 5 else "fail"), f"{free:.0f} GB free on the projects drive")
    g = gpu()
    if g:
        busy_gb = g["used"] / 1024
        add("GPU memory", "ok" if busy_gb < 3 or llm_up() else "warn",
            f"{busy_gb:.1f} GB already in use" + ("" if busy_gb < 3 else ": close other GPU apps or Qwen will be slower"))
    else:
        add("GPU", "warn", "nvidia-smi did not answer")
    if llm_up():
        add("Qwen", "warn", "a Qwen server is already loaded; the run will use it (with whatever model it has)")
    if "resolve-build" in steps:
        try:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Resolve.exe", "/NH"], capture_output=True, text=True,
                                 timeout=10, creationflags=NO_WINDOW).stdout
            add("Resolve", "ok" if "Resolve.exe" in out else "warn",
                "open" if "Resolve.exe" in out else "closed: the build step will start it")
        except Exception:
            pass
    if lock_info():
        add("Other runs", "warn", "another run is going; Start will refuse, Add to queue works")
    notes = project / "_ai" / "mckay-notes.md"
    add("Instructions", "ok", "yes" if notes.is_file() and notes.read_text(encoding="utf-8").strip() else "none (fine)")
    est = estimate(project, steps)
    add("Estimated time", "ok", f"about {round(est['left'] / 60)} min for the remaining steps")
    return {"checks": checks, "fail": any(c["level"] == "fail" for c in checks), "warn": any(c["level"] == "warn" for c in checks)}


def cut_review(project):
    project = Path(project)
    p = project / "_ai" / "cut-list.json"
    if not p.is_file():
        return {"exists": False, "files": []}
    doc = json.loads(p.read_text(encoding="utf-8"))
    files = []
    for f in doc["files"]:
        tj = next(iter((project / "_ai" / "transcripts").rglob(Path(f["source_file"]).stem + ".json")), None)
        words = json.loads(tj.read_text(encoding="utf-8"))["words"] if tj else []
        flags = []
        for fl in f.get("flags", []):
            n = max(1, len(str(fl.get("words", "")).split()))
            i = next((i for i, w in enumerate(words) if abs(w["start"] - fl.get("start", -9)) < 0.05), None)
            end = words[min(len(words) - 1, i + n - 1)]["end"] if i is not None else fl.get("start", 0) + 1.5
            flags.append({"start": fl.get("start", 0), "end": round(end, 2), "words": fl.get("words", ""), "note": fl.get("note", "")})
        files.append({"file": f["source_file"], "duration": f["duration_seconds"], "kept": f["kept_seconds"],
                      "removals": [{"start": r["start"], "end": r["end"], "words": r.get("words", ""), "reason": r.get("reason", ""),
                                    "confidence": r.get("confidence")} for r in f.get("removals", [])],
                      "flags": flags, "edits": f.get("mckay_edits", []),
                      "self_check": f.get("self_check", {})})
    return {"exists": True, "files": files}


def audio_clip(project, file, a, b, mode):
    """WAV of [a-2.5, b+2.5] as recorded, or with [a, b] cut out, for hearing a cut."""
    src = Path(project) / file
    pre, post = max(0.0, a - 2.5), b + 2.5
    if mode == "cut":
        cmd = [FFMPEG, "-v", "error", "-ss", f"{pre:.3f}", "-t", f"{max(0.05, a - pre):.3f}", "-i", str(src),
               "-ss", f"{b:.3f}", "-t", "2.5", "-i", str(src),
               "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1[o]", "-map", "[o]"]
    else:
        cmd = [FFMPEG, "-v", "error", "-ss", f"{pre:.3f}", "-t", f"{post - pre:.3f}", "-i", str(src), "-vn"]
    cmd += ["-ac", "1", "-ar", "24000", "-f", "wav", "-"]
    return subprocess.run(cmd, capture_output=True, timeout=60, creationflags=NO_WINDOW).stdout


RES_SCRIPTS = AI_OPS / "playbooks" / "resolve-execution" / "scripts"


def resolve_busy():
    run = lock_info()
    if not run:
        return None
    try:
        d = progress.load(run.get("project", ""))
        if d.get("now", {}).get("stage") == "resolve-build":
            return "A run is building a timeline in Resolve right now; try again in a minute."
    except Exception:
        pass
    return None


def run_script(args, timeout=600):
    r = subprocess.run([PYTHON, *map(str, args)], capture_output=True, text=True, timeout=timeout,
                       creationflags=NO_WINDOW, encoding="utf-8", errors="replace", cwd=str(AI_OPS))
    lines = [l for l in (r.stdout + "\n" + r.stderr).splitlines() if l.strip()]
    return r.returncode, lines


RS_CACHE = {}


def resolve_status(name):
    key = name
    c = RS_CACHE.get(key)
    if c and time.time() - c[0] < 6:
        return c[1]
    try:
        rc, lines = run_script([RES_SCRIPTS / "resolve_status.py", PROJECTS_ROOT / name] if name else [RES_SCRIPTS / "resolve_status.py"], timeout=20)
        v = json.loads(lines[-1])
    except Exception as e:
        v = {"running": False, "error": f"no answer from Resolve ({e.__class__.__name__})"}
    RS_CACHE[key] = (time.time(), v)
    return v


def comparisons(project):
    d = Path(project) / "_ai" / "compare"
    return sorted([p.stem for p in d.glob("*.json")], key=lambda n: (d / f"{n}.json").stat().st_mtime, reverse=True) if d.is_dir() else []


def lessons(project, which):
    """Proposed style-profile changes from one comparison. Numbers only; McKay approves each."""
    f = Path(project) / "_ai" / "compare" / f"{which}.json"
    if not f.is_file():
        return {"proposals": [], "examples": []}
    r = json.loads(f.read_text(encoding="utf-8"))
    prof = style.load()
    cut, br = prof.get("cut", {}), prof.get("broll", {})
    out = []

    def add(key, area, title, detail, current, proposed):
        if proposed is not None and current != proposed:
            out.append({"key": key, "area": area, "title": title, "detail": detail, "current": current, "proposed": proposed})
    ph = r["padding"]["his"]
    enough = r["words"]["both_kept"] + r["words"]["ai_overcut"] > 60
    if enough and ph.get("head_median") is not None and abs(ph["head_median"] - cut.get("head_pad", 0.12)) >= 0.04:
        v = round(min(0.4, max(0.03, ph["head_median"])), 2)
        add("cut.head_pad", "Cuts", f"Leave {v} s before the first word", f"You leave {ph['head_median']} s before words (median); the AI leaves {cut.get('head_pad')} s.", cut.get("head_pad"), v)
    if enough and ph.get("tail_median") is not None and abs(ph["tail_median"] - cut.get("tail_pad", 0.14)) >= 0.04:
        v = round(min(0.6, max(0.03, ph["tail_median"])), 2)
        add("cut.tail_pad", "Cuts", f"Leave {v} s after the last word", f"You leave {ph['tail_median']} s after words (median); the AI leaves {cut.get('tail_pad')} s.", cut.get("tail_pad"), v)
    mg = cut.get("merge_gap", 0.3)
    if enough and ph.get("pause_p90") is not None:
        if ph["pause_p90"] > mg + 0.05:
            v = round(min(1.0, ph["pause_p90"]), 2)
            add("cut.merge_gap", "Cuts", f"Keep pauses up to {v} s", f"Most pauses you keep are up to {ph['pause_p90']} s; the AI removes anything over {mg} s.", mg, v)
        elif ph.get("pause_max") is not None and ph["pause_max"] < mg - 0.05:
            v = round(max(0.12, ph["pause_max"]), 2)
            add("cut.merge_gap", "Cuts", f"Cut pauses longer than {v} s", f"The longest pause you kept is {ph['pause_max']} s; the AI keeps up to {mg} s.", mg, v)
    fo = list(cut.get("flag_only", []))
    for reason, v in r.get("reasons", {}).items():
        if v["ai_cuts"] >= 3 and v["agree_percent"] is not None:
            if v["agree_percent"] < 40 and reason not in fo:
                add(f"cut.flag_only+{reason}", "Cuts", f"Stop cutting '{reason}', only flag it",
                    f"You agreed with {v['he_agreed']} of {v['ai_cuts']} '{reason}' cuts. You kept e.g.: {' | '.join(v['examples_kept'])}", "cut", "flag only")
            if v["agree_percent"] >= 80 and reason in fo:
                add(f"cut.flag_only-{reason}", "Cuts", f"Cut '{reason}' again", f"You agreed with {v['he_agreed']} of {v['ai_cuts']}.", "flag only", "cut")
    mode_full = r["aroll_broll"]["his"]["broll_shots"] > 0
    if mode_full:
        H = r["aroll_broll"]["his"]
        cov = 100 - (H["face_percent"] or 100)
        if abs(cov - br.get("coverage_percent", 85)) >= 10:
            add("broll.coverage_percent", "B-roll", f"Cover {cov}% of the video with b-roll", f"Your face is on screen {H['face_percent']}% of your edit; the AI aims for {100 - br.get('coverage_percent', 85)}%.", br.get("coverage_percent"), cov)
        if H.get("shot_min") is not None and abs(H["shot_min"] - br.get("min_shot", 2.5)) >= 0.5:
            add("broll.min_shot", "B-roll", f"Shortest b-roll shot {round(H['shot_min'], 1)} s", "From your shortest shot.", br.get("min_shot"), round(max(1.0, H["shot_min"]), 1))
        if H.get("shot_max") is not None and abs(H["shot_max"] - br.get("max_shot", 7.0)) >= 1.0:
            add("broll.max_shot", "B-roll", f"Longest b-roll shot {round(H['shot_max'], 1)} s", "From your longest shot.", br.get("max_shot"), round(H["shot_max"], 1))
        if H.get("reused_shots") and not br.get("allow_reuse"):
            add("broll.allow_reuse", "B-roll", "Allow reusing b-roll shots", f"You reused {H['reused_shots']} shots.", False, True)
        g = r["graphics"]
        if g["ai_count"] and len(g["deleted"]) > len(g["kept"]):
            add("graphics.per_minute_max", "Graphics", f"At most {g['per_minute_his']} graphics per minute",
                f"You deleted {len(g['deleted'])} of the AI's {g['ai_count']} graphics.", prof.get("graphics", {}).get("per_minute_max"), g["per_minute_his"])
    examples = [{"file": s["file"], "source_file": s.get("source_file"), "start": s["start"], "end": s["end"], "words": s["words"], "type": s["type"],
                 "reason": s.get("ai_reason", "")} for s in r.get("spans", []) if len(s["words"].split()) >= 1][:40]
    return {"proposals": out, "examples": examples, "rules": cut.get("extra_rules", []), "timeline": r.get("timeline")}


def apply_lessons(project, which, keys, rules):
    L = {p["key"]: p for p in lessons(project, which)["proposals"]}
    prof = style.load()
    changes = {}
    fo = set(prof.get("cut", {}).get("flag_only", []))
    for k in keys:
        p = L.get(k)
        if not p:
            continue
        if k.startswith("cut.flag_only+"):
            fo.add(k.split("+", 1)[1]); changes["cut.flag_only"] = sorted(fo)
        elif k.startswith("cut.flag_only-"):
            fo.discard(k.split("-", 1)[1]); changes["cut.flag_only"] = sorted(fo)
        else:
            changes[k] = p["proposed"]
    rules = [r.strip() for r in rules if r.strip()]
    if rules:
        changes["cut.extra_rules"] = list(prof.get("cut", {}).get("extra_rules", [])) + rules
    if changes:
        style.set_many(changes, f"Cutroom Lessons from '{which}' ({Path(project).name})")
        with open(AI_OPS / "docs" / "decisions.md", "a", encoding="utf-8") as fh:
            fh.write(f"\n## {time.strftime('%Y-%m-%d')}: Style profile updated from {Path(project).name} / {which}\n" +
                     "".join(f"- {k}: {v}\n" for k, v in changes.items()))
    done = Path(project) / "_ai" / "lessons-applied.json"
    try:
        hist = json.loads(done.read_text(encoding="utf-8"))
    except Exception:
        hist = []
    hist.append({"comparison": which, "time": time.strftime("%Y-%m-%d %H:%M"), "changes": changes})
    done.write_text(json.dumps(hist, indent=1), encoding="utf-8")
    progress.note(project, f"lessons applied from {which}: {len(changes)} change(s)", "McKay")
    return changes


def audio_version(project, which, file, a, b, who):
    """What the AI's cut or McKay's edit sounds like around [a, b]: their kept pieces joined, 3 s each side."""
    f = Path(project) / "_ai" / "compare" / f"{which}.json"
    r = json.loads(f.read_text(encoding="utf-8"))
    ent = next((x for x in r["files"] if x["file"] == Path(file).name.lower()), None)
    rngs = (ent or {}).get("his_ranges" if who == "his" else "ai_ranges") or []
    lo, hi = a - 3.0, b + 3.0
    segs = [(max(x, lo), min(y, hi)) for x, y in rngs if y > lo and x < hi]
    if not segs:
        return b""
    flt = "".join(f"[0:a]atrim={x:.3f}:{y:.3f},asetpts=PTS-STARTPTS[s{i}];" for i, (x, y) in enumerate(segs))
    flt += "".join(f"[s{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=0:a=1[o]"
    cmd = [FFMPEG, "-v", "error", "-ss", f"{max(0, lo - 1):.3f}", "-t", f"{hi - lo + 2:.3f}", "-i", str(Path(project) / file),
           "-filter_complex", flt.replace("atrim=", "atrim=").replace(f"[0:a]atrim=", "[0:a]atrim="), "-map", "[o]",
           "-ac", "1", "-ar", "24000", "-f", "wav", "-"]
    # -ss before -i resets timestamps to 0 at (lo - 1): shift the trims
    off = max(0, lo - 1)
    flt2 = "".join(f"[0:a]atrim={x - off:.3f}:{y - off:.3f},asetpts=PTS-STARTPTS[s{i}];" for i, (x, y) in enumerate(segs))
    flt2 += "".join(f"[s{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=0:a=1[o]"
    cmd[cmd.index("-filter_complex") + 1] = flt2
    return subprocess.run(cmd, capture_output=True, timeout=60, creationflags=NO_WINDOW).stdout


def start_args(project, body):
    tpl = CONFIG["templates"].get(body.get("template", ""), {})
    args = ["edit", str(project), "--agent", "McKay",
            "--approve-graphics", "wait" if body.get("wait_graphics") else "auto"]
    if body.get("template"):
        args += ["--template", body["template"]]
    if body.get("steps"):
        args += ["--steps", ",".join(body["steps"])]
    elif tpl.get("steps"):
        args += ["--steps", ",".join(tpl["steps"])]
    if body.get("from"):
        args += ["--from", body["from"]]
    if body.get("go"):
        args.append("--go")
    if body.get("fresh"):
        args += ["--fresh", body["fresh"]]
    return args


def busy():
    return lock_info() or (STATE["proc"] and STATE["proc"].poll() is None)


def queue_worker():
    """Starts the next queued project whenever nothing is running. A failed or paused project is
    marked and the queue moves on, so one problem does not block the night."""
    while True:
        time.sleep(5)
        try:
            with QLOCK:
                q = load_queue()
                cur = STATE.get("queue_item")
                if cur is not None and not busy():
                    rc = STATE["proc"].poll() if STATE["proc"] else None
                    for it in q["items"]:
                        if it["id"] == cur:
                            it["status"] = {0: "done", 4: "paused", 5: "paused", 6: "waiting for approval"}.get(rc, f"failed (exit {rc})")
                            it["ended"] = time.strftime("%Y-%m-%d %H:%M")
                    STATE["queue_item"] = None
                    save_queue(q)
                if q.get("auto", True) and not busy() and STATE.get("queue_item") is None:
                    nxt = next((it for it in q["items"] if it["status"] == "queued"), None)
                    if nxt and (PROJECTS_ROOT / nxt["project"]).is_dir():
                        (PROJECTS_ROOT / nxt["project"] / "_ai" / "logs").mkdir(parents=True, exist_ok=True)
                        spawn(start_args(PROJECTS_ROOT / nxt["project"], nxt), nxt["project"], nxt.get("model"))
                        nxt["status"] = "running"; nxt["started"] = time.strftime("%Y-%m-%d %H:%M")
                        STATE["queue_item"] = nxt["id"]
                        save_queue(q)
        except Exception as e:
            log(f"queue error {e!r}")


def graphics(project):
    p = project / "_ai" / "graphics-plan.json"
    if not p.is_file():
        return {"exists": False, "items": []}
    plan = json.loads(p.read_text(encoding="utf-8"))
    items = []
    for pi, prod in enumerate(plan.get("products", [])):
        for fi, fact in enumerate(prod.get("facts", [])):
            g = fact.get("graphic")
            if g:
                items.append({"key": f"{pi}.{fi}", "product": prod.get("product", ""), "fact": fact.get("fact", ""),
                              "headline": g.get("headline", ""), "kicker": g.get("kicker", ""), "detail": g.get("detail", ""),
                              "quote": g.get("anchor_quote", ""), "time": g.get("anchor_time_seconds"),
                              "hold": g.get("hold_seconds"), "zone": g.get("zone"), "card": g.get("card_type", ""),
                              "approved": g.get("approved") is not False})
    return {"exists": True, "items": items, "status": plan.get("status", "")}


def export_text(project):
    parts = []
    el = project / "Edit Log.md"
    if el.is_file():
        parts.append(el.read_text(encoding="utf-8", errors="replace"))
    logs = project / "_ai" / "logs"
    if logs.is_dir():
        for f in sorted(logs.glob("*.log"), key=lambda p: p.stat().st_mtime):
            lines = tail(f, 80)
            parts.append(f"\n===== {f.name} (last {len(lines)} lines) =====\n" + "\n".join(lines))
    return "\n".join(parts)


# ---------- local instructions per step (AI-OPS files, shared by every project) ----------
_PB = "playbooks/"
STEP_INSTRUCTIONS = {
    "organize":        [("How the step works", _PB + "video-prep/PLAYBOOK.md")],
    "publish-info":    [("Local AI prompt", _PB + "publishing/prompts/publish-info.md"),
                        ("How the step works", _PB + "publishing/PLAYBOOK.md")],
    "transcribe":      [("How the step works", _PB + "aroll-transcript/PLAYBOOK.md")],
    "project-plan":    [("Local AI prompt", _PB + "project-plan/prompts/project-plan.md"),
                        ("How the step works", _PB + "project-plan/PLAYBOOK.md")],
    "broll":           [("Local AI prompt", _PB + "broll-index/prompts/broll.md"),
                        ("How the step works", _PB + "broll-index/PLAYBOOK.md")],
    "aroll-eval":      [("Local AI prompt", _PB + "aroll-transcript/prompts/aroll-eval.md"),
                        ("How the step works", _PB + "aroll-transcript/PLAYBOOK.md")],
    "cutlist":         [("Local AI prompt (intent, in use)", _PB + "aroll-transcript/prompts/cutlist-intent.md"),
                        ("Old word-list prompt (cut.mode = rules)", _PB + "aroll-transcript/prompts/cutlist.md"),
                        ("Style settings", "config/style-profile.json"),
                        ("How the step works", _PB + "aroll-transcript/PLAYBOOK.md")],
    "graphics-plan":   [("Local AI prompt", _PB + "video-prep/prompts/graphics-plan.md"),
                        ("How the step works", _PB + "video-prep/PLAYBOOK.md")],
    "render-graphics": [("How the step works", _PB + "video-prep/PLAYBOOK.md")],
    "broll-plan":      [("Local AI prompt", _PB + "broll-plan/prompts/broll-plan.md"),
                        ("Style settings", "config/style-profile.json"),
                        ("How the step works", _PB + "broll-plan/PLAYBOOK.md")],
    "resolve-build":   [("How the step works", _PB + "resolve-execution/PLAYBOOK.md")],
    "compare-edit":    [("How the step works", _PB + "resolve-execution/PLAYBOOK.md")],
    "lessons":         [("Style settings", "config/style-profile.json")],
}
STEP_INSTRUCTIONS["aicut"] = STEP_INSTRUCTIONS["aiopen"] = STEP_INSTRUCTIONS["resolve-build"]
STEP_INSTRUCTIONS["edit"] = STEP_INSTRUCTIONS["compare-edit"]
STEP_INSTRUCTIONS["open"] = STEP_INSTRUCTIONS["resolve-build"]
STEP_INSTRUCTIONS["gfx"] = STEP_INSTRUCTIONS["graphics-plan"]
_ALLOWED_INSTR = {rel for v in STEP_INSTRUCTIONS.values() for _, rel in v} | {_PB + "edit-run/PLAYBOOK.md"}


def step_instructions(step):
    files = STEP_INSTRUCTIONS.get(step) or [("Edit run overview", _PB + "edit-run/PLAYBOOK.md")]
    out = []
    for label, rel in files:
        f = AI_OPS / rel
        out.append({"label": label, "path": rel, "exists": f.is_file(),
                    "text": f.read_text(encoding="utf-8") if f.is_file() else "",
                    "mtime": f.stat().st_mtime if f.is_file() else 0,
                    "kind": "json" if rel.endswith(".json") else "md",
                    "shared_with": sorted(k for k, v in STEP_INSTRUCTIONS.items() if any(r == rel for _, r in v) and k != step)})
    return {"step": step, "files": out, "software": step_software(step)}


def step_software(step):
    """The step's line(s) from the '## Software' section of the playbooks (one source of truth)."""
    import re as _re
    for pb in sorted((AI_OPS / "playbooks").glob("*/PLAYBOOK.md")):
        t = pb.read_text(encoding="utf-8")
        m = _re.search(r"\n## Software\n(.*?)(?=\n## |\Z)", t, _re.S)
        if not m:
            continue
        lines = m.group(1).split("\n")
        for i, ln in enumerate(lines):
            if ln.startswith("- ") and f"**{step}**" in ln.split(":")[0]:
                block = [ln[2:]]
                for nxt in lines[i + 1:]:
                    if nxt.startswith("  "):
                        block.append(nxt.strip())
                    else:
                        break
                return {"text": "\n".join(block), "source": str(pb.relative_to(AI_OPS)).replace("\\", "/")}
    return {"text": "", "source": ""}


def save_instructions(body):
    rel = body.get("path", "")
    if rel not in _ALLOWED_INSTR:
        return {"ok": False, "msg": "That file is not a step instruction file."}
    f = AI_OPS / rel
    text = body.get("text", "").replace("\r\n", "\n")
    if f.is_file() and abs(f.stat().st_mtime - float(body.get("mtime") or 0)) > 0.01:
        return {"ok": False, "msg": "This file changed since you opened it (another agent or editor). Close and reopen to get the latest, then redo your change."}
    if rel.endswith(".json"):
        try:
            json.loads(text)
        except ValueError as e:
            return {"ok": False, "msg": f"Not saved: the JSON has an error ({e}). Fix it and save again."}
    if not text.strip():
        return {"ok": False, "msg": "Not saved: the file would be empty."}
    hist = AI_OPS / "logs" / "instruction-history"
    hist.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    if f.is_file():
        (hist / f"{rel.replace('/', '__')}.{stamp}").write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    with open(AI_OPS / "logs" / "instruction-changes.md", "a", encoding="utf-8") as fh:
        fh.write(f"- {time.strftime('%Y-%m-%d %H:%M')} McKay edited {rel} in Cutroom (step: {body.get('step', '')}); previous version in logs/instruction-history/\n")
    return {"ok": True, "msg": f"Saved {Path(rel).name}. It is used the next time the step runs (every project). The old version is backed up.",
            "mtime": f.stat().st_mtime}


def action(body):
    if body.get("action") == "save-instructions":
        return save_instructions(body)
    if body.get("action") == "set-engine":
        try:
            engines.set_engine(body.get("step", ""), body.get("engine", ""))
        except ValueError as e:
            return {"ok": False, "msg": str(e)}
        rec = engines.defaults()[body["step"]]["recommended"]
        lab = {"local": "Local AI", "claude": "Claude", "muse": "Muse"}.get(body["engine"], body["engine"])
        warn = ""
        if body["engine"] == "claude" and not claude_code():
            warn = " Claude Code is not installed yet, so this step will stop after the local part until it is."
        if body["engine"] == "muse":
            warn = " Starting a run with this step copies text to paste to Muse in chat; Muse fires it off and reviews overnight."
        return {"ok": True, "msg": f"{body['step']} will run with {lab}"
                                   + (" (recommended)." if body["engine"] == rec else ". Saved; stays after resets.") + warn}
    if body.get("action") == "reset-engines":
        engines.reset()
        return {"ok": True, "msg": "Every step is back to its recommended engine."}
    if body.get("action") == "restart-cutroom":
        if busy():
            return {"ok": False, "msg": "A step is running. Stop it or let it finish, then restart Cutroom."}
        subprocess.Popen([sys.executable, str(HERE / "restart_cutroom.py"), str(os.getpid())], cwd=str(HERE),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=NO_WINDOW | 0x00000008)
        return {"ok": True, "msg": "Restarting Cutroom. The page reloads in a few seconds."}
    if body.get("action") in ("save-directions", "test-directions"):
        return directions_action(body)
    if str(body.get("action", "")).startswith("learn-"):   # no project needed: learning is across projects
        return learn_action(body)
    if body.get("action") == "set-auto":   # no project needed: applies to every project
        cur = auto_steps()
        if body.get("reset"):
            cur = dict(AUTO_DEFAULT)
        elif body.get("step") in cur:
            cur[body["step"]] = bool(body.get("on"))
        else:
            return {"ok": False, "msg": "Unknown step."}
        AUTO_FILE.write_text(json.dumps(cur, indent=1) + "\n", encoding="utf-8")
        return {"ok": True, "auto_steps": cur,
                "msg": "Automatic steps back to the defaults." if body.get("reset") else
                       f"{body['step']}: {'runs automatically' if cur[body['step']] else 'only when you press its play button'}."}
    if body.get("action") == "download-model":   # no project needed
        m = next((m for m in models() if m["id"] == body.get("model")), None)
        if not m or not m.get("download"):
            return {"ok": False, "msg": "This model has no download source in cutroom.json."}
        if m["ready"]:
            return {"ok": True, "msg": f"{m['name']} is already downloaded."}
        # stop an earlier download of this model first (it may be the old single-connection version); the new one resumes
        ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*download_model.py*" + m["id"] + "*' } | "
              "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, creationflags=NO_WINDOW, timeout=60)
        time.sleep(2)
        subprocess.Popen([PYTHON, str(HERE / "download_model.py"), m["id"]], cwd=str(HERE), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW | NEW_GROUP)
        return {"ok": True, "msg": f"Downloading {m['name']} ({m.get('size_gb', 0):.1f} GB). The model list shows the progress."}
    if body.get("action") == "open-style-folder":   # no project needed
        r = style_examples(body.get("style", ""), body.get("orientation", "landscape"))
        if not r["ok"]:
            return r
        os.startfile(str(Path(r["folder"]) / body.get("orientation", "landscape")))
        return {"ok": True, "msg": "Opened the style folder."}
    name = body.get("project", "")
    project = PROJECTS_ROOT / name
    if not name or not project.is_dir():
        return {"ok": False, "msg": "Pick a project folder first."}
    (project / "_ai" / "logs").mkdir(parents=True, exist_ok=True)
    act = body.get("action")
    run = lock_info()
    if act in ("start", "run-step") and busy():
        who = run.get("project") if run else STATE["project"]
        return {"ok": False, "msg": f"A run is already going ({Path(str(who)).name}). One at a time."}
    if act == "start":
        tpl = CONFIG["templates"].get(body.get("template", ""), {})
        steps = body.get("steps") or tpl.get("steps") or STEP_CMDS
        d = progress.load(project) if (project / "_ai" / "progress.json").is_file() else {"stages": {}}
        fr = freshness(project)
        todo = [k for k in steps if d["stages"].get(k, {}).get("status") not in ("done", "skipped")
                or (fr.get(k) or {}).get("state") in REDO]
        if not todo and not body.get("from"):
            return {"ok": False, "msg": "Nothing to do: every step is done and up to date. Change a rule or setting, "
                                        "or use Re-run anyway on a step (↻ in the step list), to run it again."}
        if body.get("via") != "muse-paste" and muse_steps_for(todo):
            return muse_run_request(name, body, todo, "start")
        (project / "_ai" / "pause.flag").unlink(missing_ok=True)
        spawn(start_args(project, body), name, body.get("model"))
        return {"ok": True, "msg": f"Started: {', '.join(todo)}."}
    if act == "start-over":
        mode = body.get("mode")
        if busy():
            return {"ok": False, "msg": "Stop the current run first."}
        if mode == "redo-ai":
            keep = {"organize", "transcribe", "graphics-approval"}
            d = progress.load(project)
            gone = [k for k in list(d["stages"]) if k not in keep and k in STEP_CMDS + ["claude-review", "compare-edit"]]
            for k in gone:
                d["stages"].pop(k, None)
            d.pop("now", None)
            d["history"].append({"time": progress._now(), "by": "McKay", "text": "start over: AI steps reset (transcripts kept)"})
            progress.save(project, d)
            return {"ok": True, "msg": f"AI steps reset ({len(gone)}). Transcripts kept. Press Start."}
        if mode == "scratch-preview":
            pl = scratch_plan(project)
            gb = lambda b: f"{b / 1e9:.1f} GB" if b >= 1e8 else f"{b / 1e6:.0f} MB"
            return {"ok": True, "delete": [f"{p.relative_to(project)} ({gb(b)})" for p, b in pl["delete"]],
                    "move_back": [f"{a.relative_to(project)}" for a, _ in pl["move_back"]], "keep": pl["keep"],
                    "other_assets": len(pl["other_assets"])}
        if mode == "scratch":
            if any(j.get("status") in ("queued", "running") for j in changes_list(project)):
                return {"ok": False, "msg": "A change is still running on this video. Wait for it to finish."}
            return start_from_scratch(project)
        if mode == "reset-all":   # every step back to not started; all files stay
            d = progress.load(project)
            n = len(d["stages"])
            d["stages"] = {}
            d.pop("now", None)
            d["history"].append({"time": progress._now(), "by": "McKay", "text": f"Reset all: {n} steps back to not started (files kept)"})
            progress.save(project, d)
            return {"ok": True, "msg": f"All steps reset ({n}). Files are kept, so steps with saved work go quickly."}
        if mode == "fresh":
            ai = project / "_ai"
            if ai.is_dir():
                dest = project / f"_ai-old-{time.strftime('%Y%m%d-%H%M')}"
                ai.rename(dest)
                el = project / "Edit Log.md"
                if el.is_file():
                    el.rename(dest / "Edit Log.md")
                return {"ok": True, "msg": f"Started fresh. The old AI work is in {dest.name}; your footage was not touched."}
            return {"ok": True, "msg": "Already fresh."}
        return {"ok": False, "msg": "Unknown start-over mode."}
    if act in ("llm-load", "llm-unload"):
        if busy() and act == "llm-unload":
            return {"ok": False, "msg": "A run is using Qwen right now; Stop the run (or wait) instead."}
        env = model_env(dict(os.environ), body.get("model"))
        r = subprocess.run([PYTHON, str(AI_OPS / "scripts" / "llm_server.py"), "start" if act == "llm-load" else "stop"],
                           capture_output=True, text=True, timeout=600, creationflags=NO_WINDOW, env=env)
        up = llm_up()
        return {"ok": up if act == "llm-load" else not up,
                "msg": ("Qwen is loaded on the GPU." if up else "Qwen did not start; see AI-OPS\\logs\\llama-server.log.") if act == "llm-load"
                else ("Qwen unloaded; the GPU memory is free." if not up else "Qwen is still loaded.")}
    if act == "apply-lessons":
        ch = apply_lessons(project, body.get("comparison", ""), body.get("keys", []), body.get("rules", []))
        return {"ok": True, "msg": f"Saved {len(ch)} change(s) to your style profile. The next runs use them."}
    if act == "queue-add":
        tpl = CONFIG["templates"].get(body.get("template", ""), {})
        qsteps = body.get("steps") or tpl.get("steps") or STEP_CMDS
        if body.get("via") != "muse-paste" and muse_steps_for(qsteps):
            return muse_run_request(name, body, qsteps, "queue")
        with QLOCK:
            q = load_queue()
            q["items"].append({"id": int(time.time() * 1000), "project": name, "template": body.get("template", ""),
                               "model": body.get("model"), "go": bool(body.get("go")), "wait_graphics": False, "steps": body.get("steps"),
                               "status": "queued", "added": time.strftime("%Y-%m-%d %H:%M")})
            save_queue(q)
        return {"ok": True, "msg": f"Queued {name}. Graphics are auto-approved in the queue so it never waits overnight."}
    if act == "answer":
        progress.answer(project, body.get("question", ""), body.get("text", "").strip())
        redo = reset_stages(project, PLAN_DEPENDENT, "answer saved")
        return {"ok": True, "msg": "Answer saved." + (f" Continue redoes: {', '.join(redo)}." if redo else "")}
    if act == "set-video-style":
        style = body.get("style")
        if style not in VIDEO_STYLES:
            return {"ok": False, "msg": "Unknown video style."}
        (project / "_ai").mkdir(exist_ok=True)
        (project / "_ai" / "video-style.json").write_text(json.dumps({"style": style}, indent=2) + "\n", encoding="utf-8")
        progress.note(project, f"destination set to {style}", "McKay")
        look = graphics_look(project)
        extra = f" Graphics style follows it: {look['style']}." if look["style_is_default"] else ""
        return {"ok": True, "msg": f"Destination: {style}.{extra}"}
    if act == "asr-compare":   # transcription comparison (AI-OPS/scripts/asr_compare.py); uses the GPU
        if busy():
            return {"ok": False, "msg": "A step is running. Compare transcriptions when it is done."}
        files = body.get("files") or "Setup,Mic Test"
        log_f = project / "_ai" / "logs" / "asr-compare.log"
        env = dict(os.environ, HF_HOME=r"D:\AI\LLMs", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        subprocess.Popen([PYTHON, str(AI_OPS / "scripts" / "asr_compare.py"), str(project), "--files", files], cwd=str(AI_OPS),
                         stdin=subprocess.DEVNULL, stdout=open(log_f, "a", encoding="utf-8"), stderr=subprocess.STDOUT,
                         env=env, creationflags=NO_WINDOW | NEW_GROUP)
        return {"ok": True, "msg": f"Comparing transcriptions of {files}. Results: _ai/asr-compare/asr-compare.md"}
    if act == "review-save":
        area = body.get("area")
        if area not in LEARN.AREAS:
            return {"ok": False, "msg": "Unknown area."}
        rows = list(body.get("rows") or [])
        if body.get("general") is not None:
            rows.append({"key": "_general", "note": body.get("general") or "", "verdict": "", "chips": []})
        n = LEARN.upsert(name, area, rows)
        try:
            write_feedback_md(project)
        except Exception as e:
            log(f"Review Feedback.md not written: {e!r}")
        progress.event(project, f"Review ({LEARN.AREAS[area]['label']}): saved {n} feedback row(s)", "McKay")
        return {"ok": True, "msg": f"Saved {n} row(s). Press Learn when you're ready (it uses all new feedback, from every project)."}
    if act == "change-start":
        text = (body.get("text") or "").strip()
        if len(text) < 8:
            return {"ok": False, "msg": "Describe the change first (what, and roughly where in the video)."}
        if busy():
            return {"ok": False, "msg": "A pipeline step is running. Changes wait until it finishes (they use Resolve and the GPU too)."}
        if any(j.get("status") in ("queued", "running") for j in changes_list(project)):
            return {"ok": False, "msg": "Another change is still running for this video. Wait for it to finish."}
        if body.get("engine") == "copy":          # McKay pastes it into the Claude chat, then pastes the answer back
            import learn as LEARN_RUN
            prompt, fb = LEARN_RUN.build_prompt(area)
            prompt += "\n\nReply with the JSON only (one block), so McKay can paste it back into Cutroom."
            pid = time.strftime("%Y%m%d-%H%M%S") + "-" + area
            LEARN.PROPOSALS.mkdir(parents=True, exist_ok=True)
            LEARN.save_proposal({"id": pid, "area": area, "engine": "chat", "status": "waiting", "created": LEARN.NOW(),
                                 "prompt": prompt, "feedback_ids": [LEARN.fid(v["project"], area, v["key"]) for v in fb],
                                 "steps": [{"time": time.strftime("%H:%M:%S"), "text": "Waiting for you to paste Claude's answer"}]})
            return {"ok": True, "id": pid, "prompt": prompt,
                    "msg": f"Copied for Claude chat ({len(fb)} feedback rows). Paste it to Claude, then paste the answer back here."}
        engine = "claude" if body.get("engine") == "claude" else "local"
        if engine == "claude" and not claude_code():
            return {"ok": False, "msg": "Claude Code is not installed on this PC. Pick Local AI."}
        jid = changes_start(project, name, text, engine, body.get("model"))
        return {"ok": True, "msg": f"Change {jid} started: planning, then applying to the timeline open in Resolve."}
    if act == "change-undo":
        jid = str(body.get("id", ""))
        if not (project / "_ai" / "changes" / f"{jid}.json").is_file():
            return {"ok": False, "msg": "Unknown change."}
        changes_start(project, name, "", "", undo_id=jid)
        return {"ok": True, "msg": f"Undoing change {jid} (removes only what it added)."}
    if act == "toggle-graphic":
        f = project / "_ai" / "graphics-removed.json"
        rem = _removed_set(project); m = body.get("master", "")
        (rem.add if body.get("removed") else rem.discard)(m)
        f.write_text(json.dumps(sorted(rem), indent=1), encoding="utf-8")
        progress.note(project, ("removed graphic " if body.get("removed") else "kept graphic ") + Path(m).name, "McKay")
        return {"ok": True, "msg": ("Removed. " if body.get("removed") else "Kept. ") + "Takes effect on the next Build timeline."}
    if act == "continue-anyway":
        step = body.get("step", "")
        progress.finish(project, step, "done", "McKay", "continued anyway with the results that were saved")
        return {"ok": True, "msg": f"{step}: continuing with the saved results."}
    if act == "set-graphics-style":
        ids = [x["id"] for x in graphics_styles()]
        cur = graphics_look(project)
        style, orient = body.get("style") or cur["style"], body.get("orientation") or cur["orientation"]
        if style not in ids or orient not in ORIENTATIONS:
            return {"ok": False, "msg": "Unknown style or orientation."}
        (project / "_ai").mkdir(exist_ok=True)
        (project / "_ai" / "graphics-style.json").write_text(json.dumps(
            {"style": style, "orientation": orient, "set": time.strftime("%Y-%m-%d %H:%M")}, indent=2) + "\n", encoding="utf-8")
        progress.note(project, f"graphics style {style}, {orient}", "McKay")
        return {"ok": True, "msg": f"Graphics: {style}, {orient}."}

    if act == "save-notes":
        (project / "_ai").mkdir(exist_ok=True)
        (project / "_ai" / "mckay-notes.md").write_text(body.get("text", "").strip() + "\n", encoding="utf-8")
        progress.note(project, "instructions updated", "McKay")
        redo = reset_stages(project, PLAN_DEPENDENT, "instructions changed")
        return {"ok": True, "msg": "Instructions saved." + (f" Continue redoes: {', '.join(redo)}." if redo else " They are read at the project-plan step.")}
    if act in ("keep-cut", "cut-range"):
        import cutlist
        why = body.get("why") or ("McKay kept it in Cutroom" if act == "keep-cut" else "McKay cut it in Cutroom")
        res = cutlist.edit_keep(project, body["file"], float(body["start"]), float(body["end"]),
                                "keep" if act == "keep-cut" else "cut", why)
        redo = reset_stages(project, CUT_DEPENDENT, "cut list edited")
        return {"ok": True, "msg": res + (f". Continue redoes: {', '.join(redo)}." if redo else "")}
    if act in ("raw-fresh", "raw-open", "ai-fresh", "aicut-fresh", "aicut-open", "compare", "timelines") and resolve_busy():
        return {"ok": False, "msg": resolve_busy()}
    if act in ("raw-fresh", "raw-open"):
        args = [RES_SCRIPTS / "raw_build.py", project] + (["--open-latest"] if act == "raw-open" else [])
        rc, lines = run_script(args)
        progress.note(project, ("opened" if act == "raw-open" else "built") + " the raw timeline: " + (lines[-1] if lines else ""), "McKay")
        return {"ok": rc == 0, "msg": lines[-1] if lines else f"exit {rc}"}
    if act == "aicut-fresh":
        if not (project / "_ai" / "cut-list.json").is_file():
            return {"ok": False, "msg": "No AI cut list yet. Run step 1 first."}
        rc, lines = run_script([RES_SCRIPTS / "resolve_build.py", project, "--go", "--fresh", "--open", "--aroll-only"])
        msg = next((l for l in reversed(lines) if l.startswith(("Opened", "Built"))), lines[-1] if lines else f"exit {rc}")
        progress.note(project, "built the AI's A-roll cut in Resolve: " + msg, "McKay")
        return {"ok": rc == 0, "msg": msg}
    if act == "aicut-open":
        rc, lines = run_script([RES_SCRIPTS / "open_in_resolve.py", project, "--aroll-cut"], timeout=240)
        return {"ok": rc == 0, "msg": lines[-1] if lines else f"exit {rc}"}
    if act == "ai-fresh":
        if not (project / "_ai" / "cut-list.json").is_file():
            return {"ok": False, "msg": "No AI cut list yet. Run 'AI proposal only' (or a full edit) first."}
        rc, lines = run_script([AIOPS, "resolve-build", project, "--agent", "McKay", "--go", "--fresh", "--open"])
        return {"ok": rc == 0, "msg": next((l for l in reversed(lines) if l.startswith(("Opened", "Built"))), lines[-1] if lines else f"exit {rc}")}
    if act == "timelines":
        rc, lines = run_script([RES_SCRIPTS / "list_timelines.py", project], timeout=120)
        try:
            return {"ok": True, "msg": "", **json.loads(lines[-1])}
        except Exception:
            return {"ok": False, "msg": (lines[-1] if lines else "Resolve did not answer") + " (is Resolve open?)"}
    if act == "carry":
        f, t = body.get("from", ""), body.get("to", "")
        if not f or not t or f == t:
            return {"ok": False, "msg": "Pick the timeline that has the b-roll and graphics, and your edited timeline (two different ones)."}
        rc, lines = run_script([RES_SCRIPTS / "carry_to_edit.py", project, "--from", f, "--to", t], timeout=900)
        if rc == 0:
            progress.note(project, f"carried b-roll/graphics from '{f}' to '{t}': {lines[-1] if lines else ''}", "McKay")
        return {"ok": rc == 0, "msg": lines[-1] if lines else f"exit {rc}"}
    if act == "compare":
        tl = body.get("timeline", "")
        rc, lines = run_script([AIOPS, "compare-edit", project, "--timeline", tl, "--agent", "McKay"], timeout=300)
        return {"ok": rc == 0, "msg": lines[-1] if lines else f"exit {rc}"}
    if act == "set-resolve-project":
        nm = (body.get("name") or "").strip()
        f = project / "_ai" / "resolve-project.json"
        (project / "_ai").mkdir(exist_ok=True)
        if not nm:
            f.unlink(missing_ok=True)
            return {"ok": True, "msg": "This folder now uses its default Resolve project name."}
        f.write_text(json.dumps({"name": nm, "set": time.strftime("%Y-%m-%d %H:%M")}), encoding="utf-8")
        RS_CACHE.clear()
        progress.note(project, f"Resolve project for this folder: {nm}", "McKay")
        return {"ok": True, "msg": f"This folder now uses the Resolve project '{nm}'. Timelines are made and opened there."}
    if act == "open-resolve":
        try:
            rc, lines = run_script([RES_SCRIPTS / "open_in_resolve.py", project], timeout=240)
        except subprocess.TimeoutExpired:
            rc, lines = 1, ["Resolve did not answer within 4 minutes. Is a dialog open in Resolve?"]
        msg = lines[-1] if lines else f"exit {rc}"
        log(f"open-resolve {name}: rc={rc} {msg}")
        if rc != 0 and len(lines) > 1:
            log("  " + " | ".join(lines[-8:]))
        progress.note(project, ("opened the AI build in Resolve: " if rc == 0 else "could not open the AI build in Resolve: ") + msg, "McKay")
        return {"ok": rc == 0, "msg": msg}
    if act == "approve-graphics":
        p = project / "_ai" / "graphics-plan.json"
        plan = json.loads(p.read_text(encoding="utf-8"))
        keep = set(body.get("keep", []))
        n = 0
        for pi, prod in enumerate(plan.get("products", [])):
            for fi, fact in enumerate(prod.get("facts", [])):
                g = fact.get("graphic")
                if g:
                    g["approved"] = f"{pi}.{fi}" in keep
                    n += g["approved"]
        plan["status"] = "approved by McKay"
        p.write_text(json.dumps(plan, indent=2), encoding="utf-8")
        progress.finish(project, "graphics-approval", "done", "McKay", f"approved {n} graphics in Cutroom")
        return {"ok": True, "msg": f"Approved {n} graphics. Press Continue to render them."}
    if act == "claude-prompt":
        tpl = CLAUDE_PROMPTS.get(body.get("step", ""), "")
        text = tpl.format(project=str(project), log=export_text(project)[-12000:])
        return {"ok": True, "msg": "Copied. Paste it into Claude.", "text": text}
    if act == "run-step":
        step = body.get("step")
        if step not in STEP_CMDS and step not in _aiops_steps():
            return {"ok": False, "msg": f"'{step}' is not a pipeline step, so it can't be run on its own (it is done in Resolve or by you)."}
        if body.get("via") != "muse-paste" and engines.engine(step) == "muse":
            return muse_run_request(name, body, [step], "run-step")
        args = ["edit", str(project), "--agent", "McKay", "--steps", step, "--from", step]
        if body.get("go"):
            args.append("--go")
        return {"ok": True, "msg": f"Running {step} (pid {spawn(args, name, body.get('model'))})."}
    if act == "pause":
        (project / "_ai" / "pause.flag").write_text("pause", encoding="utf-8")
        progress.note(project, "pause requested: the run stops after the current step", "McKay")
        return {"ok": True, "msg": "Will pause after the current step finishes."}
    if act == "stop":
        with QLOCK:
            q = load_queue()
            if q.get("auto", True) and any(it["status"] == "queued" for it in q["items"]):
                q["auto"] = False
                save_queue(q)
        if run and Path(str(run.get("project", ""))).name != name:
            return {"ok": False, "msg": f"The active run is {Path(str(run.get('project'))).name}, not this project. Open that one to stop it."}
        pids = set()
        if run:
            pids.add(run.get("pid"))
        if STATE["proc"] and STATE["proc"].poll() is None:
            pids.add(STATE["proc"].pid)
        for pid in filter(None, pids):
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)
        subprocess.run([PYTHON, str(AI_OPS / "scripts" / "llm_server.py"), "stop"], capture_output=True,
                       creationflags=NO_WINDOW, timeout=120)
        LOCK.unlink(missing_ok=True)
        d = progress.load(project)
        now = d.pop("now", None)
        if now:
            d["stages"].setdefault(now["stage"], {}).update(
                status="failed", note=f"stopped by McKay after {progress.fmt_secs(now.get('elapsed'))}")
        d["history"].append({"time": progress._now(), "by": "McKay", "text": "stopped the run; Qwen unloaded"})
        progress.save(project, d)
        return {"ok": True, "msg": "Stopped. Qwen unloaded. The queue is paused; press Continue or turn the queue back on."}
    if act == "preview":   # 2026-12-18: run the out-of-date steps on a stretch only, as a new Resolve timeline
        if busy():
            return {"ok": False, "msg": "A run is going. Preview when it is done."}
        try:
            a, b = float(body.get("start")), float(body.get("end"))
        except (TypeError, ValueError):
            return {"ok": False, "msg": "Give the stretch as start and end, like 2:00-3:30."}
        if not 5 <= b - a <= 900:
            return {"ok": False, "msg": "Pick a stretch between 5 seconds and 15 minutes."}
        if not (project / "_ai" / "cut-list.json").is_file():
            return {"ok": False, "msg": "The preview needs a cut list first: run the steps once."}
        args = [str(AI_OPS / "scripts" / "preview_run.py"), str(project), str(a), str(b)]
        if body.get("steps"):
            args += ["--steps", ",".join(body["steps"])]
        env = model_env(dict(os.environ), body.get("model"))
        proc = subprocess.Popen([PYTHON, *args], cwd=str(AI_OPS), stdin=subprocess.DEVNULL, env=env,
                                stdout=open(project / "_ai" / "logs" / "preview.log", "a", encoding="utf-8"),
                                stderr=subprocess.STDOUT, creationflags=NO_WINDOW | NEW_GROUP)
        STATE.update(proc=proc, project=name, cmd="preview", started=time.time())
        log(f"preview pid {proc.pid}: {a}-{b}")
        return {"ok": True, "msg": "Preview started. It shows up as a new timeline in Resolve when it is done."}
    if act in ("rerun-anyway", "keep-as-is", "clear-flags"):   # 2026-12-18: overrides of the up-to-date check
        import fingerprint
        step = body.get("step")
        if step not in fingerprint.STEPS:
            return {"ok": False, "msg": f"{step} has no up-to-date check."}
        if act == "clear-flags":
            fingerprint.set_flag(project, step, "force", False)
        else:
            fingerprint.set_flag(project, step, "force" if act == "rerun-anyway" else "keep")
        _FRESH.pop(str(project), None)
        progress.note(project, {"rerun-anyway": f"{step}: re-run on the next Continue (and the steps after it)",
                                "keep-as-is": f"{step}: kept as is; Continue won't re-run it even when it is out of date",
                                "clear-flags": f"{step}: back to automatic (re-runs only when something it uses changed)"}[act], "McKay")
        return {"ok": True, "msg": {"rerun-anyway": "It re-runs on the next Continue, with the steps after it.",
                                    "keep-as-is": "Kept as is. Continue won't re-run it, even when it's out of date.",
                                    "clear-flags": "Back to automatic."}[act]}
    if act in ("skip", "reset", "done"):
        step = body.get("step")
        if act == "skip":
            progress.finish(project, step, "skipped", "McKay", "skipped by McKay")
        elif act == "done":
            progress.finish(project, step, "done", "McKay", "marked done by McKay")
            try:   # what's there now counts as up to date
                import fingerprint; fingerprint.record(project, step)
            except Exception:
                pass
        else:
            d = progress.load(project)
            d["stages"].pop(step, None)
            d["history"].append({"time": progress._now(), "by": "McKay", "text": f"reset {step}"})
            progress.save(project, d)
        return {"ok": True, "msg": f"{step}: {act}"}
    if act == "open-folder":
        os.startfile(str(project))
        return {"ok": True, "msg": "Opened the folder."}
    if act == "clear-questions":
        d = progress.load(project)
        d["questions"] = []
        progress.save(project, d)
        return {"ok": True, "msg": "Questions cleared."}
    return {"ok": False, "msg": "Unknown action."}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path == "/":
                return self.send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
            if u.path == "/icon.png":
                return self.send(200, (HERE / "cutroom.png").read_bytes(), "image/png")
            if u.path == "/api/projects":
                return self.send(200, {"projects": list_projects(), "templates": CONFIG["templates"], "models": models(),
                                       "auto_steps": auto_steps(), "auto_default": AUTO_DEFAULT,
                                       "destinations": VIDEO_STYLES, "styles": graphics_styles()})
            if u.path == "/api/changes":
                name = q.get("project", [""])[0]
                return self.send(200, {"changes": changes_list(PROJECTS_ROOT / name), "claude_code": bool(claude_code())})
            if u.path == "/api/gallery":
                return self.send(200, graphics_gallery(PROJECTS_ROOT / q.get("project", [""])[0]))
            if u.path == "/api/graphic-preview":
                data = graphic_preview(PROJECTS_ROOT / q.get("project", [""])[0], q.get("master", [""])[0])
                return self.send(200, data, "image/png") if data else self.send(404, {"ok": False, "msg": "no preview"})
            if u.path == "/api/resolve-plan":
                name = q.get("project", [""])[0]
                return self.send(200, resolve_plan(PROJECTS_ROOT / name, name))
            if u.path == "/api/style-examples":
                return self.send(200, style_examples(q.get("style", [""])[0], q.get("orientation", ["landscape"])[0]))
            if u.path == "/api/style-image":
                g = lambda k: q.get(k, [""])[0]
                r = style_examples(g("style"), g("orientation"))
                if not r["ok"] or g("name") not in r["images"]:   # only names listed in that folder: no path tricks
                    return self.send(404, {"ok": False, "msg": "not found"})
                return self.send(200, (STYLES_ROOT / g("style") / g("orientation") / g("name")).read_bytes(), "image/png")
            if u.path == "/api/queue":
                qd = load_queue()
                t = 0
                for it in qd["items"]:
                    if it["status"] in ("queued", "running"):
                        try:
                            tpl = CONFIG["templates"].get(it.get("template", ""), {})
                            t += estimate(PROJECTS_ROOT / it["project"], tpl.get("steps"))["left"]
                        except Exception:
                            pass
                        it["eta_seconds"] = t
                return self.send(200, qd)
            if u.path == "/api/preflight":
                return self.send(200, preflight(q.get("project", [""])[0], {k: v[0] for k, v in q.items()}))
            if u.path == "/api/estimate":
                name = q.get("project", [""])[0]
                tpl = CONFIG["templates"].get(q.get("template", [""])[0], {})
                return self.send(200, estimate(PROJECTS_ROOT / name, tpl.get("steps")))
            if u.path == "/api/compare":
                name = q.get("project", [""])[0]
                which = q.get("timeline", [""])[0]
                lst = comparisons(PROJECTS_ROOT / name)
                which = which or (lst[0] if lst else "")
                f = PROJECTS_ROOT / name / "_ai" / "compare" / f"{which}.json"
                return self.send(200, {"list": lst, "result": json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None})
            if u.path == "/api/resolve":
                return self.send(200, resolve_status(q.get("project", [""])[0]))
            if u.path == "/api/lessons":
                name = q.get("project", [""])[0]
                which = q.get("timeline", [""])[0] or (comparisons(PROJECTS_ROOT / name) or [""])[0]
                return self.send(200, {**lessons(PROJECTS_ROOT / name, which), "comparison": which})
            if u.path == "/api/cutlist":
                return self.send(200, cut_review(PROJECTS_ROOT / q.get("project", [""])[0]))
            if u.path == "/api/version":
                g = lambda k: q.get(k, [""])[0]
                data = audio_version(PROJECTS_ROOT / g("project"), g("cmp"), g("file"), float(g("start")), float(g("end")), g("who"))
                return self.send(200, data, "audio/wav")
            if u.path == "/api/review":
                g = lambda k: q.get(k, [""])[0]
                return self.send(200, review(PROJECTS_ROOT / g("project"), g("area") or "cuts"))
            if u.path == "/api/review-audio":
                g = lambda k: q.get(k, [""])[0]
                return self.send(200, review_audio(PROJECTS_ROOT / g("project"), g("file"), float(g("start")), float(g("end")),
                                                   g("edited") == "1", g("segs") or None), "audio/wav")
            if u.path == "/api/review-tlaudio":
                g = lambda k: q.get(k, [""])[0]
                data = review_tl_audio(PROJECTS_ROOT / g("project"), float(g("a") or 0), float(g("b") or 0))
                return self.send(200 if data else 404, data or b"", "audio/wav")
            if u.path == "/api/review-frame":
                g = lambda k: q.get(k, [""])[0]
                data = review_frame(PROJECTS_ROOT / g("project"), clip=g("clip") or None, t=float(g("t") or 0),
                                    tl=float(g("tl")) if g("tl") else None, overlay=g("overlay") or None,
                                    width=int(g("w") or 640))
                return self.send(200 if data else 404, data or b"", "image/jpeg")
            if u.path == "/api/learn":
                return self.send(200, learn_list())
            if u.path == "/api/audio":
                g = lambda k: q.get(k, [""])[0]
                data = audio_clip(PROJECTS_ROOT / g("project"), g("file"), float(g("start")), float(g("end")), g("mode"))
                return self.send(200, data, "audio/wav")
            if u.path == "/api/graphics":
                return self.send(200, graphics(PROJECTS_ROOT / q.get("project", [""])[0]))
            if u.path == "/api/export":
                name = q.get("project", [""])[0]
                data = export_text(PROJECTS_ROOT / name).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="cutroom-log - {name}.txt"')
                self.end_headers()
                self.wfile.write(data)
                return
            if u.path == "/api/engines":
                return self.send(200, {"steps": engines.table(), "claude_code": claude_code(), "muse_heartbeat_age": muse_heartbeat_age()})
            if u.path == "/api/directions":
                return self.send(200, directions_panel(q.get("step", [""])[0], q.get("project", [""])[0]))
            if u.path == "/api/step-code":
                rel, _ = step_code_path(q.get("step", [""])[0])
                if not rel or not (AI_OPS / rel).is_file():
                    return self.send(404, {"error": "no code for this step"})
                return self.send(200, {"path": rel, "text": (AI_OPS / rel).read_text(encoding="utf-8", errors="replace")})
            if u.path == "/api/directions-test":
                f = DIR_TESTS / (Path(q.get("id", [""])[0]).name + ".json")
                return self.send(200, json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {"status": "missing"})
            if u.path == "/api/instructions":
                return self.send(200, step_instructions(q.get("step", [""])[0]))
            if u.path == "/api/state":
                return self.send(200, project_state(q.get("project", [""])[0]))
        except Exception as e:
            log(f"GET error {e!r}")
            return self.send(500, {"error": repr(e)})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if self.headers.get("Origin") not in (None, f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return self.send(403, {"ok": False, "msg": "forbidden"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            if urlparse(self.path).path == "/api/queue":
                with QLOCK:
                    q = load_queue()
                    op, iid = body.get("op"), body.get("id")
                    items = q["items"]
                    idx = next((i for i, it in enumerate(items) if it["id"] == iid), None)
                    if op == "remove" and idx is not None and items[idx]["status"] != "running":
                        items.pop(idx)
                    elif op in ("up", "down") and idx is not None:
                        j = idx - 1 if op == "up" else idx + 1
                        if 0 <= j < len(items):
                            items[idx], items[j] = items[j], items[idx]
                    elif op == "requeue" and idx is not None:
                        items[idx]["status"] = "queued"
                    elif op == "clear-finished":
                        q["items"] = [it for it in items if it["status"] in ("queued", "running")]
                    elif op == "auto":
                        q["auto"] = bool(body.get("value"))
                    save_queue(q)
                return self.send(200, {"ok": True, "queue": q})
            res = action(body)
            log_action(body, res)
            return self.send(200, res)
        except Exception as e:
            log(f"POST error {e!r}")
            return self.send(500, {"ok": False, "msg": repr(e)})



# Edit Log: every Cutroom action McKay takes on a project (McKay 2026-12-16). Actions that already write their own
# Edit Log line are skipped here; read-only lookups are not logged.
ACTION_WORDS = {
    "start": "pressed Start", "start-over": "pressed Start over", "run-step": "pressed play on a step",
    "stop": "pressed Stop", "done": "marked a step done", "keep-cut": "kept a cut", "cut": "cut a section",
    "answer": "answered a question", "clear-questions": "cleared the questions", "apply-lessons": "applied lessons",
    "queue-add": "added the project to the queue", "open-folder": "opened a folder", "raw-open": "opened the raw timeline",
    "raw-fresh": None, "aicut-open": "opened the AI cut", "ai-fresh": "rebuilt the AI timeline",
    "change-start": "asked for a change", "change-undo": "undid a change", "claude-prompt": "copied a prompt for Claude",
    "llm-load": "loaded the local AI", "llm-unload": "unloaded the local AI",
}
QUIET_ACTIONS = {"timelines", "compare", "open-style-folder", "restart-cutroom", "set-engine", "reset-engines"}
ALREADY_NOTED = {"review-save", "aicut-fresh", "approve-graphics", "carry", "continue-anyway", "open-resolve", "pause", "raw-fresh",
                 "save-notes", "set-graphics-style", "set-resolve-project", "set-video-style", "skip", "toggle-graphic"}


def log_action(body, res):
    try:
        act, name = body.get("action"), body.get("project", "")
        if not act or not name or act in QUIET_ACTIONS or act in ALREADY_NOTED or not (PROJECTS_ROOT / name).is_dir():
            return
        words = ACTION_WORDS.get(act) or f"used {act}"
        if body.get("via") == "muse-paste":
            words = "Muse started it from McKay's paste (" + words + ")"
        extra = [f"{k}: {str(v)[:200]}" for k, v in body.items() if k not in ("action", "project") and v not in ("", None)]
        ok = isinstance(res, dict) and res.get("ok", True)
        msg = (res or {}).get("msg", "") if isinstance(res, dict) else ""
        progress.event(PROJECTS_ROOT / name, f"Cutroom: {words}" + ("" if ok else " (refused)") + (f". {msg}" if msg else ""),
                       "McKay", detail=extra or None)
    except Exception as e:
        log(f"log_action failed: {e!r}")



# ---------- Start over from scratch (McKay 2026-12-16) ----------
# Deletes the AI's work (_ai, Assets/graphics) so every step runs again from zero. Footage (A-Roll, B-Roll), Product Info,
# Thumbs, exports and Resolve projects are never touched. McKay's inputs that older Organize runs filed into _ai or
# Assets go back: Amazon product .md files to Product Info, images to the project folder (Organize files them again). Kept in the new _ai:
# his notes (mckay-notes.md) and his Destination / Style / Orientation choices.
SCRATCH_KEEP = ("mckay-notes.md", "video-style.json", "graphics-style.json")


def _folder_size(p):
    try:
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else (p.stat().st_size if p.is_file() else 0)
    except OSError:
        return 0


def scratch_plan(project):
    """What Start over from scratch would do: {delete: [(path, bytes)], move_back: [(from, to)], keep: [...], note}."""
    ai, assets = project / "_ai", project / "Assets"
    move_back = []
    try:
        man = json.loads((ai / "organize-manifest.json").read_text(encoding="utf-8"))
        for it in man.get("plan", []):
            dest = str(it.get("destination") or "").replace("\\", "/")
            if it.get("action") == "move" and (dest.startswith("_ai/") or dest.startswith("Assets/")):
                src = project / dest
                if src.is_file():   # product files go to Product Info (their home since 2026-12-16), anything else back to the root
                    move_back.append((src, project / "Product Info" / it["file"] if it.get("rule") == "amazon-product-md"
                                      else project / it["file"]))
    except (OSError, ValueError):
        pass
    have = {a for a, _ in move_back}
    if (ai / "products").is_dir():   # product files placed there by hand
        move_back += [(f, project / "Product Info" / f.name) for f in (ai / "products").glob("*.md") if f not in have]
    have = {a for a, _ in move_back}
    other_assets = [f for f in assets.rglob("*") if f.is_file() and "graphics" not in f.relative_to(assets).parts[:1]
                    and f not in have] if assets.is_dir() else []
    delete = []
    if ai.is_dir():
        delete.append((ai, _folder_size(ai)))
    if assets.is_dir():
        if other_assets:   # something of his besides the AI's graphics: keep Assets, delete only Assets/graphics
            if (assets / "graphics").is_dir():
                delete.append((assets / "graphics", _folder_size(assets / "graphics")))
        else:
            delete.append((assets, _folder_size(assets)))
    keep = [k for k in SCRATCH_KEEP if (ai / k).is_file()]
    return {"delete": delete, "move_back": move_back, "keep": keep, "other_assets": other_assets}


def _recycle(path):
    """Send a file or folder to the Recycle Bin (Windows permanently deletes it when it is too big for the bin)."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                        ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                        ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
        op = SHFILEOPSTRUCTW(None, 3, str(path) + "\0", None, 0x40 | 0x10 | 0x04 | 0x400, False, None, None)
        if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.fAnyOperationsAborted and not path.exists():
            return "Recycle Bin"
    import shutil
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()
    return "deleted"


def start_from_scratch(project):
    plan = scratch_plan(project)
    ai = project / "_ai"
    kept = {k: (ai / k).read_bytes() for k in plan["keep"]}
    moved = 0
    for src, dst in plan["move_back"]:
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            src.replace(dst); moved += 1
    where = [f"{p.relative_to(project)} ({_recycle(p)})" for p, _ in plan["delete"] if p.exists()]
    ai.mkdir(exist_ok=True)
    for k, b in kept.items():
        (ai / k).write_bytes(b)
    progress.event(project, "Started over from scratch: removed " + (", ".join(where) or "nothing") +
                   f"; moved {moved} of your files back to the project folder; kept " + (", ".join(plan["keep"]) or "no settings"),
                   "McKay")
    return {"ok": True, "msg": f"Started over. Removed {', '.join(where) or 'nothing'}. "
                               f"{moved} of your files moved back for Organize. Footage untouched. Press Start."}



# ---------- Review & learn (McKay 2026-12-16) ----------
# The Review page shows the AI's decisions per area (cuts / b-roll / graphics) with its reasons; McKay marks them
# good or bad with reason chips and notes. Rows he already changed in his own Resolve edit (compare-edit) arrive
# pre-filled. Saved to AI-OPS/learning (all projects). Learn proposes instruction edits + examples; he approves;
# Test re-runs the step in a sandbox and scores it against his rows. Code: AI-OPS/scripts/learning.py, learn.py,
# learn_test.py.
import hashlib as _hl
from urllib.parse import quote
import learning as LEARN  # noqa: E402  (AI-OPS/scripts is on sys.path)

_FPS_CACHE = {}


def _fps(path):
    if path not in _FPS_CACHE:
        r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                            "-of", "csv=p=0", str(path)], capture_output=True, text=True, creationflags=NO_WINDOW)
        try:
            a, b = r.stdout.strip().split("/"); _FPS_CACHE[path] = float(a) / float(b)
        except ValueError:
            _FPS_CACHE[path] = 30.0
    return _FPS_CACHE[path]


def _latest_compare(project):
    lst = comparisons(project)
    return (json.loads((Path(project) / "_ai" / "compare" / f"{lst[0]}.json").read_text(encoding="utf-8")), lst[0]) if lst else (None, None)


def cut_paragraphs(items):
    """Paragraph number per sentence, like reading a book (McKay 2026-12-17): a new paragraph at a new file, after a
    pause of 0.9 s once the paragraph has 25+ words, or at 70 words. Same rule in cutlist.py (Cut Review.md)."""
    para, n, words, prev = [], -1, 0, None
    for it in items:
        w = len(it["original"].split())
        gap = it["start"] - prev["end"] if prev and prev["file"] == it["file"] else 99
        if prev is None or prev["file"] != it["file"] or (gap >= 0.9 and words >= 25) or words + w > 70:
            n += 1; words = 0
        para.append(n); words += w; prev = it
    return para


def review_cuts(project):
    rv = _jload(project / "_ai" / "cut-review.json")
    if not rv:
        return {"items": [], "msg": "No cut review yet. Run Cut list again (it now writes the review)."}
    cmp, cmp_name = _latest_compare(project)
    spans = (cmp or {}).get("spans", [])
    items = []
    for it in rv["items"]:
        pieces = [{**p, "should": ""} for p in it["removed"]]
        pre = []
        for s in spans:
            if s.get("source_file", "").replace("\\", "/") != it["file"] or s["end"] < it["start"] or s["start"] > it["end"]:
                continue
            if s["type"] == "ai_overcut":       # he kept words the AI cut
                hit = next((p for p in pieces if p["start"] - 0.2 <= s["start"] <= p["end"] + 0.2), None)
                if hit:
                    hit["should"] = "keep"
                else:
                    pieces.append({"words": s["words"], "start": s["start"], "end": s["end"], "reason": "trimmed by the AI", "should": "keep"})
                pre.append("You kept words the AI cut")
            elif s["type"] == "ai_missed":      # he cut words the AI kept
                pieces.append({"words": s["words"], "start": s["start"], "end": s["end"], "reason": "the AI kept this", "should": "cut"})
                pre.append("You cut words the AI kept")
        items.append({**it, "pieces": pieces, "prefill": sorted(set(pre)), "changed": bool(it["removed"] or it["notes"] or pre)})
    for it, n in zip(items, cut_paragraphs(items)):
        it["para"] = n
    cut = _jload(project / "_ai" / "cut-list.json") or {}
    keeps = {f["source_file"].replace("\\", "/"): [[k["start"], k["end"]] for k in f["keep_ranges"]] for f in cut.get("files", [])}
    return {"items": items, "compare": cmp_name, "made": rv.get("made"), "keeps": keeps}


def review_broll(project):
    plan = _jload(project / "_ai" / "broll-plan.json")
    if not plan:
        return {"items": [], "msg": "No b-roll plan yet."}
    lines = plan.get("lines") or []
    items = []
    for it in plan["items"]:
        said = " ".join(l["text"] for l in lines if l["end"] > it["tl_start"] and l["start"] < it["tl_end"])[:240]
        items.append({"key": f"{it['tl_start']:.1f}", "tl_start": it["tl_start"], "tl_end": it["tl_end"], "clip": it["clip"],
                      "src_start": it["src_start"], "product": it.get("on_screen") or it.get("product") or "",
                      "why": it.get("why", ""), "desc": it.get("desc", ""), "said": said,
                      "frame": f"clip={quote(it['clip'])}&t={it['src_start'] + (it['tl_end'] - it['tl_start']) / 2:.2f}"})
    return {"items": items}


def _graphic_texts(project):
    out = {}
    for g in (_jload(project / "_ai" / "graphics-rendered.json") or {}).get("graphics", []):
        f = g.get("fields") or {}
        txt = " / ".join(str(v) if not isinstance(v, list) else ", ".join(" ".join(map(str, x)) if isinstance(x, list) else str(x) for x in v)
                         for v in f.values() if v)
        out[g["name"]] = {"element": g.get("element", ""), "text": txt, "product": g.get("product", "")}
    for c in (_jload(project / "_ai" / "broll-graphics.json") or {}).get("cards", []):
        name = Path(c.get("master", "")).name.replace(".master.mov", "")
        card = c.get("card") or {}
        txt = " / ".join(str(v) if not isinstance(v, list) else ", ".join(" ".join(map(str, x)) if isinstance(x, list) else str(x) for x in v)
                         for k, v in card.items() if v and k not in ("fact", "facts", "headline"))
        out[name] = {"element": c.get("element", ""), "text": txt or card.get("headline", ""), "product": c.get("product", "")}
    return out


def review_graphics(project):
    man = _jload(project / "_ai" / "build-manifest.json")
    if not man:
        return {"items": [], "msg": "No timeline built yet."}
    texts = _graphic_texts(project)
    cmp, cmp_name = _latest_compare(project)
    g = (cmp or {}).get("graphics") or {}
    deleted, moved = set(g.get("deleted") or []), {m["file"] for m in g.get("moved") or []}
    lines = (_jload(project / "_ai" / "broll-plan.json") or {}).get("lines") or []   # what he says, timeline times
    items = []
    for gr in man.get("graphics", []):
        f = gr["file"]
        name = next((n for n in sorted(texts, key=len, reverse=True) if f.startswith(n + "_")), None)
        info = texts.get(name, {"element": gr.get("kind", ""), "text": f, "product": ""})
        t = gr["record"] / 30.0
        pre = (["You deleted it"] if f in deleted else []) + (["You moved it"] if f in moved else [])
        hold = 6.0
        try:
            hold = int(f.rsplit("_", 1)[1].split(".")[0]) / 30.0   # placed files end in _<frames>.mov
        except (ValueError, IndexError):
            pass
        said = " ".join(l["text"] for l in lines if l["end"] > t - 0.5 and l["start"] < t + hold)[:300]
        items.append({"key": name or f, "file": f, "t": round(t, 2), "hold": round(hold, 1), "said": said,
                      "kind": gr.get("kind", ""), "corner": gr.get("corner", ""),
                      "element": info["element"], "text": info["text"], "product": info["product"], "prefill": pre,
                      "frame": f"tl={t + 1.0:.2f}&overlay={quote(f)}"})
    return {"items": items, "compare": cmp_name}


def _jload(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def review(project, area):
    d = {"cuts": review_cuts, "broll": review_broll, "graphics": review_graphics}[area](project)
    saved = LEARN.project_feedback(project.name, area)
    for it in d["items"]:
        s = saved.get(it["key"])
        if s:
            it["saved"] = {k: s.get(k) for k in ("verdict", "chips", "note", "pieces", "applied")}
    gen = saved.get("_general")
    d["general"] = gen.get("note", "") if gen else ""
    return d


def review_audio(project, file, a, b, edited, segs=None):
    """The lines as recorded, or as edited (the cut list's keep ranges inside them), as WAV. `segs` ("s-e,s-e") are
    the exact pieces to play: the Review page sends them so McKay's own marks (keep / cut) are heard too."""
    src = Path(project) / file
    a0, b0 = max(0.0, a - 0.3), b + 0.4
    if segs:
        try:
            segs = [(float(x), float(y)) for x, y in (p.split("-") for p in segs.split(",")[:400])]
            segs = [(max(a0 - 1, x), min(b0 + 1, y)) for x, y in segs if y - x > 0.02] or [(a0, a0 + 0.05)]
            a0, b0 = min(x for x, _ in segs), max(y for _, y in segs)
        except ValueError:
            segs = None
    if segs:
        pass
    elif not edited:
        segs = [(a0, b0)]
    else:
        cut = _jload(Path(project) / "_ai" / "cut-list.json") or {}
        f = next((x for x in cut.get("files", []) if x["source_file"].replace("\\", "/") == file.replace("\\", "/")), None)
        segs = [(max(a0, k["start"]), min(b0, k["end"])) for k in (f or {}).get("keep_ranges", []) if k["end"] > a0 and k["start"] < b0]
        segs = [(x, y) for x, y in segs if y - x > 0.03] or [(a0, a0 + 0.05)]
    cmd = [FFMPEG, "-v", "error", "-ss", f"{max(0, a0 - 1):.3f}", "-t", f"{b0 - a0 + 1.5:.3f}", "-i", str(src)]
    off = max(0, a0 - 1)
    fc = "".join(f"[0:a]atrim={x - off:.3f}:{y - off:.3f},asetpts=PTS-STARTPTS[s{i}];" for i, (x, y) in enumerate(segs)) + \
        "".join(f"[s{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=0:a=1[o]"
    cmd += ["-filter_complex", fc, "-map", "[o]", "-ac", "1", "-ar", "24000", "-f", "wav", "-"]
    return subprocess.run(cmd, capture_output=True, timeout=60, creationflags=NO_WINDOW).stdout


def review_tl_audio(project, a, b):
    """WAV of what is heard on the AI's timeline between timeline seconds a and b (his A-roll pieces from the build
    manifest, in order). For the B-roll and Graphics review rows."""
    man = _jload(project / "_ai" / "build-manifest.json") or {}
    a, b = max(0.0, a - 0.4), b + 0.4
    parts = []
    for p in man.get("aroll", []):
        cf = _fps(str(project / p["file"]))
        rec, dur, src0 = p["record"] / 30.0, (p["src_out"] - p["src_in"]) / cf, p["src_in"] / cf
        s, e = max(a, rec), min(b, rec + dur)
        if e - s > 0.03:
            parts.append((rec, p["file"], src0 + (s - rec), e - s))
    parts = [x[1:] for x in sorted(parts)][:40]
    if not parts:
        return b""
    cmd = [FFMPEG, "-v", "error"]
    for f, ss, d in parts:
        cmd += ["-ss", f"{ss:.3f}", "-t", f"{d:.3f}", "-i", str(project / f)]
    fc = "".join(f"[{i}:a]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[o]"
    cmd += ["-filter_complex", fc, "-map", "[o]", "-ac", "1", "-ar", "24000", "-f", "wav", "-"]
    return subprocess.run(cmd, capture_output=True, timeout=90, creationflags=NO_WINDOW).stdout


def _on_screen_at(project, tl):
    """(file, source seconds) of the shot on screen at timeline time tl: b-roll plan first, then the A-roll."""
    plan = _jload(project / "_ai" / "broll-plan.json") or {}
    it = next((i for i in plan.get("items", []) if i["tl_start"] <= tl < i["tl_end"]), None)
    if it:
        return it["clip"], it["src_start"] + (tl - it["tl_start"])
    man = _jload(project / "_ai" / "build-manifest.json") or {}
    fr = tl * 30.0
    for a in man.get("aroll", []):
        cf = _fps(str(project / a["file"]))
        length = (a["src_out"] - a["src_in"]) * 30.0 / cf
        if a["record"] <= fr < a["record"] + length:
            return a["file"], a["src_in"] / cf + (fr - a["record"]) / 30.0
    return None, 0.0


def review_frame(project, clip=None, t=0.0, tl=None, overlay=None, width=640):
    """JPEG of a b-roll clip at t, or of the timeline at tl with a placed graphic on top. Cached in _ai/review-cache."""
    if tl is not None:
        clip, t = _on_screen_at(project, tl)
        if not clip:
            return b""
    width = 1280 if int(width or 640) > 640 else 640
    key = _hl.sha1(f"{clip}|{t:.2f}|{overlay}|{width}".encode()).hexdigest()[:16]
    cache = project / "_ai" / "review-cache" / f"{key}.jpg"
    if cache.is_file():
        return cache.read_bytes()
    cmd = [FFMPEG, "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(project / clip)]
    ov = project / "Assets" / "graphics" / "placed" / overlay if overlay else None
    if ov and ov.is_file():
        cmd += ["-ss", "0.9", "-i", str(ov), "-filter_complex",
                f"[1:v][0:v]scale2ref[g][b];[b][g]overlay=0:0,scale={width}:-2[o]", "-map", "[o]"]
    else:
        cmd += ["-vf", f"scale={width}:-2"]
    cmd += ["-frames:v", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "4", "-"]
    data = subprocess.run(cmd, capture_output=True, timeout=60, creationflags=NO_WINDOW).stdout
    if data:
        cache.parent.mkdir(parents=True, exist_ok=True); cache.write_bytes(data)
    return data


LEARN_JOBS = {}


def write_feedback_md(project):
    """<project>/Review Feedback.md: everything McKay saved on the Review page for this video, readable, so he can
    point Claude to it or paste it. The library (AI-OPS/learning/feedback.json) stays the source for Learn and Test."""
    fb = [v for v in LEARN.load_feedback().values() if v.get("project") == project.name]
    md = ["# Review feedback", "", f"Your marks from Cutroom > Review & learn for this video. Updated {time.strftime('%Y-%m-%d %H:%M')}.",
          "Saved automatically; also kept in AI-OPS/learning/feedback.json (all videos), which Learn and Test use.", ""]
    for area, cfg in LEARN.AREAS.items():
        def when(v):
            ai = v.get("ai") or {}
            t = ai.get("start", ai.get("tl_start", ai.get("t")))
            return (str(ai.get("file", "")), t if isinstance(t, (int, float)) else 1e9)
        rows = sorted((v for v in fb if v["area"] == area), key=when)
        if not rows:
            continue
        md += [f"## {cfg['label']}", ""]
        for v in rows:
            ai = v.get("ai") or {}
            if v["key"] == "_general":
                md += [f"**What it missed:** {v.get('note', '')}", ""]; continue
            when = ai.get("start", ai.get("tl_start", ai.get("t")))
            head = f"`{fmt_secs(when) if isinstance(when, (int, float)) else ''}` " + ("👍 right" if v.get("verdict") == "good" else "👎 wrong" if v.get("verdict") == "bad" else "")
            md.append(head + (" · applied by Learn" if v.get("applied") else ""))
            if area == "cuts":
                md.append(f"> {ai.get('original', '')}")
                for p in v.get("pieces") or []:
                    if p.get("should"):
                        what = {"keep": "keep (AI cut it)", "cut": "cut (AI kept it)", "ok": "AI was right to cut"}.get(p["should"], p["should"])
                        md.append(f"- \"{p['words']}\": {what}" + (f" (AI: {p['reason']})" if p.get("reason") else ""))
            elif area == "broll":
                md.append(f"> {ai.get('clip', '').split('/')[-1]} at {ai.get('tl_start', '')} s, while you say: \"{ai.get('said', '')[:160]}\"")
            else:
                md.append(f"> {ai.get('text', '')} (you say: \"{ai.get('said', '')[:160]}\")")
            if v.get("chips"):
                md.append("- " + ", ".join(v["chips"]))
            if v.get("note"):
                md.append(f"- Note: {v['note']}")
            md.append("")
    (project / "Review Feedback.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def fmt_secs(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def learn_list():
    out = []
    d = LEARN.PROPOSALS
    for f in sorted(d.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:12] if d.is_dir() else []:
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except ValueError:
            pass
    fb = LEARN.load_feedback().values()
    counts = {a: {"new": sum(1 for v in fb if v["area"] == a and not v.get("applied")),
                  "total": sum(1 for v in fb if v["area"] == a), "examples": len(LEARN.load_examples(a))} for a in LEARN.AREAS}
    return {"proposals": out, "counts": counts, "claude": bool(claude_code())}


def learn_spawn(script, args, model_id=None, log=None):
    env = model_env(dict(os.environ), model_id)
    return subprocess.Popen([PYTHON, str(AI_OPS / "scripts" / script), *args], cwd=str(AI_OPS), stdin=subprocess.DEVNULL, env=env,
                            stdout=open(log, "a", encoding="utf-8") if log else subprocess.DEVNULL, stderr=subprocess.STDOUT,
                            creationflags=NO_WINDOW | NEW_GROUP)


DIR_TESTS = AI_OPS / "learning" / "direction-tests"
DIR_TESTABLE = {"cutlist", "broll-plan", "graphics-plan", "publish-info", "project-plan"}


DIR_ALIAS = {"publish-final": "publish-info"}   # same AI instructions
AI_CODE = {"publish-info": "playbooks/publishing/scripts/publish_info.py", "publish-final": "playbooks/publishing/scripts/publish_final.py",
           "project-plan": "playbooks/project-plan/scripts/project_plan.py", "broll": "playbooks/broll-index/scripts/evaluate_broll.py",
           "aroll-eval": "playbooks/aroll-transcript/scripts/aroll_eval.py", "cutlist": "playbooks/aroll-transcript/scripts/cutlist.py",
           "graphics-plan": "playbooks/video-prep/scripts/graphics_plan.py", "broll-plan": "playbooks/broll-plan/scripts/broll_plan.py"}


def step_code_path(step):
    import importlib, step_guide
    importlib.reload(step_guide)
    rel = (step_guide.GUIDE.get(step) or {}).get("code") or AI_CODE.get(step)
    return rel, step_guide.GUIDE.get(step)


def directions_panel(step, project):
    rel, guide = step_code_path(step)
    step = DIR_ALIAS.get(step, step)
    d = DIRS.panel(step, project)
    d["guide"] = guide or {}
    d["kind"] = (guide or {}).get("kind") or ("ai" if d["prompts"] or step in AI_CODE else "script")
    if rel and (AI_OPS / rel).is_file():
        txt = (AI_OPS / rel).read_text(encoding="utf-8", errors="replace")
        d["code"] = {"path": rel, "lines": txt.count("\n") + 1}
    d["testable"] = step in DIR_TESTABLE
    d["docs"] = [{"label": f["label"], "path": f["path"]} for f in step_instructions(step)["files"]]
    last = None
    if DIR_TESTS.is_dir():
        for f in sorted(DIR_TESTS.glob("*.json"), reverse=True):
            try:
                t = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if t.get("step") == step and t.get("project") == project:
                last = t; break
    d["test"] = last
    return d


def directions_action(body):
    step, name = DIR_ALIAS.get(body.get("step", ""), body.get("step", "")), body.get("project", "")
    if body["action"] == "save-directions":
        before = DIRS.panel(step, name)
        DIRS.save(step, name, body.get("prompts") or {}, body.get("settings") or [])
        after = DIRS.panel(step, name)
        what = []
        for a, b in zip(before["prompts"], after["prompts"]):
            on_b, on_a = sum(r["on"] for r in a["defaults"]), sum(r["on"] for r in b["defaults"])
            if on_b != on_a: what.append(f"default rules on: {on_b} -> {on_a}")
            mb, ma = len([r for r in a["mine"] if r["on"]]), len([r for r in b["mine"] if r["on"]])
            if mb != ma or [r["text"] for r in a["mine"]] != [r["text"] for r in b["mine"]]: what.append(f"your rules: {ma} on")
        for a, b in zip(before["settings"], after["settings"]):
            if a["value"] != b["value"] or a["this_video"] != b["this_video"]:
                what.append(f"{b['label']}: {b['value']}" + (" (this video)" if b["this_video"] else ""))
        if name and (PROJECTS_ROOT / name / "_ai").is_dir() and what:
            try:
                progress.event(PROJECTS_ROOT / name, f"Direct the AI ({step}): " + "; ".join(what), "McKay")
            except Exception:
                pass
        return {"ok": True, "msg": ("Saved. Used the next time this step runs." if what else "Saved (nothing changed)."),
                "panel": directions_panel(step, name)}
    if body["action"] == "test-directions":
        if step not in DIR_TESTABLE:
            return {"ok": False, "msg": "This step can't be tested in a sandbox."}
        if busy():
            return {"ok": False, "msg": "A pipeline step is running. Test when it is done (it uses the GPU)."}
        if not name or not (PROJECTS_ROOT / name / "_ai").is_dir():
            return {"ok": False, "msg": "Pick a video that has run this step first."}
        tid = time.strftime("%Y%m%d-%H%M%S") + "-" + step
        DIR_TESTS.mkdir(parents=True, exist_ok=True)
        (DIR_TESTS / f"{tid}.json").write_text(json.dumps({"id": tid, "step": step, "project": name, "status": "running",
                                                           "steps": [{"time": time.strftime("%H:%M:%S"), "text": "Starting..."}]}), encoding="utf-8")
        learn_spawn("directions_test.py", [step, str(PROJECTS_ROOT / name), tid], body.get("model"), DIR_TESTS / f"{tid}.log")
        return {"ok": True, "msg": "Testing your rules on this video in a sandbox. Nothing in the real project changes.", "id": tid}
    return {"ok": False, "msg": "Unknown action."}


def learn_action(body):
    act = body.get("action")
    if act == "learn-start":
        area = body.get("area")
        if area not in LEARN.AREAS:
            return {"ok": False, "msg": "Unknown area."}
        if any(p.get("status") == "running" or (p.get("test") or {}).get("status") == "running" for p in learn_list()["proposals"]):
            return {"ok": False, "msg": "A Learn or Test run is still going. Wait for it to finish."}
        if not LEARN.unapplied(area):
            return {"ok": False, "msg": "No new feedback for this area yet. Mark some rows and press Submit first."}
        engine = "claude" if body.get("engine") == "claude" else "local"
        if engine == "claude" and not claude_code():
            return {"ok": False, "msg": "Claude Code is not installed on this PC. Pick Local AI."}
        pid = time.strftime("%Y%m%d-%H%M%S") + "-" + area
        LEARN.PROPOSALS.mkdir(parents=True, exist_ok=True)
        LEARN.save_proposal({"id": pid, "area": area, "engine": engine, "status": "running", "created": LEARN.NOW(), "steps": []})
        learn_spawn("learn.py", [area, pid, "--engine", engine], body.get("model"), LEARN.PROPOSALS / f"{pid}.log")
        return {"ok": True, "msg": f"Learning from your {LEARN.AREAS[area]['label']} feedback with {'Claude' if engine == 'claude' else 'Local AI'}..."}
    pid = body.get("id", "")
    if not (LEARN.PROPOSALS / f"{pid}.json").is_file():
        return {"ok": False, "msg": "Unknown proposal."}
    if act == "learn-answer":
        import learn as LEARN_RUN
        doc = LEARN.load_proposal(pid)
        if doc.get("status") != "waiting":
            return {"ok": False, "msg": "This one is not waiting for an answer."}
        try:
            ans = LEARN.parse_json(body.get("text") or "")
        except ValueError:
            return {"ok": False, "msg": "That doesn't look like Claude's answer (no JSON block). Copy Claude's whole reply and paste it again."}
        changes = LEARN_RUN.changes_from(doc["area"], ans)
        doc.update(status="proposed", changes=changes, summary=ans.get("summary", ""), no_change=ans.get("no_change") or [])
        doc["steps"].append({"time": time.strftime("%H:%M:%S"), "text": f"Answer pasted: {len(changes)} changes proposed"})
        LEARN.save_proposal(doc)
        return {"ok": True, "msg": f"{len(changes)} changes from Claude. Tick the ones you agree with and press Apply checked."}
    if act == "learn-discard":
        doc = LEARN.load_proposal(pid)
        if doc.get("status") in ("waiting", "proposed", "failed", "done"):
            doc["status"] = "discarded"; LEARN.save_proposal(doc)
            return {"ok": True, "msg": "Discarded. Your feedback stays saved for the next Learn."}
        return {"ok": False, "msg": "Applied changes are taken back with Undo."}
    if act == "learn-apply":
        try:
            n = LEARN.apply_proposal(pid, body.get("accept") or [])
        except ValueError as e:
            return {"ok": False, "msg": str(e)}
        return {"ok": True, "msg": f"Applied {n} change(s). Press Test to check them on your finished projects."}
    if act == "learn-undo":
        LEARN.undo_proposal(pid)
        return {"ok": True, "msg": "Undone: instruction files restored and its examples removed."}
    if act == "learn-test":
        if busy():
            return {"ok": False, "msg": "A pipeline step is running. Test when it is done (it uses the GPU)."}
        doc = LEARN.load_proposal(pid)
        if doc.get("status") != "applied":
            return {"ok": False, "msg": "Apply the changes first, then test them."}
        doc["test"] = {"status": "running", "steps": [{"time": time.strftime("%H:%M:%S"), "text": "Starting..."}]}
        LEARN.save_proposal(doc)
        learn_spawn("learn_test.py", [pid], body.get("model"), LEARN.PROPOSALS / f"{pid}.test.log")
        return {"ok": True, "msg": "Testing on your reviewed projects in a sandbox. A cut list takes a few minutes per project."}
    return {"ok": False, "msg": "Unknown learn action."}


def already_running():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def main():
    url = f"http://127.0.0.1:{PORT}/"
    if already_running():
        webbrowser.open(url)
        return
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    log(f"Cutroom listening on {url}")
    threading.Thread(target=queue_worker, daemon=True).start()
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
