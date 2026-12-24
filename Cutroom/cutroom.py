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
import destinations as DEST  # noqa: E402  (per-destination instructions, 2026-12-21)
import render_name as RENDER  # noqa: E402  (Finish render root/name rule, 2026-12-22)
try:
    import variety as VARIETY  # noqa: E402  (seeded variety for planner steps, 2026-12-19)
except Exception:  # noqa: BLE001
    VARIETY = None
try:
    import versions as VERS  # noqa: E402  (edit versions: Default is the project root, Version N is "version N")
except Exception:  # noqa: BLE001 - older AI-OPS without scripts/versions.py: use the fallback below
    VERS = None


# ---------- edit versions (2026-12-19) ----------
# Default (version 1) is the project root, exactly as before. Version N >= 2
# keeps its own _ai, Assets, Edit Log.md, seed, model and engines in
# project/"version N", with links to the shared A-Roll, B-Roll and
# Product Info folders. scripts/versions.py owns the layout when present;
# the fallback here only covers an AI-OPS copy that does not have it yet.
SOURCE_FOLDERS = ("A-Roll", "B-Roll", "Product Info")


def v_parse(value):
    if VERS is not None:
        return VERS.parse_version(value)
    if value is None or value == "":
        return 1
    if isinstance(value, bool):
        raise ValueError(f"not a version number: {value!r}")
    if isinstance(value, int):
        number = value
    else:
        import re as _re
        text = str(value).strip().lower()
        if text in ("default", "1"):
            return 1
        match = _re.fullmatch(r"(?:version\s*|v)?(\d+)", text)
        if not match:
            raise ValueError(f"not a version number: {value!r}")
        number = int(match.group(1))
    if number < 1:
        raise ValueError(f"version must be 1 or more, got {number}")
    return number


def v_label(version):
    return "Default" if v_parse(version) == 1 else f"Version {v_parse(version)}"


def v_folder(version):
    return "" if v_parse(version) == 1 else f"version {v_parse(version)}"


def v_work(source, version=1):
    source = Path(source)
    return source if v_parse(version) == 1 else source / v_folder(version)


def v_is_link(path):
    if VERS is not None:
        return VERS.is_link(path)
    path = Path(path)
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if is_junction is not None:
        try:
            return bool(is_junction())
        except OSError:
            return False
    try:
        return bool(os.lstat(path).st_file_attributes & 0x400)
    except (OSError, AttributeError):
        return False


def v_meta(work):
    if VERS is not None:
        return VERS.read_version_json(work)
    try:
        data = json.loads((Path(work) / "_ai" / "version.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def v_update_meta(work, **fields):
    work = Path(work)
    if VERS is not None:
        return VERS.update_snapshot(work, **fields)
    meta = v_meta(work)
    if not meta:
        number = 1
        import re as _re
        match = _re.match(r"^version (\d+)$", work.name)
        if match:
            number = int(match.group(1))
        meta = {"version": number, "label": v_label(number),
                "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                "parent_version": None if number == 1 else 1,
                "source_project": str(work.parent if number > 1 else work)}
    meta.update({k: v for k, v in fields.items() if v is not None})
    ai = work / "_ai"
    ai.mkdir(parents=True, exist_ok=True)
    target = ai / "version.json"
    tmp = ai / f"version.json.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    return meta


def normalize_model_id(value):
    """A version snapshot may hold a model id or a gguf path. The UI uses ids."""
    if not value:
        return value
    for m in models():
        if value in (m.get("id"), m.get("gguf")):
            return m["id"]
    return value


def model_arg(value):
    """What aiops --model and the snapshot store: the gguf path, so a run
    started outside Cutroom still loads this version's model. The UI and the
    queue keep the short model id."""
    model_id = normalize_model_id(value)
    for m in models():
        if m.get("id") == model_id and m.get("gguf"):
            return m["gguf"]
    return model_id


def v_list(source):
    source = Path(source)
    if VERS is not None:
        rows = VERS.list_versions(source)
    else:
        import re as _re
        numbers = [1]
        try:
            for child in source.iterdir():
                match = _re.match(r"^version (\d+)$", child.name)
                if match and int(match.group(1)) >= 2 and (child.is_dir() or v_is_link(child)):
                    numbers.append(int(match.group(1)))
        except OSError:
            pass
        rows = []
        for number in sorted(set(numbers)):
            work = v_work(source, number)
            meta = v_meta(work)
            seed = meta.get("seed")
            if not seed and VARIETY:
                seed = VARIETY.stored(work).get("seed")
            rows.append({"version": number, "label": v_label(number), "folder": v_folder(number),
                         "exists": work.is_dir(), "seed": seed, "model": meta.get("model"),
                         "created": meta.get("created"), "parent": meta.get("parent_version")})
    out = []
    for row in rows:
        row = dict(row)
        row["version"] = v_parse(row.get("version"))
        row["label"] = row.get("label") or v_label(row["version"])
        row["folder"] = row.get("folder", v_folder(row["version"]))
        row["exists"] = bool(row.get("exists"))
        if row.get("model"):
            raw = row["model"]
            row["model"] = normalize_model_id(raw)
            if row["model"] != raw:
                row["model_raw"] = raw
        row["parent_version"] = row.get("parent_version", row.get("parent"))
        if not row.get("seed") and VARIETY:
            row["seed"] = VARIETY.stored(v_work(source, row["version"])).get("seed")
        out.append(row)
    return out


def v_check(source, version):
    """(ok, plain message, work root, meta). Default is always the project root.
    A Version N folder must exist, not be a link, and hold a matching
    _ai/version.json before Cutroom writes into it."""
    source = Path(source)
    version = v_parse(version)
    work = v_work(source, version)
    if version == 1:
        return True, "", work, v_meta(work)
    if v_is_link(work):
        return False, f"{v_label(version)} is a link, not a real folder. Cutroom will not use it.", work, {}
    if not work.is_dir():
        return False, f"{v_label(version)} does not exist for this project.", work, {}
    meta = v_meta(work)
    if not meta:
        return False, (f"The folder \"{v_folder(version)}\" has no _ai/version.json, so Cutroom "
                       "cannot tell that it is a version folder. It will not write into it or delete it."), work, meta
    if meta.get("version") != version:
        return False, (f"The folder \"{v_folder(version)}\" says it is version "
                       f"{meta.get('version')!r} in _ai/version.json, so Cutroom will not use it."), work, meta
    return True, "", work, meta


def effective_engines(source, version=1):
    """Step -> engine for one version. Default uses the global picks, as before.
    Version N uses its own snapshot in _ai/version.json (and the matching
    _ai/engine-choices.json the pipeline reads)."""
    table = engines.table()
    out = {step: info["actual"] for step, info in table.items()}
    version = v_parse(version)
    if version >= 2:
        work = v_work(source, version)
        saved = {}
        meta = v_meta(work)
        if isinstance(meta.get("engines"), dict):
            saved.update(meta["engines"])
        try:
            choices = json.loads((work / "_ai" / "engine-choices.json").read_text(encoding="utf-8"))
            if isinstance(choices, dict):
                saved.update(choices)
        except (OSError, ValueError):
            pass
        for step, engine in saved.items():
            if step in table and engine in (table[step].get("options") or []):
                out[step] = engine
    return out


def engines_table(source, version=1):
    table = engines.table()
    if v_parse(version) < 2:
        return table
    chosen = effective_engines(source, version)
    out = {}
    for step, info in table.items():
        row = dict(info)
        row["chosen"] = row["requested"] = row["actual"] = chosen.get(step, info["actual"])
        row["custom"] = row["chosen"] != info.get("recommended")
        out[step] = row
    return out


def save_version_engines(source, version, engine_map):
    work = v_work(source, version)
    v_update_meta(work, engines=dict(engine_map))
    ai = work / "_ai"
    ai.mkdir(parents=True, exist_ok=True)
    (ai / "engine-choices.json").write_text(json.dumps(dict(engine_map), indent=2) + "\n", encoding="utf-8")


def save_version_model(source, version, model):
    model = normalize_model_id(model)
    known = [m["id"] for m in models()]
    if not model or (known and model not in known):
        return None
    work = v_work(source, version)
    fields = {"model": model_arg(model)}
    seed = v_meta(work).get("seed") or (VARIETY.stored(work).get("seed") if VARIETY else None)
    if seed:
        fields["seed"] = seed
    return v_update_meta(work, **fields)


def save_version_seed(source, version, seed):
    work = v_work(source, version)
    fields = {"seed": int(seed)}
    model = v_meta(work).get("model")
    if model:
        fields["model"] = model
    return v_update_meta(work, **fields)


def version_env(source, version=1):
    source = Path(source)
    return {"AIOPS_VERSION": str(v_parse(version)), "AIOPS_SOURCE_ROOT": str(source),
            "AIOPS_WORK_ROOT": str(v_work(source, version)), "AIOPS_PROJECT": str(source),
            "AIOPS_PROJECT_NAME": source.name}


def fix_version_progress_name(source, version):
    """A new version's Edit Log should name the video, not just "version 2"."""
    if v_parse(version) < 2:
        return
    work = v_work(source, version)
    if not (work / "_ai" / "progress.json").is_file():
        return
    try:
        data = progress.load(work)
        want = f"{Path(source).name} ({v_label(version)})"
        if data.get("project") in (work.name, Path(source).name, "", None):
            data["project"] = want
            progress.save(work, data)
    except Exception as e:  # noqa: BLE001 - naming must never block the page
        log(f"version progress name not fixed: {e!r}")


def v_create(source, parent_version=1, model=None):
    """Create the next version from the selected one. Fresh seed, same model
    and engines as the parent unless a model is given. The parent's notes and
    Destination / Style choices come along; its AI work does not."""
    source = Path(source)
    parent_version = v_parse(parent_version)
    parent_work = v_work(source, parent_version)
    parent_meta = v_meta(parent_work)
    model = model_arg(normalize_model_id(model or parent_meta.get("model")) or CONFIG.get("default_model"))
    engine_map = effective_engines(source, parent_version)
    if VERS is not None:
        snap = VERS.create_version(source, seed=None, model=model, engines=engine_map,
                                   parent_version=parent_version)
        number = v_parse(snap["version"])
    else:
        import re as _re
        import secrets as _secrets
        numbers = [1]
        for child in source.iterdir():
            match = _re.match(r"^version (\d+)$", child.name)
            if match:
                numbers.append(int(match.group(1)))
        number = max(max(numbers) + 1, 2)
        work = v_work(source, number)
        work.mkdir(parents=True, exist_ok=True)
        (work / "_ai").mkdir(exist_ok=True)
        (work / "Assets").mkdir(exist_ok=True)
        for folder in SOURCE_FOLDERS:
            target, link = source / folder, work / folder
            if target.is_dir() and not os.path.lexists(link):
                try:
                    os.symlink(target, link, target_is_directory=True)
                except OSError:
                    if os.name == "nt":
                        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                                       capture_output=True, text=True, timeout=30)
        seed = _secrets.randbelow(900000) + 100000
        snap = v_update_meta(work, version=number, label=v_label(number), seed=seed, model=model,
                             engines=engine_map, created=time.strftime("%Y-%m-%d %H:%M:%S"),
                             parent_version=parent_version, source_project=str(source))
        save_version_engines(source, number, engine_map)
        if VARIETY:
            VARIETY.set_seed(work, seed, source="version created")
    work = v_work(source, number)
    for keep in ("mckay-notes.md", "video-style.json", "graphics-style.json", "resolve-project.json"):
        src_file, dst_file = parent_work / "_ai" / keep, work / "_ai" / keep
        if src_file.is_file() and not dst_file.exists():
            try:
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                dst_file.write_bytes(src_file.read_bytes())
            except OSError as e:
                log(f"version create: {keep} not copied: {e!r}")
    fix_version_progress_name(source, number)
    meta = v_meta(work)
    return {"version": number, "label": v_label(number), "folder": v_folder(number),
            "work_root": str(work), "exists": True, "seed": meta.get("seed") or snap.get("seed"),
            "model": normalize_model_id(meta.get("model") or model),
            "created": meta.get("created") or snap.get("created"),
            "parent_version": parent_version}


def v_delete(source, version):
    """Delete one version folder. Refuses Default, a missing or mismatched
    _ai/version.json, a linked folder, and real source folders inside."""
    source = Path(source)
    version = v_parse(version)
    if VERS is not None:
        return VERS.delete_version(source, version)
    if version == 1:
        raise ValueError("refusing to delete the Default version: it is the project itself")
    ok, msg, work, _meta = v_check(source, version)
    if not ok:
        raise ValueError(msg)
    for folder in SOURCE_FOLDERS:
        inside = work / folder
        if os.path.lexists(inside) and not v_is_link(inside):
            raise ValueError(f"refusing to delete {work}: {folder} inside it is a real "
                             "folder, not a link to the shared source, so deleting could destroy footage")
    import shutil as _sh
    for root, dirs, files in os.walk(work, topdown=True, followlinks=False):
        for name in list(dirs):
            path = Path(root) / name
            if v_is_link(path):
                try:
                    os.unlink(path)
                except (OSError, IsADirectoryError):
                    os.rmdir(path)
                dirs.remove(name)
        for name in files:
            path = Path(root) / name
            if path.is_symlink():
                os.unlink(path)
    _sh.rmtree(work)
    if os.path.lexists(work):
        raise OSError(f"delete did not finish: {work} still exists")
    return {"version": version, "label": v_label(version), "folder": v_folder(version),
            "deleted": str(work)}


def run_version_of(run, source_name):
    """Version a lock file belongs to, or None when it is another project.
    Handles a lock naming the source root plus a version field, and a lock
    naming the work root itself."""
    if not run:
        return None
    raw = str(run.get("project") or "")
    if not raw:
        return None
    path = Path(raw)
    import re as _re
    if path.name == source_name:
        try:
            return v_parse(run.get("version"))
        except ValueError:
            return 1
    match = _re.match(r"^version (\d+)$", path.name)
    if match and path.parent.name == source_name:
        return int(match.group(1))
    return None


def project_busy(name, version=None):
    """True when a run or queued item for this project (and version, when
    given) is going. Used to refuse deleting a version under a run."""
    run = lock_info()
    if run:
        run_version = run_version_of(run, name)
        if run_version is not None and (version is None or run_version == v_parse(version)):
            return True
    if STATE.get("proc") is not None and STATE["proc"].poll() is None and STATE.get("project") == name:
        if version is None or v_parse(STATE.get("version") or 1) == v_parse(version):
            return True
    try:
        for item in load_queue().get("items", []):
            if item.get("project") == name and item.get("status") in ("queued", "running"):
                if version is None or v_parse(item.get("version") or 1) == v_parse(version):
                    return True
    except Exception:
        pass
    return False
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
             "publish-final": (None, 120), "transcribe-final": (None, 180),
             "export-video": (None, 300), "export-project": (None, 30), "learn-edit": (None, 20)}

STEP_CMDS = ["organize", "transcribe", "broll", "aroll-eval", "publish-info", "project-plan", "cutlist",
             "graphics-plan", "render-graphics", "broll-plan", "resolve-build",
             "export-project", "export-video", "transcribe-final", "publish-final", "learn-edit"]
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
STATE = {"proc": None, "project": None, "version": 1, "cmd": None, "started": None, "queue_item": None}
LOG_FILE = HERE / "cutroom.log"
QUEUE_FILE = HERE / "queue.json"
QLOCK = threading.Lock()

# Muse engine (2026-12-18): steps set to Muse are reviewed by McKay's agent over SSH.
# Starting a run that includes Muse steps does not fire from here. Cutroom writes a run
# request and copies paste text; McKay pastes it to Muse in chat, and Muse starts the
# run through this API with via="muse-paste". Review jobs land in inbox/muse-jobs.
MUSE_JOBS = AI_OPS / "inbox" / "muse-jobs"
MUSE_RUNS = AI_OPS / "inbox" / "muse-runs"


def muse_steps_for(steps, source=None, version=1):
    if source is not None:
        chosen = effective_engines(source, version)
        return [k for k in steps if chosen.get(k) == "muse"]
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
    version = v_parse(body.get("version"))
    source = PROJECTS_ROOT / name
    chosen = effective_engines(source, version)
    muse_steps = [k for k in steps if chosen.get(k) == "muse"]
    slug = _re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "project"
    run_id = time.strftime("%Y%m%d-%H%M") + "-" + slug + (f"-v{version}" if version > 1 else "")
    MUSE_RUNS.mkdir(parents=True, exist_ok=True)
    MUSE_JOBS.mkdir(parents=True, exist_ok=True)
    req = {"run_id": run_id, "mode": mode, "project": name, "version": version,
           "version_label": v_label(version), "work_root": str(v_work(source, version)),
           "steps": steps,
           "muse_steps": muse_steps, "template": body.get("template", ""),
           "model": body.get("model"), "go": bool(body.get("go")),
           "wait_graphics": bool(body.get("wait_graphics")) if mode == "start" else False,
           "created": time.strftime("%Y-%m-%d %H:%M:%S"), "status": "awaiting-paste"}
    (MUSE_RUNS / f"{run_id}.json").write_text(json.dumps(req, indent=2), encoding="utf-8")
    others = sorted({chosen.get(k, "local") for k in steps if k not in muse_steps})
    mode_text = {"start": "start now", "queue": "add to queue", "run-step": "run one step"}.get(mode, mode)
    lines = ["Start this Cutroom run.",
             f"Run ID: {run_id}",
             f"Project: {name}",
             f"Version: {version} ({v_label(version)})",
             f"Mode: {mode_text}",
             f"Steps: {', '.join(steps)}",
             f"Muse steps: {', '.join(muse_steps)}"]
    if others:
        lines.append(f"Other engines: {', '.join(others)}")
    if req["template"]:
        lines.append(f"Template: {req['template']}")
    if req["model"]:
        lines.append(f"Model: {req['model']}")
    lines.append("Rules: no overnight messages, morning report, 90 minute timeout per Muse step, "
                 "then keep the local result and continue.")
    text = "\n".join(lines)
    return {"ok": True,
            "msg": "Copied. Paste it to Muse in chat to start the run. Nothing has started yet.",
            "text": text, "paste": text, "run_id": run_id}


def muse_replay_fill(body):
    """A muse-paste replay carries the version (and model) from its run
    request when the caller only sends the run id."""
    if body.get("via") != "muse-paste" or not body.get("run_id"):
        return body
    try:
        req = json.loads((MUSE_RUNS / f"{Path(str(body['run_id'])).name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return body
    if req.get("project") and body.get("project") and req["project"] != body["project"]:
        return body
    body = dict(body)
    if body.get("version") in (None, "") and req.get("version") is not None:
        body["version"] = req["version"]
    if not body.get("model") and req.get("model"):
        body["model"] = req["model"]
    return body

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
                "resolve-build": True, "export-video": False, "publish-final": False, "export-project": False,
                "transcribe-final": False, "learn-edit": False}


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
        if not d.is_dir() or d.name.startswith((".", "_")) or d.name == "Video Staging" or d.name in CONFIG.get("hide_folders", []):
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


VIDEO_STYLES = ["GoTechGeek", "McKay C", "McKay C - Podcast", "TutorialGeek", "Other"]   # destinations (channels)
STYLES_ROOT = Path(CONFIG.get("styles_root", r"D:\AI\styles"))   # one folder per graphics style, with examples
DEFAULT_GRAPHICS_STYLE = {"GoTechGeek": "glass", "McKay C": "editorial", "McKay C - Podcast": "editorial",
                          "TutorialGeek": "showroom", "Other": "editorial"}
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


def graphics_look(project, fallback=None):
    """The version's graphics style and orientation: _ai/graphics-style.json in
    the work root, then the project root, else the destination's default."""
    ids = [s["id"] for s in graphics_styles()]
    _dcfg = {}
    try:
        _dcfg = DEST.config(video_style(project, fallback)).get("defaults") or {}
    except Exception:
        pass
    default = _dcfg.get("graphics_style") or DEFAULT_GRAPHICS_STYLE.get(video_style(project, fallback), "graphite")
    d = {}
    for root in (project, fallback):
        if root is None:
            continue
        try:
            d = json.loads((Path(root) / "_ai" / "graphics-style.json").read_text(encoding="utf-8"))
            break
        except (OSError, ValueError):
            d = {}
    style = d.get("style") if d.get("style") in ids else (default if default in ids or not ids else ids[0])
    orient = d.get("orientation") if d.get("orientation") in ORIENTATIONS else (
        _dcfg.get("orientation") if _dcfg.get("orientation") in ORIENTATIONS else "landscape")
    return {"style": style, "orientation": orient, "style_is_default": "style" not in d or d.get("style") not in ids,
            "default_style": default}


def style_examples(style, orientation):
    d = STYLES_ROOT / style
    if style not in [s["id"] for s in graphics_styles()] or orientation not in ORIENTATIONS:
        return {"ok": False, "msg": "Unknown style or orientation."}
    imgs = sorted(p.name for p in (d / orientation).glob("*.png")) if (d / orientation).is_dir() else []
    md = (d / "style.md").read_text(encoding="utf-8", errors="replace") if (d / "style.md").is_file() else ""
    return {"ok": True, "style": style, "orientation": orientation, "images": imgs, "style_md": md, "folder": str(d)}


def video_style(project, fallback=None):
    """The version's video style (channel). Saved in _ai/video-style.json in
    the work root, then the project root; GoTechGeek if not set."""
    for root in (project, fallback):
        if root is None:
            continue
        try:
            s = json.loads((Path(root) / "_ai" / "video-style.json").read_text(encoding="utf-8")).get("style")
            if s in VIDEO_STYLES:
                return s
        except (OSError, ValueError, AttributeError):
            pass
    return VIDEO_STYLES[0]


def cut_settings_payload(name, version=1):
    """Audio-level cut settings for one project: {settings, defaults,
    destination}. Settings are the effective values (project override in
    _ai/cut-settings.json when present, else the destination default).
    Returns (status, payload)."""
    if not isinstance(name, str) or not name or Path(name).name != name or name in (".", ".."):
        return 400, {"ok": False, "msg": "project name is missing or not a plain folder name"}
    source = PROJECTS_ROOT / name
    if not source.is_dir():
        return 404, {"ok": False, "msg": f"no such project: {name}"}
    try:
        version = v_parse(version)
    except ValueError:
        return 400, {"ok": False, "msg": "version is not a version number"}
    work = v_work(source, version)
    destination = video_style(work, source)
    settings, defaults, destination, _source = DEST.effective_audio_cut_settings(work, destination)
    return 200, {"settings": settings, "defaults": defaults, "destination": destination}


def save_cut_settings(body):
    """POST /api/cut-settings: save the project override and return the same
    shape as the GET. Partial settings merge over the current effective
    values; every value is range checked before anything is written."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "msg": "body must be an object"}
    status, payload = cut_settings_payload(body.get("project", ""), body.get("version", 1))
    if status != 200:
        return status, payload
    given = body.get("settings")
    if not isinstance(given, dict) or not given:
        return 400, {"ok": False, "msg": "settings must be an object with at least one value"}
    try:
        settings = DEST.validate_audio_cut_settings(given, payload["settings"])
    except ValueError as e:
        return 400, {"ok": False, "msg": str(e)}
    work = v_work(PROJECTS_ROOT / body["project"], v_parse(body.get("version", 1)))
    try:
        (work / "_ai").mkdir(parents=True, exist_ok=True)
        (work / "_ai" / "cut-settings.json").write_text(
            json.dumps(settings, indent=1) + "\n", encoding="utf-8")
    except OSError as e:
        return 500, {"ok": False, "msg": f"could not save cut settings: {e}"}
    return cut_settings_payload(body["project"], body.get("version", 1))


def dest_meta():
    try:
        return DEST.meta()
    except Exception:
        return {d: {"color": "#888", "steps": list(ALL_STAGE_KEYS) if "ALL_STAGE_KEYS" in globals() else [],
                    "defaults": {}} for d in VIDEO_STYLES}


def dest_steps_for(source, project=None):
    """Pipeline steps for this project's destination (steps.json per destination)."""
    dest = video_style(project, source) if project is not None else video_style(source)
    try:
        steps = DEST.steps(dest)
    except Exception:
        steps = []
    return [s for s in steps if s in ALL_STAGE_KEYS] or list(ALL_STAGE_KEYS)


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


def graphics_gallery(project, source=None):
    """Every rendered graphic of the selected version with its text, time, corner and a preview of the settled frame."""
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
                          "corner": "bottom band" if g["kind"] == "end" else "top-left by default (clear indexed corner otherwise)", "removed": g["master"] in removed})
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
    style = graphics_look(project, source)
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
def resolve_plan(project, name, version=1, source=None):
    """Resolve state and what Open in Resolve / Build timeline will do: which project, new or existing, which timeline.
    The manifest comes from the selected version's work root."""
    st = resolve_status(name, version, source)
    target = st.get("mapped") or project_name_for(project, source)
    man = {}
    try:
        man = json.loads((project / "_ai" / "build-manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    exists = target in (st.get("projects") or [])
    tl = man.get("timeline") or f"{target} - Rendered"
    return {"running": st.get("running", False), "open_project": st.get("project"), "open_timeline": st.get("timeline"),
            "target_project": target, "project_exists": exists, "built": bool(man), "timeline": tl,
            "built_at": man.get("built", ""), "error": st.get("error", ""),
            "version": v_parse(version), "work_root": str(project)}


def project_name_for(project, source=None):
    for root in (project, source):
        if root is None:
            continue
        try:
            n = json.loads((Path(root) / "_ai" / "resolve-project.json").read_text(encoding="utf-8")).get("name")
            if n:
                return n
        except (OSError, ValueError):
            pass
    base = Path(source).name if source else project.name
    if base == project.name and v_folder(2) and project.name.startswith("version "):
        base = project.parent.name
    return base.split(" - ", 1)[-1] if " - " in base else base


# ---------- Changes: requests in plain words, applied to the timeline open in Resolve (AI-OPS/scripts/change_run.py) ----------
CHANGES = {}   # (project, version, id) -> Popen


def changes_list(project, name=None, version=1):
    d = project / "_ai" / "changes"
    out = []
    for f in sorted(d.glob("*.json"), key=lambda p: int(p.stem) if p.stem.isdigit() else 0, reverse=True) if d.is_dir() else []:
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        p = CHANGES.get((name or project.name, v_parse(version), j.get("id")))
        if j.get("status") in ("queued", "running") and p is not None and p.poll() is not None and p.returncode != 0:
            j["status"] = "failed"; j["error"] = j.get("error") or "stopped unexpectedly; see _ai/changes/" + f.stem + ".log"
        out.append(j)
    return out


def changes_start(project, name, text, engine, model_id=None, undo_id=None, version=1, source=None):
    d = project / "_ai" / "changes"; d.mkdir(parents=True, exist_ok=True)
    if undo_id:
        jid = str(undo_id)
    else:
        jid = str(max([int(p.stem) for p in d.glob("*.json") if p.stem.isdigit()] + [0]) + 1)
        (d / f"{jid}.json").write_text(json.dumps({"id": jid, "text": text, "engine": engine, "status": "queued",
                                                    "version": v_parse(version),
                                                    "created": time.strftime("%Y-%m-%d %H:%M:%S"), "steps": []}, indent=1), encoding="utf-8")
    env = model_env(dict(os.environ), model_id)
    env.update(version_env(source or PROJECTS_ROOT / name, version))
    args = [PYTHON, str(AI_OPS / "scripts" / "change_run.py"), str(project), jid] + (["--undo"] if undo_id else [])
    CHANGES[(name, v_parse(version), jid)] = subprocess.Popen(args, cwd=str(AI_OPS), stdin=subprocess.DEVNULL, env=env,
                                            stdout=open(d / f"{jid}.log", "a", encoding="utf-8"), stderr=subprocess.STDOUT,
                                            creationflags=NO_WINDOW | NEW_GROUP)
    log(f"change {jid} {'undo' if undo_id else 'start'} for {name} {v_label(version)}: {text[:80] if text else ''}")
    return jid


_FRESH = {}   # project -> (time, key, status): the up-to-date check reads files, so not on every poll


def freshness(project):
    """fingerprint.status for Cutroom: which steps are up to date, out of date (and why), affected, kept, forced.
    Cached for 20 s, and redone at once when progress.json or Direct the AI changed."""
    try:
        import fingerprint
        key = tuple((p.stat().st_mtime if p.exists() else 0) for p in
                    (project / "_ai" / "progress.json", AI_OPS / "config" / "directions.json", project / "_ai",
                     *(AI_OPS / "destinations" / d / "default-rules.json" for d in VIDEO_STYLES)))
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


# ---------- step states (2026-12-20) ----------
# Dependency model: step -> (input needs, step needs). Inputs are checked
# against the project folder; step needs against progress + freshness.
# Adjust here if a step's real prerequisites differ.
STEP_DEPS = {
    "organize": (["footage"], []),
    "publish-info": (["product"], []),
    "transcribe": (["aroll"], []),
    "project-plan": ([], ["publish-info"]),
    "broll": (["broll"], []),
    "aroll-eval": (["aroll"], ["transcribe"]),
    "cutlist": (["aroll"], ["transcribe"]),
    "graphics-plan": ([], ["publish-info"]),
    "graphics-approval": ([], ["graphics-plan"]),
    "render-graphics": ([], ["graphics-plan"]),
    "broll-plan": (["broll"], ["cutlist", "broll"]),
    "resolve-build": ([], ["cutlist"]),
    "claude-review": ([], ["resolve-build"]),
    "mckay-edit": ([], ["resolve-build"]),
    "compare-edit": ([], ["mckay-edit"]),
    "export-project": ([], ["mckay-edit"]),
    "export-video": ([], ["mckay-edit"]),
    "transcribe-final": ([], ["export-video"]),
    "publish-final": ([], ["transcribe-final"]),
    "learn-edit": ([], ["transcribe-final", "cutlist"]),
}
INPUT_LABEL = {"footage": "footage", "aroll": "a-roll recording", "broll": "b-roll footage",
               "product": "product info", "instructions": "instructions"}
# Other has no rules: AI steps need McKay's written prompt first.
# Deterministic steps (organize, transcribe, render, resolve-build, exports,
# transcribe-final) can run without it.
OTHER_AI_STEPS = {"publish-info", "project-plan", "cutlist", "graphics-plan", "broll",
                  "aroll-eval", "broll-plan", "claude-review", "publish-final", "learn-edit"}

def _other_instructions_missing(source, project):
    if video_style(project, source) != "Other":
        return False
    for root in (project, source):
        try:
            if (Path(root) / "_ai" / "mckay-notes.md").read_text(encoding="utf-8").strip():
                return False
        except OSError:
            pass
    return True

def step_deps_for(source, project=None):
    """STEP_DEPS adjusted by destination rules (2026-12-21): publish-info
    waits on product info only when that destination's publish-info rule
    requires a product file (GoTechGeek). McKay C, Podcast and TutorialGeek
    publish-info is Ready from title, notes and transcript."""
    deps = {k: (list(v[0]), list(v[1])) for k, v in STEP_DEPS.items()}
    dest = video_style(project, source) if project is not None else video_style(source)
    try:
        req = DEST.publish_requirements(dest)
    except Exception:
        req = {"requires_product_file": dest == VIDEO_STYLES[0]}
    if not req.get("requires_product_file"):
        deps["publish-info"] = ([], [])
    return deps
MANUAL_REVIEW = {"graphics-approval", "claude-review", "mckay-edit"}

def _project_inputs(source, project):
    def vids(folder):
        d = source / folder
        return d.is_dir() and any(f.is_file() and f.suffix.lower() in VIDEO for f in d.rglob("*"))
    root_vids = any(f.is_file() and f.suffix.lower() in VIDEO for f in source.iterdir()) if source.is_dir() else False
    aroll, broll = vids("A-Roll"), vids("B-Roll")
    product = (source / "Publishing Info.md").is_file() or any(
        f.is_file() and f.suffix.lower() == ".md" and f.name not in ("Edit Log.md", "Publishing Info.md")
        for f in source.iterdir()) if source.is_dir() else False
    if not product:
        pi = source / "Product Info"
        product = pi.is_dir() and any(pi.rglob("*.md"))
    notes = False
    for root in (project, source):
        try:
            notes = bool((Path(root) / "_ai" / "mckay-notes.md").read_text(encoding="utf-8").strip())
            if notes:
                break
        except OSError:
            pass
    return {"footage": root_vids or aroll or broll, "aroll": aroll, "broll": broll,
            "product": bool(product), "instructions": notes}

def step_states(source, project):
    """State per step: ready / waiting / done / stale / running / needs-review / failed.
    Order follows the Edit groups, so dependencies are decided before the
    steps that need them. Finish steps wait on the Your edit checkpoint
    until McKay marks it done, even if they ran before."""
    d = progress.load(project) if (project / "_ai" / "progress.json").is_file() else {"stages": {}}
    fr = freshness(project)
    inputs = _project_inputs(source, project)
    labels = {"publish-info": "Publishing info", "transcribe": "transcription", "cutlist": "cut list",
              "graphics-plan": "graphics plan", "broll": "b-roll index", "resolve-build": "Resolve timeline",
              "mckay-edit": "your edit", "export-video": "rendered video",
              "transcribe-final": "final transcript", "export-project": "project export"}
    labels.update({k: l.split(":")[0].split("(")[0].strip().lower()
                   for k, l, _ in list(progress.STAGES) + SYNTHETIC_STAGES if k not in labels})
    running = (d.get("now") or {}).get("stage")
    checkpoint = checkpoint_state(project)
    stage_by_key = {k: (k, l, w) for k, l, w in list(progress.STAGES) + SYNTHETIC_STAGES}
    allowed = dest_steps_for(source, project)
    ordered = [stage_by_key[k] for k in allowed if k in stage_by_key]
    out = {}
    for key, label, _who in ordered:
        st = d["stages"].get(key, {}).get("status", "not started")
        if st == "running" or key == running:
            out[key] = {"state": "running", "label": "Running", "waiting_on": []}
            continue
        if key in OTHER_AI_STEPS and _other_instructions_missing(source, project):
            out[key] = {"state": "waiting",
                        "label": "Waiting on instructions: write a prompt in Instructions for this video (Other has no rules)",
                        "waiting_on": ["instructions"]}
            continue
        if key == "mckay-edit":
            # Always pressable (2026-12-24): McKay may export during any
            # phase, even before a build or while earlier steps are stale.
            if checkpoint.get("marked"):
                out[key] = {"state": "done", "label": "Done", "waiting_on": []}
            else:
                out[key] = {"state": "needs-review", "label": "Needs review: waiting on your edit",
                            "waiting_on": []}
            continue
        if key in FINISH_STEPS and not checkpoint.get("marked"):
            out[key] = {"state": "waiting", "label": "Waiting on your edit",
                        "waiting_on": ["your edit"]}
            continue
        if key == "learn-edit" and not final_transcript(project):
            out[key] = {"state": "waiting", "label": "Waiting on final transcript",
                        "waiting_on": ["final transcript"]}
            continue
        if st == "failed":
            out[key] = {"state": "failed", "label": "Failed", "waiting_on": []}
        elif st in ("done", "skipped"):
            stale_why = ""
            if key in FINISH_STEPS or key == "learn-edit":
                stale_why = _finish_stale_reason(source, project, key, checkpoint)
            if stale_why:
                out[key] = {"state": "stale", "label": f"Stale: {stale_why}", "waiting_on": []}
            elif key == "learn-edit":
                doc = learn_suggestions(project) or {}
                pending = [x for x in doc.get("suggestions", []) if x.get("status") == "pending"]
                if pending:
                    out[key] = {"state": "needs-review",
                                "label": f"Needs review: {len(pending)} suggestion(s)",
                                "waiting_on": []}
                else:
                    out[key] = {"state": "done", "label": "Done", "waiting_on": []}
            elif (fr.get(key) or {}).get("state") in REDO:
                why = ", ".join((fr.get(key) or {}).get("why") or [])
                out[key] = {"state": "stale", "label": "Stale" + (f": {why} changed" if why else ""),
                            "waiting_on": []}
            else:
                out[key] = {"state": "done", "label": "Done", "waiting_on": []}
        else:
            needs_in, needs_step = step_deps_for(source, project).get(key, ([], []))
            missing = [INPUT_LABEL[i] for i in needs_in if not inputs.get(i)]
            missing += [labels.get(k, k) for k in needs_step
                        if out.get(k, {}).get("state") not in ("done",)
                        and not (k == "resolve-build"
                                 and out.get(k, {}).get("state") == "stale")]
            if missing:
                out[key] = {"state": "waiting", "label": "Waiting on " + missing[0],
                            "waiting_on": missing}
            elif key in MANUAL_REVIEW:
                out[key] = {"state": "needs-review", "label": "Needs review", "waiting_on": []}
            else:
                out[key] = {"state": "ready", "label": "Ready", "waiting_on": []}
    return {"inputs": inputs, "steps": out, "checkpoint": checkpoint,
            "destination": video_style(project, source), "destination_steps": allowed}


def possible_steps(source, project):
    """Ordered steps Do what's possible can run now: Ready or Stale, Auto on,
    with prerequisites satisfied by done steps or earlier steps in this run.
    Finish and Learn steps only join when their Auto switch is on, and Finish
    never joins before the Your edit checkpoint is marked (their state is
    Waiting on your edit until then)."""
    info = step_states(source, project)
    inputs, states = info["inputs"], info["steps"]
    auto = auto_steps()
    done = {k for k, v in states.items() if v["state"] == "done"}
    seq = []
    for key in dest_steps_for(source, project):
        if key not in STEP_CMDS or not auto.get(key, False):
            continue
        state = states.get(key, {}).get("state")
        if "instructions" in (states.get(key, {}).get("waiting_on") or []):
            continue   # Other: no written prompt yet, AI steps cannot run
        if state not in ("ready", "stale", "waiting", "done"):
            continue
        needs_in, needs_step = step_deps_for(source, project).get(key, ([], []))
        inputs_ok = all(inputs.get(i) or (i in ("aroll", "broll") and "organize" in seq
                                          and inputs.get("footage"))
                        for i in needs_in)
        if not inputs_ok or not all(k in done or k in seq for k in needs_step):
            continue
        if state in ("ready", "stale", "waiting"):
            seq.append(key)
        elif state == "done" and any(dep in seq for dep in _all_deps(key)) and \
                key in MANUAL_ONLY_STEPS:
            seq.append(key)   # downstream Finish or Learn redo after a re-render
    waiting = {k: v["waiting_on"] for k, v in states.items()
               if v["state"] == "waiting" and k not in seq}
    return seq, waiting, info



# ---------- Edit groups, checkpoint, Finish and Learn (2026-12-21) ----------
# Five groups on the Edit tab. Prep and First cut run the existing AI-OPS
# pipeline steps. Your edit is a manual checkpoint that hard-blocks Finish.
# Finish exports the .drp and the rendered video, transcribes the render and
# updates Publishing Info chapters. Learn compares the final transcript with
# the cut list kept words and proposes rule changes for McKay to accept,
# edit or decline. Accepted rules go to directions.json custom rules through
# directions.add_rule, never into code. compare-edit stays in Learn as the
# optional timeline-based comparison; it reads the Resolve timeline, while
# Learn reads words only (no b-roll swaps, graphics or timing).
EDIT_GROUPS = [
    ("prep", "Prep", ["organize", "transcribe", "broll", "aroll-eval", "publish-info"]),
    ("first", "First cut", ["project-plan", "cutlist", "graphics-plan", "graphics-approval",
                            "render-graphics", "broll-plan", "resolve-build", "claude-review"]),
    ("your", "Your edit", ["mckay-edit"]),
    ("finish", "Finish", ["export-project", "export-video", "transcribe-final", "publish-final"]),
    ("learn", "Learn", ["learn-edit", "compare-edit"]),
]
GROUP_OF = {k: g for g, _label, keys in EDIT_GROUPS for k in keys}
GROUP_LABEL = {g: label for g, label, _keys in EDIT_GROUPS}
# Steps Cutroom runs itself instead of through aiops.py. publish-final keeps
# its old key and progress stage, but now updates chapters in place and
# preserves the rest of Publishing Info.md (backup in _ai/publishing).
INTERNAL_STEPS = {"transcribe-final", "publish-final", "learn-edit"}
FINISH_STEPS = ["export-project", "export-video", "transcribe-final", "publish-final"]
# Exports and Learn never run from Start, Continue or the queue. They run
# from the Finish or Learn group play, the primary button, their own play
# button, or Do what's possible when their Auto switch is on.
MANUAL_ONLY_STEPS = set(FINISH_STEPS) | {"learn-edit"}
OPTIONAL_STEPS = {"claude-review", "compare-edit"}
SYNTHETIC_STAGES = [("transcribe-final", "Transcribe final render", "script"),
                    ("learn-edit", "Learn from your final edit", "script")]
ALL_STAGE_KEYS = [k for _g, _l, keys in EDIT_GROUPS for k in keys]
GROUP_RUN = {"active": False, "project": None, "version": 1, "steps": [], "cancel": False, "label": ""}
GROUP_LOCK = threading.Lock()
LEARN_DECLINED_GLOBAL = AI_OPS / "config" / "learn-final-declined.json"


def _gjload(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _jwrite(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def checkpoint_state(project):
    """Your edit checkpoint for one version work root: _ai/checkpoint.json.
    Legacy projects with mckay-edit already done count as marked."""
    d = _gjload(Path(project) / "_ai" / "checkpoint.json", {}) or {}
    if "marked" not in d:
        st = {}
        try:
            st = progress.load(project)["stages"].get("mckay-edit", {})
        except Exception:
            pass
        if st.get("status") in ("done", "skipped"):
            return {"marked": True, "marked_at": st.get("ended") or "", "mark_count": 0,
                    "legacy": True, "history": []}
        return {"marked": False, "marked_at": "", "mark_count": 0, "history": []}
    d.setdefault("mark_count", 0)
    d.setdefault("history", [])
    return d


def finish_meta(project):
    return _gjload(Path(project) / "_ai" / "finish.json", {}) or {}


def _file_id(path):
    p = Path(path)
    try:
        s = p.stat()
        return {"file": str(p), "name": p.name, "size": s.st_size, "mtime": int(s.st_mtime)}
    except OSError:
        return None


def final_render(project):
    """The rendered final video: the one Finish recorded, else a root
    "Video Title - Rendered" file, else an older Exports timestamped render
    or finished video in the work root. Transcribe-final, publish-final and
    Learn all use this lookup."""
    project = Path(project)
    meta = (finish_meta(project).get("steps") or {}).get("export-video") or {}
    return RENDER.find_final_render(project, meta.get("file"))


def final_transcript(project):
    """_ai/final-transcript.json if present, else the older cache that
    publish-final wrote in _ai/publishing."""
    project = Path(project)
    d = _gjload(project / "_ai" / "final-transcript.json")
    if d and d.get("words") is not None:
        return d
    old = _gjload(project / "_ai" / "publishing" / "final-transcript.json")
    if old and old.get("words") is not None:
        return {"words": old["words"], "legacy_key": old.get("key", "")}
    return None


def _transcript_id(project):
    f = Path(project) / "_ai" / "final-transcript.json"
    if f.is_file():
        return _file_id(f)
    d = final_transcript(project)
    return {"legacy_key": d.get("legacy_key", "")} if d else None


def learn_suggestions(project):
    return _gjload(Path(project) / "_ai" / "learn-suggestions.json")


def _stage_status(project, key):
    try:
        return progress.load(project)["stages"].get(key, {})
    except Exception:
        return {}


def _ended_epoch(stage):
    try:
        from datetime import datetime as _dt
        return _dt.fromisoformat(stage.get("ended") or "").timestamp()
    except Exception:
        return 0


def _finish_stale_reason(source, project, key, checkpoint):
    """Why a done Finish or Learn step is stale, or '' when it is current.
    Re-marking Your edit stales timeline-dependent steps. A new render
    stales the final transcript, Publishing Info update and Learn. A new
    final transcript stales Publishing Info update and Learn."""
    stage = _stage_status(project, key)
    if stage.get("status") not in ("done", "skipped"):
        return ""
    meta = (finish_meta(project).get("steps") or {}).get(key) or {}
    if checkpoint.get("marked"):
        if meta and int(meta.get("mark_count") or 0) < int(checkpoint.get("mark_count") or 0):
            return "your edit changed"
        if not meta and checkpoint.get("marked_at_epoch") and \
                _ended_epoch(stage) < float(checkpoint["marked_at_epoch"]) - 1:
            return "your edit changed"
    render = final_render(project)
    render_id = _file_id(render) if render else None
    if key == "transcribe-final":
        tr = final_transcript(project)
        if not tr:
            return "final transcript is missing"
        if render_id and tr.get("source_name") and \
                (tr.get("source_name") != render_id["name"] or
                 int(tr.get("source_size") or 0) != render_id["size"] or
                 int(tr.get("source_mtime") or 0) != render_id["mtime"]):
            return "the render changed"
    if key in ("publish-final", "learn-edit"):
        if meta.get("render") and render_id and meta["render"].get("name") != render_id["name"]:
            return "the render changed"
        if meta.get("render") and render_id and \
                int(meta["render"].get("mtime") or 0) != render_id["mtime"]:
            return "the render changed"
        tid = _transcript_id(project)
        if meta.get("transcript") and tid and meta["transcript"] != tid:
            return "the final transcript changed"
    if key == "learn-edit":
        doc = learn_suggestions(project)
        if not doc:
            return "suggestions are missing"
        tid = _transcript_id(project)
        if doc.get("transcript_id") and tid and doc["transcript_id"] != tid:
            return "the final transcript changed"
    return ""


def group_steps(source, project, group):
    """Steps a group play runs: Ready or Stale automatic steps in dependency
    order, including steps unblocked by earlier steps in the same run and
    done steps that must redo because an earlier step in the group redoes.
    Manual review steps and optional steps are never included. Finish steps
    are included only after the Your edit checkpoint is marked."""
    allowed = set(dest_steps_for(source, project))
    keys = [k for k in next((ks for g, _l, ks in EDIT_GROUPS if g == group), []) if k in allowed]
    info = step_states(source, project)
    states, inputs = info["steps"], info["inputs"]
    done = {k for k, v in states.items() if v["state"] == "done"}
    seq = []
    for key in keys:
        if key in OPTIONAL_STEPS or key in MANUAL_REVIEW or key == "mckay-edit":
            continue
        state = states.get(key, {}).get("state")
        if state in ("ready", "stale"):
            seq.append(key)
            continue
        if state == "done" and any(dep in seq for dep in _all_deps(key)):
            seq.append(key)   # downstream of a redo in this group
            continue
        if state == "waiting" and "instructions" not in (states.get(key, {}).get("waiting_on") or []):
            needs_in, needs_step = step_deps_for(source, project).get(key, ([], []))
            inputs_ok = all(inputs.get(i) or (i in ("aroll", "broll") and "organize" in seq
                                              and inputs.get("footage"))
                            for i in needs_in)
            if inputs_ok and all(k in done or k in seq for k in needs_step):
                seq.append(key)
    return seq


def _all_deps(key):
    seen, stack = set(), list(STEP_DEPS.get(key, ([], []))[1])
    while stack:
        k = stack.pop()
        if k in seen:
            continue
        seen.add(k)
        stack += STEP_DEPS.get(k, ([], []))[1]
    return seen


def group_states(source, project):
    """Aggregate state per group for the Edit tab headers."""
    info = step_states(source, project)
    states = info["steps"]
    out = []
    allowed = set(dest_steps_for(source, project))
    for group, label, all_keys in EDIT_GROUPS:
        keys = [k for k in all_keys if k in allowed]
        core = [k for k in keys if k not in OPTIONAL_STEPS]
        sts = [states.get(k, {}).get("state", "waiting") for k in core]
        runnable = group_steps(source, project, group)
        if "running" in sts:
            agg, agg_label = "running", "Running"
        elif "failed" in sts:
            agg, agg_label = "failed", "Failed"
        elif all(s == "done" for s in sts):
            agg, agg_label = "done", "Done"
        elif "needs-review" in sts:
            agg, agg_label = "needs-review", "Needs review"
        elif runnable and any(states.get(k, {}).get("state") == "stale" for k in runnable):
            agg, agg_label = "stale", "Stale"
        elif runnable:
            agg, agg_label = "ready", "Ready"
        elif "stale" in sts:
            agg, agg_label = "stale", "Stale"
        elif "ready" in sts:
            agg, agg_label = "ready", "Ready"
        else:
            first = next((k for k in core if states.get(k, {}).get("state") == "waiting"), None)
            agg = "waiting"
            agg_label = states.get(first, {}).get("label", "Waiting") if first else "Waiting"
        counts = {}
        for s in sts:
            counts[s] = counts.get(s, 0) + 1
        out.append({"key": group, "label": label, "steps": keys, "state": agg,
                    "state_label": agg_label, "runnable": runnable, "counts": counts})
    return out


def primary_action(source, project):
    """The next obvious thing, for the primary button at the top of Edit."""
    groups = group_states(source, project)
    states = step_states(source, project)["steps"]
    checkpoint = checkpoint_state(project)
    if GROUP_RUN["active"] or busy():
        return {"label": "Working...", "action": "none", "group": "",
                "detail": "A run is going. Stop it from the top card if you need to."}
    # Finish first once the checkpoint is marked, even if Prep is stale
    # from a code change. Stale Prep can be re-run from its group.
    if checkpoint.get("marked"):
        fin = next((g for g in groups if g["key"] == "finish"), None)
        if fin and fin["runnable"]:
            return {"label": "Run Finish", "action": "run-group", "group": "finish",
                    "steps": fin["runnable"],
                    "detail": "Your edit is marked done. Runs " + ", ".join(fin["runnable"]) + " in order."}
    for g in groups:
        if g["key"] in ("prep", "first", "finish", "learn") and g["runnable"]:
            return {"label": f"Run {g['label']}", "action": "run-group", "group": g["key"],
                    "steps": g["runnable"],
                    "detail": "Runs " + ", ".join(g["runnable"]) + " in order."}
    if states.get("mckay-edit", {}).get("state") == "needs-review" and not checkpoint.get("marked"):
        return {"label": "Waiting on your edit", "action": "none", "group": "your",
                "detail": "Finish your edit in Resolve, then press I finished my edit in Your edit. "
                          "Finish stays blocked until then."}
    doc = learn_suggestions(project) or {}
    pending = [s for s in doc.get("suggestions", []) if s.get("status") == "pending"]
    if pending:
        return {"label": "Review Learn suggestions", "action": "scroll-learn", "group": "learn",
                "detail": f"{len(pending)} suggestion(s) from your final edit are waiting in Learn."}
    if states.get("graphics-approval", {}).get("state") == "needs-review":
        return {"label": "Review the graphics plan", "action": "scroll-first", "group": "first",
                "detail": "Approve or untick graphics in First cut, then render them."}
    core = [k for k in dest_steps_for(source, project) if k not in OPTIONAL_STEPS]
    if core and all(states.get(k, {}).get("state") == "done" for k in core):
        return {"label": "All done", "action": "none", "group": "",
                "detail": "Prep, First cut, Your edit, Finish and Learn are all done."}
    failed = [k for k in core if states.get(k, {}).get("state") == "failed"]
    if failed:
        return {"label": f"Fix {failed[0]}", "action": "none", "group": GROUP_OF.get(failed[0], ""),
                "detail": "A step failed. The top card says what to do."}
    waiting = [(k, states[k].get("label", "")) for k in core
               if states.get(k, {}).get("state") == "waiting"]
    if waiting:
        return {"label": waiting[0][1] or "Waiting", "action": "none",
                "group": GROUP_OF.get(waiting[0][0], ""),
                "detail": "Add the missing input, or run an earlier group."}
    return {"label": "Nothing to run", "action": "none", "group": "", "detail": ""}


def _record_finish(project, key, extra=None):
    meta = finish_meta(project)
    steps = meta.setdefault("steps", {})
    entry = {"mark_count": int(checkpoint_state(project).get("mark_count") or 0),
             "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    render = final_render(project)
    if render:
        entry["render"] = _file_id(render)
    tid = _transcript_id(project)
    if tid:
        entry["transcript"] = tid
    if extra:
        entry.update(extra)
    steps[key] = entry
    _jwrite(Path(project) / "_ai" / "finish.json", meta)
    return entry


def _sequence_thread(name, source, project, version, steps, model_id, label):
    """Run steps in order: existing pipeline steps through aiops.py one at a
    time (so group order is honored, Finish exports .drp before rendering),
    internal steps here. Stops at the first failure or on Stop."""
    ok_all = True
    try:
        for step in steps:
            if GROUP_RUN["cancel"]:
                ok_all = False
                progress.note(project, f"{label} stopped by McKay before {step}", "McKay")
                break
            if step in INTERNAL_STEPS:
                rc, msg = _run_internal_step(name, source, project, version, step, model_id)
            else:
                rc, msg = _run_aiops_step(name, source, project, version, step, model_id)
            if rc != 0:
                ok_all = False
                log(f"{label} stopped at {step}: {msg}")
                break
            if step in FINISH_STEPS or step == "learn-edit":
                extra = {}
                if step == "export-video":
                    placed = _place_render_in_root(source, project)
                    if placed:
                        extra["file"] = str(placed)
                if step == "export-project":
                    drps = sorted(Path(project).glob("*.drp"), key=lambda f: f.stat().st_mtime)
                    if drps:
                        extra["file"] = str(drps[-1])
                _record_finish(project, step, extra)
        if ok_all:
            progress.note(project, f"{label} finished: {', '.join(steps)}", "McKay")
    except Exception as e:  # noqa: BLE001
        log(f"{label} crashed: {e!r}")
        try:
            progress.note(project, f"{label} stopped: {e}", "script")
        except Exception:
            pass
    finally:
        with GROUP_LOCK:
            GROUP_RUN.update(active=False, steps=[], cancel=False, label="")
        STATE["proc"] = None


def start_sequence(name, source, project, version, steps, model_id, label):
    with GROUP_LOCK:
        if GROUP_RUN["active"]:
            return {"ok": False, "msg": "A group run is already going. One at a time."}
        GROUP_RUN.update(active=True, project=name, version=version, steps=list(steps),
                         cancel=False, label=label)
    threading.Thread(target=_sequence_thread,
                     args=(name, source, project, version, list(steps), model_id, label),
                     daemon=True).start()
    return {"ok": True, "version": version, "steps": list(steps),
            "msg": f"{label}: running {', '.join(steps)} in order."}


def _run_aiops_step(name, source, project, version, step, model_id):
    args = ["edit", str(source), "--agent", "McKay", "--version", str(version),
            "--steps", step]
    if model_id:
        args += ["--model", str(model_arg(model_id))]
    if step == "resolve-build":
        args.append("--go")
    def render_snapshot():
        out = {}
        for folder in (Path(project), Path(project) / "Exports"):
            if folder.is_dir():
                for f in folder.iterdir():
                    if f.is_file() and f.suffix.lower() in RENDER.VIDEO_SUFFIXES:
                        st = f.stat()
                        out[str(f)] = (st.st_size, st.st_mtime_ns)
        return out
    before = render_snapshot() if step == "export-video" else {}
    spawn(args, name, model_id, version)
    proc = STATE["proc"]
    rc = proc.wait()
    if step == "export-video" and rc == 0:
        after = render_snapshot()
        changed = [Path(p) for p, sig in after.items() if before.get(p) != sig]
        if changed:
            GROUP_RUN["new_render"] = str(max(changed, key=lambda f: f.stat().st_mtime))
    stage = _stage_status(project, step)
    if rc == 0 and stage.get("status") == "failed":
        rc = 1
    return rc, stage.get("note", "")


def _place_render_in_root(source, project):
    """Keep the Finish render in the project root as
    "Video Title - Rendered.mp4". The export step normally writes that exact
    name. This also repairs an older Exports/timestamped result from this run.
    An existing exact render is never overwritten: a collision gets a
    timestamp suffix and is logged."""
    project = Path(project)
    src = GROUP_RUN.pop("new_render", None)
    if not src or not Path(src).is_file():
        return final_render(project)
    src = Path(src)
    exact = RENDER.exact_render_path(project, source, src.suffix.lower())
    if src.parent == project and (src == exact or RENDER._is_render_name(src)):
        progress.note(project, f"final render in project root: {src.name}", "script")
        return src
    dest, exact, collided = RENDER.render_target(project, source, src.suffix.lower())
    try:
        os.replace(src, dest)
    except OSError:
        import shutil as _sh
        _sh.move(src, dest)
    if collided:
        progress.note(project,
                      f"final render name collision: {exact.name} already existed, "
                      f"kept it and saved this render as {dest.name} in the project root",
                      "script")
        log(f"render name collision in {project}: kept {exact.name}, saved {dest.name}")
    else:
        progress.note(project, f"final render in project root: {dest.name}", "script")
    return dest


def _internal_lock(source, project, version, step):
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(json.dumps({"pid": os.getpid(), "project": str(source),
                                "version": version,
                                "version_label": v_label(version),
                                "source_root": str(source), "work_root": str(project),
                                "agent": "Cutroom", "stage": step,
                                "started": time.strftime("%Y-%m-%dT%H:%M:%S")}),
                    encoding="utf-8")


def _run_internal_step(name, source, project, version, step, model_id):
    t0 = time.time()
    progress.start(project, step, "script", note="Cutroom Finish/Learn step",
                   pid=os.getpid(), log=f"_ai/logs/{step}.log")
    _internal_lock(source, project, version, step)
    try:
        if step == "transcribe-final":
            rc, msg = _transcribe_final(name, source, project, version)
        elif step == "publish-final":
            rc, msg = _publish_update(name, source, project, version, model_id)
        elif step == "learn-edit":
            rc, msg = _learn_run(name, source, project, version)
        else:
            rc, msg = 1, f"unknown internal step {step}"
    except Exception as e:  # noqa: BLE001
        rc, msg = 1, f"{step} failed: {e}"
    finally:
        try:
            info = json.loads(LOCK.read_text(encoding="utf-8"))
            if info.get("stage") == step and info.get("pid") == os.getpid():
                LOCK.unlink(missing_ok=True)
        except (OSError, ValueError):
            pass
    progress.finish(project, step, "done" if rc == 0 else "failed", "script", msg,
                    seconds=time.time() - t0)
    return rc, msg


def _transcribe_final(name, source, project, version):
    """Transcribe the final render with the existing faster-whisper stack.
    Runs as a subprocess so Stop can cancel it and progress stays visible."""
    render = final_render(project)
    if not render:
        return 1, "No final render found. Run Render video first."
    out_json = Path(project) / "_ai" / "final-transcript.json"
    code = (
        "import json, sys, time\n"
        "from pathlib import Path\n"
        "render, out = Path(sys.argv[1]), Path(sys.argv[2])\n"
        "ai_ops = Path(sys.argv[3])\n"
        "print('Transcribing ' + render.name + ' (faster-whisper large-v3-turbo)...', flush=True)\n"
        "sys.path.insert(0, str(ai_ops / 'scripts'))\n"
        "from whisper_cuda import transcribe_audio\n"
        "local = Path(r'D:\\AI\\LLMs\\whisper') / 'faster-whisper-large-v3-turbo'\n"
        "model_ref = str(local) if (local / 'model.bin').is_file() else 'large-v3-turbo'\n"
        "sys.path.insert(0, str(ai_ops / 'playbooks' / 'aroll-transcript' / 'scripts'))\n"
        "from transcribe_aroll import decode_audio\n"
        "audio, _info = decode_audio(render)\n"
        "segs, info = transcribe_audio(model_ref, audio, language='en', beam_size=5, temperature=0,"
        " word_timestamps=True, vad_filter=True, condition_on_previous_text=False)\n"
        "words, segments = [], []\n"
        "for sg in segs:\n"
        "    segments.append({'start': round(sg.start, 2), 'end': round(sg.end, 2),"
        " 'text': sg.text.strip()})\n"
        "    for w in (sg.words or []):\n"
        "        if w.word.strip():\n"
        "            words.append({'word': w.word.strip(), 'start': round(w.start, 2),"
        " 'end': round(w.end, 2)})\n"
        "    print('Transcribed to %.0f s, %d words' % (sg.end, len(words)), flush=True)\n"
        "st = render.stat()\n"
        "doc = {'source_file': str(render), 'source_name': render.name,"
        " 'source_size': st.st_size, 'source_mtime': int(st.st_mtime),"
        " 'transcribed_at': time.strftime('%Y-%m-%d %H:%M:%S'),"
        " 'duration_seconds': round(words[-1]['end'], 2) if words else 0,"
        " 'words': words, 'segments': segments}\n"
        "out.parent.mkdir(parents=True, exist_ok=True)\n"
        "out.write_text(json.dumps(doc, indent=1), encoding='utf-8')\n"
        "print('Done: %d words' % len(words), flush=True)\n"
    )
    log_path = Path(project) / "_ai" / "logs" / "transcribe-final.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update(version_env(source, version))
    with open(log_path, "a", encoding="utf-8") as log_fh:
        proc = subprocess.Popen([PYTHON, "-c", code, str(render), str(out_json), str(AI_OPS)],
                                cwd=str(AI_OPS), stdin=subprocess.DEVNULL, env=env,
                                stdout=log_fh, stderr=subprocess.STDOUT,
                                creationflags=NO_WINDOW | NEW_GROUP)
        STATE.update(proc=proc, project=name, version=version,
                     cmd="transcribe-final", started=time.time())
        t0 = time.time()
        while proc.poll() is None:
            if GROUP_RUN["cancel"]:
                proc.kill()
                break
            lines = tail(log_path, 5)
            progress.heartbeat(project, "transcribe-final",
                               lines[-1] if lines else "transcribing",
                               time.time() - t0)
            try:
                os.utime(LOCK, None)
            except OSError:
                pass
            time.sleep(3)
        rc = proc.wait()
    if GROUP_RUN["cancel"]:
        return 1, "stopped by McKay"
    if rc != 0 or not out_json.is_file():
        lines = tail(log_path, 5)
        return 1, "Transcription failed. " + (lines[-1] if lines else f"exit {rc}")
    doc = _gjload(out_json, {}) or {}
    words = doc.get("words", [])
    md = [f"# Final transcript: {render.name}", "",
          f"Transcribed {doc.get('transcribed_at', '')} from {render.name}. "
          "Words only, with final video times.", ""]
    cur_t, cur = None, []
    for w in words:
        if cur_t is None:
            cur_t = w["start"]
        cur.append(w["word"])
        if w["end"] - cur_t >= 25 and w["word"].endswith((".", "?", "!")):
            md.append(f"**{_fmt_time(cur_t)}** " + " ".join(cur))
            md.append("")
            cur_t, cur = None, []
    if cur:
        md.append(f"**{_fmt_time(cur_t or 0)}** " + " ".join(cur))
        md.append("")
    (Path(project) / "_ai" / "final-transcript.md").write_text(
        "\n".join(md).replace("\u2014", ", "), encoding="utf-8")
    legacy = Path(project) / "_ai" / "publishing" / "final-transcript.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    st = render.stat()
    legacy.write_text(json.dumps(
        {"key": f"{render.name}|{st.st_size}|{int(st.st_mtime)}", "words": words}),
        encoding="utf-8")
    return 0, f"{len(words)} words from {render.name} in _ai/final-transcript.json"


def _fmt_time(t):
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def _chapter_blocks(words, block=25.0):
    blocks, cur_t, cur = [], None, []
    for w in words:
        if cur_t is None:
            cur_t = w["start"]
        cur.append(w["word"])
        if w["end"] - cur_t >= block and w["word"].endswith((".", "?", "!")):
            blocks.append((cur_t, " ".join(cur)))
            cur_t, cur = None, []
    if cur:
        blocks.append((cur_t or 0.0, " ".join(cur)))
    return blocks


def _chapters_llm(blocks, length, model_id, source, version):
    """Chapter titles from the local AI, times only from transcript blocks.
    Returns [] when the local AI is not available, caller falls back."""
    base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1")
    model = os.environ.get("AIOPS_LLM_MODEL", "qwen4")
    started = False
    try:
        urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5)
    except Exception:
        env = model_env(dict(os.environ), model_id)
        env.update(version_env(source, version))
        subprocess.call([PYTHON, str(AI_OPS / "scripts" / "llm_server.py"), "start"],
                        env=env, creationflags=NO_WINDOW, timeout=600)
        started = True
    try:
        listing = "\n".join(f"{_fmt_time(t)} | {x[:220]}" for t, x in blocks)
        payload = {"model": model, "temperature": 0.3, "max_tokens": 1200,
                   "chat_template_kwargs": {"enable_thinking": False},
                   "messages": [
                       {"role": "system", "content":
                        "You write YouTube chapters. Reply with JSON only: "
                        "{\"chapters\": [{\"time\": \"0:00\", \"title\": \"...\"}]}. "
                        "Use only the block times given. First chapter 0:00. "
                        "At least 10 seconds apart. 3 to 12 chapters. Short plain titles, "
                        "no prices, no em dashes.\n\n" + DEST.layer_text(project=v_work(source, version))},
                       {"role": "user", "content":
                        f"Finished video, {_fmt_time(length)} long. Transcript blocks:\n{listing}"}]}
        req = urllib.request.Request(base.rstrip("/") + "/chat/completions",
                                     data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=900) as r:
            text = json.loads(r.read())["choices"][0]["message"]["content"]
        import re as _re
        data = json.loads(_re.search(r"\{.*\}", text, _re.S).group(0))
        allowed = {_fmt_time(t): t for t, _x in blocks}
        out, last = [], -99
        for c in data.get("chapters") or []:
            if isinstance(c, dict) and c.get("time") in allowed and \
                    allowed[c["time"]] - last >= 10 and str(c.get("title") or "").strip():
                title = str(c["title"]).replace("\u2014", ", ").strip()[:80]
                out.append((allowed[c["time"]], title))
                last = allowed[c["time"]]
        if out:
            out[0] = (0.0, out[0][1])
        return out if len(out) >= 3 else []
    except Exception as e:  # noqa: BLE001
        log(f"chapter titles from local AI failed: {e!r}")
        return []
    finally:
        if started:
            subprocess.call([PYTHON, str(AI_OPS / "scripts" / "llm_server.py"), "stop"],
                            creationflags=NO_WINDOW, timeout=120)


def _chapters_fallback(blocks, length):
    """Deterministic chapters when the local AI is unavailable: a chapter
    every few minutes at a block start, titled from its first words."""
    if not blocks:
        return []
    step = max(60.0, length / 8) if length else 120.0
    out, last = [(0.0, "Intro")], 0.0
    for t, text in blocks:
        if t - last >= step and t > 10:
            words = [w.strip(".,!?") for w in text.split() if w.strip(".,!?")][:6]
            title = " ".join(words).strip()
            out.append((t, (title[:1].upper() + title[1:]) if title else "More"))
            last = t
    return out


def _insert_chapters(md, chapters, render_name):
    """Insert or replace the Chapters block, preserving every other section.
    Existing format is a Chapters: list inside YouTube description."""
    import re as _re
    lines = md.splitlines()
    chapter_lines = ["Chapters:"] + [f"{_fmt_time(t)} {title}" for t, title in chapters]
    stamp = time.strftime("%Y-%m-%d %H:%M")
    for i, line in enumerate(lines):
        if line.startswith("**Plan**") or line.startswith("**Final**"):
            lines[i] = (f"**Final** ({stamp}): chapters updated from the finished video "
                        f"{render_name}. The rest of this file was kept as it was.")
            break
    start = None
    for i, line in enumerate(lines):
        if line.strip().lower() in ("chapters:", "## chapters"):
            start = i
            break
    if start is not None:
        end = start + 1
        while end < len(lines) and _re.match(r"^\d+:\d{2}(:\d{2})?\s+\S", lines[end].strip()):
            end += 1
        lines[start:end] = chapter_lines
        return "\n".join(lines).rstrip() + "\n"
    desc = next((i for i, l in enumerate(lines) if l.strip() == "## YouTube description"), None)
    if desc is not None:
        insert_at = len(lines)
        for i in range(desc + 1, len(lines)):
            if lines[i].startswith("## ") or lines[i].startswith("Products in this video:") or \
                    lines[i].startswith("Disclosure:"):
                insert_at = i
                break
        lines[insert_at:insert_at] = chapter_lines + [""]
        return "\n".join(lines).rstrip() + "\n"
    return md.rstrip() + "\n\n## Chapters\n\n" + "\n".join(chapter_lines[1:]) + "\n"


def _publish_update(name, source, project, version, model_id):
    tr = final_transcript(project)
    if not tr or not tr.get("words"):
        return 1, "No final transcript yet. Run Transcribe final render first."
    words = tr["words"]
    length = words[-1]["end"] if words else 0
    blocks = _chapter_blocks(words)
    chapters = _chapters_llm(blocks, length, model_id, source, version)
    how = "local AI chapter titles"
    if not chapters:
        chapters = _chapters_fallback(blocks, length)
        how = "plain chapters from the transcript (local AI was not available)"
    if not chapters:
        return 1, "No chapters could be made from the final transcript."
    out = Path(project) / "Publishing Info.md"
    render = final_render(project)
    render_name = render.name if render else "the final render"
    if out.is_file():
        md = out.read_text(encoding="utf-8", errors="replace")
        backup_dir = Path(project) / "_ai" / "publishing"
        backup_dir.mkdir(parents=True, exist_ok=True)
        (backup_dir / f"Publishing Info {time.strftime('%Y%m%d-%H%M%S')}.md").write_text(
            md, encoding="utf-8")
    else:
        title = source.name.split(" - ", 1)[-1]
        md = (f"# Publishing info: {title}\n\n## YouTube description\n\n"
              "(McKay adds the intro, disclosure and product links himself. "
              "Only the chapters below are generated.)\n")
    out.write_text(_insert_chapters(md, chapters, render_name).replace("\u2014", ", "),
                   encoding="utf-8")
    return 0, (f"{len(chapters)} chapters at final times in Publishing Info.md ({how}); "
               "the rest of the file was kept, backup in _ai/publishing")


# ---------- Learn: final transcript vs cut list kept words ----------
_MARKERS = {"so", "and", "but", "well", "okay", "ok", "now", "then", "basically",
            "actually", "honestly", "yeah", "right", "like", "um", "uh", "alright"}
_FILLER_PHRASES = {("you", "know"), ("i", "mean"), ("kind", "of"), ("sort", "of")}


def _norm_tokens(text):
    import re as _re
    return _re.findall(r"[a-z0-9']+", str(text).lower())


def _kept_and_removed_words(project):
    """Kept words in cut list order, and removed words, from _ai/cut-list.json
    keep_ranges and the A-roll transcripts (aligned when present)."""
    project = Path(project)
    cut = _gjload(project / "_ai" / "cut-list.json")
    if not cut:
        return None, None, "No cut list yet. Run Cut list in First cut first."
    kept, removed = [], []
    for entry in cut.get("files", []):
        stem = Path(entry.get("source_file", "")).stem
        tj = None
        for folder in (project / "_ai" / "aligned", project / "_ai" / "transcripts"):
            hits = sorted(folder.rglob(stem + ".json")) if folder.is_dir() else []
            if hits:
                tj = hits[0]
                break
        if not tj:
            continue
        words = (_gjload(tj, {}) or {}).get("words", [])
        ranges = [(r["start"], r["end"]) for r in entry.get("keep_ranges", [])]
        reasons = entry.get("removals", [])
        for w in words:
            mid = (w["start"] + w["end"]) / 2
            item = {"word": w["word"].strip(), "start": w["start"], "end": w["end"],
                    "file": entry.get("source_file", stem)}
            if any(a <= mid <= b for a, b in ranges):
                kept.append(item)
            else:
                reason = next((r.get("reason", "") for r in reasons
                               if r.get("start", 0) - 0.1 <= mid <= r.get("end", 0) + 0.1), "")
                removed.append({**item, "reason": reason})
    if not kept:
        return None, None, "The cut list has no kept words with transcripts to compare."
    return kept, removed, ""


def _classify_segment(tokens, kind, reason=""):
    toks = list(tokens)
    if not toks:
        return "other"
    if all(t in _MARKERS for t in toks) or tuple(toks[:2]) in _FILLER_PHRASES or \
            (toks[0] in _MARKERS and len(toks) <= 4):
        return "discourse marker"
    if "repeat" in reason or "restart" in reason or "false start" in reason:
        return "repeated take"
    if any(any(ch.isdigit() for ch in t) for t in toks):
        return "number or spec detail"
    if len(toks) >= 18:
        return "long aside"
    return "other speech"


_RULES = {
    ("cut", "discourse marker"):
        "Cut sentence-starting discourse markers such as 'so', 'okay' and 'now' when they add no meaning.",
    ("restored", "discourse marker"):
        "Keep sentence-starting discourse markers such as 'so' and 'okay' when they help the flow. Do not cut them automatically.",
    ("cut", "repeated take"):
        "When a phrase is repeated or restarted, keep only the last complete attempt and cut the earlier attempt.",
    ("restored", "repeated take"):
        "When a phrase is repeated for emphasis and both attempts are complete, keep the repetition. Do not cut it as a retake.",
    ("cut", "long aside"):
        "Cut long asides that do not explain the product, its setup, or the test result.",
    ("restored", "long aside"):
        "Keep longer asides when they explain real use, setup, or a buying consideration. Do not cut them only for length.",
    ("cut", "number or spec detail"):
        "Cut spoken number and spec details that repeat what is already shown on screen or in the description.",
    ("restored", "number or spec detail"):
        "Keep spoken numbers and measurements when they support a claim, even if they also appear on screen.",
    ("cut", "other speech"):
        "Cut speech that does not help the viewer decide, set up, or use the product.",
    ("restored", "other speech"):
        "Keep speech that helps the viewer decide, set up, or use the product, even when it is not part of the main review section.",
    ("reordered", "section order"):
        "Order sections by importance to the buying decision, not strictly by recording order, when a later section answers the main question sooner.",
}


def learn_diff(kept, removed, final_words):
    """Align final transcript words against cut list kept words.
    Returns (suggestions, observations, summary). Deterministic heuristics:
    difflib alignment, restored segments matched against removed words,
    delete plus insert pairs with the same text counted as reordering."""
    import difflib
    import hashlib
    kept_tokens, kept_index = [], []
    for i, w in enumerate(kept):
        for tok in _norm_tokens(w["word"]):
            kept_tokens.append(tok)
            kept_index.append(i)
    final_tokens, final_index = [], []
    for i, w in enumerate(final_words):
        for tok in _norm_tokens(w["word"]):
            final_tokens.append(tok)
            final_index.append(i)
    removed_tokens = []
    for w in removed or []:
        removed_tokens += _norm_tokens(w["word"])
    removed_grams = set()
    for n in (3, 4, 5):
        for i in range(max(0, len(removed_tokens) - n + 1)):
            removed_grams.add(tuple(removed_tokens[i:i + n]))

    def quote(words):
        return " ".join(w["word"] for w in words)[:140]

    matcher = difflib.SequenceMatcher(a=kept_tokens, b=final_tokens, autojunk=False)
    deletes, inserts = [], []
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        if tag in ("delete", "replace") and a1 > a0:
            words = [kept[kept_index[i]] for i in range(a0, a1)]
            deletes.append({"tokens": kept_tokens[a0:a1], "words": words,
                            "time": words[0]["start"], "file": words[0].get("file", "")})
        if tag in ("insert", "replace") and b1 > b0:
            words = [final_words[final_index[i]] for i in range(b0, b1)]
            inserts.append({"tokens": final_tokens[b0:b1], "words": words,
                            "time": words[0]["start"], "file": "final video"})
    # Reordering: the same speech deleted at one place and inserted at another.
    reordered = []
    used_inserts = set()
    kept_deletes = []
    for d in deletes:
        match, best = None, 0.0
        if len(d["tokens"]) >= 4:
            for j, ins in enumerate(inserts):
                if j in used_inserts or len(ins["tokens"]) < 4:
                    continue
                ratio = difflib.SequenceMatcher(a=d["tokens"], b=ins["tokens"],
                                                autojunk=False).ratio()
                if ratio > best:
                    match, best = j, ratio
            if best < 0.75:
                match = None
        if match is not None:
            used_inserts.add(match)
            reordered.append({"delete": d, "insert": inserts[match]})
        else:
            kept_deletes.append(d)
    inserts = [ins for j, ins in enumerate(inserts) if j not in used_inserts]

    segments = []
    for d in kept_deletes:
        if len(d["tokens"]) < 2 and d["tokens"][0] not in _MARKERS:
            continue
        segments.append({"kind": "cut", "category": _classify_segment(d["tokens"], "cut"),
                         "evidence": {"time": round(d["time"], 1), "where": d["file"],
                                      "quote": quote(d["words"]),
                                      "detail": "Kept by the cut list, not in the final video."}})
    for ins in inserts:
        toks = ins["tokens"]
        if len(toks) < 2 and toks[0] not in _MARKERS:
            continue
        grams = {tuple(toks[i:i + n]) for n in (3, 4, 5)
                 for i in range(max(0, len(toks) - n + 1))}
        restored = bool(grams & removed_grams) or \
            (len(toks) < 3 and tuple(toks) in
             {tuple(removed_tokens[i:i + len(toks)])
              for i in range(max(0, len(removed_tokens) - len(toks) + 1))})
        kind = "restored" if restored else "added"
        reason = ""
        if restored:
            seg_text = " ".join(toks[:5])
            hit = next((w for w in (removed or [])
                        if seg_text.split()[0] in _norm_tokens(w["word"])), None)
            reason = (hit or {}).get("reason", "")
        segments.append({"kind": kind,
                         "category": _classify_segment(toks, kind, reason),
                         "evidence": {"time": round(ins["time"], 1), "where": "final video",
                                      "quote": quote(ins["words"]),
                                      "detail": ("Cut by the cut list, back in the final video."
                                                 if restored else
                                                 "In the final video, not in the cut list kept words.")}})
    for r in reordered:
        segments.append({"kind": "reordered", "category": "section order",
                         "evidence": {"time": round(r["insert"]["time"], 1),
                                      "where": "final video",
                                      "quote": quote(r["insert"]["words"]),
                                      "detail": f"Moved: cut list had it at source "
                                                f"{_fmt_time(r['delete']['time'])} in "
                                                f"{r['delete']['file']}."}})
    groups = {}
    for seg in segments:
        groups.setdefault((seg["kind"], seg["category"]), []).append(seg)
    suggestions, observations = [], []
    for (kind, category), segs in sorted(groups.items()):
        rule = _RULES.get((kind, category), "")
        section = "project-plan" if kind == "reordered" else "cutlist-intent"
        sig = hashlib.sha1(f"{kind}|{category}|{rule}".encode()).hexdigest()[:12]
        item = {"id": sig, "signature": sig, "kind": kind, "category": category,
                "count": len(segs), "section": section,
                "title": {"cut": "You cut speech the cut list kept",
                          "restored": "You restored speech the cut list cut",
                          "reordered": "You reordered kept speech",
                          "added": "Speech in the final video that the cut list did not keep"
                          }[kind] + f" ({category}, {len(segs)} time{'s' if len(segs) != 1 else ''})",
                "evidence": [s["evidence"] for s in segs[:6]], "status": "pending"}
        if kind == "added" or len(segs) < 2 or not rule:
            item["confidence"] = "observation"
            item["rule"] = ""
            item["note"] = ("Seen once, so this is an observation only, not a proposed rule."
                            if len(segs) < 2 else
                            "Observation only: this speech was not in the cut list, so no rule is proposed.")
            observations.append(item)
        else:
            item["confidence"] = "proposed rule"
            item["rule"] = rule
            item["note"] = f"Seen {len(segs)} times in this video."
            suggestions.append(item)
    summary = {"cut_segments": sum(1 for s in segments if s["kind"] == "cut"),
               "restored_segments": sum(1 for s in segments if s["kind"] == "restored"),
               "reordered_segments": sum(1 for s in segments if s["kind"] == "reordered"),
               "added_segments": sum(1 for s in segments if s["kind"] == "added"),
               "kept_words": len(kept), "final_words": len(final_words)}
    return suggestions, observations, summary


def _declined_signatures(project):
    sigs = set()
    for path in (Path(project) / "_ai" / "learn-declined.json", LEARN_DECLINED_GLOBAL):
        d = _gjload(path, {}) or {}
        sigs |= set(d.get("declined", [])) | set(d.get("accepted", []))
    return sigs


def _remember_decision(project, signature, decision):
    for path in (Path(project) / "_ai" / "learn-declined.json", LEARN_DECLINED_GLOBAL):
        d = _gjload(path, {}) or {}
        lst = d.setdefault(decision, [])
        if signature not in lst:
            lst.append(signature)
        try:
            _jwrite(path, d)
        except OSError as e:
            log(f"learn decision not saved to {path}: {e!r}")


def _learn_run(name, source, project, version):
    tr = final_transcript(project)
    if not tr or not tr.get("words"):
        return 1, "No final transcript yet. Run Finish first."
    kept, removed, err = _kept_and_removed_words(project)
    if err:
        return 1, err
    suggestions, observations, summary = learn_diff(kept, removed, tr["words"])
    decided = _declined_signatures(project)
    existing_rules = set()
    try:
        d = DIRS.load()
        for cfg in (d.get("prompts") or {}).values():
            for r in cfg.get("mine", []):
                existing_rules.add(" ".join(str(r.get("text", "")).split()).lower())
    except Exception:
        pass
    items = []
    for item in suggestions + observations:
        if item["signature"] in decided:
            continue
        if item.get("rule") and " ".join(item["rule"].split()).lower() in existing_rules:
            continue
        items.append(item)
    doc = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "project": name,
           "version": version, "transcript_id": _transcript_id(project),
           "summary": summary, "suggestions": items,
           "note": "Words and structure only. B-roll swaps, graphics and timing are not compared."}
    _jwrite(Path(project) / "_ai" / "learn-suggestions.json", doc)
    pending = [i for i in items if i["confidence"] == "proposed rule"]
    if pending:
        return 0, f"{len(pending)} rule suggestion(s) waiting in Learn, {len(items) - len(pending)} observation(s)"
    if items:
        return 0, f"No rule suggestions. {len(items)} observation(s) in Learn."
    return 0, "Nothing found: the final words match the cut list kept words closely enough that no rule is proposed."


def learn_public(project):
    doc = learn_suggestions(project)
    transcript_ready = (Path(project) / "_ai" / "final-transcript.json").is_file()
    if not doc:
        return {"exists": False, "suggestions": [], "transcript_ready": transcript_ready,
                "note": "Words and structure only. B-roll swaps, graphics and timing are not compared."}
    return {"exists": True, "transcript_ready": transcript_ready, "generated_at": doc.get("generated_at", ""),
            "summary": doc.get("summary", {}), "suggestions": doc.get("suggestions", []),
            "note": doc.get("note", "")}


def project_state(name, version=1):
    source = PROJECTS_ROOT / name
    try:
        version = v_parse(version)
    except ValueError:
        version = 1
    versions = v_list(source) if source.is_dir() else []
    version_missing = None
    if version > 1 and not v_work(source, version).is_dir():
        version_missing = version
        version = 1
    ok, warning, project, meta = v_check(source, version)
    if ok:
        fix_version_progress_name(source, version)
        meta = v_meta(project)
    d = progress.load(project) if (project / "_ai" / "progress.json").is_file() else {
        "project": name, "stages": {}, "history": [], "blockers": []}
    now = d.get("now")
    run = lock_info()
    run_version = run_version_of(run, name)
    running_here = bool(run and run_version == version)
    own_alive = STATE["proc"] is not None and STATE["proc"].poll() is None
    own = own_alive and STATE["project"] == name and v_parse(STATE.get("version") or 1) == version
    own_elsewhere = own_alive and not own
    if now and not running_here and not own:
        now = dict(now, dead=True)
    logname = (now or {}).get("log")
    log_path = None
    if logname:
        cand = Path(logname)
        log_path = cand if cand.is_absolute() else (project / cand if (project / cand).is_file() else source / cand)
    lines = tail(log_path) if log_path else []
    if not lines:
        lines = tail(project / "_ai" / "logs" / "edit-run.log")
    last_mod = None
    for p in [project / "_ai" / "progress.json"] + ([log_path] if log_path else []):
        try:
            last_mod = max(last_mod or 0, p.stat().st_mtime)
        except OSError:
            pass
    stages = []
    run_total = 0
    states_info = step_states(source, project) if ok else {"inputs": {}, "steps": {}}
    stage_rows = {k: (k, l, w) for k, l, w in list(progress.STAGES) + SYNTHETIC_STAGES}
    for key, label, who in [stage_rows[k] for k in dest_steps_for(source, project) if k in stage_rows]:
        v = d["stages"].get(key, {})
        t = (v.get("llm_in") or 0) + (v.get("llm_out") or 0)
        run_total += t
        stages.append({"key": key, "label": label, "who": who, "status": v.get("status", "not started"),
                       "by": v.get("by", ""), "seconds": v.get("seconds"), "tokens": t, "running_tokens": run_total,
                       "note": v.get("note", ""), "started": v.get("started"), "ended": v.get("ended"), "runnable": key in STEP_CMDS, "group": GROUP_OF.get(key, ""), "optional": key in OPTIONAL_STEPS,
                       "help": failure_help(project, key, v.get("note", "")) if v.get("status") == "failed" else None,
                       "state": (states_info["steps"].get(key) or {}).get("state", ""),
                       "state_label": (states_info["steps"].get(key) or {}).get("label", ""),
                       "waiting_on": (states_info["steps"].get(key) or {}).get("waiting_on", [])})
    notes_f, plan_f = project / "_ai" / "mckay-notes.md", project / "_ai" / "project-plan.md"
    if not notes_f.is_file() and version > 1:
        notes_f = source / "_ai" / "mckay-notes.md"
    if VARIETY and ok:
        if meta.get("seed") and VARIETY.stored(project).get("seed") != meta["seed"]:
            try:
                VARIETY.set_seed(project, int(meta["seed"]), source="version")
                fix_version_progress_name(source, version)
            except (TypeError, ValueError):
                pass
        variety = VARIETY.state(project)
        fix_version_progress_name(source, version)
    elif VARIETY:
        variety = {**(d.get("variety") or {}), "seed": (d.get("variety") or {}).get("seed") or meta.get("seed"),
                   "level": "medium", "history": []}
    else:
        variety = {**(d.get("variety") or {}), "level": "medium"}
    model = normalize_model_id(meta.get("model")) if meta.get("model") else None
    return {"notes": notes_f.read_text(encoding="utf-8") if notes_f.is_file() else "",
            "video_style": video_style(project, source),
            "destination": video_style(project, source),
            "destination_color": (dest_meta().get(video_style(project, source)) or {}).get("color", "#888"),
            "destination_steps": dest_steps_for(source, project),
            "destinations_meta": dest_meta(),
            "graphics": graphics_look(project, source),
            "plan": plan_f.read_text(encoding="utf-8") if plan_f.is_file() else "",
            "built": (project / "_ai" / "build-manifest.json").is_file(),
            "raw": (json.loads((project / "_ai" / "raw-manifest.json").read_text(encoding="utf-8")).get("timeline")
                    if (project / "_ai" / "raw-manifest.json").is_file() else None),
            "compares": comparisons(project),
            "aicut": (json.loads((project / "_ai" / "aroll-cut-manifest.json").read_text(encoding="utf-8")).get("timeline")
                      if (project / "_ai" / "aroll-cut-manifest.json").is_file() else None),
            "lessons_applied": (json.loads((project / "_ai" / "lessons-applied.json").read_text(encoding="utf-8"))
                                if (project / "_ai" / "lessons-applied.json").is_file() else []),
            "project": name, "stages": stages, "now": now, "step_states": states_info,
            "groups": group_states(source, project) if ok else [],
            "primary": primary_action(source, project) if ok else {},
            "checkpoint": checkpoint_state(project),
            "learn": learn_public(project),
            "group_run": {"active": GROUP_RUN["active"], "steps": GROUP_RUN["steps"],
                          "label": GROUP_RUN["label"]},
            "fresh": freshness(project) if ok else {},
            "variety": variety,
            "versions": versions, "version": version, "selected_version": version,
            "version_label": v_label(version), "work_root": str(project), "source_root": str(source),
            "model": model, "seed": variety.get("seed"),
            "engines": effective_engines(source, version) if ok else {},
            "version_warning": "" if ok else warning, "version_missing": version_missing,
            "preview": preview_state(project), "questions": d.get("questions", []), "answers": d.get("answers", {}),
            "blockers": d.get("blockers", []), "history": list(reversed(d.get("history", [])[-60:])),
            "agent_tokens": d.get("agent_tokens", {}), "log": lines, "idle_seconds": time.time() - last_mod if last_mod else None,
            "run": run, "run_version": run_version,
            "busy_elsewhere": bool((run and not running_here) or own_elsewhere),
            "running_here": running_here or own,
            "llm": llm_up(), "gpu": gpu(), "edit_log": str(project / "Edit Log.md")}


def spawn(args, name, model_id=None, version=1):
    source = PROJECTS_ROOT / name
    work = v_work(source, version)
    env = model_env(dict(os.environ), model_id)
    env.update(version_env(source, version))
    (work / "_ai" / "logs").mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen([PYTHON, str(AIOPS), *args], cwd=str(AI_OPS), stdin=subprocess.DEVNULL, env=env,
                            stdout=open(work / "_ai" / "logs" / "cutroom-run.log", "a", encoding="utf-8"),
                            stderr=subprocess.STDOUT, creationflags=NO_WINDOW | NEW_GROUP)
    STATE.update(proc=proc, project=name, version=v_parse(version), cmd=" ".join(map(str, args)), started=time.time())
    log(f"started pid {proc.pid} ({name} {v_label(version)}): {' '.join(map(str, args))}")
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


def media_sizes(project, source=None):
    """Minutes of A-roll and B-roll (ffprobe, cached in the work root's
    _ai/media-sizes.json). Footage is read from the shared source root."""
    project = Path(project)
    footage = Path(source) if source else project
    cache_f = project / "_ai" / "media-sizes.json"
    try:
        cache = json.loads(cache_f.read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    out = {"aroll": 0.0, "broll": 0.0, "aroll_files": 0}
    changed = False
    for kind, folder in (("aroll", "A-Roll"), ("broll", "B-Roll")):
        base = footage / folder
        files = [p for p in base.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO] if base.is_dir() else []
        if kind == "aroll" and not files:  # not organized yet: named files in the root count as A-roll
            files = [p for p in footage.iterdir() if p.is_file() and p.suffix.lower() in VIDEO]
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


def estimate(project, steps=None, source=None):
    project = Path(project)
    sizes = media_sizes(project, source)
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


def source_videos(source):
    """Video files in the shared project folder. Version folders are left
    out, so linked footage and version graphics are not counted again."""
    import re as _re
    out = []
    for root, dirs, files in os.walk(source, followlinks=False):
        rel = Path(root).relative_to(source)
        dirs[:] = [d for d in dirs if d != "_ai" and not (rel == Path(".") and _re.match(r"^version \d+$", d))]
        for f in files:
            p = Path(root) / f
            if p.suffix.lower() in VIDEO:
                out.append(p)
    return out


def preflight(name, body):
    source = PROJECTS_ROOT / name
    try:
        version = v_parse(body.get("version"))
    except ValueError as e:
        return {"checks": [{"label": "Version", "level": "fail", "detail": str(e)}], "fail": True, "warn": False}
    ok, warning, project, meta = v_check(source, version)
    tpl = CONFIG["templates"].get(body.get("template", ""), {})
    steps = tpl.get("steps") or STEP_CMDS
    checks = []

    def add(label, level, detail=""):
        checks.append({"label": label, "level": level, "detail": detail})
    add("Version", "ok" if ok else "fail",
        v_label(version) + (f" (folder \"{v_folder(version)}\")" if version > 1 else " (the project folder)")
        if ok else warning)
    add("ffmpeg", "ok" if Path(FFMPEG).is_file() else "fail", FFMPEG)
    add("GPU Python", "ok" if Path(PYTHON).is_file() else "fail", PYTHON)
    chosen = effective_engines(source, version) if ok else {}
    on_claude = [k for k in steps if chosen.get(k) == "claude"]
    if on_claude:
        cc = claude_code()
        add("Claude Code", "ok" if cc else "warn",
            (f"{cc['version']} for {', '.join(on_claude)}" if cc else
             f"not installed: {', '.join(on_claude)} will stop after the local part (PowerShell: irm https://claude.ai/install.ps1 | iex, then run 'claude' once to sign in)"))
    on_muse = muse_steps_for(steps, source, version) if ok else []
    if on_muse:
        age = muse_heartbeat_age()
        add("Muse", "ok",
            f"{', '.join(on_muse)} reviewed by Muse overnight. Start copies text to paste to Muse in chat."
            + (f" Watcher checked in {age // 60} min ago." if age is not None and age < 3600
               else " Watcher arms when you paste the start text."))
    model_id = normalize_model_id(body.get("model") or meta.get("model"))
    m = next((m for m in models() if m["id"] == model_id), None)
    if m:
        add("Model", "ok" if m["ready"] else "fail", f"{m['name']}: {m['status']}")
    vids = source_videos(source)
    add("Footage", "ok" if vids else "fail", f"{len(vids)} video files" if vids else "no video files in this folder")
    named = [p for p in vids if p.parent == source or p.parent.name == "A-Roll"]
    if vids and not (source / "A-Roll").is_dir():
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
    if not notes.is_file() and version > 1:
        notes = source / "_ai" / "mckay-notes.md"
    add("Instructions", "ok", "yes" if notes.is_file() and notes.read_text(encoding="utf-8").strip() else "none (fine)")
    est = estimate(project, steps, source)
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
        raw = Path(str(run.get("project", "")))
        work = raw
        if not raw.name.startswith("version "):
            try:
                work = v_work(raw, run.get("version"))
            except ValueError:
                work = raw
        d = progress.load(work)
        if d.get("now", {}).get("stage") == "resolve-build":
            return "A run is building a timeline in Resolve right now; try again in a minute."
    except Exception:
        pass
    return None


def run_script(args, timeout=600, env=None):
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    r = subprocess.run([PYTHON, *map(str, args)], capture_output=True, text=True, timeout=timeout,
                       creationflags=NO_WINDOW, encoding="utf-8", errors="replace", cwd=str(AI_OPS), env=full_env)
    lines = [l for l in (r.stdout + "\n" + r.stderr).splitlines() if l.strip()]
    return r.returncode, lines


RS_CACHE = {}


def resolve_status(name, version=1, source=None):
    try:
        version = v_parse(version)
    except ValueError:
        version = 1
    key = (name, version)
    c = RS_CACHE.get(key)
    if c and time.time() - c[0] < 6:
        return c[1]
    try:
        src = Path(source) if source else PROJECTS_ROOT / name
        work = v_work(src, version)
        rc, lines = run_script([RES_SCRIPTS / "resolve_status.py", work] if name else [RES_SCRIPTS / "resolve_status.py"],
                               timeout=20, env=version_env(src, version) if name else None)
        v = json.loads(lines[-1])
        if name and not v.get("mapped"):
            v["mapped"] = project_name_for(work, src)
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


def apply_lessons(project, which, keys, rules, name=None, version=1):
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
        who = f"{name or Path(project).name} {v_label(version)}"
        style.set_many(changes, f"Cutroom Lessons from '{which}' ({who})")
        with open(AI_OPS / "docs" / "decisions.md", "a", encoding="utf-8") as fh:
            fh.write(f"\n## {time.strftime('%Y-%m-%d')}: Style profile updated from {who} / {which}\n" +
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


def audio_version(project, which, file, a, b, who, source=None):
    """What the AI's cut or McKay's edit sounds like around [a, b]: their kept pieces joined, 3 s each side.
    The comparison is in the work root; the footage is in the source root."""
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
    cmd = [FFMPEG, "-v", "error", "-ss", f"{max(0, lo - 1):.3f}", "-t", f"{hi - lo + 2:.3f}", "-i", str(Path(source or project) / file),
           "-filter_complex", flt.replace("atrim=", "atrim=").replace(f"[0:a]atrim=", "[0:a]atrim="), "-map", "[o]",
           "-ac", "1", "-ar", "24000", "-f", "wav", "-"]
    # -ss before -i resets timestamps to 0 at (lo - 1): shift the trims
    off = max(0, lo - 1)
    flt2 = "".join(f"[0:a]atrim={x - off:.3f}:{y - off:.3f},asetpts=PTS-STARTPTS[s{i}];" for i, (x, y) in enumerate(segs))
    flt2 += "".join(f"[s{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=0:a=1[o]"
    cmd[cmd.index("-filter_complex") + 1] = flt2
    return subprocess.run(cmd, capture_output=True, timeout=60, creationflags=NO_WINDOW).stdout


def start_args(project, body):
    """aiops edit for the source project, with the version and model named.
    The backend points pipeline scripts at that version's work root."""
    tpl = CONFIG["templates"].get(body.get("template", ""), {})
    args = ["edit", str(project), "--agent", "McKay",
            "--version", str(v_parse(body.get("version"))),
            "--approve-graphics", "wait" if body.get("wait_graphics") else "auto"]
    if body.get("model"):
        args += ["--model", str(model_arg(body["model"]))]
    if body.get("template"):
        args += ["--template", body["template"]]
    _allowed = set(dest_steps_for(project))
    if body.get("steps"):
        # Finish exports and Learn are manual only; hidden destination steps never run.
        args += ["--steps", ",".join(k for k in body["steps"]
                                      if k not in MANUAL_ONLY_STEPS and k in _allowed)]
    elif tpl.get("steps"):
        args += ["--steps", ",".join(k for k in tpl["steps"] if k in _allowed)]
    if body.get("from"):
        args += ["--from", body["from"]]
    if body.get("go"):
        args.append("--go")
    if body.get("fresh"):
        args += ["--fresh", body["fresh"]]
    if body.get("seed"):
        args += ["--seed", str(body["seed"])]
    return args


def busy():
    return GROUP_RUN["active"] or lock_info() or (STATE["proc"] and STATE["proc"].poll() is None)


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
                        try:
                            nxt_version = v_parse(nxt.get("version") or 1)
                        except ValueError as e:
                            nxt["status"] = "failed"
                            nxt["ended"] = time.strftime("%Y-%m-%d %H:%M")
                            nxt["error"] = str(e)
                            save_queue(q)
                            continue
                        nxt["version"] = nxt_version
                        ok, warning, work, _meta = v_check(PROJECTS_ROOT / nxt["project"], nxt_version)
                        if not ok:
                            nxt["status"] = "failed"
                            nxt["ended"] = time.strftime("%Y-%m-%d %H:%M")
                            nxt["error"] = warning
                            save_queue(q)
                            continue
                        (work / "_ai" / "logs").mkdir(parents=True, exist_ok=True)
                        spawn(start_args(PROJECTS_ROOT / nxt["project"], nxt), nxt["project"],
                              nxt.get("model"), nxt_version)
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


# ---------- File Preparation (2026-12-19) ----------
# Create a new project from ASINs: Cutroom drives Chrome headless with its own
# profile (D:\AI\Cutroom\chrome-profile, never McKay's main profile) to load
# each Amazon product page, builds a Markdown snapshot in the Taipo format,
# asks the chosen AI for a short folder name and Publishing Info.md, then
# creates the project folder after McKay confirms the name.
import html as _html
import random as _random
import re as _re

FP_CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]
FP_CHECK_RE = _re.compile(r"unauthorized AI agent|click the button below to continue shopping|"
                          r"enter the characters you see below|validateCaptcha", _re.I)


def fp_parse_asins(text):
    asins, seen, invalid = [], set(), []
    for tok in _re.split(r"[\s,;]+", str(text or "")):
        t = tok.strip()
        if not t:
            continue
        m = _re.search(r"\b(B0[A-Z0-9]{8}|[0-9]{9}[0-9X])\b", t.upper()) or _re.fullmatch(r"([A-Z0-9]{10})", t.upper())
        if not m:
            invalid.append(t)
            continue
        if m.group(1) not in seen:
            seen.add(m.group(1))
            asins.append(m.group(1))
    return asins, invalid


def _fp_text(fragment):
    t = _re.sub(r"<script.*?</script>|<style.*?</style>", " ", fragment or "", flags=_re.S | _re.I)
    t = _re.sub(r"<[^>]+>", " ", t)
    return _re.sub(r"\s+", " ", _html.unescape(t)).strip()


def _fp_first(pattern, page, flags=_re.S | _re.I):
    m = _re.search(pattern, page, flags)
    return _fp_text(m.group(1)) if m else ""


def fp_fetch_page(asin):
    """Load the product page in headless Chrome. Returns (html, route) or (None, reason)."""
    url = f"https://www.amazon.com/dp/{asin}"
    chrome = next((c for c in FP_CHROME_CANDIDATES if Path(c).is_file()), None)
    if chrome:
        profile = HERE / "chrome-profile"
        profile.mkdir(parents=True, exist_ok=True)
        try:
            r = subprocess.run(
                [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                 f"--user-data-dir={profile}", "--virtual-time-budget=20000",
                 "--window-size=1600,2400", "--dump-dom", url],
                capture_output=True, timeout=90, creationflags=NO_WINDOW)
            page = r.stdout.decode("utf-8", "replace")
            if "productTitle" in page and not FP_CHECK_RE.search(page):
                return page, "chrome-headless"
            if page and FP_CHECK_RE.search(page):
                return None, "Amazon showed a check page in headless Chrome"
        except Exception as e:  # noqa: BLE001
            log(f"fileprep chrome fetch failed for {asin}: {e!r}")
    # Fallback: plain HTTP with browser headers.
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            page = resp.read().decode("utf-8", "replace")
        if "productTitle" in page and not FP_CHECK_RE.search(page):
            return page, "http-fallback"
        return None, "Amazon did not return a product page (check page or dead listing)"
    except Exception as e:  # noqa: BLE001
        return None, f"fetch failed: {e}"


def fp_snapshot(asin, page):
    """Markdown snapshot in the Taipo format, essential sections only."""
    today = time.strftime("%Y-%m-%d")
    url = f"https://www.amazon.com/dp/{asin}"
    title = _fp_first(r'id="productTitle"[^>]*>(.*?)</span>', page)
    brand = _fp_first(r'id="bylineInfo"[^>]*>(.*?)</a>', page)
    brand = _re.sub(r"^(Visit the|Brand:\s*)", "", brand).replace(" Store", "").strip()
    price = _fp_first(r'class="a-price-whole">(.*?)</span>', page)
    frac = _fp_first(r'class="a-price-fraction">(.*?)</span>', page)
    if price:
        price = "$" + price.replace(",", "").strip(" .") + ("." + frac if frac else "")
    rating = _fp_first(r'id="acrPopover"[^>]*title="([^"]+)"', page) or \
        _fp_first(r'([0-9.]+ out of 5 stars)', page)
    ratings = _fp_first(r'id="acrCustomerReviewText"[^>]*>(.*?)</span>', page)
    bullets = []
    m = _re.search(r'id="feature-bullets"(.*?)</ul>', page, _re.S | _re.I)
    if m:
        for li in _re.findall(r'<span class="a-list-item">(.*?)</span>', m.group(1), _re.S | _re.I):
            t = _fp_text(li)
            if t:
                bullets.append(t)
    specs = []
    for tbl in _re.findall(r'id="(?:productOverview_feature_div|detailBullets_feature_div|productDetails[^"]*)"(.*?)(?=<div id=|\Z)', page, _re.S | _re.I):
        for k, v in _re.findall(r"<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>", tbl, _re.S | _re.I):
            k, v = _fp_text(k), _fp_text(v)
            if k and v and (k, v) not in specs:
                specs.append((k, v))
        for li in _re.findall(r'<span class="a-text-bold">(.*?)</span>\s*<span>(.*?)</span>', tbl, _re.S | _re.I):
            k, v = _fp_text(li[0]).strip(" :"), _fp_text(li[1])
            if k and v and (k, v) not in specs:
                specs.append((k, v))
    desc = _fp_first(r'id="productDescription"[^>]*>(.*?)</div>', page)
    category = " > ".join(_fp_text(a) for a in _re.findall(
        r'id="wayfinding-breadcrumbs_feature_div".*?</div>', page, _re.S | _re.I)[:1] and
        _re.findall(r'<a[^>]*class="a-link-normal[^"]*"[^>]*>([^<]+)</a>',
                    (_re.search(r'id="wayfinding-breadcrumbs_feature_div"(.*?)</ul>', page, _re.S | _re.I) or [None, ""])[1]))
    lines = [f"# {title or 'Amazon product'}", "",
             f"- **ASIN:** {asin}", f"- **URL:** {url}", f"- **Saved:** {today}"]
    if brand:
        lines.append(f"- **Brand:** {brand}")
    if category:
        lines.append(f"- **Category:** {category}")
    lines += ["", "## Price & availability", ""]
    lines.append(f"- **Price:** {price}" if price else "- **Price:** not shown")
    if rating or ratings:
        lines += ["", "## Ratings", ""]
        if rating:
            lines.append(f"- **Rating:** {rating}")
        if ratings:
            lines.append(f"- **Ratings:** {ratings}")
    if bullets:
        lines += ["", "## About this item", ""] + [f"- {b}" for b in bullets]
    if specs:
        lines += ["", "## Product information", ""] + [f"- **{k}:** {v}" for k, v in specs[:40]]
    if desc:
        lines += ["", "## Product description", "", desc]
    md = "\n".join(lines) + "\n"
    return {"asin": asin, "title": title, "brand": brand, "price": price,
            "rating": rating, "ratings": ratings, "url": url, "markdown": md, "dead": False}


def fp_dead_stub(asin, reason):
    today = time.strftime("%Y-%m-%d")
    url = f"https://www.amazon.com/dp/{asin}"
    md = (f"# {asin}: listing no longer available\n\n"
          f"- **ASIN:** {asin}\n- **URL:** {url}\n- **Checked:** {today}\n\n"
          f"Amazon did not return a product page for this ASIN ({reason}). "
          f"The listing is removed, unavailable, or no longer valid.\n")
    return {"asin": asin, "title": "", "brand": "", "price": "", "rating": "", "ratings": "",
            "url": url, "markdown": md, "dead": True, "reason": reason}


def fp_ai(prompt, engine, max_tokens=1200):
    """Ask the chosen AI. Local: llama-server on 8080, started if needed.
    Claude: Claude Code CLI. Muse: not callable from here, returns None."""
    if engine == "claude":
        cc = claude_code()
        if not cc:
            return None, "Claude Code is not installed on this PC"
        try:
            r = subprocess.run([cc["path"], "-p", prompt], capture_output=True, text=True,
                               timeout=300, creationflags=NO_WINDOW)
            out = (r.stdout or "").strip()
            return (out, "claude") if out else (None, "Claude returned nothing")
        except Exception as e:  # noqa: BLE001
            return None, f"Claude failed: {e}"
    if engine == "muse":
        return None, "Muse runs from chat, not from Cutroom. Pick Local or Claude, or fill it in later."
    # local
    if not llm_up():
        try:
            subprocess.run([PYTHON, str(AI_OPS / "scripts" / "llm_server.py"), "start"],
                           capture_output=True, timeout=240, creationflags=NO_WINDOW,
                           env=model_env(dict(os.environ), CONFIG.get("default_model")))
        except Exception as e:  # noqa: BLE001
            return None, f"local AI did not start: {e}"
    if not llm_up():
        return None, "local AI is not running (llama-server on port 8080)"
    try:
        body = json.dumps({
            "model": "qwen4",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3, "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }).encode()
        req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as resp:
            data = json.loads(resp.read())
        out = data["choices"][0]["message"]["content"].strip()
        out = _re.sub(r"<think>.*?</think>", "", out, flags=_re.S).strip()
        return (out, "local") if out else (None, "local AI returned nothing")
    except Exception as e:  # noqa: BLE001
        return None, f"local AI failed: {e}"


def _fp_clean(text):
    return str(text or "").replace("\u2014", ", ").replace("\u2013", "-")


def fp_short_names(products, engine):
    """AI short name per product, with a deterministic fallback."""
    fallback = []
    for p in products:
        words = _re.sub(r"[^A-Za-z0-9 ]", " ", p["title"] or p["asin"]).split()
        fallback.append(" ".join(words[:4]) or p["asin"])
    listing = "\n".join(f"{i + 1}. ASIN {p['asin']}: {p['title'] or 'listing no longer available'}"
                        for i, p in enumerate(products))
    prompt = ("For each Amazon product below, give a very short folder name: brand plus model or "
              "product type, 2 to 5 words, no marketing words, no punctuation except hyphens. "
              "Reply with one name per line, numbered the same way, nothing else.\n\n" + listing)
    out, _route = fp_ai(prompt, engine, max_tokens=300)
    if out:
        names = []
        for line in out.splitlines():
            m = _re.match(r"\s*\d+[.)]\s*(.+)", line)
            if m:
                names.append(_re.sub(r'[\\/:*?"<>|]', "", m.group(1)).strip()[:60])
        if len(names) == len(products) and all(names):
            return names, True
    return fallback, False


def fp_run_publish_script(project):
    """Run the real AI-OPS Publishing info step on a project folder.
    This is the same generator the Edit tab uses, so the file matches the
    existing examples exactly. It backs up the old version itself."""
    script = AI_OPS / "playbooks" / "publishing" / "scripts" / "publish_info.py"
    if not script.is_file():
        return False, "AI-OPS publishing script not found"
    try:
        r = subprocess.run([PYTHON, str(script), str(project)], capture_output=True, text=True,
                           timeout=900, creationflags=NO_WINDOW,
                           env=model_env(dict(os.environ), CONFIG.get("default_model")))
        tail = (r.stdout or r.stderr or "").strip().splitlines()
        return r.returncode == 0, tail[-1] if tail else f"exit {r.returncode}"
    except Exception as e:  # noqa: BLE001
        return False, f"publishing script failed: {e}"


def fp_publishing_info_claude(project, products):
    """Claude engine: same AI-OPS prompt, same sections, rendered here."""
    prompt_file = AI_OPS / "playbooks" / "publishing" / "prompts" / "publish-info.md"
    base_prompt = prompt_file.read_text(encoding="utf-8") if prompt_file.is_file() else ""
    title = _re.sub(r"^\d{4}-\d{2}-\d{2} - ", "", Path(project).name)
    facts = "\n\n".join(p["markdown"][:6000] for p in products)
    prompt = (DEST.append_layers(base_prompt, project=project) + f"\n\nSTAGE: plan\nPROJECT: {title}\n\nPRODUCT INFO:\n{facts}"
              "\n\nHIS NOTES:\n(none)\n\nNO A-ROLL YET")
    out, route = fp_ai(prompt, "claude", max_tokens=4000)
    if not out:
        return False, route
    m = _re.search(r"\{.*\}", out, _re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except Exception:
        data = {}
    if not data:
        return False, "Claude did not return usable JSON"
    stamp = time.strftime("%Y-%m-%d %H:%M")
    md = [f"# Publishing info: {title}", "",
          f"**Plan** ({stamp}): written before recording, from the product info and notes. Run it again any time; "
          "**Publishing info: final** adds chapters after Export video.", "",
          f"Claude used {len(products)} product file(s). This file is rewritten every run "
          "(older versions: _ai/publishing). Put notes you want used in _ai/mckay-notes.md.",
          "Check every fact against the listing before publishing. No prices on purpose.", "",
          "## YouTube description", "",
          "*(McKay adds the intro, disclosure and product links himself. "
          "Only the chapters are generated, by Publishing info: final after Export video.)*", ""]
    md += ["## Title ideas", ""] + [f"{i}. {t}" for i, t in enumerate(data.get("titles") or [], 1)] + [""]
    md += ["## Thumbnail text", ""] + [f"- {t}" for t in data.get("thumbnail_text") or []] + [""]
    if data.get("keywords"):
        md += ["## Search keywords", "", ", ".join(str(k) for k in data["keywords"]), ""]
    if data.get("fact_checks"):
        md += ["## Check before publishing", ""] + [f"- {x}" for x in data["fact_checks"]] + [""]
    o = data.get("outline") or {}
    md += ["## Outline", "", "Hook ideas:"] + [f"- {h}" for h in o.get("hooks") or []] + [""]
    for sec in o.get("sections") or []:
        md += [f"**{sec.get('title', '')}**"] + [f"- {q}" for q in sec.get("points") or []] + [""]
    out_file = Path(project) / "Publishing Info.md"
    if out_file.is_file():
        bak = Path(project) / "_ai" / "publishing"
        bak.mkdir(parents=True, exist_ok=True)
        (bak / f"Publishing Info {time.strftime('%Y%m%d-%H%M%S')}.md").write_text(
            out_file.read_text(encoding="utf-8"), encoding="utf-8")
    out_file.write_text(_fp_clean("\n".join(md)) + "\n", encoding="utf-8")
    return True, "claude"


def fp_generate_publishing(project, products, engine):
    if engine == "claude":
        ok, route = fp_publishing_info_claude(project, products)
        if ok:
            return True, route
        # fall through to local script so the project still gets a full file
    if engine == "muse":
        return False, "Muse runs from chat. Use Local or Claude here, or ask Muse in chat to regenerate."
    return fp_run_publish_script(project)


def fp_product_files(project):
    """Product .md files: project root first (current convention), then
    Product Info folder, then _ai/products (older projects)."""
    project = Path(project)
    found = []
    for folder in (project, project / "Product Info", project / "_ai" / "products"):
        if folder.is_dir():
            for f in sorted(folder.glob("*.md")):
                if f.name.lower() in ("publishing info.md", "edit log.md", "cut review.md", "review feedback.md"):
                    continue
                if _re.search(r"\bB0[A-Z0-9]{8}\b", f.name) or "amazon.com/dp/" in f.read_text(encoding="utf-8", errors="ignore")[:2000]:
                    found.append(f)
    return found


def fp_project_status(project):
    project = Path(project)
    name = project.name
    m = _re.match(r"(\d{4}-\d{2}-\d{2}) - (.*)", name)
    asins = _re.findall(r"\bB0[A-Z0-9]{8}\b", name)
    def count(sub, exts=None):
        d = project / sub
        if not d.is_dir():
            return 0
        return sum(1 for f in d.rglob("*") if f.is_file() and (not exts or f.suffix.lower() in exts))
    video_exts = {".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm"}
    exports = [f.name for f in project.glob("*") if f.is_file() and f.suffix.lower() in (".mp4", ".mov", ".drp")]
    status = {
        "name": name, "path": str(project),
        "date": m.group(1) if m else "", "title": m.group(2) if m else name,
        "asins": asins,
        "product_files": [str(f.relative_to(project)) for f in fp_product_files(project)],
        "has_publishing": (project / "Publishing Info.md").is_file(),
        "aroll": count("A-Roll", video_exts), "broll": count("B-Roll", video_exts),
        "assets": count("Assets"), "exports": exports,
        "next_step": "", "questions": [], "updated": "", "stages_done": 0, "stages_total": 0,
    }
    log_file = project / "Edit Log.md"
    if log_file.is_file():
        text = log_file.read_text(encoding="utf-8", errors="ignore")
        mm = _re.search(r"\*\*Next step:\*\*\s*(.+)", text)
        if mm:
            status["next_step"] = mm.group(1).strip()
        mm = _re.search(r"Updated ([0-9T: -]+)\.", text)
        if mm:
            status["updated"] = mm.group(1).strip()
        qm = _re.search(r"Questions for McKay[^\n]*\n((?:\s*- .*\n?)+)", text)
        if qm:
            status["questions"] = [_re.sub(r"^\s*-\s*", "", ln).strip() for ln in qm.group(1).splitlines() if ln.strip()]
        rows = _re.findall(r"^\| \d+ \| [^|]+ \| (done|skipped|not started|running|failed) \|", text, _re.M)
        status["stages_total"] = len(rows)
        status["stages_done"] = sum(1 for r in rows if r in ("done", "skipped"))
    return status



# ---------- Video Staging: Immich intake (2026-12-20) ----------
# Fetch new camera videos from Immich into Video Staging, Tier 1 index each
# clip (keyframes, transcript, vision description, product match), McKay
# reviews per clip and files it into a project. Index sidecar travels with
# the file into the project _ai folder. Immich is never modified.
import base64 as _b64
import datetime as _dt
import hashlib as _hashlib
import shutil as _shutil

STG_DIR = PROJECTS_ROOT / "Video Staging"
STG_VIDEOS = STG_DIR / "videos"
STG_OBS_INTAKE = STG_DIR / "OBS Intake"
STG_INDEX = STG_DIR / "_index"
STG_STATE_FILE = STG_DIR / "state.json"
STG_CORRECTIONS = STG_DIR / "corrections.jsonl"
STG_JOB = {"running": False, "phase": "", "detail": "", "done": 0, "total": 0, "error": "", "started": "",
           "kind": "", "stop_requested": False, "stop_requested_at": ""}
STG_LOCK = threading.Lock()
# Scheduler off means stop now (2026-12-22). Toggling the scheduler off
# sets this flag; the scheduled job checks it between clips/files and
# stops there, so a file move, download, or index write in progress
# always finishes whole. Manual jobs ignore the flag (kind check).
STG_STOP_EVENT = threading.Event()


class StgStopped(BaseException):
    """Raised at a safe boundary when McKay toggles the scheduler off
    mid-run. BaseException on purpose: the per-clip and per-phase
    `except Exception` handlers must not swallow a stop request."""


def stg_stopped_text():
    at = STG_JOB.get("stop_requested_at") or time.strftime("%Y-%m-%d %H:%M")
    return (f"Stopped by you at {at}. The clip in progress finished "
            f"safely, and no further clips were processed.")


def stg_check_stop():
    """Safe-boundary check. Call between clips/files, never inside a
    file operation. Only the scheduled job can be stopped this way."""
    if STG_JOB.get("kind") == "scheduled" and STG_STOP_EVENT.is_set():
        raise StgStopped(stg_stopped_text())


def stg_request_schedule_stop():
    """Ask the currently running scheduled job to stop between clips.
    Returns True if a scheduled job was signalled. A manual job McKay
    started himself is never signalled."""
    if not STG_JOB.get("running") or STG_JOB.get("kind") != "scheduled":
        return False
    at = time.strftime("%Y-%m-%d %H:%M")
    STG_STOP_EVENT.set()
    stg_job_update(stop_requested=True, stop_requested_at=at,
                   detail=f"Stopping: stopped by you at {at}. Finishing the current clip first, then no further clips.")
    stg_save_config({"last_scheduled_result":
                     f"Stopping: stopped by you at {at}. Finishing the current clip first."})
    log(f"scheduled staging stop requested by toggle off at {at}")
    return True
STG_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def stg_config():
    cfg = dict(CONFIG.get("staging") or {})
    cfg.setdefault("immich_url", "http://192.168.1.111:2283")
    cfg.setdefault("api_key", "")
    cfg.setdefault("schedule_enabled", False)
    # Legacy daily time, kept in the file for rollback. Scheduling now uses
    # an interval plus quiet hours (2026-12-21).
    cfg.setdefault("schedule_time", "01:00")
    cfg.setdefault("schedule_interval_minutes", 60)
    cfg.setdefault("schedule_quiet_start", "07:00")
    cfg.setdefault("schedule_quiet_end", "21:00")
    cfg.setdefault("last_fetch", "")
    cfg.setdefault("days_back", 2)
    cfg.setdefault("obs_folder", str(STG_OBS_INTAKE))
    cfg.setdefault("last_scheduled_run", "")
    cfg.setdefault("last_scheduled_run_at", "")
    cfg.setdefault("last_scheduled_result", "")
    # Why a due check has not run yet (waiting for edit or staging work).
    # Kept apart from last_scheduled_result so the previous run stays visible.
    cfg.setdefault("last_schedule_note", "")
    cfg.setdefault("last_schedule_note_at", "")
    cfg.setdefault("schedule_anchor_at", "")
    return cfg


def stg_days_range(days):
    """Last N days ending today. days=2 means yesterday and today."""
    try:
        days = max(1, min(365, int(days)))
    except Exception:
        days = 2
    today = time.localtime()
    start = time.localtime(time.mktime(today) - (days - 1) * 86400)
    return time.strftime("%Y-%m-%d", start), time.strftime("%Y-%m-%d", today), days


def stg_save_config(updates):
    cfg = stg_config()
    cfg.update(updates)
    CONFIG["staging"] = cfg
    (HERE / "cutroom.json").write_text(json.dumps(CONFIG, indent=1), encoding="utf-8")
    if updates.get("schedule_enabled") is False:
        # Off means off now: stop the current scheduled run between
        # clips. No-op when nothing scheduled is running, and manual
        # jobs are never signalled.
        stg_request_schedule_stop()
    return cfg


STG_SCHEDULE_INTERVALS = (15, 30, 60, 120, 240)


def stg_schedule_interval(cfg):
    """Minutes between scheduled checks, clamped to a sane range."""
    try:
        return max(5, min(1440, int(cfg.get("schedule_interval_minutes") or 60)))
    except Exception:
        return 60


def stg_hhmm_minutes(value, default):
    """Parse an HH:MM time into minutes after midnight."""
    try:
        hh, mm = str(value).strip().split(":")[:2]
        hh, mm = int(hh), int(mm)
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return hh * 60 + mm
    except Exception:
        pass
    return default


def stg_format_hhmm(minutes):
    minutes %= 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def stg_quiet_bounds(cfg):
    return (stg_hhmm_minutes(cfg.get("schedule_quiet_start"), 7 * 60),
            stg_hhmm_minutes(cfg.get("schedule_quiet_end"), 21 * 60))


def stg_in_quiet(minutes, start, end):
    """Quiet window test. Equal start and end means no quiet hours.
    A window like 22:00 to 06:00 wraps past midnight."""
    if start == end:
        return False
    if start < end:
        return start <= minutes < end
    return minutes >= start or minutes < end


def stg_push_out_of_quiet(moment, start, end):
    """First moment at or after `moment` that is outside quiet hours."""
    for _ in range(3):
        minutes = moment.hour * 60 + moment.minute
        if not stg_in_quiet(minutes, start, end):
            return moment
        end_today = moment.replace(hour=end // 60, minute=end % 60,
                                   second=0, microsecond=0)
        moment = end_today if end_today > moment else end_today + _dt.timedelta(days=1)
    return moment


def stg_last_scheduled_at(cfg):
    raw = str(cfg.get("last_scheduled_run_at") or "").strip()
    if raw:
        try:
            return _dt.datetime.fromisoformat(raw)
        except Exception:
            pass
    # Migrate the old daily schedule record: date plus the old daily time.
    day = str(cfg.get("last_scheduled_run") or "").strip()
    if day:
        mins = stg_hhmm_minutes(cfg.get("schedule_time"), 60)
        try:
            return _dt.datetime.fromisoformat(day).replace(
                hour=mins // 60, minute=mins % 60)
        except Exception:
            pass
    return None


def stg_next_scheduled_run(cfg, now=None):
    """When the next scheduled check is due, or None when scheduling is off.
    A run that was missed during quiet hours or edit work is due as soon as
    the quiet window ends, not one full interval later."""
    if not cfg.get("schedule_enabled"):
        return None
    now = now or _dt.datetime.now()
    last = stg_last_scheduled_at(cfg)
    candidate = last + _dt.timedelta(minutes=stg_schedule_interval(cfg)) if last else now
    # Toggling the scheduler on anchors the next check one interval out,
    # so turning it back on never fires a check immediately.
    try:
        anchor = _dt.datetime.fromisoformat(str(cfg.get("schedule_anchor_at") or ""))
        candidate = max(candidate, anchor + _dt.timedelta(minutes=stg_schedule_interval(cfg)))
    except Exception:
        pass
    if candidate < now:
        candidate = now
    start, end = stg_quiet_bounds(cfg)
    return stg_push_out_of_quiet(candidate, start, end)


def stg_schedule_wait_reason():
    """Why a due scheduled check must wait right now, or "" if it can run."""
    if STG_JOB.get("running"):
        return "a staging job"
    if busy():
        return "the current edit"
    try:
        if any(it.get("status") == "running" for it in load_queue().get("items", [])):
            return "a queued edit"
    except Exception:
        pass
    return ""


def stg_note_schedule_waiting(cfg, due, reason, now=None):
    """Persist why a due check is waiting, without advancing the last run
    time, so the worker keeps retrying. Writes at most every 10 minutes
    for the same reason, and keeps the original due time on rewrites."""
    now = now or _dt.datetime.now()
    existing = str(cfg.get("last_schedule_note") or "").strip()
    if existing and reason in existing:
        try:
            noted_at = _dt.datetime.fromisoformat(str(cfg.get("last_schedule_note_at") or ""))
        except Exception:
            noted_at = None
        if noted_at and (now - noted_at).total_seconds() < 600:
            return False
        m = _re.search(r"Due (\d{4}-\d{2}-\d{2} \d{2}:\d{2})", existing)
        due_text = m.group(1) if m else due.strftime("%Y-%m-%d %H:%M")
    else:
        due_text = due.strftime("%Y-%m-%d %H:%M")
    stg_save_config({"last_schedule_note": f"Due {due_text}, waiting for {reason} to finish.",
                     "last_schedule_note_at": now.isoformat(timespec="seconds")})
    return True


def stg_schedule_status(cfg, now=None, edit_busy=False, wait_reason=""):
    """Schedule state for the UI, as separate previous and next lines.
    stg_next_scheduled_run is the single source for the next run time."""
    now = now or _dt.datetime.now()
    nxt = stg_next_scheduled_run(cfg, now)
    last = stg_last_scheduled_at(cfg)
    previous_run = last.strftime("%Y-%m-%d %H:%M") if last else ""
    previous_result = str(cfg.get("last_scheduled_result") or "").strip()
    if last:
        previous_text = f"Previous run: {previous_run}" + (f", {previous_result}" if previous_result else "")
    else:
        previous_text = "Previous run: never" + (f", {previous_result}" if previous_result else "")
    note = str(cfg.get("last_schedule_note") or "").strip()
    if nxt is None:
        next_run = ""
        next_text = "Next run: off, automatic checks are disabled."
        if STG_JOB.get("running"):
            next_text += " the current scheduled run will stop after the clip it is on, then no new runs start."
    else:
        next_run = nxt.strftime("%Y-%m-%d %H:%M")
        start, end = stg_quiet_bounds(cfg)
        if stg_in_quiet(now.hour * 60 + now.minute, start, end):
            next_text = (f"In quiet hours {stg_format_hhmm(start)} to {stg_format_hhmm(end)}. "
                         f"Next run: {next_run}")
        elif nxt <= now and (edit_busy or wait_reason):
            reason = wait_reason or "the current edit"
            if note and reason in note:
                next_text = f"Next run: {note[0].lower() + note[1:]}"
            else:
                next_text = f"Next run: due {next_run}, waiting for {reason} to finish."
        elif nxt <= now:
            next_text = f"Next run: due now ({next_run})."
        else:
            next_text = f"Next run: {next_run}"
    return {"previous_run": previous_run, "previous_result": previous_result,
            "previous_text": previous_text, "next_run": next_run,
            "next_text": next_text, "note": note,
            "status": previous_text + " " + next_text}


def stg_obs_dir():
    return Path(str(stg_config().get("obs_folder") or STG_OBS_INTAKE).strip().strip('"'))


def stg_ensure_dirs():
    for d in (STG_DIR, STG_VIDEOS, STG_INDEX, STG_OBS_INTAKE):
        d.mkdir(parents=True, exist_ok=True)


def stg_state():
    stg_ensure_dirs()
    try:
        return json.loads(STG_STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"downloaded_ids": [], "hashes": {}}


def stg_save_state(state):
    stg_ensure_dirs()
    STG_STATE_FILE.write_text(json.dumps(state, indent=1), encoding="utf-8")


def stg_hash(path):
    h = _hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def stg_sidecar_path(video_name):
    return STG_INDEX / (Path(video_name).stem + ".json")


def stg_clip_path(file_name):
    name = Path(str(file_name)).name
    for folder in (STG_VIDEOS, stg_obs_dir()):
        cand = folder / name
        if cand.is_file():
            return cand
    return STG_VIDEOS / name


def stg_clips():
    """Staged clips with sidecars, newest first. OBS recordings are indexed
    in place in the OBS intake folder, no copying."""
    stg_ensure_dirs()
    out, seen_names = [], set()
    folders = [(STG_VIDEOS, False)]
    obs_dir = stg_obs_dir()
    if obs_dir.is_dir() and obs_dir.resolve() != STG_VIDEOS.resolve():
        folders.append((obs_dir, True))
    for folder, in_place in folders:
        for f in sorted(folder.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not f.is_file() or f.suffix.lower() not in STG_VIDEO_EXTS or f.name in seen_names:
                continue
            seen_names.add(f.name)
            side = {}
            sp = stg_sidecar_path(f.name)
            if sp.is_file():
                try:
                    side = json.loads(sp.read_text(encoding="utf-8"))
                except Exception:
                    side = {}
            obs_named = _re.match(r"^\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2}\.", f.name) is not None
            if (in_place or obs_named) and not side.get("source"):
                side.update({"source": "obs", "original_path": str(f), "in_place": True,
                             "taken_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime))})
            out.append({"file": f.name, "path": str(f), "size_mb": round(f.stat().st_size / 1e6, 1),
                        "indexed": bool(side.get("indexed_at")), "sidecar": side})
    out.sort(key=lambda c: Path(c["path"]).stat().st_mtime, reverse=True)
    return out


def stg_projects():
    names = []
    for d in sorted(PROJECTS_ROOT.iterdir(), reverse=True):
        if d.is_dir() and d.name != "Video Staging" and not d.name.startswith((".", "_")) \
                and d.name not in CONFIG.get("hide_folders", []):
            product = ""
            for md in sorted(d.glob("*.md")):
                if md.name.lower() != "publishing info.md" and md.name.lower() != "edit log.md":
                    product = md.read_text(encoding="utf-8", errors="ignore")[:2500]
                    break
            names.append({"name": d.name, "product": product, "destination": video_style(d)})
    return names


def stg_immich(cfg, path, body=None, timeout=60):
    url = cfg["immich_url"].rstrip("/") + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={
        "x-api-key": cfg.get("api_key", ""), "Content-Type": "application/json",
        "Accept": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def stg_is_camera_video(name):
    low = name.lower()
    if any(k in low for k in ("screenshot", "screen-record", "screenrecord", "export", "rendered")):
        return False
    return low.startswith(("pxl_", "vid_", "vid-", "img_", "mov_", "dji_", "gopro", "gx", "gh")) \
        or _re.match(r"^\d{8}[_-]\d{6}", low) is not None


def stg_job_update(**kw):
    with STG_LOCK:
        STG_JOB.update(kw)


def stg_index_pending(detail_prefix="Indexing"):
    """Index every staged clip not indexed yet, then neighbor pass.
    Returns (indexed_count, boosted). Skips files still being written."""
    pending = []
    for c in stg_clips():
        if c["indexed"]:
            continue
        path = Path(c.get("path") or STG_VIDEOS / c["file"])
        try:
            if path.stat().st_size == 0 or time.time() - path.stat().st_mtime < 60:
                continue
        except OSError:
            continue
        pending.append(c)
    stg_job_update(phase="indexing", total=len(pending), done=0,
                   detail=f"{detail_prefix} {len(pending)} staged clip(s).")
    done = 0
    for i, clip in enumerate(pending):
        stg_check_stop()  # between clips, never mid-index
        stg_job_update(done=i, detail=f"{detail_prefix} {clip['file']} ({i + 1} of {len(pending)})")
        try:
            stg_index_clip(Path(clip.get("path") or STG_VIDEOS / clip["file"]))
            done += 1
        except Exception as e:  # noqa: BLE001
            log(f"staging index failed for {clip['file']}: {e!r}")
    stg_check_stop()
    boosted = stg_neighbor_pass()
    return done, boosted


def stg_fetch_and_index(date_from, date_to, cap=0):
    cfg = stg_config()
    if not cfg.get("api_key"):
        raise RuntimeError("No Immich API key saved yet. Paste one in the Video Staging settings.")
    stg_ensure_dirs()
    state = stg_state()
    known_ids = set(state.get("downloaded_ids", []))
    known_hashes = dict(state.get("hashes", {}))
    stg_job_update(phase="fetching", detail="Asking Immich for videos in the date range")
    assets, page = [], 1
    while True:
        body = {"type": "VIDEO", "page": page, "size": 100, "withExif": True}
        if date_from:
            body["takenAfter"] = date_from + "T00:00:00.000Z"
        if date_to:
            body["takenBefore"] = date_to + "T23:59:59.999Z"
        with stg_immich(cfg, "/api/search/metadata", body) as resp:
            data = json.loads(resp.read())
        items = (data.get("assets") or {}).get("items", [])
        assets.extend(items)
        if not (data.get("assets") or {}).get("nextPage"):
            break
        stg_check_stop()  # between Immich search pages
        page += 1
        if page > 50:
            break
    todo = []
    skipped = {"already": 0, "not_camera": 0}
    for a in assets:
        if a.get("id") in known_ids:
            skipped["already"] += 1
            continue
        name = a.get("originalFileName") or (a.get("id", "clip") + ".mp4")
        if not stg_is_camera_video(name):
            skipped["not_camera"] += 1
            continue
        todo.append(a)
    if cap:
        todo = todo[:cap]
    stg_job_update(total=len(todo), done=0,
                   detail=f"{len(assets)} videos in range, {len(todo)} new camera clips to download "
                          f"({skipped['already']} already downloaded, {skipped['not_camera']} skipped as not camera originals)")
    downloaded = []
    downloaded_indexed = 0
    duplicates = 0
    for i, a in enumerate(todo):
        stg_check_stop()  # between clips: previous download, index,
        # and state save are all complete at this point
        name = Path(a.get("originalFileName") or (a["id"] + ".mp4")).name
        dest = STG_VIDEOS / name
        n = 2
        while dest.exists():
            dest = STG_VIDEOS / f"{Path(name).stem}-{n}{Path(name).suffix}"
            n += 1
        stg_job_update(phase="downloading", done=i, detail=f"Downloading {name} ({i + 1} of {len(todo)})")
        with stg_immich(cfg, f"/api/assets/{a['id']}/original", timeout=1800) as resp, open(dest, "wb") as fh:
            _shutil.copyfileobj(resp, fh, 1024 * 1024)
        digest = stg_hash(dest)
        if digest in known_hashes:
            duplicates += 1
            dest.unlink()
            stg_job_update(detail=f"Skipped {name}, identical file already staged or filed")
        else:
            known_hashes[digest] = dest.name
            downloaded.append(dest)
            side = {"asset_id": a["id"], "file": dest.name, "hash": digest,
                    "taken_at": a.get("fileCreatedAt") or a.get("localDateTime") or "",
                    "duration": a.get("duration", ""), "source": "immich"}
            stg_sidecar_path(dest.name).write_text(json.dumps(side, indent=1), encoding="utf-8")
            # Index immediately, so review data appears clip by clip
            # instead of only after every download finishes.
            stg_job_update(phase="indexing", done=i,
                           detail=f"Downloaded {name}. Indexing it now ({i + 1} of {len(todo)}).")
            try:
                stg_index_clip(dest)
                downloaded_indexed += 1
            except Exception as e:  # noqa: BLE001
                log(f"staging index failed for {dest.name}: {e!r}")
        known_ids.add(a["id"])
        state["downloaded_ids"] = sorted(known_ids)
        state["hashes"] = known_hashes
        stg_save_state(state)
    stg_save_config({"last_fetch": time.strftime("%Y-%m-%d")})
    # Final sweep: index anything still unindexed, not only new downloads.
    stg_check_stop()
    swept, boosted = stg_index_pending("Indexing remaining")
    indexed_total = len(downloaded) + swept
    if downloaded:
        detail = f"Done. {len(downloaded)} downloaded, {downloaded_indexed} indexed"
    else:
        detail = "Done. Immich: 0 new videos"
    stg_job_update(phase="done", done=indexed_total,
                   detail=detail
                          + (f", {boosted} matched with neighbor context" if boosted else "")
                          + ", ready for review.")
    return {"in_range": len(assets), "new": len(todo),
            "downloaded": len(downloaded), "indexed": downloaded_indexed,
            "already": skipped["already"], "not_camera": skipped["not_camera"],
            "duplicates": duplicates, "swept": swept, "boosted": boosted}


def stg_duration(path):
    try:
        out = subprocess.run([FFPROBE, "-v", "quiet", "-show_entries", "format=duration",
                              "-of", "csv=p=0", str(path)], capture_output=True, text=True,
                             timeout=60, creationflags=NO_WINDOW).stdout.strip()
        return float(out)
    except Exception:
        return 0.0


def stg_scene_times(path, duration):
    """Timestamps where the scene changes, from ffmpeg scene detection."""
    times = []
    try:
        r = subprocess.run([FFMPEG, "-i", str(path), "-vf",
                            "select='gt(scene,0.35)',metadata=print", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=900, creationflags=NO_WINDOW)
        for m in _re.finditer(r"pts_time:([0-9.]+)", r.stderr):
            t = float(m.group(1))
            if 0 < t < max(duration - 0.2, 0):
                times.append(t)
    except Exception:
        pass
    return times


def stg_keyframes(path, duration, cap=8, scene_out=None):
    """Up to 8 frames: one per scene (sharpest of a few candidates by file
    size, a detail proxy), plus start/middle/end anchors. More chances to
    catch the product than three fixed frames."""
    stem = path.stem
    for old in STG_INDEX.glob(stem + "-*.jpg"):
        old.unlink(missing_ok=True)
    anchors = [duration * f for f in (0.08, 0.5, 0.9)] if duration else [1.0]
    scene_ts = stg_scene_times(path, duration) if duration and duration > 4 else []
    if scene_out is not None:
        scene_out.extend(round(t, 2) for t in scene_ts)
    # Scene starts first (new angle or action), anchors fill remaining slots.
    wanted = []
    for t in [x + 0.4 for x in scene_ts] + anchors:
        if all(abs(t - w) > 1.5 for w in wanted):
            wanted.append(min(max(t, 0.1), max(duration - 0.2, 0.1)))
    if duration and duration > 8:
        for i in range(cap):  # fill evenly so vision sees the whole clip
            t = duration * (i + 0.5) / cap
            if all(abs(t - w) > 1.5 for w in wanted):
                wanted.append(t)
            if len(wanted) >= cap:
                break
    if len(wanted) > cap:  # keep an even spread across the clip
        step = (len(wanted) - 1) / (cap - 1)
        wanted = [wanted[round(i * step)] for i in range(cap)]
    frames = []
    for i, at in enumerate(sorted(wanted)):
        best = None
        for j, off in enumerate((0.0, 0.6, 1.2)):
            cand = STG_INDEX / f"{stem}-f{i + 1}c{j}.jpg"
            t = min(at + off, max(duration - 0.2, 0.1)) if duration else at
            r = subprocess.run([FFMPEG, "-y", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                                "-vf", "scale=640:-2", "-q:v", "4", str(cand)],
                               capture_output=True, timeout=120, creationflags=NO_WINDOW)
            if r.returncode == 0 and cand.is_file() and cand.stat().st_size > 0:
                if best is None or cand.stat().st_size > best.stat().st_size:
                    if best is not None:
                        best.unlink(missing_ok=True)
                    best = cand
                else:
                    cand.unlink(missing_ok=True)
        if best is not None:
            final = STG_INDEX / f"{stem}-f{i + 1}.jpg"
            best.replace(final)
            frames.append(final.name)
    return frames


def stg_scene_count(path):
    try:
        r = subprocess.run([FFMPEG, "-i", str(path), "-vf",
                            "select='gt(scene,0.4)',metadata=print", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=600, creationflags=NO_WINDOW)
        return r.stderr.count("lavfi.scene_score")
    except Exception:
        return None


def stg_transcribe(path):
    # faster-whisper's decode_audio breaks with the installed PyAV
    # (metadata_errors kwarg), and CUDA needs the nvidia wheel DLL dirs on
    # PATH. Feed whisper a numpy array from the wav instead, and register
    # the DLL dirs. CPU fallback if CUDA still fails at encode time.
    code = (
        "import json,sys,wave\n"
        "sys.path.insert(0, sys.argv[2])\n"
        "from whisper_cuda import transcribe_audio\n"
        "import numpy as np\n"
        "model_path=r'D:\\AI\\LLMs\\whisper\\faster-whisper-large-v3-turbo'\n"
        "w=wave.open(sys.argv[1]); raw=w.readframes(w.getnframes())\n"
        "audio=np.frombuffer(raw,dtype=np.int16).astype(np.float32)/32768.0\n"
        "segs,info=transcribe_audio(model_path,audio,vad_filter=True,language='en')\n"
        "out=[{'start':round(s.start,2),'end':round(s.end,2),'text':s.text.strip()} for s in segs]\n"
        "print(json.dumps({'segments':out,'language':info.language}))\n"
    )
    # Extract audio first: clips with no audio track then return empty
    # instead of a decode error, and whisper gets clean 16k mono wav.
    wav = STG_INDEX / (path.stem + ".wav")
    ex = subprocess.run([FFMPEG, "-y", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000",
                         str(wav)], capture_output=True, timeout=600, creationflags=NO_WINDOW)
    if ex.returncode != 0 or not wav.is_file() or wav.stat().st_size < 1000:
        return {"segments": [], "language": "", "note": "no audio track"}
    try:
        r = subprocess.run([PYTHON, "-c", code, str(wav), str(AI_OPS / "scripts")], capture_output=True, text=True,
                           timeout=3600, creationflags=NO_WINDOW)
    finally:
        wav.unlink(missing_ok=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or "transcription failed")[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def stg_ensure_llm():
    if llm_up():
        return True
    try:
        subprocess.run([PYTHON, str(AI_OPS / "scripts" / "llm_server.py"), "start"],
                       capture_output=True, timeout=300, creationflags=NO_WINDOW,
                       env=model_env(dict(os.environ), CONFIG.get("default_model")))
    except Exception:
        pass
    return llm_up()


def stg_vision_match(path, frames, transcript_text, projects, source="immich"):
    if not stg_ensure_llm():
        return None, "local AI did not start"
    listing = "\n".join(f"- {p['name']}" + (f" :: {p['product'][:500]}" if p["product"] else "")
                        for p in projects) or "(no projects)"
    prompt = (
        "You are sorting camera clips for a product review channel. The images are frames "
        "from scenes across one clip, in time order. Transcript excerpt: "
        + (transcript_text[:2000 if source == "obs" else 800] or "(no speech)") + "\n\nCurrent projects (folder name :: product info):\n" + listing + "\n\n"
        "Match in this order: (1) product clearly visible or named in transcript, "
        "(2) ACTIVITY match: what the person is doing, the setting, and any tool in use, "
        "scored against each project's product and its use cases, even when the product itself "
        "is small, partly out of frame, or not visible. Example: a man pruning tree branches "
        "outdoors matches a pruning shears project by activity. Do not return no-match just "
        "because the product is not clearly visible if the activity clearly fits one project.\n"
        "Reply with ONLY a JSON object, no other text:\n"
        '{"description": "one sentence, what is visible", '
        '"activity": "one sentence, what the person is doing and where", '
        '"project": "exact project folder name from the list, or empty string if none fits", '
        '"confidence": 0-100, '
        '"basis": "product visible, activity match, transcript, or none", '
        '"reason": "short reason naming the basis, or why no match", '
        '"type": "a-roll if a person talks to camera (talking head) and speech drives the clip; '
        'both if top-down desk or setup view WITH narration (dual use, speech plus usable picture); '
        'else b-roll (top-down or product view without narration)", '
        '"type_reason": "short reason", '
        '"view": "talking head, top-down, screen, or other", '
        '"people": number of people visible, '
        '"destination": "one of GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek", '
        '"destination_confidence": 0-100, '
        '"destination_reason": "short reason", '
        '"aroll_name": "short file name suggestion if a-roll or both, else empty string"}\n'
        "Destination guide: GoTechGeek is product reviews with a physical product. McKay C is about "
        "the Amazon Influencer Program, Creator Connections, upper carousel, commissions, storefront, "
        "or earnings, often talking head or screen capture of Amazon or analytics. McKay C - Podcast "
        "is two people talking, McKay with his brother Tyler. TutorialGeek is a how-to or setup "
        "tutorial, step by step instructions, rare. Default GoTechGeek when unsure.\n"
        "Confidence guide: product clearly visible 90-100, activity clearly fits one project "
        "65-84, activity could fit several projects 40-60, no fit 0-30 with empty project. "
        "Similar products are common: if you cannot tell which, lower the confidence. "
        "Family or personal footage gets empty project and low confidence.")
    content = [{"type": "text", "text": prompt}]
    for name in frames[:16]:
        data = _b64.b64encode((STG_INDEX / name).read_bytes()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}})
    body = json.dumps({"model": "qwen4", "messages": [{"role": "user", "content": content}],
                       "temperature": 0.2, "max_tokens": 900,
                       "chat_template_kwargs": {"enable_thinking": False}}).encode()
    req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as resp:
        data = json.loads(resp.read())
    out = data["choices"][0]["message"]["content"]
    out = _re.sub(r"<think>.*?</think>", "", out, flags=_re.S)
    m = _re.search(r"\{.*\}", out, flags=_re.S)
    if not m:
        return None, "vision model did not return JSON"
    return json.loads(m.group(0)), "local vision"


def stg_keyword_match(transcript_text, projects):
    words = set(_re.findall(r"[a-z0-9]+", transcript_text.lower()))
    best, score = "", 0
    for p in projects:
        name_words = set(_re.findall(r"[a-z0-9]+", p["name"].lower())) - {"2026", "the", "a"}
        hit = len(words & name_words)
        if hit > score:
            best, score = p["name"], hit
    if best and score >= 2:
        return {"description": "", "activity": "", "basis": "transcript", "project": best, "confidence": 40,
                "reason": "transcript mentions words from the project name (vision unavailable)",
                "type": "a-roll", "type_reason": "speech present", "aroll_name": ""}
    return {"description": "", "activity": "", "basis": "none", "project": "", "confidence": 0,
            "reason": "no vision match and transcript does not name a project",
            "type": "b-roll", "type_reason": "default", "aroll_name": ""}


DEST_KEYWORDS = {
    "McKay C": ("amazon influencer", "creator connections", "upper carousel", "commission",
                "storefront", "influencer program", "carousel", "earnings", "associates"),
    "TutorialGeek": ("how to", "step by step", "tutorial", "settings", "install", "set up your"),
}


def stg_destination(transcript_text, match, projects):
    """Destination proposal: inherit from matched project, else transcript
    vocabulary, else the vision model's call, else GoTechGeek default."""
    by_name = {p["name"]: p for p in projects}
    proj = match.get("project") or ""
    if proj in by_name and by_name[proj].get("destination"):
        return {"destination": by_name[proj]["destination"], "destination_confidence": 90,
                "destination_reason": f"inherited from matched project {proj}"}
    low = transcript_text.lower()
    scores = {d: sum(low.count(k) for k in kws) for d, kws in DEST_KEYWORDS.items()}
    best, score = max(scores.items(), key=lambda kv: kv[1])
    if score >= 2:
        try:
            ppl = int(match.get("people") or 0)
        except Exception:
            ppl = 0
        if best == "McKay C" and ppl >= 2:
            return {"destination": "McKay C - Podcast", "destination_confidence": 90,
                    "destination_reason": "two people discussing Amazon Influencer topics, podcast format"}
        return {"destination": best, "destination_confidence": min(95, 60 + 10 * score),
                "destination_reason": f"transcript vocabulary matches {best}"}
    try:
        people = int(match.get("people") or 0)
    except Exception:
        people = 0
    if people >= 2:
        return {"destination": "McKay C - Podcast", "destination_confidence": 75,
                "destination_reason": "two people visible, podcast format"}
    dest = match.get("destination")
    if dest in VIDEO_STYLES and dest != "Other":   # Other is manual only, never guessed
        try:
            conf = int(match.get("destination_confidence") or 50)
        except Exception:
            conf = 50
        return {"destination": dest, "destination_confidence": conf,
                "destination_reason": str(match.get("destination_reason") or "vision model call")}
    return {"destination": "GoTechGeek", "destination_confidence": 50,
            "destination_reason": "default, no strong signal for another channel"}


def stg_mistake_check(side, match, transcript_text):
    """Flag likely throwaway OBS takes. Never auto-deletes."""
    if side.get("source") != "obs":
        return {"likely_mistake": False, "mistake_reason": ""}
    dur = float(side.get("duration_seconds") or 0)
    words = len(transcript_text.split())
    view = str(match.get("view") or "").lower()
    talking = "talking" in view or match.get("type") == "a-roll"
    if talking and 0 < dur <= 15:
        return {"likely_mistake": True,
                "mistake_reason": f"very short talking head ({round(dur)}s), likely an aborted take"}
    if talking and words == 0 and dur < 180:
        return {"likely_mistake": True,
                "mistake_reason": "talking head with no speech in the audio, likely a false start"}
    if dur and dur <= 30 and words <= 5:
        return {"likely_mistake": True,
                "mistake_reason": f"short clip ({round(dur)}s) with almost no speech, likely a mistake take"}
    return {"likely_mistake": False, "mistake_reason": ""}



def stg_thumb_frames(path, duration, count=6):
    """Full-resolution candidate thumbnail frames, sharpest of candidates
    spaced through the clip (file size as detail proxy)."""
    frames = []
    if not duration:
        return frames
    for i in range(count):
        at = duration * (i + 0.5) / count
        best = None
        for j, off in enumerate((-0.4, 0.0, 0.4)):
            t = max(0.05, min(at + off, max(duration - 0.1, 0.1)))
            cand = STG_INDEX / f"{path.stem}-thumb{i + 1}-{j}.jpg"
            r = subprocess.run([FFMPEG, "-y", "-ss", f"{t:.2f}", "-i", str(path),
                                "-frames:v", "1", "-q:v", "2", str(cand)],
                               capture_output=True, timeout=120, creationflags=NO_WINDOW)
            if r.returncode == 0 and cand.is_file() and cand.stat().st_size > 0:
                if best is None or cand.stat().st_size > best.stat().st_size:
                    if best is not None:
                        best.unlink(missing_ok=True)
                    best = cand
                else:
                    cand.unlink(missing_ok=True)
        if best is not None:
            final = STG_INDEX / f"{path.stem}-thumb{i + 1}.jpg"
            best.replace(final)
            frames.append(final.name)
    return frames


def stg_classify(side, match, transcript_text):
    """Split Unknown into thumbnail clip / new project proposal / unknown."""
    dur = float(side.get("duration_seconds") or 0)
    words = len(transcript_text.split())
    people = 0
    try:
        people = int(match.get("people") or 0)
    except Exception:
        pass
    view = str(match.get("view") or "").lower()
    if (0 < dur <= 60 and words <= 15 and people >= 1 and "talking" in view
            and not match.get("project")):
        return {"classification": "thumbnail",
                "classification_reason": f"short clip ({round(dur)}s), faces to camera, no speech, no product: thumbnail poses"}
    dest_conf = int(match.get("destination_confidence") or 0)
    if (not match.get("project") and dur >= 120 and words >= 50
            and match.get("type") in ("a-roll", "both") and dest_conf >= 60):
        return {"classification": "new_project",
                "classification_reason": f"substantial {match.get('type')} clip, destination {match.get('destination')} at {dest_conf} percent, no existing project fits"}
    return {"classification": "matched" if match.get("project") else "unknown",
            "classification_reason": ""}


def stg_propose_name(transcript_text, match):
    """Guessed project name from transcript topic via local AI, fallback
    deterministic from activity."""
    fallback = ""
    act = str(match.get("activity") or "")
    if act:
        fallback = act.rstrip(".")[:70]
    if not stg_ensure_llm():
        return fallback
    prompt = ("Propose a short project title (3 to 8 words, title case, no quotes) for a video "
              f"for the {match.get('destination') or 'GoTechGeek'} channel. Activity: {act}. "
              f"Transcript excerpt: {transcript_text[:3000]}\nReply with ONLY the title.")
    body = json.dumps({"model": "qwen4", "messages": [{"role": "user", "content": prompt}],
                       "temperature": 0.3, "max_tokens": 60,
                       "chat_template_kwargs": {"enable_thinking": False}}).encode()
    try:
        req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as resp:
            data = json.loads(resp.read())
        out = data["choices"][0]["message"]["content"].strip().strip('"')
        out = _re.sub(r"<think>.*?</think>", "", out, flags=_re.S).strip()
        return _fp_clean(out.splitlines()[0][:80]) if out else fallback
    except Exception:
        return fallback


def stg_index_clip(path):
    stg_ensure_dirs()
    sp = stg_sidecar_path(path.name)
    side = {}
    if sp.is_file():
        try:
            side = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            side = {}
    side.update({"file": path.name, "hash": side.get("hash") or stg_hash(path),
                 "size_bytes": path.stat().st_size})
    duration = stg_duration(path)
    side["duration_seconds"] = round(duration, 2)
    scene_times = []
    cap = 16 if side.get("source") == "obs" else 8
    side["keyframes"] = stg_keyframes(path, duration, cap=cap, scene_out=scene_times)
    side["scene_times"] = scene_times
    side["scene_changes"] = stg_scene_count(path)
    transcript_text = ""
    try:
        tr = stg_transcribe(path)
        side["transcript"] = tr
        transcript_text = " ".join(s["text"] for s in tr.get("segments", []))
    except Exception as e:  # noqa: BLE001
        side["transcript"] = {"segments": [], "error": str(e)[:300]}
    side["transcript_text"] = transcript_text[:8000]
    side["banana_markers"] = [{"start": seg.get("start"), "end": seg.get("end"), "text": seg.get("text", "")}
                              for seg in (side.get("transcript") or {}).get("segments", [])
                              if "banana" in str(seg.get("text", "")).lower()]
    projects = stg_projects()
    match, route = (None, "no keyframes")
    if side["keyframes"]:
        try:
            match, route = stg_vision_match(path, side["keyframes"], transcript_text, projects, side.get("source", "immich"))
        except Exception as e:  # noqa: BLE001
            match, route = None, f"vision failed: {e}"
    if not match:
        match = stg_keyword_match(transcript_text, projects)
        route = route + "; keyword fallback"
    if str(match.get("basis") or "").startswith("activity"):
        match["confidence"] = min(int(match.get("confidence") or 0), 84)
    valid = {p["name"] for p in projects}
    if match.get("project") not in valid:
        match["project"] = ""
        match["confidence"] = min(int(match.get("confidence") or 0), 30)
    preserved = {k: v for k, v in side.items()
                 if k.startswith(("user_", "review_"))}
    if side.get("review_locked") and side.get("match"):
        match = side["match"]  # user decision stands, re-index does not override
    if match.get("type") not in ("a-roll", "b-roll", "both"):
        match["type"] = "b-roll"
    match.update(stg_destination(transcript_text, match, projects))
    match.update(stg_mistake_check(side, match, transcript_text))
    match.update(stg_classify(side, match, transcript_text))
    if match["classification"] == "thumbnail":
        match["likely_mistake"] = False
        match["mistake_reason"] = ""
        side["thumb_frames"] = stg_thumb_frames(path, duration)
    if match["classification"] == "new_project":
        match["proposed_name"] = stg_propose_name(transcript_text, match)
    side["dual_use"] = match.get("type") == "both"
    if side["dual_use"]:
        side["broll_segments"] = [{"start": t} for t in scene_times]
    side["match"] = {k: _fp_clean(match.get(k, "")) if isinstance(match.get(k), str) else match.get(k)
                     for k in ("description", "activity", "basis", "project", "confidence",
                               "reason", "type", "type_reason", "aroll_name", "view", "people",
                               "destination", "destination_confidence", "destination_reason",
                               "likely_mistake", "mistake_reason", "classification", "classification_reason", "proposed_name")}
    side.update(preserved)
    side["match_route"] = route
    side["indexed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    sp.write_text(json.dumps(side, indent=1), encoding="utf-8")
    return side



def stg_clip_time(clip):
    """When the clip was taken: Immich taken_at, PXL filename, else mtime."""
    import datetime as _dt
    side = clip.get("sidecar") or {}
    taken = str(side.get("taken_at") or "")
    for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"):
        try:
            return _dt.datetime.strptime(taken[:26], fmt).timestamp()
        except Exception:
            pass
    m = _re.search(r"(\d{8})_(\d{6})", clip["file"])
    if m:
        try:
            return _dt.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S").timestamp()
        except Exception:
            pass
    try:
        return Path(clip.get("path") or STG_VIDEOS / clip["file"]).stat().st_mtime
    except Exception:
        return 0.0


def stg_neighbor_pass(window_minutes=30):
    """Second pass: high-confidence neighbors vote for uncertain clips.

    Boosts only when neighbors within the window agree on one project and
    the clip activity is consistent with it. Disagreeing neighbors or a
    contradictory direct match mean no boost. Context-only confidence is
    capped at 84, below the 85 batch-accept threshold."""
    clips = [c for c in stg_clips() if c["indexed"]]
    if len(clips) < 2:
        return 0
    projects = {p["name"]: p for p in stg_projects()}
    times = {c["file"]: stg_clip_time(c) for c in clips}
    def match_of(c):
        return (c["sidecar"].get("match") or {})
    def conf_of(c):
        try:
            return int(match_of(c).get("confidence") or 0)
        except Exception:
            return 0
    voters = [c for c in clips if match_of(c).get("project") and conf_of(c) >= 85]
    stop = {"2026", "2025", "the", "a", "an", "and", "with", "for", "man", "person",
            "using", "uses", "outdoor", "outdoors", "video", "clip"}
    boosted = 0
    for clip in clips:
        stg_check_stop()  # between sidecar writes
        m = dict(match_of(clip))
        conf = conf_of(clip)
        if m.get("project") and conf >= 85:
            continue  # direct evidence already strong
        if clip["sidecar"].get("review_locked"):
            continue
        near = [v for v in voters if v["file"] != clip["file"]
                and abs(times[v["file"]] - times[clip["file"]]) <= window_minutes * 60]
        votes = {}
        for v in near:
            votes[match_of(v)["project"]] = votes.get(match_of(v)["project"], 0) + 1
        if len(votes) != 1:
            continue  # no voters, or neighbors disagree: no boost
        project, n_votes = next(iter(votes.items()))
        if m.get("project") and m["project"] != project and conf >= 50:
            continue  # contradictory direct evidence wins
        # Activity consistency: activity/description words vs project words.
        text = ((m.get("activity") or "") + " " + (m.get("description") or "")).lower()
        words = set(_re.findall(r"[a-z]{3,}", text)) - stop
        proj = projects.get(project, {"name": project, "product": ""})
        name_words = set(_re.findall(r"[a-z]{3,}", proj["name"].lower())) - stop
        overlap = words & name_words
        activity_says = m.get("project") == project
        if any(w in words for w in ("child", "kid", "kids", "baby", "toddler", "family")):
            continue  # personal footage never inherits a project from neighbors
        if not activity_says and not overlap:
            continue  # activity does not support the neighbors
        direct = str(m.get("basis") or "") in ("product visible", "transcript")
        cap = 92 if direct else 84
        new_conf = min(cap, max(conf, 62 + 6 * min(n_votes, 3) + (8 if activity_says else 0)))
        if m.get("project") == project and new_conf <= conf:
            continue
        minutes = sorted(round(abs(times[v["file"]] - times[clip["file"]]) / 60) for v in near)
        evidence = (f"neighbor context: {n_votes} clip(s) within {minutes[-1]} min matched "
                    f"this project at 85% or higher")
        m["project"] = project
        m["confidence"] = new_conf
        if not direct:
            m["basis"] = "activity match + neighbor context" if activity_says else "neighbor context"
        m["reason"] = ((m.get("reason") or "").rstrip(". ") + ". " if m.get("reason") else "") + evidence + "."
        side = dict(clip["sidecar"])
        side["match"] = m
        side["neighbor_evidence"] = evidence
        stg_sidecar_path(clip["file"]).write_text(json.dumps(side, indent=1), encoding="utf-8")
        boosted += 1
    return boosted


def stg_obs_scan_and_index():
    """Index OBS recordings in place in the intake folder. No copying.
    Files modified in the last minute are skipped, OBS may still be
    writing them. Accept moves the file, delete removes it."""
    obs_dir = stg_obs_dir()
    obs_dir.mkdir(parents=True, exist_ok=True)
    stg_ensure_dirs()
    state = stg_state()
    seen = dict(state.get("obs_seen", {}))
    known_hashes = dict(state.get("hashes", {}))
    files = sorted((f for f in obs_dir.iterdir()
                    if f.is_file() and f.suffix.lower() in STG_VIDEO_EXTS),
                   key=lambda f: f.stat().st_mtime)
    registered, skipped_recent = 0, 0
    for f in files:
        stg_check_stop()  # between OBS files
        if time.time() - f.stat().st_mtime < 60:
            skipped_recent += 1
            continue
        sp = stg_sidecar_path(f.name)
        side = {}
        if sp.is_file():
            try:
                side = json.loads(sp.read_text(encoding="utf-8"))
            except Exception:
                side = {}
        if not side.get("hash"):
            side["hash"] = stg_hash(f)
            known_hashes[side["hash"]] = f.name
        side.update({"file": f.name, "source": "obs", "original_path": str(f),
                     "in_place": True,
                     "taken_at": side.get("taken_at") or time.strftime(
                         "%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime))})
        sp.write_text(json.dumps(side, indent=1), encoding="utf-8")
        seen[str(f)] = f"{f.stat().st_size}:{int(f.stat().st_mtime)}"
        registered += 1
    state["obs_seen"] = seen
    state["hashes"] = known_hashes
    stg_save_state(state)
    # Index pending clips, but never one still being written.
    pending = [c for c in stg_clips() if not c["indexed"]
               and Path(c["path"]).stat().st_size > 0
               and time.time() - Path(c["path"]).stat().st_mtime >= 60]
    stg_job_update(phase="indexing", total=len(pending), done=0,
                   detail=f"{registered} OBS recording(s) in {obs_dir}"
                          + (f", {skipped_recent} skipped as still being written" if skipped_recent else "")
                          + f". Indexing {len(pending)} staged clip(s) in place.")
    indexed = 0
    for i, clip in enumerate(pending):
        stg_check_stop()  # between clips, never mid-index
        stg_job_update(done=i, detail=f"Indexing {clip['file']} ({i + 1} of {len(pending)})")
        try:
            stg_index_clip(Path(clip["path"]))
            indexed += 1
        except Exception as e:  # noqa: BLE001
            log(f"staging index failed for {clip['file']}: {e!r}")
    stg_check_stop()
    boosted = stg_neighbor_pass()
    stg_job_update(phase="done", done=len(pending),
                   detail=f"Done. {indexed} clip(s) indexed in place"
                          + (f", {boosted} matched with neighbor context" if boosted else "")
                          + ", ready for review. Nothing was copied.")
    return {"registered": registered, "skipped_recent": skipped_recent,
            "pending": len(pending), "indexed": indexed, "boosted": boosted}


def stg_run_custom(fn, label, kind=None):
    kind = kind or label
    with STG_LOCK:
        if STG_JOB["running"]:
            return False
        if kind == "scheduled":
            STG_STOP_EVENT.clear()  # fresh run, no stale stop request
        STG_JOB.update(running=True, phase="starting", detail="", done=0, total=0,
                       error="", started=time.strftime("%Y-%m-%d %H:%M:%S"),
                       kind=kind, stop_requested=False, stop_requested_at="")
    def worker():
        try:
            fn()
        except StgStopped as e:
            stg_job_update(phase="stopped", detail=str(e))
            log(f"staging {label} job {e}")
        except Exception as e:  # noqa: BLE001
            stg_job_update(phase="error", error=str(e), detail=f"Stopped: {e}")
            log(f"staging {label} job failed: {e!r}")
        finally:
            if kind == "scheduled":
                STG_STOP_EVENT.clear()
            stg_job_update(running=False)
    threading.Thread(target=worker, daemon=True).start()
    return True


def stg_run_job(date_from, date_to, cap=0):
    with STG_LOCK:
        if STG_JOB["running"]:
            return False
        # Manual fetch McKay started himself: scheduler toggle must
        # never stop it, hence kind is not "scheduled".
        STG_JOB.update(running=True, phase="starting", detail="", done=0, total=0,
                       error="", started=time.strftime("%Y-%m-%d %H:%M:%S"),
                       kind="manual-fetch", stop_requested=False, stop_requested_at="")
    def worker():
        try:
            stg_fetch_and_index(date_from, date_to, cap)
        except Exception as e:  # noqa: BLE001
            stg_job_update(phase="error", error=str(e), detail=f"Stopped: {e}")
            log(f"staging job failed: {e!r}")
        finally:
            stg_job_update(running=False)
    threading.Thread(target=worker, daemon=True).start()
    return True


def stg_index_only_job(mode="pending"):
    with STG_LOCK:
        if STG_JOB["running"]:
            return False
        STG_JOB.update(running=True, phase="indexing", detail="", done=0, total=0,
                       error="", started=time.strftime("%Y-%m-%d %H:%M:%S"),
                       kind="manual-index", stop_requested=False, stop_requested_at="")
    def worker():
        try:
            if mode == "all":
                pending = stg_clips()
            elif mode == "unknowns":
                pending = [c for c in stg_clips()
                           if not c["indexed"] or not (c["sidecar"].get("match") or {}).get("project")]
            else:
                pending = [c for c in stg_clips() if not c["indexed"]]
            pending = [c for c in pending
                       if Path(c.get("path") or STG_VIDEOS / c["file"]).stat().st_size > 0
                       and time.time() - Path(c.get("path") or STG_VIDEOS / c["file"]).stat().st_mtime >= 60]
            label = {"all": "Re-indexing all", "unknowns": "Re-indexing unknown"}.get(mode, "Indexing")
            stg_job_update(total=len(pending), detail=f"{label} {len(pending)} staged clip(s).")
            for i, clip in enumerate(pending):
                stg_job_update(done=i, detail=f"{label} {clip['file']} ({i + 1} of {len(pending)})")
                try:
                    stg_index_clip(Path(clip.get("path") or STG_VIDEOS / clip["file"]))
                except Exception as e:  # noqa: BLE001
                    log(f"staging index failed for {clip['file']}: {e!r}")
            boosted = stg_neighbor_pass()
            stg_job_update(phase="done", done=len(pending),
                           detail=f"Indexing done, {len(pending)} clip(s)"
                                  + (f", {boosted} matched with neighbor context" if boosted else "")
                                  + ", ready for review.")
        except Exception as e:  # noqa: BLE001
            stg_job_update(phase="error", error=str(e), detail=f"Stopped: {e}")
        finally:
            stg_job_update(running=False)
    threading.Thread(target=worker, daemon=True).start()
    return True


def stg_schedule_worker():
    while True:
        time.sleep(30)
        try:
            cfg = stg_config()
            nxt = stg_next_scheduled_run(cfg)
            now = _dt.datetime.now()
            if nxt is None or nxt > now:
                continue
            reason = stg_schedule_wait_reason()
            if reason:
                # Due, but edit or staging work is running. Record why,
                # keep the last run time untouched, retry next check.
                stg_note_schedule_waiting(cfg, nxt, reason, now)
                continue
            prev = {k: cfg.get(k, "") for k in
                    ("last_scheduled_run", "last_scheduled_run_at", "last_scheduled_result")}
            stg_save_config({"last_scheduled_run": now.strftime("%Y-%m-%d"),
                             "last_scheduled_run_at": now.isoformat(timespec="seconds"),
                             "last_scheduled_result": "Running.",
                             "last_schedule_note": "", "last_schedule_note_at": ""})
            date_from, date_to, _days = stg_days_range(cfg.get("days_back", 2))
            def scheduled():
                parts, problems = [], []
                try:
                    try:
                        obs = stg_obs_scan_and_index() or {}
                        parts.append(f"OBS: {obs.get('registered', 0)} recording(s) found, "
                                     f"{obs.get('indexed', 0)} indexed"
                                     + (f", {obs['skipped_recent']} skipped as still being written"
                                        if obs.get("skipped_recent") else ""))
                    except Exception as e:  # noqa: BLE001
                        problems.append(f"OBS scan failed: {e}")
                        log(f"scheduled OBS scan failed: {e!r}")
                    stg_check_stop()  # between phases
                    if stg_config().get("api_key"):
                        try:
                            got = stg_fetch_and_index(date_from, date_to) or {}
                            if got.get("downloaded"):
                                parts.append(f"Immich: {got['downloaded']} downloaded, "
                                             f"{got.get('indexed', 0)} indexed "
                                             f"({got.get('in_range', 0)} in range, "
                                             f"{got.get('already', 0)} already downloaded)")
                            else:
                                parts.append(f"Immich: 0 new videos "
                                             f"({got.get('in_range', 0)} in range, "
                                             f"{got.get('already', 0)} already downloaded"
                                             + (f", {got['duplicates']} duplicate(s) skipped"
                                                if got.get("duplicates") else "") + ")")
                        except Exception as e:  # noqa: BLE001
                            problems.append(f"Immich fetch failed: {e}")
                            log(f"scheduled Immich fetch failed: {e!r}")
                    else:
                        parts.append("Immich: skipped, no API key saved")
                    stg_check_stop()  # between phases
                    try:
                        swept, boosted = stg_index_pending("Indexing remaining")
                        parts.append(f"Final sweep: {swept} indexed"
                                     + (f", {boosted} matched with neighbor context" if boosted else ""))
                        if swept:
                            log(f"scheduled final sweep indexed {swept} clip(s)")
                    except Exception as e:  # noqa: BLE001
                        problems.append(f"Indexing failed: {e}")
                        log(f"scheduled indexing sweep failed: {e!r}")
                    stg_check_stop()
                except StgStopped:
                    stg_save_config({"last_scheduled_result": stg_stopped_text()[:500]})
                    raise
                result = ". ".join(parts + problems) or "Done."
                if not result.endswith("."):
                    result += "."
                log(f"scheduled check result: {result}")
                stg_save_config({"last_scheduled_result": result[:500]})
            if not stg_run_custom(scheduled, "scheduled", kind="scheduled"):
                # A manual staging job grabbed the slot first. Restore the
                # previous run record so the next check retries instead of
                # waiting a full interval, and note why it is waiting.
                stg_save_config(prev)
                stg_note_schedule_waiting(stg_config(), nxt, "a staging job")
        except Exception as e:  # noqa: BLE001
            log(f"staging schedule error: {e!r}")


def stg_log_correction(entry):
    stg_ensure_dirs()
    entry["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(STG_CORRECTIONS, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def stg_accuracy():
    total = correct = 0
    if STG_CORRECTIONS.is_file():
        for line in STG_CORRECTIONS.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get("action") == "move":
                total += 1
                if e.get("proposed_project") and e.get("proposed_project") == e.get("chosen_project") \
                        and e.get("proposed_type") == e.get("chosen_type"):
                    correct += 1
    return {"reviewed": total, "correct": correct,
            "percent": round(100 * correct / total) if total else None}


def stg_move_clip(file_name, project_name, clip_type, aroll_name="", destination=""):
    src = stg_clip_path(file_name)
    if not src.is_file():
        return {"ok": False, "msg": f"Staged file not found: {file_name}"}
    project = PROJECTS_ROOT / Path(project_name).name
    if not project.is_dir() or project.name == "Video Staging":
        return {"ok": False, "msg": f"Project not found: {project_name}"}
    clip_type = clip_type if clip_type in ("a-roll", "b-roll", "both") else "b-roll"
    if clip_type in ("a-roll", "both"):
        name = _re.sub(r'[\\/:*?"<>|]', "", str(aroll_name or "").strip())
        if not name:
            return {"ok": False, "msg": "A-roll and dual-use clips need a name before moving."}
        if Path(name).suffix.lower() not in STG_VIDEO_EXTS:
            name += src.suffix
        dest_dir = project / "A-Roll"
    else:
        name = src.name
        dest_dir = project / "B-Roll"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / name
    digest = stg_hash(src)
    # Duplicate guard: same hash already in the project.
    for existing in project.rglob("*"):
        if existing.is_file() and existing.suffix.lower() in STG_VIDEO_EXTS \
                and existing.stat().st_size == src.stat().st_size and stg_hash(existing) == digest:
            return {"ok": False, "duplicate": True,
                    "msg": f"Identical clip already in this project: {existing.relative_to(project)}. "
                           f"Delete it from staging if you do not need the copy."}
    n = 2
    while dest.exists():
        dest = dest_dir / f"{Path(name).stem}-{n}{Path(name).suffix}"
        n += 1
    side = {}
    sp = stg_sidecar_path(src.name)
    if sp.is_file():
        try:
            side = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            side = {}
    _shutil.move(str(src), str(dest))
    # Sidecar and keyframes travel into the project _ai folder.
    ai_dir = project / "_ai" / "staging-index"
    ai_dir.mkdir(parents=True, exist_ok=True)
    if destination in VIDEO_STYLES:
        side["destination"] = destination
        style_file = project / "_ai" / "video-style.json"
        if not style_file.is_file():
            style_file.parent.mkdir(parents=True, exist_ok=True)
            style_file.write_text(json.dumps({"style": destination}, indent=2) + "\n", encoding="utf-8")
    side["dual_use"] = clip_type == "both"
    side.update({"filed_as": str(dest.relative_to(project)), "filed_type": clip_type,
                 "filed_at": time.strftime("%Y-%m-%d %H:%M:%S"), "hash": digest})
    (ai_dir / (dest.stem + ".json")).write_text(json.dumps(side, indent=1), encoding="utf-8")
    for frame in side.get("keyframes", []):
        fp = STG_INDEX / frame
        if fp.is_file():
            _shutil.move(str(fp), str(ai_dir / frame))
    if sp.is_file():
        sp.unlink()
    match = side.get("match") or {}
    stg_log_correction({"action": "move", "file": src.name,
                        "proposed_project": match.get("project", ""),
                        "chosen_project": project.name,
                        "proposed_type": match.get("type", ""), "chosen_type": clip_type,
                        "proposed_destination": match.get("destination", ""),
                        "chosen_destination": destination or match.get("destination", ""),
                        "source": side.get("source", ""),
                        "confidence": match.get("confidence")})
    return {"ok": True, "msg": f"Moved {src.name} to {project.name} / {dest.relative_to(project)}."}


def staging_action(body):
    act = body.get("action")
    cfg = stg_config()
    if act == "staging-state":
        stg_ensure_dirs()
        clips = stg_clips()
        total_bytes = sum(Path(c["path"]).stat().st_size for c in clips)
        return {"ok": True, "job": dict(STG_JOB), "clips": clips,
                "projects": [p["name"] for p in stg_projects()],
                "staging_path": str(STG_DIR), "staging_gb": round(total_bytes / 1e9, 2),
                "accuracy": stg_accuracy(),
                "settings": {"immich_url": cfg["immich_url"], "has_key": bool(cfg.get("api_key")),
                             "schedule_enabled": bool(cfg.get("schedule_enabled")),
                             "schedule_time": cfg.get("schedule_time", "01:00"),
                             "schedule_interval_minutes": stg_schedule_interval(cfg),
                             "schedule_quiet_start": stg_format_hhmm(stg_quiet_bounds(cfg)[0]),
                             "schedule_quiet_end": stg_format_hhmm(stg_quiet_bounds(cfg)[1]),
                             **{f"schedule_{k}": v for k, v in stg_schedule_status(
                                 cfg, wait_reason=stg_schedule_wait_reason()).items()},
                             "last_fetch": cfg.get("last_fetch", ""), "days_back": cfg.get("days_back", 2),
                             "obs_folder": cfg.get("obs_folder", "")},
                "destinations": VIDEO_STYLES}
    if act == "staging-toggle-schedule":
        enabled = bool(body.get("enabled"))
        now = _dt.datetime.now()
        updates = {"schedule_enabled": enabled,
                   "last_schedule_note": "", "last_schedule_note_at": ""}
        if enabled:
            # Resume sensibly: keep a future scheduled time as is, but if
            # a check is already overdue, anchor one interval out so
            # turning the scheduler on never fires it immediately.
            probe = dict(cfg); probe["schedule_enabled"] = True
            probe["schedule_anchor_at"] = ""
            due = stg_next_scheduled_run(probe, now)
            updates["schedule_anchor_at"] = (
                now.isoformat(timespec="seconds") if due and due <= now else "")
        stg_save_config(updates)
        cfg = stg_config()
        status = stg_schedule_status(cfg, wait_reason=stg_schedule_wait_reason())
        if enabled:
            msg = "Scheduler on. " + status["next_text"]
        else:
            msg = "Scheduler off. No new automatic checks will start."
            if STG_JOB.get("running"):
                msg += " the current scheduled run will stop after the clip it is on first."
        return {"ok": True, "msg": msg, "schedule_enabled": enabled,
                **{f"schedule_{k}": v for k, v in status.items()}}
    if act == "staging-save-settings":
        updates = {"immich_url": str(body.get("immich_url") or cfg["immich_url"]).strip(),
                   "schedule_enabled": bool(body.get("schedule_enabled")),
                   # Keep the legacy daily time untouched unless a client
                   # still sends it, so saved settings survive the change.
                   "schedule_time": str(body.get("schedule_time") or cfg.get("schedule_time") or "01:00").strip(),
                   "schedule_interval_minutes": stg_schedule_interval(
                       {"schedule_interval_minutes": body.get(
                           "schedule_interval_minutes", cfg.get("schedule_interval_minutes", 60))}),
                   "schedule_quiet_start": stg_format_hhmm(stg_hhmm_minutes(
                       body.get("schedule_quiet_start", cfg.get("schedule_quiet_start")), 7 * 60)),
                   "schedule_quiet_end": stg_format_hhmm(stg_hhmm_minutes(
                       body.get("schedule_quiet_end", cfg.get("schedule_quiet_end")), 21 * 60)),
                   "days_back": stg_days_range(body.get("days_back", cfg.get("days_back", 2)))[2],
                   "last_schedule_note": "", "last_schedule_note_at": "",
                   "obs_folder": str(body.get("obs_folder") or cfg.get("obs_folder", "")).strip()}
        if str(body.get("api_key") or "").strip():
            updates["api_key"] = str(body["api_key"]).strip()
        stg_save_config(updates)
        return {"ok": True, "msg": "Video Staging settings saved."}
    if act == "staging-test-immich":
        test_cfg = dict(cfg)
        if str(body.get("immich_url") or "").strip():
            test_cfg["immich_url"] = str(body["immich_url"]).strip()
        if str(body.get("api_key") or "").strip():
            test_cfg["api_key"] = str(body["api_key"]).strip()
        try:
            with stg_immich(test_cfg, "/api/server/ping", timeout=10) as resp:
                ping = json.loads(resp.read())
            if not test_cfg.get("api_key"):
                return {"ok": False, "msg": f"Immich answered ({ping.get('res', '?')}) but no API key is saved. "
                                            f"Create one in Immich under Account Settings, API Keys, and paste it here."}
            with stg_immich(test_cfg, "/api/users/me", timeout=10) as resp:
                me = json.loads(resp.read())
            return {"ok": True, "msg": f"Connected to Immich as {me.get('name') or me.get('email') or 'user'}."}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"Could not reach Immich at {test_cfg['immich_url']}: {e}"}
    if act == "staging-fetch":
        date_from, date_to, days = stg_days_range(body.get("days_back", cfg.get("days_back", 2)))
        stg_save_config({"days_back": days})
        cap = int(body.get("cap") or 0)
        if not stg_run_job(date_from, date_to, cap):
            return {"ok": False, "msg": "A staging fetch is already running."}
        return {"ok": True, "msg": f"Fetching from Immich, last {days} day(s): {date_from} to {date_to}. "
                                   f"Already downloaded clips are skipped. Indexing follows automatically."}
    if act == "staging-index":
        if not stg_index_only_job():
            return {"ok": False, "msg": "A staging job is already running."}
        return {"ok": True, "msg": "Indexing staged clips that are not indexed yet."}
    if act == "staging-reindex":
        mode = body.get("mode") if body.get("mode") in ("all", "unknowns") else "unknowns"
        if not stg_index_only_job(mode):
            return {"ok": False, "msg": "A staging job is already running."}
        what = "all staged clips" if mode == "all" else "unknown staged clips"
        return {"ok": True, "msg": f"Re-indexing {what} with scene frames, activity matching, "
                                   f"and neighbor context. No re-fetch needed."}
    if act == "staging-scan-obs":
        if str(body.get("obs_folder") or "").strip():
            stg_save_config({"obs_folder": str(body["obs_folder"]).strip()})
        if not stg_run_custom(stg_obs_scan_and_index, "obs-scan"):
            return {"ok": False, "msg": "A staging job is already running."}
        return {"ok": True, "msg": "Scanning the OBS intake folder. Recordings are indexed in place, "
                                   "nothing is copied. Files still being written are skipped."}
    if act == "staging-move":
        return stg_move_clip(body.get("file", ""), body.get("project", ""),
                             body.get("type", "b-roll"), body.get("aroll_name", ""),
                             body.get("destination", ""))
    if act == "staging-batch-accept":
        threshold = int(body.get("threshold") or 85)
        moved, failed = [], []
        for clip in stg_clips():
            match = (clip["sidecar"].get("match") or {})
            if not clip["indexed"] or not match.get("project"):
                continue
            if int(match.get("confidence") or 0) < threshold:
                continue
            if match.get("type") in ("a-roll", "both") and not match.get("aroll_name"):
                continue
            if match.get("likely_mistake"):
                continue
            r = stg_move_clip(clip["file"], match["project"], match.get("type", "b-roll"),
                              match.get("aroll_name", ""), match.get("destination", ""))
            (moved if r.get("ok") else failed).append(clip["file"] if r.get("ok") else r.get("msg"))
        return {"ok": True, "msg": f"Batch accept at {threshold} percent or higher: "
                                   f"{len(moved)} moved" + (f", {len(failed)} not moved: " + "; ".join(failed[:3]) if failed else ".")}
    if act == "staging-delete":
        src = stg_clip_path(body.get("file", ""))
        if not src.is_file():
            return {"ok": False, "msg": "Staged file not found."}
        sp = stg_sidecar_path(src.name)
        side = {}
        if sp.is_file():
            try:
                side = json.loads(sp.read_text(encoding="utf-8"))
            except Exception:
                side = {}
        for frame in side.get("keyframes", []):
            fp = STG_INDEX / frame
            if fp.is_file():
                fp.unlink()
        if sp.is_file():
            sp.unlink()
        src.unlink()
        deleted_original = str(src) if side.get("in_place") else ""
        # Legacy OBS copies: delete the original too when asked.
        # Safety: only inside the configured OBS folder.
        if side.get("source") == "obs" and not side.get("in_place") and body.get("delete_original"):
            orig = Path(str(side.get("original_path") or ""))
            obs_dir = Path(str(cfg.get("obs_folder") or "").strip().strip('"'))
            try:
                if orig.is_file() and orig.parent.resolve() == obs_dir.resolve():
                    orig.unlink()
                    deleted_original = str(orig)
            except OSError:
                pass
        stg_log_correction({"action": "delete", "file": src.name, "source": side.get("source", ""),
                            "deleted_original": deleted_original,
                            "proposed_project": (side.get("match") or {}).get("project", "")})
        if side.get("source") == "obs":
            msg = (f"Deleted OBS recording {deleted_original}." if side.get("in_place")
                   else f"Deleted {src.name} from staging" + (f" and the OBS original {deleted_original}." if deleted_original else ". OBS original kept."))
            return {"ok": True, "msg": msg}
        return {"ok": True, "msg": f"Deleted {src.name} from staging. Immich was not touched."}
    if act == "staging-save-thumbs":
        project = str(body.get("project") or "")
        frames = [Path(str(f)).name for f in (body.get("frames") or [])]
        dest_dir = PROJECTS_ROOT / project / "Assets"
        if not project or not (PROJECTS_ROOT / project).is_dir():
            return {"ok": False, "msg": "Choose an existing project first."}
        dest_dir.mkdir(parents=True, exist_ok=True)
        saved = []
        for f in frames:
            src = STG_INDEX / f
            if src.is_file() and "-thumb" in f:
                target = dest_dir / f
                n = 2
                while target.exists():
                    target = dest_dir / f"{Path(f).stem}-{n}{Path(f).suffix}"
                    n += 1
                import shutil as _sh2
                _sh2.copy2(src, target)
                saved.append(target.name)
        if not saved:
            return {"ok": False, "msg": "No thumbnail frames selected."}
        return {"ok": True, "msg": f"Saved {len(saved)} thumbnail frame(s) to {project} Assets: " + ", ".join(saved)}
    if act == "staging-open":
        src = stg_clip_path(body.get("file", ""))
        if not src.is_file():
            return {"ok": False, "msg": "Staged file not found."}
        try:
            os.startfile(str(src))  # noqa: S606, local desktop app
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"Could not open the clip: {e}"}
        return {"ok": True, "msg": f"Opened {src.name} in your default player."}
    return {"ok": False, "msg": "Unknown staging action."}


def fp_sanitize_name(text, limit=90):
    return _re.sub(r'[\\/:*?"<>|]', "", str(text or "")).strip()[:limit].strip(" .-")


def fp_guess_destination(text, people=0):
    """Best-guess destination from title/transcript/activity text."""
    low = str(text or "").lower()
    scores = {d: sum(low.count(k) for k in kws) for d, kws in DEST_KEYWORDS.items()}
    # DEST_KEYWORDS is defined with the staging code below; at call time it exists.
    best, score = max(scores.items(), key=lambda kv: kv[1]) if scores else ("", 0)
    if score >= 1:
        return {"destination": best, "destination_confidence": min(95, 65 + 10 * score),
                "destination_reason": f"title or transcript vocabulary matches {best}"}
    if int(people or 0) >= 2:
        return {"destination": "McKay C - Podcast", "destination_confidence": 75,
                "destination_reason": "two people, podcast format"}
    return {"destination": "GoTechGeek", "destination_confidence": 50,
            "destination_reason": "default, no strong signal for another channel"}


def fp_propose_title(context, engine):
    """AI-proposed short project title from clip context, deterministic fallback."""
    context = context or {}
    fallback = (context.get("aroll_name") or context.get("project") or
                context.get("activity") or context.get("description") or "")
    fallback = fp_sanitize_name(_re.sub(r"\s+", " ", str(fallback)).strip(), 70)
    # Activity descriptions read like sentences; trim to a title-ish phrase.
    if len(fallback.split()) > 8:
        fallback = " ".join(fallback.split()[:8])
    facts = "\n".join(str(context.get(k) or "")[:1500] for k in
                      ("activity", "description", "transcript", "aroll_name", "project"))
    if not facts.strip():
        return fallback, False
    prompt = ("Give one short project folder title, 3 to 8 words, for a YouTube video "
              "based on the clip notes below. It may be a product review for GoTechGeek, "
              "an Amazon Influencer Program topic for McKay C, a podcast, or a tutorial. "
              "No date, no punctuation except hyphens, reply with the title only.\n\n" + facts)
    out, _route = fp_ai(prompt, engine, max_tokens=80)
    if out:
        title = fp_sanitize_name(out.splitlines()[0], 70)
        if title:
            return title, True
    return fallback, False


def fp_publishing_info_generic(project, title, destination, context, engine):
    """Publishing Info for a project with no product/ASIN, e.g. McKay C topic.
    AI draft when available, fixed template otherwise."""
    context = context or {}
    facts = "\n".join(str(context.get(k) or "")[:3000] for k in
                      ("activity", "description", "transcript"))
    stamp = time.strftime("%Y-%m-%d %H:%M")
    data = {}
    route = "template"
    if engine in ("local", "claude"):
        prompt = (
            "Draft Publishing Info content as JSON only, keys: titles (7 title ideas), "
            "thumbnail_text (4 short options), "
            "keywords (list), outline_hooks (list), outline_sections (list of "
            "{title, points list}). No description intro, disclosure or link block: "
            "McKay adds those himself. No prices. No em dashes.\n"
            f"Destination channel: {destination}. Project title: {title}.\n"
            + DEST.layer_text(project=project, destination=destination) + "\n"
            f"Clip notes and transcript:\n{facts or '(none yet)'}")
        out, route = fp_ai(prompt, engine, max_tokens=2500)
        if out:
            m = _re.search(r"\{.*\}", out, _re.S)
            try:
                data = json.loads(m.group(0)) if m else {}
            except Exception:
                data = {}
    md = [f"# Publishing info: {title}", "",
          f"**Plan** ({stamp}): created without an ASIN for {destination}. "
          "Run Publishing Info again any time to refresh it.", "",
          "## YouTube description", "",
          "*(McKay adds the intro, disclosure and links himself. "
          "Only the chapters are generated, once a timed transcript or the final render exists.)*", ""]
    md += ["## Title ideas", ""]
    titles = data.get("titles") or [title]
    md += [f"{i}. {t}" for i, t in enumerate(titles, 1)] + [""]
    md += ["## Thumbnail text", ""] + [f"- {t}" for t in (data.get("thumbnail_text") or [title])] + [""]
    if data.get("keywords"):
        md += ["## Search keywords", "", ", ".join(str(k) for k in data["keywords"]), ""]
    md += ["## Outline", "", "Hook ideas:"]
    md += [f"- {h}" for h in (data.get("outline_hooks") or ["Open with the main point."])] + [""]
    for sec in data.get("outline_sections") or []:
        if isinstance(sec, dict):
            md += [f"**{sec.get('title', '')}**"] + [f"- {q}" for q in sec.get("points") or []] + [""]
    if facts.strip():
        md += ["## Source clip notes", "", facts[:4000], ""]
    (Path(project) / "Publishing Info.md").write_text(
        _fp_clean("\n".join(md)) + "\n", encoding="utf-8")
    return True, route if data else "template"


def fp_dated_name(folder_name):
    """Every new project folder starts with today's local date: YYYY-MM-DD - name.
    Any date already at the front is stripped first, so it never doubles."""
    name = fp_sanitize_name(folder_name, 200)
    while True:
        stripped = _re.sub(r"^\d{4}-\d{2}-\d{2}\s*-\s*", "", name).strip(" .-")
        if stripped == name:
            break
        name = stripped
    today = time.strftime("%Y-%m-%d")
    return fp_sanitize_name(f"{today} - {name}", 110) if name else ""


def fp_create_folder(location, folder_name, destination, confirm_duplicate=False):
    """Create project skeleton. Returns (dest, error_dict_or_None)."""
    location = Path(str(location or PROJECTS_ROOT).strip().strip('"'))
    folder_name = fp_dated_name(folder_name)
    if not folder_name:
        return None, {"ok": False, "msg": "Project title is empty."}
    dest = location / folder_name
    if dest.exists() and not confirm_duplicate:
        alt, n = folder_name + "-2", 2
        while (location / alt).exists():
            n += 1
            alt = f"{folder_name}-{n}"
        return None, {"ok": False, "duplicate": True, "alt": alt,
                      "msg": f"A folder with this date and name already exists: {dest}. "
                             f"It may already have been created. Use the suggested name or edit it."}
    if dest.exists():
        return None, {"ok": False, "msg": f"That folder already exists: {dest}. Pick a different name."}
    for sub in ("A-Roll", "B-Roll", "Assets", "_ai"):
        (dest / sub).mkdir(parents=True, exist_ok=True)
    if destination in VIDEO_STYLES:
        (dest / "_ai" / "video-style.json").write_text(
            json.dumps({"style": destination}, indent=2) + "\n", encoding="utf-8")
    return dest, None


# Fetched products wait here between Fetch and Create, keyed by a token.
FP_PENDING = {}


def fileprep_action(body):
    act = body.get("action")
    if act == "fileprep-check-folder":
        location = Path(str(body.get("location") or PROJECTS_ROOT).strip().strip('"'))
        folder = fp_dated_name(body.get("folder"))
        if not folder:
            return {"ok": True, "duplicate": False, "folder": ""}
        dest = location / folder
        alt = ""
        if dest.exists():
            alt, n = folder + "-2", 2
            while (location / alt).exists():
                n += 1
                alt = f"{folder}-{n}"
        return {"ok": True, "duplicate": dest.exists(), "folder": folder, "alt": alt,
                "path": str(dest)}
    if act == "fileprep-fetch":
        asins, invalid = fp_parse_asins(body.get("asins", ""))
        if not asins:
            return {"ok": False, "msg": "Paste one ASIN or Amazon product link."}
        if len(asins) > 1:
            return {"ok": False, "msg": "Paste one ASIN at a time."}
        engine = body.get("engine") or "local"
        products, routes = [], []
        for asin in asins:
            if body.get("force_stub"):
                route = "stub requested after lookup failed"
                routes.append(route)
                products.append(fp_dead_stub(asin, route))
                continue
            page, route = fp_fetch_page(asin)
            routes.append(route)
            products.append(fp_snapshot(asin, page) if page else fp_dead_stub(asin, route))
        names, ai_ok = fp_short_names(products, engine)
        today = time.strftime("%Y-%m-%d")
        if len(products) == 1:
            folder = f"{today} - {names[0]} - {products[0]['asin']}"
        else:
            folder = f"{today} - {' + '.join(names)}"
            if len(folder) <= 90:
                folder += f" - {products[0]['asin']}"
        folder = _re.sub(r'[\\/:*?"<>|]', "", folder)[:100].strip()
        token = str(int(time.time() * 1000))
        FP_PENDING[token] = {"products": products, "names": names, "engine": engine}
        location = Path(str(body.get("location") or PROJECTS_ROOT).strip().strip('"'))
        dated = fp_dated_name(folder)
        duplicate = (location / dated).exists()
        alt = ""
        if duplicate:
            alt, n = dated + "-2", 2
            while (location / alt).exists():
                n += 1
                alt = f"{dated}-{n}"
        return {"ok": True, "token": token, "folder": folder, "ai_names": ai_ok,
                "invalid": invalid, "routes": routes, "duplicate": duplicate, "alt": alt,
                "products": [{k: p.get(k, "") for k in
                              ("asin", "title", "brand", "price", "rating", "ratings", "dead", "reason")}
                             for p in products],
                "msg": f"Looked up {products[0]['asin']} via {routes[0] if routes else '?'}. "
                       f"Check the folder name, then create the project."}
    if act == "fileprep-create":
        pend = FP_PENDING.get(str(body.get("token", "")))
        if not pend:
            return {"ok": False, "msg": "Fetch first, then create. The fetched data is gone (Cutroom restarted?)."}
        if not str(body.get("folder", "")).strip():
            return {"ok": False, "msg": "Folder name is empty."}
        try:
            dest, err = fp_create_folder(body.get("location"), body.get("folder"),
                                         body.get("destination"),
                                         bool(body.get("confirm_duplicate")))
            if err:
                return err
            today = time.strftime("%Y-%m-%d")
            for p, short in zip(pend["products"], pend["names"]):
                fname = _re.sub(r'[\\/:*?"<>|]', "", f"{p['asin']} - {short} - {today}.md")[:120]
                (dest / fname).write_text(_fp_clean(p["markdown"]), encoding="utf-8")
            instructions = str(body.get("instructions") or "").strip()
            if instructions:
                (dest / "_ai" / "mckay-notes.md").write_text(instructions + "\n", encoding="utf-8")
            ok_pub, route = fp_generate_publishing(dest, pend["products"], pend["engine"])
            if not ok_pub:
                (dest / "Publishing Info.md").write_text(
                    "# Publishing info\n\nNote: generation did not run (" + str(route) +
                    "). Use Regenerate Publishing Info on the File Preparation tab.\n", encoding="utf-8")
        except OSError as e:
            return {"ok": False, "msg": f"Could not create the project: {e}"}
        FP_PENDING.pop(str(body.get("token", "")), None)
        return {"ok": True, "path": str(dest), "folder": dest.name,
                "destination": body.get("destination") or "", "publishing_route": route,
                "msg": f"Created {dest} with A-Roll, B-Roll, Assets, product .md in the root and Publishing Info.md."}
    if act == "fileprep-propose":
        context = body.get("context") or {}
        engine = body.get("engine") or "local"
        title, ai_ok = fp_propose_title(context, engine)
        guess_text = " ".join(str(context.get(k) or "") for k in
                              ("transcript", "activity", "description", "aroll_name", "project"))
        guess = fp_guess_destination(guess_text, context.get("people") or 0)
        # A destination already proposed by staging wins over the text guess.
        if context.get("destination") in VIDEO_STYLES:
            # A destination the user picked in staging (including Other) wins;
            # guessing itself never returns Other.
            guess = {"destination": context["destination"],
                     "destination_confidence": context.get("destination_confidence") or 60,
                     "destination_reason": context.get("destination_reason") or "proposed from the clip"}
        return {"ok": True, "title": title, "ai_title": ai_ok, **guess}
    if act == "fileprep-create-generic":
        # No-ASIN path: title plus destination, context optional.
        title = _re.sub(r"^\d{4}-\d{2}-\d{2}\s*-\s*", "", fp_sanitize_name(body.get("title"), 90)).strip(" .-")
        if not title:
            return {"ok": False, "msg": "Give the project a title first."}
        destination = body.get("destination") if body.get("destination") in VIDEO_STYLES else "GoTechGeek"
        engine = body.get("engine") or "local"
        folder = body.get("folder") or f"{time.strftime('%Y-%m-%d')} - {title}"
        try:
            dest, err = fp_create_folder(body.get("location"), folder, destination,
                                         bool(body.get("confirm_duplicate")))
        except OSError as e:
            return {"ok": False, "msg": f"Could not create the project: {e}"}
        if err:
            return err
        context = body.get("context") or {}
        if context:
            (dest / "_ai" / "project-context.json").write_text(
                json.dumps(context, indent=2) + "\n", encoding="utf-8")
        instructions = str(body.get("instructions") or "").strip()
        if instructions:
            (dest / "_ai" / "mckay-notes.md").write_text(instructions + "\n", encoding="utf-8")
        ok_pub, route = fp_publishing_info_generic(dest, title, destination, context, engine)
        return {"ok": True, "path": str(dest), "folder": dest.name, "destination": destination,
                "publishing_route": route,
                "msg": f"Created {dest} for {destination} with A-Roll, B-Roll, Assets and Publishing Info.md."
                       + (" Write a prompt in Instructions for this video: Other has no rules, "
                          "and AI steps wait for your instructions."
                          if destination == "Other" and not instructions else "")}
    if act == "fileprep-browse":
        start = Path(str(body.get("path") or PROJECTS_ROOT).strip().strip('"'))
        if not start.is_dir():
            start = start.parent if start.parent.is_dir() else PROJECTS_ROOT
        try:
            folders = sorted((d.name for d in start.iterdir() if d.is_dir() and not d.name.startswith(".")),
                             key=str.lower)
        except OSError as e:
            return {"ok": False, "msg": f"Cannot read that folder: {e}"}
        return {"ok": True, "path": str(start), "parent": str(start.parent) if start.parent != start else "",
                "folders": folders[:300]}
    if act == "fileprep-projects":
        location = Path(str(body.get("location") or PROJECTS_ROOT).strip().strip('"'))
        if not location.is_dir():
            return {"ok": False, "msg": f"Location does not exist: {location}"}
        projects = sorted((d.name for d in location.iterdir()
                           if d.is_dir() and d.name not in CONFIG.get("hide_folders", []) and d.name not in ("_ai", "Video Staging")),
                          reverse=True)
        return {"ok": True, "location": str(location), "projects": projects}
    if act == "fileprep-status":
        project = Path(str(body.get("location") or PROJECTS_ROOT).strip().strip('"')) / str(body.get("project", ""))
        if not project.is_dir():
            return {"ok": False, "msg": f"Project not found: {project}"}
        return {"ok": True, "status": fp_project_status(project)}
    if act == "fileprep-refetch":
        project = Path(str(body.get("location") or PROJECTS_ROOT).strip().strip('"')) / str(body.get("project", ""))
        if not project.is_dir():
            return {"ok": False, "msg": f"Project not found: {project}"}
        asins = _re.findall(r"\bB0[A-Z0-9]{8}\b", project.name)
        for f in fp_product_files(project):
            for a in _re.findall(r"\bB0[A-Z0-9]{8}\b", f.name + f.read_text(encoding="utf-8", errors="ignore")[:2000]):
                if a not in asins:
                    asins.append(a)
        if not asins:
            return {"ok": False, "msg": "No ASIN found in the folder name or product files."}
        done = []
        for i, asin in enumerate(asins):
            if i:
                time.sleep(_random.uniform(3, 6))
            page, route = fp_fetch_page(asin)
            p = fp_snapshot(asin, page) if page else fp_dead_stub(asin, route)
            today = time.strftime("%Y-%m-%d")
            short = " ".join(_re.sub(r"[^A-Za-z0-9 ]", " ", p["title"] or asin).split()[:5]) or asin
            fname = _re.sub(r'[\\/:*?"<>|]', "", f"{asin} - {short} - {today}.md")[:120]
            for old in fp_product_files(project):
                if asin in old.name:
                    old.rename(old.with_name(old.name + ".bak"))
            (project / fname).write_text(_fp_clean(p["markdown"]), encoding="utf-8")
            done.append({"asin": asin, "file": fname, "dead": p["dead"], "route": route})
        return {"ok": True, "done": done, "status": fp_project_status(project),
                "msg": "Re-fetched " + ", ".join(d["asin"] for d in done) + ". Old product files kept as .bak."}
    if act == "fileprep-regen-publishing":
        project = Path(str(body.get("location") or PROJECTS_ROOT).strip().strip('"')) / str(body.get("project", ""))
        if not project.is_dir():
            return {"ok": False, "msg": f"Project not found: {project}"}
        engine = body.get("engine") or "local"
        products = []
        for f in fp_product_files(project):
            text = f.read_text(encoding="utf-8", errors="ignore")
            ma = _re.search(r"\bB0[A-Z0-9]{8}\b", f.name + text)
            asin = ma.group(0) if ma else ""
            title = text.splitlines()[0].lstrip("# ").strip() if text.strip() else f.stem
            products.append({"asin": asin, "title": title, "brand": "", "price": "",
                             "url": f"https://www.amazon.com/dp/{asin}" if asin else "",
                             "markdown": text, "dead": False})
        if not products:
            return {"ok": False, "msg": "No product .md found. Re-fetch product info first."}
        ok_pub, route = fp_generate_publishing(project, products, engine)
        if not ok_pub:
            return {"ok": False, "msg": f"Publishing Info was not regenerated: {route}"}
        return {"ok": True, "status": fp_project_status(project),
                "msg": f"Publishing Info.md regenerated ({route}). Previous version kept in _ai/publishing."}
    return {"ok": False, "msg": "Unknown file preparation action."}


def destination_instructions(destination, project_name="", version=1):
    dest = destination if destination in VIDEO_STYLES else None
    if dest is None and project_name:
        dest = video_style(v_work(PROJECTS_ROOT / project_name, version), PROJECTS_ROOT / project_name)
    dest = dest or VIDEO_STYLES[0]
    f = DEST.instructions_path(dest)
    return {"ok": True, "destination": dest, "destinations": VIDEO_STYLES, "path": str(f),
            "text": f.read_text(encoding="utf-8") if f.is_file() else "",
            "mtime": f.stat().st_mtime if f.is_file() else 0}


def save_destination_instructions(body):
    dest = body.get("destination", "")
    if dest not in VIDEO_STYLES:
        return {"ok": False, "msg": "Unknown destination."}
    text = str(body.get("text", "")).replace("\r\n", "\n")
    if not text.strip():
        return {"ok": False, "msg": "Not saved: the file would be empty."}
    if "\u2014" in text:
        return {"ok": False, "msg": "Not saved: remove the em dash first (McKay never uses them)."}
    f = DEST.instructions_path(dest)
    if f.is_file() and body.get("mtime") and abs(f.stat().st_mtime - float(body["mtime"])) > 0.01:
        return {"ok": False, "msg": "This file changed since you opened it. Reload it, then redo your change."}
    hist = AI_OPS / "logs" / "instruction-history"
    hist.mkdir(parents=True, exist_ok=True)
    if f.is_file():
        (hist / f"destinations__{dest}__instructions.md.{time.strftime('%Y%m%d-%H%M%S')}").write_text(
            f.read_text(encoding="utf-8"), encoding="utf-8")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    with open(AI_OPS / "logs" / "instruction-changes.md", "a", encoding="utf-8") as fh:
        fh.write(f"- {time.strftime('%Y-%m-%d %H:%M')} McKay edited destinations/{dest}/instructions.md in Cutroom; previous version in logs/instruction-history/\n")
    return {"ok": True, "destination": dest, "path": str(f), "mtime": f.stat().st_mtime,
            "msg": f"Saved {dest} destination instructions. AI steps for {dest} videos show Stale "
                   f"until they run again with the new instructions. The old version is backed up."}


def action(body):
    body = muse_replay_fill(body)
    if str(body.get("action", "")).startswith("fileprep-"):
        return fileprep_action(body)
    if str(body.get("action", "")).startswith("staging-"):
        return staging_action(body)
    if body.get("action") == "save-instructions":
        return save_instructions(body)
    if body.get("action") == "save-destination-instructions":
        return save_destination_instructions(body)
    if body.get("action") == "set-engine":
        try:
            version = v_parse(body.get("version"))
        except ValueError as e:
            return {"ok": False, "msg": str(e)}
        step, engine = body.get("step", ""), body.get("engine", "")
        try:
            rec = engines.defaults()[step]["recommended"]
            options = engines.defaults()[step].get("options") or []
        except KeyError:
            return {"ok": False, "msg": f"{step} has no engine choice."}
        if engine not in options:
            return {"ok": False, "msg": f"{step} can't use {engine}."}
        if version >= 2:
            name = body.get("project", "")
            source = PROJECTS_ROOT / name
            if not name or not source.is_dir():
                return {"ok": False, "msg": "Pick a project folder first."}
            ok, warning, _work, _meta = v_check(source, version)
            if not ok:
                return {"ok": False, "msg": warning}
            engine_map = effective_engines(source, version)
            engine_map[step] = engine
            save_version_engines(source, version, engine_map)
            scope = f" for {v_label(version)} only"
        else:
            try:
                engines.set_engine(step, engine)
            except ValueError as e:
                return {"ok": False, "msg": str(e)}
            scope = ""
        lab = {"local": "Local AI", "claude": "Claude", "muse": "Muse"}.get(engine, engine)
        warn = ""
        if engine == "claude" and not claude_code():
            warn = " Claude Code is not installed yet, so this step will stop after the local part until it is."
        if engine == "muse":
            warn = " Starting a run with this step copies text to paste to Muse in chat; Muse fires it off and reviews overnight."
        return {"ok": True, "version": version,
                "msg": f"{step} will run with {lab}{scope}"
                       + (" (recommended)." if engine == rec else ". Saved; stays after resets.") + warn}
    if body.get("action") == "reset-engines":
        try:
            version = v_parse(body.get("version"))
        except ValueError as e:
            return {"ok": False, "msg": str(e)}
        if version >= 2:
            name = body.get("project", "")
            source = PROJECTS_ROOT / name
            if not name or not source.is_dir():
                return {"ok": False, "msg": "Pick a project folder first."}
            ok, warning, _work, _meta = v_check(source, version)
            if not ok:
                return {"ok": False, "msg": warning}
            save_version_engines(source, version,
                                 {step: info["recommended"] for step, info in engines.defaults().items()})
            return {"ok": True, "version": version,
                    "msg": f"Every step in {v_label(version)} is back to its recommended engine. Other versions are unchanged."}
        engines.reset()
        return {"ok": True, "version": 1, "msg": "Every step is back to its recommended engine."}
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
    source = PROJECTS_ROOT / name
    if not name or not source.is_dir():
        return {"ok": False, "msg": "Pick a project folder first."}
    act = body.get("action")
    try:
        version = v_parse(body.get("version"))
    except ValueError as e:
        return {"ok": False, "msg": str(e)}
    body = dict(body, version=version)
    if act == "create-version":
        ok, warning, _parent_work, _meta = v_check(source, version)
        if not ok:
            return {"ok": False, "msg": warning}
        try:
            created = v_create(source, parent_version=version, model=body.get("model"))
        except (ValueError, OSError) as e:
            return {"ok": False, "msg": f"Could not create the new version: {e}"}
        return {"ok": True, "version": created["version"], "selected_version": created["version"],
                "created_version": created, "versions": v_list(source),
                "seed": created.get("seed"), "model": created.get("model"),
                "msg": f"{created['label']} is ready and selected. It has its own AI work, seed and model. Footage is shared."}
    if act == "delete-version":
        if version == 1:
            return {"ok": False, "msg": "Default cannot be deleted. It is the project folder itself."}
        if project_busy(name):
            return {"ok": False, "msg": f"A run for this project is going or queued. Stop it or remove it from the queue, then delete {v_label(version)}."}
        ok, warning, work, _meta = v_check(source, version)
        if ok and any(j.get("status") in ("queued", "running") for j in changes_list(work, name, version)):
            return {"ok": False, "msg": f"A change is still running in {v_label(version)}. Wait for it to finish, then delete it."}
        try:
            deleted = v_delete(source, version)
        except (ValueError, OSError) as e:
            return {"ok": False, "msg": str(e)}
        return {"ok": True, "version": 1, "selected_version": 1, "deleted_version": deleted,
                "versions": v_list(source),
                "msg": f"Deleted {v_label(version)} (folder \"{v_folder(version)}\"). Source footage and Resolve timelines stay."}
    ok, warning, project, meta = v_check(source, version)
    if not ok:
        return {"ok": False, "msg": warning, "version": version}
    (project / "_ai" / "logs").mkdir(parents=True, exist_ok=True)
    run = lock_info()
    if act in ("start", "run-step", "run-group", "run-primary", "do-possible") and busy():
        run_version = run_version_of(run, name) if run else None
        if run and run_version is not None:
            who = f"{v_label(run_version)} of this project"
        elif run:
            who = Path(str(run.get("project"))).name
        else:
            who = STATE["project"]
        return {"ok": False, "msg": f"A run is already going ({who}). One at a time."}
    if act == "set-model":
        model_id = normalize_model_id(body.get("model"))
        m = next((m for m in models() if m["id"] == model_id), None)
        if not m:
            return {"ok": False, "msg": "Pick a model from the list."}
        save_version_model(source, version, model_id)
        return {"ok": True, "version": version, "model": model_id, "versions": v_list(source),
                "msg": f"{m['name']} is the model for {v_label(version)}. Other versions keep their own model."}
    if act == "set-seed":   # main-screen variety seed: dice, typed, or history click
        if not VARIETY:
            return {"ok": False, "msg": "Variety is not available."}
        if project_busy(name, version):
            return {"ok": False, "msg": f"{v_label(version)} is running or queued. Change its seed when it finishes."}
        before = VARIETY.stored(project).get("seed")
        try:
            seed = int(body["seed"]) if body.get("seed") else VARIETY.new_seed()
            if not 100000 <= seed <= 999999:
                raise ValueError("seed out of range")
            VARIETY.set_seed(project, seed, body.get("source") or "main screen")
        except (TypeError, ValueError):
            return {"ok": False, "msg": "Seed must be six digits."}
        save_version_seed(source, version, seed)
        fix_version_progress_name(source, version)
        if seed == before:
            return {"ok": True, "version": version, "seed": seed, "variety": VARIETY.state(project),
                    "versions": v_list(source),
                    "msg": f"Seed {seed} is already set for {v_label(version)}. Nothing changes."}
        reset_stages(project, ["graphics-plan", "broll-plan", "resolve-build"], "seed changed")
        return {"ok": True, "version": version, "seed": seed, "variety": VARIETY.state(project),
                "versions": v_list(source),
                "msg": f"New seed ready for {v_label(version)}. B-roll and graphics will re-roll on next run."}
    if act == "start":
        tpl = CONFIG["templates"].get(body.get("template", ""), {})
        _allowed = set(dest_steps_for(source, project))
        steps = [k for k in (body.get("steps") or tpl.get("steps") or STEP_CMDS)
                 if k not in MANUAL_ONLY_STEPS and k in _allowed]
        d = progress.load(project) if (project / "_ai" / "progress.json").is_file() else {"stages": {}}
        fr = freshness(project)
        todo = [k for k in steps if d["stages"].get(k, {}).get("status") not in ("done", "skipped")
                or (fr.get(k) or {}).get("state") in REDO]
        # Variety seed (2026-12-19): persistent per project, main screen dice.
        # Changing it resets graphics-plan, broll-plan and resolve-build (see
        # set-seed), so Start only redoes planners after a seed change.
        if not todo and not body.get("from"):
            return {"ok": False, "msg": f"Nothing to do in {v_label(version)}: every step is done and up to date. Change a rule or setting, "
                                        "or use Re-run anyway on a step (↻ in the step list), to run it again."}
        if body.get("model"):
            save_version_model(source, version, body["model"])
        if body.get("seed"):
            try:
                seed = int(body["seed"])
                if not 100000 <= seed <= 999999:
                    raise ValueError("seed out of range")
                save_version_seed(source, version, seed)
            except (TypeError, ValueError):
                return {"ok": False, "msg": "Seed must be six digits."}
        if body.get("via") != "muse-paste" and muse_steps_for(todo, source, version):
            return muse_run_request(name, body, todo, "start")
        (project / "_ai" / "pause.flag").unlink(missing_ok=True)
        spawn(start_args(source, body), name, body.get("model"), version)
        return {"ok": True, "version": version, "msg": f"Started {v_label(version)}: {', '.join(todo)}."}
    if act == "start-over":
        mode = body.get("mode")
        if mode == "scratch-preview":
            pl = scratch_plan(project, source, version)
            gb = lambda b: f"{b / 1e9:.1f} GB" if b >= 1e8 else f"{b / 1e6:.0f} MB"
            return {"ok": True, "version": version,
                    "delete": [f"{p.relative_to(project)} ({gb(b)})" for p, b in pl["delete"]],
                    "move_back": [f"{a.relative_to(project)}" for a, _ in pl["move_back"]], "keep": pl["keep"],
                    "other_assets": len(pl["other_assets"])}
        if busy():
            return {"ok": False, "msg": "Stop the current run first."}
        if project_busy(name):
            return {"ok": False, "msg": "This project is queued or running. Remove it from the queue or stop the run first."}
        if mode == "redo-ai":
            keep = {"organize", "transcribe", "graphics-approval"}
            d = progress.load(project)
            gone = [k for k in list(d["stages"]) if k not in keep and k in STEP_CMDS + ["claude-review", "compare-edit", "mckay-edit"]]
            for f in ("checkpoint.json", "finish.json"):
                (project / "_ai" / f).unlink(missing_ok=True)
            for k in gone:
                d["stages"].pop(k, None)
            d.pop("now", None)
            d["history"].append({"time": progress._now(), "by": "McKay", "text": "start over: AI steps reset (transcripts kept)"})
            progress.save(project, d)
            return {"ok": True, "version": version,
                    "msg": f"AI steps reset in {v_label(version)} ({len(gone)}). Transcripts kept. Press Start."}
        if mode == "scratch":
            if any(j.get("status") in ("queued", "running") for j in changes_list(project, name, version)):
                return {"ok": False, "msg": "A change is still running on this video. Wait for it to finish."}
            return start_from_scratch(project, source, version)
        if mode == "reset-all":   # every step back to not started; all files stay
            d = progress.load(project)
            n = len(d["stages"])
            d["stages"] = {}
            for f in ("checkpoint.json", "finish.json"):
                (project / "_ai" / f).unlink(missing_ok=True)
            d.pop("now", None)
            d["history"].append({"time": progress._now(), "by": "McKay", "text": f"Reset all: {n} steps back to not started (files kept)"})
            progress.save(project, d)
            return {"ok": True, "version": version,
                    "msg": f"All steps reset in {v_label(version)} ({n}). Files are kept, so steps with saved work go quickly."}
        if mode == "fresh":
            ai = project / "_ai"
            if ai.is_dir():
                saved_meta = v_meta(project)
                dest = project / f"_ai-old-{time.strftime('%Y%m%d-%H%M')}"
                ai.rename(dest)
                el = project / "Edit Log.md"
                if el.is_file():
                    el.rename(dest / "Edit Log.md")
                if saved_meta:
                    # Keep this version's seed, model and engines. Only its AI work moved aside.
                    ai.mkdir(parents=True, exist_ok=True)
                    v_update_meta(project, **{k: saved_meta.get(k) for k in
                                              ("version", "label", "seed", "model", "engines", "created",
                                               "parent_version", "source_project")})
                    if version > 1 and isinstance(saved_meta.get("engines"), dict) and saved_meta["engines"]:
                        save_version_engines(source, version, saved_meta["engines"])
                return {"ok": True, "version": version,
                        "msg": f"Started {v_label(version)} fresh. Its old AI work is in {dest.name}; shared footage and other versions were not touched."}
            return {"ok": True, "version": version, "msg": "Already fresh."}
        return {"ok": False, "msg": "Unknown start-over mode."}
    if act in ("llm-load", "llm-unload"):
        if busy() and act == "llm-unload":
            return {"ok": False, "msg": "A run is using Qwen right now; Stop the run (or wait) instead."}
        if act == "llm-load" and body.get("model"):
            save_version_model(source, version, body["model"])
        env = model_env(dict(os.environ), body.get("model"))
        r = subprocess.run([PYTHON, str(AI_OPS / "scripts" / "llm_server.py"), "start" if act == "llm-load" else "stop"],
                           capture_output=True, text=True, timeout=600, creationflags=NO_WINDOW, env=env)
        up = llm_up()
        return {"ok": up if act == "llm-load" else not up,
                "msg": ("Qwen is loaded on the GPU." if up else "Qwen did not start; see AI-OPS\\logs\\llama-server.log.") if act == "llm-load"
                else ("Qwen unloaded; the GPU memory is free." if not up else "Qwen is still loaded.")}
    if act == "apply-lessons":
        ch = apply_lessons(project, body.get("comparison", ""), body.get("keys", []), body.get("rules", []),
                           name=name, version=version)
        return {"ok": True, "version": version, "msg": f"Saved {len(ch)} change(s) to your style profile. The next runs use them."}
    if act == "queue-add":
        tpl = CONFIG["templates"].get(body.get("template", ""), {})
        _allowed = set(dest_steps_for(source, project))
        qsteps = [k for k in (body.get("steps") or tpl.get("steps") or STEP_CMDS)
                  if k not in MANUAL_ONLY_STEPS and k in _allowed]
        if body.get("model"):
            save_version_model(source, version, body["model"])
        if body.get("via") != "muse-paste" and muse_steps_for(qsteps, source, version):
            return muse_run_request(name, body, qsteps, "queue")
        with QLOCK:
            q = load_queue()
            q["items"].append({"id": int(time.time() * 1000), "project": name, "version": version,
                               "version_label": v_label(version), "template": body.get("template", ""),
                               "model": normalize_model_id(body.get("model")), "go": bool(body.get("go")),
                               "wait_graphics": False,
                               "steps": [k for k in (body.get("steps") or [])
                                         if k not in MANUAL_ONLY_STEPS] or None,
                               "seed": body.get("seed"),
                               "status": "queued", "added": time.strftime("%Y-%m-%d %H:%M")})
            save_queue(q)
        return {"ok": True, "version": version,
                "msg": f"Queued {name} ({v_label(version)}). Graphics are auto-approved in the queue so it never waits overnight."}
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
        look = graphics_look(project, source)
        extra = f" Graphics style follows it: {look['style']}." if look["style_is_default"] else ""
        return {"ok": True, "msg": f"Destination: {style}.{extra}"}
    if act == "asr-compare":   # transcription comparison (AI-OPS/scripts/asr_compare.py); uses the GPU
        if busy():
            return {"ok": False, "msg": "A step is running. Compare transcriptions when it is done."}
        files = body.get("files") or "Setup,Mic Test"
        log_f = project / "_ai" / "logs" / "asr-compare.log"
        env = dict(os.environ, HF_HOME=r"D:\AI\LLMs", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        env.update(version_env(source, version))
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
            write_feedback_md(project, name)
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
        if any(j.get("status") in ("queued", "running") for j in changes_list(project, name, version)):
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
        jid = changes_start(project, name, text, engine, body.get("model"), version=version, source=source)
        return {"ok": True, "version": version, "msg": f"Change {jid} started: planning, then applying to the timeline open in Resolve."}
    if act == "change-undo":
        jid = str(body.get("id", ""))
        if not (project / "_ai" / "changes" / f"{jid}.json").is_file():
            return {"ok": False, "msg": "Unknown change."}
        changes_start(project, name, "", "", undo_id=jid, version=version, source=source)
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
        cur = graphics_look(project, source)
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
        rc, lines = run_script(args, env=version_env(source, version))
        progress.note(project, ("opened" if act == "raw-open" else "built") + " the raw timeline: " + (lines[-1] if lines else ""), "McKay")
        return {"ok": rc == 0, "msg": lines[-1] if lines else f"exit {rc}"}
    if act == "aicut-fresh":
        if not (project / "_ai" / "cut-list.json").is_file():
            return {"ok": False, "msg": "No AI cut list yet. Run step 1 first."}
        rc, lines = run_script([RES_SCRIPTS / "resolve_build.py", project, "--go", "--fresh", "--open", "--aroll-only"], env=version_env(source, version))
        msg = next((l for l in reversed(lines) if l.startswith(("Opened", "Built"))), lines[-1] if lines else f"exit {rc}")
        progress.note(project, "built the AI's A-roll cut in Resolve: " + msg, "McKay")
        return {"ok": rc == 0, "msg": msg}
    if act == "aicut-open":
        rc, lines = run_script([RES_SCRIPTS / "open_in_resolve.py", project, "--aroll-cut"], timeout=240, env=version_env(source, version))
        return {"ok": rc == 0, "msg": lines[-1] if lines else f"exit {rc}"}
    if act == "ai-fresh":
        if not (project / "_ai" / "cut-list.json").is_file():
            return {"ok": False, "msg": "No AI cut list yet. Run 'AI proposal only' (or a full edit) first."}
        args = [AIOPS, "resolve-build", source, "--agent", "McKay", "--version", str(version), "--go", "--fresh", "--open"]
        if body.get("model"):
            args += ["--model", str(model_arg(body["model"]))]
        rc, lines = run_script(args, env=version_env(source, version))
        return {"ok": rc == 0, "msg": next((l for l in reversed(lines) if l.startswith(("Opened", "Built"))), lines[-1] if lines else f"exit {rc}")}
    if act == "timelines":
        rc, lines = run_script([RES_SCRIPTS / "list_timelines.py", project], timeout=120, env=version_env(source, version))
        try:
            return {"ok": True, "msg": "", "version": version, **json.loads(lines[-1])}
        except Exception:
            return {"ok": False, "msg": (lines[-1] if lines else "Resolve did not answer") + " (is Resolve open?)"}
    if act == "carry":
        f, t = body.get("from", ""), body.get("to", "")
        if not f or not t or f == t:
            return {"ok": False, "msg": "Pick the timeline that has the b-roll and graphics, and your edited timeline (two different ones)."}
        rc, lines = run_script([RES_SCRIPTS / "carry_to_edit.py", project, "--from", f, "--to", t], timeout=900, env=version_env(source, version))
        if rc == 0:
            progress.note(project, f"carried b-roll/graphics from '{f}' to '{t}': {lines[-1] if lines else ''}", "McKay")
        return {"ok": rc == 0, "msg": lines[-1] if lines else f"exit {rc}"}
    if act == "compare":
        tl = body.get("timeline", "")
        args = [AIOPS, "compare-edit", source, "--timeline", tl, "--agent", "McKay", "--version", str(version)]
        if body.get("model"):
            args += ["--model", str(model_arg(body["model"]))]
        rc, lines = run_script(args, timeout=300, env=version_env(source, version))
        return {"ok": rc == 0, "msg": lines[-1] if lines else f"exit {rc}"}
    if act == "set-resolve-project":
        nm = (body.get("name") or "").strip()
        f = project / "_ai" / "resolve-project.json"
        (project / "_ai").mkdir(exist_ok=True)
        if not nm:
            f.unlink(missing_ok=True)
            RS_CACHE.clear()
            return {"ok": True, "version": version, "msg": f"{v_label(version)} now uses its default Resolve project name."}
        f.write_text(json.dumps({"name": nm, "set": time.strftime("%Y-%m-%d %H:%M")}), encoding="utf-8")
        RS_CACHE.clear()
        progress.note(project, f"Resolve project for this folder: {nm}", "McKay")
        return {"ok": True, "version": version, "msg": f"{v_label(version)} now uses the Resolve project '{nm}'. Timelines are made and opened there."}
    if act == "open-resolve":
        try:
            rc, lines = run_script([RES_SCRIPTS / "open_in_resolve.py", project], timeout=240, env=version_env(source, version))
        except subprocess.TimeoutExpired:
            rc, lines = 1, ["Resolve did not answer within 4 minutes. Is a dialog open in Resolve?"]
        msg = lines[-1] if lines else f"exit {rc}"
        log(f"open-resolve {name} {v_label(version)}: rc={rc} {msg}")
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
        if version > 1:
            text = f"This is {v_label(version)} of {name}. Its AI work is in {project}. Shared footage is in {source}.\n\n" + text
        text = DEST.append_layers(text, project=project)
        return {"ok": True, "version": version, "msg": "Copied. Paste it into Claude.", "text": text}
    if act == "do-possible":
        seq, waiting, info = possible_steps(source, project)
        labels = {"publish-info": "Publishing info", "transcribe": "transcription", "cutlist": "cut list",
              "graphics-plan": "graphics plan", "broll": "b-roll index", "resolve-build": "Resolve timeline",
              "mckay-edit": "your edit", "export-video": "rendered video",
              "transcribe-final": "final transcript"}
        labels.update({k: l.split(":")[0].split("(")[0].strip().lower()
                       for k, l, _ in list(progress.STAGES) + SYNTHETIC_STAGES if k not in labels})
        wait_text = "; ".join(f"{labels.get(k, k)} waiting on {', '.join(v)}" for k, v in waiting.items())
        if not seq:
            return {"ok": True, "version": version, "steps": [], "waiting": waiting,
                    "msg": "Nothing ready to run. " + (wait_text or "Every step is done and up to date.")}
        if body.get("model"):
            save_version_model(source, version, body["model"])
        if body.get("via") != "muse-paste" and muse_steps_for(seq, source, version):
            aiops_seq = [k for k in seq if k not in INTERNAL_STEPS]
            return muse_run_request(name, body, aiops_seq, "start")
        (project / "_ai" / "pause.flag").unlink(missing_ok=True)
        r = start_sequence(name, source, project, version, seq, body.get("model"),
                           "Do what's possible")
        r["waiting"] = waiting
        if wait_text and r.get("ok"):
            r["msg"] += f" Waiting: {wait_text}."
        return r
    if act in ("run-group", "run-primary"):
        if act == "run-primary":
            prim = primary_action(source, project)
            if prim.get("action") != "run-group":
                return {"ok": True, "version": version, "steps": [],
                        "msg": prim.get("label", "Nothing to run") + ". " + prim.get("detail", "")}
            group = prim["group"]
        else:
            group = body.get("group", "")
        if group not in GROUP_LABEL:
            return {"ok": False, "msg": "Unknown group."}
        if group == "your":
            return {"ok": False, "version": version,
                    "msg": "Your edit is manual. Finish in Resolve, then press I finished my edit."}
        seq = group_steps(source, project, group)
        if not seq:
            states = step_states(source, project)["steps"]
            if group == "finish" and not checkpoint_state(project).get("marked"):
                return {"ok": False, "version": version,
                        "msg": "Finish is waiting on your edit. Mark Your edit done first."}
            waiting = [f"{k} {states.get(k, {}).get('label', '')}" for k in
                       next(ks for g, _l, ks in EDIT_GROUPS if g == group)
                       if states.get(k, {}).get("state") == "waiting"]
            return {"ok": True, "version": version, "steps": [],
                    "msg": f"Nothing ready or stale in {GROUP_LABEL[group]}." +
                           (f" Waiting: {'; '.join(waiting)}." if waiting else " It is done.")}
        if body.get("model"):
            save_version_model(source, version, body["model"])
        if body.get("via") != "muse-paste" and muse_steps_for(seq, source, version):
            return muse_run_request(name, body, seq, "start")
        (project / "_ai" / "pause.flag").unlink(missing_ok=True)
        return start_sequence(name, source, project, version, seq, body.get("model"),
                              f"Run {GROUP_LABEL[group]}")
    if act == "checkpoint-mark":
        # Always allowed (2026-12-24), any phase: stale or unfinished
        # Prep/First cut steps never block marking or the Finish batch.
        cp = checkpoint_state(project)
        if cp.get("marked"):
            return {"ok": True, "version": version, "msg": "Your edit is already marked done."}
        cp = {"marked": True, "marked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "marked_at_epoch": time.time(),
              "mark_count": int(cp.get("mark_count") or 0) + 1,
              "history": (cp.get("history") or []) +
                         [{"action": "marked done", "at": time.strftime("%Y-%m-%d %H:%M:%S")}]}
        _jwrite(project / "_ai" / "checkpoint.json", cp)
        progress.finish(project, "mckay-edit", "done", "McKay",
                        "I finished my edit (Your edit checkpoint marked done; Finish is unblocked)")
        return {"ok": True, "version": version,
                "msg": "Your edit is marked done. Finish can run now: Run Finish exports the project and video, transcribes the render, and updates Publishing Info."}
    if act == "checkpoint-unmark":
        cp = checkpoint_state(project)
        if not cp.get("marked"):
            return {"ok": True, "version": version, "msg": "Your edit is not marked done."}
        cp.update(marked=False, unmarked_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        cp["history"] = (cp.get("history") or []) + \
            [{"action": "un-marked", "at": time.strftime("%Y-%m-%d %H:%M:%S")}]
        _jwrite(project / "_ai" / "checkpoint.json", cp)
        d = progress.load(project)
        d["stages"].pop("mckay-edit", None)
        d["history"].append({"time": progress._now(), "by": "McKay",
                             "text": "un-marked Your edit checkpoint; Finish is blocked again until it is marked done"})
        progress.save(project, d)
        return {"ok": True, "version": version,
                "msg": "Your edit is un-marked. Finish is blocked again. Mark it done after your changes and the Finish steps will show Stale to redo."}
    if act in ("suggestion-accept", "suggestion-decline"):
        doc = learn_suggestions(project) or {}
        items = doc.get("suggestions", [])
        item = next((x for x in items if x.get("id") == body.get("id")), None)
        if not item:
            return {"ok": False, "version": version, "msg": "That suggestion is gone. Run Learn again."}
        if item.get("status") != "pending":
            return {"ok": True, "version": version, "msg": f"Already {item.get('status')}."}
        if act == "suggestion-decline":
            item["status"] = "declined"
            _remember_decision(project, item["signature"], "declined")
            _jwrite(project / "_ai" / "learn-suggestions.json", doc)
            progress.note(project, f"Learn suggestion declined ({item['kind']}, {item['category']}): "
                                   "it will not be proposed again", "McKay")
            return {"ok": True, "version": version,
                    "msg": "Declined. This suggestion will not be proposed again for this or other videos."}
        rule = str(body.get("rule") or item.get("rule") or "").replace("\u2014", ", ").strip()
        if not rule or item.get("confidence") != "proposed rule":
            return {"ok": False, "version": version,
                    "msg": "This is an observation only, so there is no rule to accept."}
        prompt = item.get("section") or "cutlist-intent"
        dest = video_style(project, source)
        added = DIRS.add_rule(prompt, rule, source=f"Learn final edit: {name}", project="", scope=dest)
        item["status"] = "accepted"
        item["accepted_rule"] = rule
        _remember_decision(project, item["signature"], "accepted")
        _jwrite(project / "_ai" / "learn-suggestions.json", doc)
        step_label = "Project plan" if prompt == "project-plan" else "Cut list"
        progress.note(project, f"Learn rule accepted into Direct the AI ({step_label}): {rule}", "McKay")
        return {"ok": True, "version": version,
                "msg": f"Rule saved in Direct the AI for {step_label}, scoped to {dest}. Switch it off or reword it there any time."}
    if act == "run-step":
        step = body.get("step")
        if step == "mckay-edit":
            return {"ok": False, "version": version,
                    "msg": "Your edit is manual. Use I finished my edit in the Your edit group."}
        if step not in STEP_CMDS and step not in _aiops_steps():
            return {"ok": False, "msg": f"'{step}' is not a pipeline step, so it can't be run on its own (it is done in Resolve or by you)."}
        if step not in dest_steps_for(source, project):
            return {"ok": False, "version": version,
                    "msg": f"{step} is not part of the {video_style(project, source)} pipeline, so it does not run for this destination."}
        if body.get("model"):
            save_version_model(source, version, body["model"])
        seq, waiting, info = possible_steps(source, project)
        state = info["steps"].get(step, {})
        if state.get("state") == "waiting" and (step in MANUAL_ONLY_STEPS or
                not all(k in seq or info["steps"].get(k, {}).get("state") == "done"
                        for k in STEP_DEPS.get(step, ([], []))[1])):
            return {"ok": False, "version": version,
                    "msg": f"{step} is {state.get('label', 'waiting').lower()}. " +
                           ("Mark Your edit done first." if "your edit" in state.get("waiting_on", [])
                            else "Add that first, or run the group play for the steps that can finish.")}
        if step in MANUAL_ONLY_STEPS:
            run_list = [step]
        else:
            run_list = [k for k in seq if k not in MANUAL_ONLY_STEPS and
                        STEP_CMDS.index(k) <= STEP_CMDS.index(step)] if step in seq else [step]
            if step not in run_list:
                run_list.append(step)
        if body.get("via") != "muse-paste" and muse_steps_for(run_list, source, version):
            return muse_run_request(name, body, run_list, "run-step")
        (project / "_ai" / "pause.flag").unlink(missing_ok=True)
        return start_sequence(name, source, project, version, run_list, body.get("model"),
                              f"Run {step}")
    if act == "redo-first-cut":
        if busy():
            return {"ok": False, "msg": "A run is going. Redo the first cut when it finishes, or stop it first."}
        import shutil as _sh
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = project / "_ai" / f"redo-backup-{stamp}"
        backup.mkdir(parents=True, exist_ok=True)
        moved = []
        for rel in ("project-plan.json", "cut-list.json", "cut-list.md", "graphics-plan.json",
                    "broll-plan.json", "build-manifest.json", "section-guard.json",
                    "learn-suggestions.json"):
            src = project / "_ai" / rel
            if src.is_file():
                _sh.copy2(src, backup / rel); moved.append(rel)
        keys = ["project-plan", "cutlist", "graphics-plan", "graphics-approval",
                "render-graphics", "broll-plan", "resolve-build", "claude-review",
                "mckay-edit", "export-project", "export-video", "transcribe-final",
                "publish-final", "learn-edit", "compare-edit"]
        hit = reset_stages(project, keys, "redo first cut")
        try:
            cp = checkpoint_state(project)
            if cp.get("marked"):
                cp["marked"] = False
                (project / "_ai" / "checkpoint.json").write_text(json.dumps(cp, indent=2), encoding="utf-8")
        except Exception:
            pass
        progress.note(project, f"redo first cut: backed up {len(moved)} file(s) to _ai/{backup.name}; "
                               "Prep transcripts kept; First cut steps reset", "McKay")
        return {"ok": True, "version": version,
                "msg": f"First cut reset. Old plan, cut list and build files backed up to _ai/{backup.name}. "
                       "Prep (organize, transcribe, publish-info) kept. Press Run First cut to rebuild "
                       "with the current destination rules. The old Resolve timeline is untouched; "
                       "the rebuild makes a new numbered timeline."}
    if act == "pause":
        if run and run_version_of(run, name) is None:
            return {"ok": False, "msg": f"The active run is {Path(str(run.get('project'))).name}, not this project. Open that one to pause it."}
        (project / "_ai" / "pause.flag").write_text("pause", encoding="utf-8")
        progress.note(project, "pause requested: the run stops after the current step", "McKay")
        return {"ok": True, "version": version, "msg": f"Will pause {v_label(version)} after the current step finishes."}
    if act == "stop":
        # Validate first (2026-12-22): a wrong-project stop must have no side effects.
        run_version = run_version_of(run, name) if run else None
        if run and run_version is None:
            return {"ok": False, "msg": f"The active run is {Path(str(run.get('project'))).name}, not this project. Open that one to stop it."}
        if run and run_version != version:
            return {"ok": False, "msg": f"The active run is {v_label(run_version)} of this project, not {v_label(version)}. Select {v_label(run_version)} to stop it."}
        GROUP_RUN["cancel"] = True
        with QLOCK:
            q = load_queue()
            if q.get("auto", True) and any(it["status"] == "queued" for it in q["items"]):
                q["auto"] = False
                save_queue(q)
        if STATE["proc"] and STATE["proc"].poll() is None and STATE["project"] == name \
                and v_parse(STATE.get("version") or 1) != version:
            return {"ok": False, "msg": f"The active run is {v_label(STATE.get('version') or 1)} of this project, not {v_label(version)}. Select it to stop it."}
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
        return {"ok": True, "version": version, "msg": f"Stopped {v_label(version)}. Qwen unloaded. The queue is paused; press Continue or turn the queue back on."}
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
        env.update(version_env(source, version))
        proc = subprocess.Popen([PYTHON, *args], cwd=str(AI_OPS), stdin=subprocess.DEVNULL, env=env,
                                stdout=open(project / "_ai" / "logs" / "preview.log", "a", encoding="utf-8"),
                                stderr=subprocess.STDOUT, creationflags=NO_WINDOW | NEW_GROUP)
        STATE.update(proc=proc, project=name, version=version, cmd="preview", started=time.time())
        log(f"preview pid {proc.pid} ({name} {v_label(version)}): {a}-{b}")
        return {"ok": True, "version": version, "msg": f"Preview started for {v_label(version)}. It shows up as a new timeline in Resolve when it is done."}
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
        return {"ok": True, "version": version, "msg": f"{step} in {v_label(version)}: {act}"}
    if act == "open-folder":
        os.startfile(str(project))
        return {"ok": True, "version": version,
                "msg": "Opened the project folder." if version == 1 else f"Opened the {v_label(version)} folder."}
    if act == "clear-questions":
        d = progress.load(project)
        d["questions"] = []
        progress.save(project, d)
        return {"ok": True, "version": version, "msg": f"Questions cleared for {v_label(version)}."}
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

        def ctx():
            name = q.get("project", [""])[0]
            try:
                version = v_parse(q.get("version", [""])[0])
            except ValueError:
                version = 1
            source = PROJECTS_ROOT / name
            return name, version, source, v_work(source, version)
        try:
            if u.path == "/":
                return self.send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/staging-frame":
                name = Path(q.get("name", [""])[0]).name
                f = STG_INDEX / name
                if name and f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png"):
                    return self.send(200, f.read_bytes(), "image/jpeg")
                return self.send(404, {"ok": False, "msg": "no frame"})
            if u.path == "/icon.png":
                return self.send(200, (HERE / "cutroom.png").read_bytes(), "image/png")
            if u.path == "/api/projects":
                return self.send(200, {"projects": list_projects(), "templates": CONFIG["templates"], "models": models(),
                                       "auto_steps": auto_steps(), "auto_default": AUTO_DEFAULT,
                                       "destinations": VIDEO_STYLES, "styles": graphics_styles()})
            if u.path == "/api/changes":
                name, version, source, work = ctx()
                return self.send(200, {"changes": changes_list(work, name, version), "version": version,
                                       "claude_code": bool(claude_code())})
            if u.path == "/api/gallery":
                name, version, source, work = ctx()
                return self.send(200, {**graphics_gallery(work, source), "version": version})
            if u.path == "/api/graphic-preview":
                name, version, source, work = ctx()
                data = graphic_preview(work, q.get("master", [""])[0])
                return self.send(200, data, "image/png") if data else self.send(404, {"ok": False, "msg": "no preview"})
            if u.path == "/api/resolve-plan":
                name, version, source, work = ctx()
                return self.send(200, resolve_plan(work, name, version, source))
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
                    try:
                        it["version"] = v_parse(it.get("version") or 1)
                    except ValueError:
                        it["version"] = 1
                    it["version_label"] = v_label(it["version"])
                    if it.get("model"):
                        it["model"] = normalize_model_id(it["model"])
                    try:
                        _dest = video_style(PROJECTS_ROOT / it["project"])
                        it["destination"] = _dest
                        it["destination_color"] = dest_meta().get(_dest, {}).get("color", "#888")
                    except Exception:
                        it["destination"] = ""; it["destination_color"] = "#888"
                    if it["status"] == "running":
                        try:
                            _w = v_work(PROJECTS_ROOT / it["project"], it["version"])
                            _now = progress.load(_w).get("now") or {}
                            it["current_step"] = _now.get("stage", "")
                            it["elapsed"] = _now.get("elapsed")
                        except Exception:
                            pass
                    if it["status"] in ("queued", "running"):
                        try:
                            tpl = CONFIG["templates"].get(it.get("template", ""), {})
                            src = PROJECTS_ROOT / it["project"]
                            t += estimate(v_work(src, it["version"]), tpl.get("steps"), src)["left"]
                        except Exception:
                            pass
                        it["eta_seconds"] = t
                return self.send(200, qd)
            if u.path == "/api/preflight":
                return self.send(200, preflight(q.get("project", [""])[0], {k: v[0] for k, v in q.items()}))
            if u.path == "/api/estimate":
                name, version, source, work = ctx()
                tpl = CONFIG["templates"].get(q.get("template", [""])[0], {})
                return self.send(200, {**estimate(work, tpl.get("steps"), source), "version": version})
            if u.path == "/api/compare":
                name, version, source, work = ctx()
                which = q.get("timeline", [""])[0]
                lst = comparisons(work)
                which = which or (lst[0] if lst else "")
                f = work / "_ai" / "compare" / f"{which}.json"
                return self.send(200, {"list": lst, "version": version,
                                       "result": json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None})
            if u.path == "/api/resolve":
                name, version, source, work = ctx()
                return self.send(200, {**resolve_status(name, version, source), "version": version})
            if u.path == "/api/lessons":
                name, version, source, work = ctx()
                which = q.get("timeline", [""])[0] or (comparisons(work) or [""])[0]
                return self.send(200, {**lessons(work, which), "comparison": which, "version": version})
            if u.path == "/api/cut-settings":
                status, payload = cut_settings_payload(q.get("project", [""])[0],
                                                       q.get("version", [""])[0] or 1)
                return self.send(status, payload)
            if u.path == "/api/cutlist":
                name, version, source, work = ctx()
                return self.send(200, {**cut_review(work), "version": version})
            if u.path == "/api/version":
                g = lambda k: q.get(k, [""])[0]
                name, version, source, work = ctx()
                data = audio_version(work, g("cmp"), g("file"), float(g("start")), float(g("end")), g("who"), source=source)
                return self.send(200, data, "audio/wav")
            if u.path == "/api/review":
                g = lambda k: q.get(k, [""])[0]
                name, version, source, work = ctx()
                return self.send(200, {**review(work, g("area") or "cuts", source=source, name=name), "version": version})
            if u.path == "/api/review-audio":
                g = lambda k: q.get(k, [""])[0]
                name, version, source, work = ctx()
                return self.send(200, review_audio(work, g("file"), float(g("start")), float(g("end")),
                                                   g("edited") == "1", g("segs") or None, source=source), "audio/wav")
            if u.path == "/api/review-tlaudio":
                g = lambda k: q.get(k, [""])[0]
                name, version, source, work = ctx()
                data = review_tl_audio(work, float(g("a") or 0), float(g("b") or 0), source=source)
                return self.send(200 if data else 404, data or b"", "audio/wav")
            if u.path == "/api/review-frame":
                g = lambda k: q.get(k, [""])[0]
                name, version, source, work = ctx()
                data = review_frame(work, clip=g("clip") or None, t=float(g("t") or 0),
                                    tl=float(g("tl")) if g("tl") else None, overlay=g("overlay") or None,
                                    width=int(g("w") or 640), source=source)
                return self.send(200 if data else 404, data or b"", "image/jpeg")
            if u.path == "/api/learn":
                return self.send(200, learn_list())
            if u.path == "/api/audio":
                g = lambda k: q.get(k, [""])[0]
                name, version, source, work = ctx()
                data = audio_clip(source, g("file"), float(g("start")), float(g("end")), g("mode"))
                return self.send(200, data, "audio/wav")
            if u.path == "/api/graphics":
                name, version, source, work = ctx()
                return self.send(200, {**graphics(work), "version": version})
            if u.path == "/api/export":
                name, version, source, work = ctx()
                data = export_text(work).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                suffix = "" if version == 1 else f" - {v_label(version)}"
                self.send_header("Content-Disposition", f'attachment; filename="cutroom-log - {name}{suffix}.txt"')
                self.end_headers()
                self.wfile.write(data)
                return
            if u.path == "/api/engines":
                name, version, source, work = ctx()
                table = engines_table(source, version) if name and source.is_dir() else engines.table()
                return self.send(200, {"steps": table, "version": version, "claude_code": claude_code(),
                                       "muse_heartbeat_age": muse_heartbeat_age()})
            if u.path == "/api/directions":
                name, version, source, work = ctx()
                return self.send(200, directions_panel(q.get("step", [""])[0], name, version,
                                                       q.get("view_destination", [""])[0]))
            if u.path == "/api/step-code":
                rel, _ = step_code_path(q.get("step", [""])[0])
                if not rel or not (AI_OPS / rel).is_file():
                    return self.send(404, {"error": "no code for this step"})
                return self.send(200, {"path": rel, "text": (AI_OPS / rel).read_text(encoding="utf-8", errors="replace")})
            if u.path == "/api/directions-test":
                f = DIR_TESTS / (Path(q.get("id", [""])[0]).name + ".json")
                return self.send(200, json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {"status": "missing"})
            if u.path == "/api/destination-instructions":
                name, version, source, work = ctx()
                return self.send(200, destination_instructions(q.get("destination", [""])[0], name, version))
            if u.path == "/api/instructions":
                return self.send(200, step_instructions(q.get("step", [""])[0]))
            if u.path == "/api/state":
                name, version, source, work = ctx()
                return self.send(200, project_state(name, version))
            if u.path == "/api/step-states":
                name, version, source, work = ctx()
                seq, waiting, info = possible_steps(source, work)
                return self.send(200, {"version": version, "inputs": info["inputs"],
                                       "steps": info["steps"], "possible": seq, "waiting": waiting,
                                       "groups": group_states(source, work),
                                       "primary": primary_action(source, work),
                                       "checkpoint": checkpoint_state(work),
                                       "destination": info.get("destination"),
                                       "destination_steps": info.get("destination_steps"),
                                       "learn": learn_public(work)})
        except Exception as e:
            log(f"GET error {e!r}")
            return self.send(500, {"error": repr(e)})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if self.headers.get("Origin") not in (None, f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return self.send(403, {"ok": False, "msg": "forbidden"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            if urlparse(self.path).path == "/api/cut-settings":
                status, payload = save_cut_settings(body)
                return self.send(status, payload)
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
    "create-version": "created a new version", "delete-version": "deleted a version",
    "set-model": "picked the model", "set-seed": "changed the variety seed",
}
QUIET_ACTIONS = {"timelines", "compare", "open-style-folder", "restart-cutroom", "set-engine", "reset-engines"}
ALREADY_NOTED = {"review-save", "aicut-fresh", "approve-graphics", "carry", "continue-anyway", "open-resolve", "pause", "raw-fresh",
                 "run-group", "run-primary", "do-possible", "checkpoint-mark", "checkpoint-unmark",
                 "suggestion-accept", "suggestion-decline",
                 "save-notes", "set-graphics-style", "set-resolve-project", "set-video-style", "skip", "toggle-graphic"}


def log_action(body, res):
    try:
        act, name = body.get("action"), body.get("project", "")
        source = PROJECTS_ROOT / name
        if not act or not name or act in QUIET_ACTIONS or act in ALREADY_NOTED or not source.is_dir():
            return
        try:
            version = v_parse((res or {}).get("version") if isinstance(res, dict) and act == "create-version"
                              else body.get("version"))
        except ValueError:
            version = 1
        if act == "delete-version" and isinstance(res, dict) and res.get("ok"):
            version = 1   # the deleted folder is gone; the note goes in Default
        ok_version, _warning, work, _meta = v_check(source, version)
        if not ok_version:
            return
        words = ACTION_WORDS.get(act) or f"used {act}"
        if version > 1:
            words += f" ({v_label(version)})"
        if body.get("via") == "muse-paste":
            words = "Muse started it from McKay's paste (" + words + ")"
        extra = [f"{k}: {str(v)[:200]}" for k, v in body.items()
                 if k not in ("action", "project", "version") and v not in ("", None)]
        ok = isinstance(res, dict) and res.get("ok", True)
        msg = (res or {}).get("msg", "") if isinstance(res, dict) else ""
        progress.event(work, f"Cutroom: {words}" + ("" if ok else " (refused)") + (f". {msg}" if msg else ""),
                       "McKay", detail=extra or None)
        fix_version_progress_name(source, version)
    except Exception as e:
        log(f"log_action failed: {e!r}")



# ---------- Start over from scratch (McKay 2026-12-16) ----------
# Deletes the AI's work (_ai, Assets/graphics) so every step runs again from zero. Footage (A-Roll, B-Roll), Product Info,
# Thumbs, exports and Resolve projects are never touched. McKay's inputs that older Organize runs filed into _ai or
# Assets go back: Amazon product .md files to Product Info, images to the project folder (Organize files them again). Kept in the new _ai:
# his notes (mckay-notes.md) and his Destination / Style / Orientation choices.
# For a version this only ever touches that version folder: never the shared
# source folders, never another version. Its seed, model and engines stay.
SCRATCH_KEEP = ("mckay-notes.md", "video-style.json", "graphics-style.json",
                "version.json", "engine-choices.json", "resolve-project.json",
                "cut-settings.json")


def _folder_size(p):
    try:
        if p.is_file() and not v_is_link(p):
            return p.stat().st_size
        total = 0
        for root, dirs, files in os.walk(p, followlinks=False):
            dirs[:] = [d for d in dirs if not v_is_link(Path(root) / d)]
            for f in files:
                fp = Path(root) / f
                if not fp.is_symlink():
                    total += fp.stat().st_size
        return total
    except OSError:
        return 0


def scratch_plan(project, source=None, version=1):
    """What Start over from scratch would do in one work root:
    {delete: [(path, bytes)], move_back: [(from, to)], keep: [...]}.
    Version N stays inside its own folder; rescued files land in the version
    folder itself, never in the shared source folders."""
    project = Path(project)
    version = v_parse(version)
    ai, assets = project / "_ai", project / "Assets"
    move_back = []

    def rescue_dest(file_name, rule=""):
        if version > 1:
            return project / Path(file_name).name
        return project / "Product Info" / file_name if rule == "amazon-product-md" else project / file_name
    try:
        man = json.loads((ai / "organize-manifest.json").read_text(encoding="utf-8"))
        for it in man.get("plan", []):
            dest = str(it.get("destination") or "").replace("\\", "/")
            if it.get("action") == "move" and (dest.startswith("_ai/") or dest.startswith("Assets/")):
                src = project / dest
                if src.is_file() and not src.is_symlink():
                    move_back.append((src, rescue_dest(it["file"], it.get("rule", ""))))
    except (OSError, ValueError):
        pass
    have = {a for a, _ in move_back}
    if (ai / "products").is_dir():   # product files placed there by hand
        move_back += [(f, rescue_dest(f.name, "amazon-product-md"))
                      for f in (ai / "products").glob("*.md") if f not in have]
    have = {a for a, _ in move_back}
    other_assets = []
    if assets.is_dir() and not v_is_link(assets):
        for root, dirs, files in os.walk(assets, followlinks=False):
            dirs[:] = [d for d in dirs if not v_is_link(Path(root) / d)]
            for f in files:
                fp = Path(root) / f
                if "graphics" not in fp.relative_to(assets).parts[:1] and fp not in have:
                    other_assets.append(fp)
    delete = []
    if ai.is_dir() and not v_is_link(ai):
        delete.append((ai, _folder_size(ai)))
    if assets.is_dir() and not v_is_link(assets):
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


def start_from_scratch(project, source=None, version=1):
    project = Path(project)
    version = v_parse(version)
    if version > 1:
        ok, warning, _work, _meta = v_check(source or project.parent, version)
        if not ok:
            return {"ok": False, "msg": warning}
    plan = scratch_plan(project, source, version)
    allowed_delete = {project / "_ai", project / "Assets", project / "Assets" / "graphics"}
    for path, _size in plan["delete"]:
        if path not in allowed_delete or v_is_link(path):
            return {"ok": False, "msg": f"Refusing to start over: {path} is not inside {v_label(version)}."}
    ai = project / "_ai"
    kept = {k: (ai / k).read_bytes() for k in plan["keep"]}
    moved = 0
    for src, dst in plan["move_back"]:
        if version > 1 and project not in dst.parents:
            continue   # never rescue a version file into the shared source
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            src.replace(dst); moved += 1
    where = [f"{p.relative_to(project)} ({_recycle(p)})" for p, _ in plan["delete"] if p.exists()]
    ai.mkdir(exist_ok=True)
    if version > 1:
        (project / "Assets").mkdir(exist_ok=True)
    for k, b in kept.items():
        (ai / k).write_bytes(b)
    progress.event(project, "Started over from scratch: removed " + (", ".join(where) or "nothing") +
                   f"; moved {moved} of your files back; kept " + (", ".join(plan["keep"]) or "no settings"),
                   "McKay")
    if source:
        fix_version_progress_name(source, version)
    scope = "the project folder" if version == 1 else f"the {v_label(version)} folder"
    return {"ok": True, "version": version,
            "msg": f"Started {v_label(version)} over. Removed {', '.join(where) or 'nothing'} from {scope}. "
                   f"{moved} of your files moved back for Organize. Shared footage and other versions untouched. Press Start."}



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
    cut = _gjload(project / "_ai" / "cut-list.json") or {}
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


def review(project, area, source=None, name=None):
    """Review one version: its AI files come from the work root. Feedback is
    still saved under the video name, so Learn sees every version together."""
    d = {"cuts": review_cuts, "broll": review_broll, "graphics": review_graphics}[area](project)
    saved = LEARN.project_feedback(name or Path(source or project).name, area)
    for it in d["items"]:
        s = saved.get(it["key"])
        if s:
            it["saved"] = {k: s.get(k) for k in ("verdict", "chips", "note", "pieces", "applied")}
    gen = saved.get("_general")
    d["general"] = gen.get("note", "") if gen else ""
    return d


def review_audio(project, file, a, b, edited, segs=None, source=None):
    """The lines as recorded, or as edited (the cut list's keep ranges inside them), as WAV. `segs` ("s-e,s-e") are
    the exact pieces to play: the Review page sends them so McKay's own marks (keep / cut) are heard too.
    The cut list is in the work root; the footage is in the source root."""
    src = Path(source or project) / file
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


def review_tl_audio(project, a, b, source=None):
    """WAV of what is heard on the AI's timeline between timeline seconds a and b (his A-roll pieces from the build
    manifest, in order). For the B-roll and Graphics review rows."""
    man = _jload(project / "_ai" / "build-manifest.json") or {}
    a, b = max(0.0, a - 0.4), b + 0.4
    parts = []
    for p in man.get("aroll", []):
        cf = _fps(str(Path(source or project) / p["file"]))
        rec, dur, src0 = p["record"] / 30.0, (p["src_out"] - p["src_in"]) / cf, p["src_in"] / cf
        s, e = max(a, rec), min(b, rec + dur)
        if e - s > 0.03:
            parts.append((rec, p["file"], src0 + (s - rec), e - s))
    parts = [x[1:] for x in sorted(parts)][:40]
    if not parts:
        return b""
    cmd = [FFMPEG, "-v", "error"]
    for f, ss, d in parts:
        cmd += ["-ss", f"{ss:.3f}", "-t", f"{d:.3f}", "-i", str(Path(source or project) / f)]
    fc = "".join(f"[{i}:a]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[o]"
    cmd += ["-filter_complex", fc, "-map", "[o]", "-ac", "1", "-ar", "24000", "-f", "wav", "-"]
    return subprocess.run(cmd, capture_output=True, timeout=90, creationflags=NO_WINDOW).stdout


def _on_screen_at(project, tl, source=None):
    """(file, source seconds) of the shot on screen at timeline time tl: b-roll plan first, then the A-roll."""
    plan = _jload(project / "_ai" / "broll-plan.json") or {}
    it = next((i for i in plan.get("items", []) if i["tl_start"] <= tl < i["tl_end"]), None)
    if it:
        return it["clip"], it["src_start"] + (tl - it["tl_start"])
    man = _jload(project / "_ai" / "build-manifest.json") or {}
    fr = tl * 30.0
    for a in man.get("aroll", []):
        cf = _fps(str(Path(source or project) / a["file"]))
        length = (a["src_out"] - a["src_in"]) * 30.0 / cf
        if a["record"] <= fr < a["record"] + length:
            return a["file"], a["src_in"] / cf + (fr - a["record"]) / 30.0
    return None, 0.0


def review_frame(project, clip=None, t=0.0, tl=None, overlay=None, width=640, source=None):
    """JPEG of a b-roll clip at t, or of the timeline at tl with a placed graphic on top.
    Cached in the work root's _ai/review-cache. Footage comes from the source root;
    placed graphics come from the version's Assets."""
    if tl is not None:
        clip, t = _on_screen_at(project, tl, source)
        if not clip:
            return b""
    width = 1280 if int(width or 640) > 640 else 640
    key = _hl.sha1(f"{clip}|{t:.2f}|{overlay}|{width}".encode()).hexdigest()[:16]
    cache = project / "_ai" / "review-cache" / f"{key}.jpg"
    if cache.is_file():
        return cache.read_bytes()
    cmd = [FFMPEG, "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(Path(source or project) / clip)]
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


def write_feedback_md(project, name=None):
    """<work root>/Review Feedback.md: everything McKay saved on the Review page for this video, readable, so he can
    point Claude to it or paste it. The library (AI-OPS/learning/feedback.json) stays the source for Learn and Test."""
    fb = [v for v in LEARN.load_feedback().values() if v.get("project") == (name or project.name)]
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


def learn_spawn(script, args, model_id=None, log=None, extra_env=None):
    env = model_env(dict(os.environ), model_id)
    if extra_env:
        env.update(extra_env)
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


def directions_panel(step, project, version=1, view_destination=""):
    rel, guide = step_code_path(step)
    step = DIR_ALIAS.get(step, step)
    d = DIRS.panel(step, project, project_path=v_work(PROJECTS_ROOT / project, version) if project else None,
                   view_destination=view_destination if view_destination in VIDEO_STYLES else None)
    d["destination_colors"] = {k: (v or {}).get("color", "#888") for k, v in dest_meta().items()}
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
    d["version"] = v_parse(version)
    return d


def directions_action(body):
    step, name = DIR_ALIAS.get(body.get("step", ""), body.get("step", "")), body.get("project", "")
    try:
        version = v_parse(body.get("version"))
    except ValueError as e:
        return {"ok": False, "msg": str(e)}
    source = PROJECTS_ROOT / name
    work = v_work(source, version)
    if body["action"] == "save-directions":
        viewed = body.get("view_destination") if body.get("view_destination") in VIDEO_STYLES else (
            video_style(work, source) if name else VIDEO_STYLES[0])
        before = DIRS.panel(step, name, project_path=work if name else None, view_destination=viewed)
        DIRS.save(step, name, body.get("prompts") or {}, body.get("settings") or [],
                  destination=viewed)
        after = DIRS.panel(step, name, project_path=work if name else None, view_destination=viewed)
        what = []
        for a, b in zip(before["prompts"], after["prompts"]):
            on_b, on_a = sum(r["on"] for r in a["defaults"]), sum(r["on"] for r in b["defaults"])
            if on_b != on_a: what.append(f"default rules on: {on_b} -> {on_a}")
            mb, ma = len([r for r in a["mine"] if r["on"]]), len([r for r in b["mine"] if r["on"]])
            if mb != ma or [r["text"] for r in a["mine"]] != [r["text"] for r in b["mine"]]: what.append(f"your rules: {ma} on")
        for a, b in zip(before["settings"], after["settings"]):
            if a["value"] != b["value"] or a["this_video"] != b["this_video"]:
                what.append(f"{b['label']}: {b['value']}" + (" (this video)" if b["this_video"] else ""))
        if name and (work / "_ai").is_dir() and what:
            try:
                progress.event(work, f"Direct the AI ({step}): " + "; ".join(what), "McKay")
                fix_version_progress_name(source, version)
            except Exception:
                pass
        return {"ok": True, "version": version,
                "msg": ("Saved. Used the next time this step runs." if what else "Saved (nothing changed)."),
                "panel": directions_panel(step, name, version, viewed)}
    if body["action"] == "test-directions":
        if step not in DIR_TESTABLE:
            return {"ok": False, "msg": "This step can't be tested in a sandbox."}
        if busy():
            return {"ok": False, "msg": "A pipeline step is running. Test when it is done (it uses the GPU)."}
        if not name or not (work / "_ai").is_dir():
            return {"ok": False, "msg": "Pick a video that has run this step first."}
        tid = time.strftime("%Y%m%d-%H%M%S") + "-" + step
        DIR_TESTS.mkdir(parents=True, exist_ok=True)
        (DIR_TESTS / f"{tid}.json").write_text(json.dumps({"id": tid, "step": step, "project": name, "version": version,
                                                           "status": "running",
                                                           "steps": [{"time": time.strftime("%H:%M:%S"), "text": "Starting..."}]}), encoding="utf-8")
        learn_spawn("directions_test.py", [step, str(work), tid], body.get("model"), DIR_TESTS / f"{tid}.log",
                    extra_env=version_env(source, version))
        return {"ok": True, "version": version,
                "msg": f"Testing your rules on {v_label(version)} in a sandbox. Nothing in the real project changes.", "id": tid}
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
    threading.Thread(target=stg_schedule_worker, daemon=True).start()
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
