#!/usr/bin/env python3
"""Which steps are up to date (McKay 2026-12-18: "if all I want to change are the graphics, don't redo the hour").

Every step records a fingerprint when it finishes: a hash of each thing it was made from. Those are the files it
reads (other steps' results), the footage it looks at, McKay's rules and settings for it (as the AI actually gets
them), his learned examples, and the step's own code. On the next run a step whose fingerprint still matches is
skipped; one whose inputs changed runs again, and so does everything that reads its result, because that result
changes in turn.

Results are compared by content, without the time stamps inside them, so a step that re-runs and comes out the
same does not make the steps after it re-run.

Overrides per step, saved in _ai/progress.json:
  force: re-run on the next Continue even if up to date ("Re-run anyway"); cleared when it has run.
  keep:  never re-run on Continue even if out of date ("Keep as is"); Cutroom warns when it is out of date.

Usage: python fingerprint.py <project> [step] [--version N]
       prints the status of every step (or one) for that version's work root.
Callers pass the work root as project, so fingerprints live in that version's
_ai/progress.json. Planner fingerprints include the work root's variety seed;
version and pinned model join the inputs where they change the result.
"""
import hashlib, json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
AI_OPS = HERE.parent
PB = "playbooks/"
sys.path.insert(0, str(HERE))
STYLES_ROOT = Path(os.environ.get("AIOPS_STYLES", r"D:\AI\styles"))

# What each step is made from. files: project-relative files or folders (compared by content);
# media: footage folders (compared by name, size and date: fast); prompts / settings: Direct the AI names;
# learning: example areas; config: AI-OPS files; code: AI-OPS files; up: the steps whose results it reads.
# Keep in step with the scripts: when a script starts reading something new, add it here.
STEPS = {
    "organize": {"media": ["."], "code": [PB + "video-prep/scripts/organize_project.py", "scripts/product_files.py"], "up": []},
    "publish-info": {"files": ["_ai/transcripts", "_ai/mckay-notes.md", "_ai/video-style.json", "Product Info"], "prompts": ["publish-info"],
                     "code": [PB + "publishing/scripts/publish_info.py"], "up": ["organize"]},   # runs before transcribe
    "transcribe": {"media": ["A-Roll"], "code": [PB + "aroll-transcript/scripts/transcribe_aroll.py"], "up": ["organize"]},
    "project-plan": {"files": ["_ai/mckay-notes.md", "_ai/video-style.json", "_ai/aroll-transcript.md"], "prompts": ["project-plan"],
                     "code": [PB + "project-plan/scripts/project_plan.py"], "up": ["transcribe"]},
    "broll": {"media": ["B-Roll"], "files": ["Product Info", "_ai/mckay-notes.md", "_ai/video-style.json"], "prompts": ["broll"],
              "code": [PB + "broll-index/scripts/evaluate_broll.py", PB + "broll-index/scripts/frame_select.py"], "up": ["organize"]},
    "aroll-eval": {"media": ["A-Roll"], "files": ["Product Info", "_ai/mckay-notes.md", "_ai/video-style.json"], "prompts": ["aroll-eval"],
                   "code": [PB + "aroll-transcript/scripts/aroll_eval.py", PB + "broll-index/scripts/frame_select.py"],
                   "up": ["organize"]},
    "cutlist": {"files": ["_ai/transcripts", "_ai/project-plan.json", "_ai/mckay-notes.md", "_ai/video-style.json",
                          "_ai/cut-settings.json"], "prompts": ["cutlist-intent"], "settings": ["cutlist"],
                "learning": ["cuts"], "config": ["config/style-profile.json"],
                "code": [PB + "aroll-transcript/scripts/cutlist.py", PB + "aroll-transcript/scripts/verify_cutlist.py",
                         PB + "aroll-transcript/prompts/cutlist.md", "scripts/assembly.py",
                         "scripts/destinations.py"],
                "up": ["transcribe", "project-plan"]},
    "graphics-plan": {"files": ["Product Info", "_ai/aroll-transcript.md", "_ai/cut-list.json", "_ai/broll-index.json",
                                "_ai/aroll-index.json", "_ai/project-plan.json", "_ai/graphics-style.json", "_ai/video-style.json"],
                      "prompts": ["graphics-plan", "graphics-topdown"], "settings": ["graphics-plan", "broll-plan"], "learning": ["graphics"], "variety": True,
                      "config": ["config/style-profile.json"],
                      "code": [PB + "video-prep/scripts/graphics_plan.py", PB + "video-prep/scripts/topdown_graphics.py",
                               "scripts/assembly.py", "scripts/variety.py"],
                      "up": ["transcribe", "project-plan", "broll", "aroll-eval", "cutlist"]},
    "render-graphics": {"files": ["_ai/graphics-plan.json", "_ai/graphics-style.json", "_ai/video-style.json",
                                  "Assets/graphics/cutouts"],
                        "styles": True, "code": [PB + "video-prep/scripts/render_graphics.py", "scripts/gfx.py"],
                        "up": ["graphics-plan"]},
    "broll-plan": {"files": ["_ai/cut-list.json", "_ai/broll-index.json", "_ai/aroll-index.json", "_ai/graphics-plan.json",
                             "_ai/project-plan.json", "Product Info", "_ai/graphics-style.json", "_ai/video-style.json"],
                   "prompts": ["broll-plan", "broll-graphics"], "settings": ["broll-plan", "graphics-plan"],
                   "learning": ["broll", "graphics"], "config": ["config/style-profile.json"], "styles": True, "variety": True,
                   "code": [PB + "broll-plan/scripts/broll_plan.py", PB + "video-prep/scripts/broll_graphics.py",
                            "scripts/assembly.py", "scripts/gfx.py", "scripts/variety.py"],
                   "up": ["project-plan", "broll", "aroll-eval", "cutlist", "graphics-plan"]},
    "resolve-build": {"files": ["_ai/cut-list.json", "_ai/broll-plan.json", "_ai/broll-graphics.json", "_ai/graphics-rendered.json",
                                "_ai/graphics-plan.json", "_ai/graphics-removed.json", "_ai/graphics-style.json",
                                "_ai/video-style.json"],
                      "settings": ["resolve-build"], "variety": True,
                      "code": [PB + "resolve-execution/scripts/resolve_build.py", "scripts/gfx.py", "scripts/assembly.py",
                               "scripts/variety.py"],
                      "up": ["cutlist", "render-graphics", "broll-plan"]},
}
ORDER = list(STEPS)
# Inside results: keys that change on every run without the result changing (times, durations)
VOLATILE = {"generated_at", "evaluated_at", "made", "created", "updated", "processing_seconds", "render_seconds",
            "elapsed", "started", "finished", "ended", "duration_ms"}
NICE = {"_ai/cut-list.json": "the cut list", "_ai/graphics-plan.json": "the graphics plan",
        "_ai/broll-plan.json": "the b-roll plan", "_ai/broll-index.json": "the b-roll index", "_ai/aroll-index.json": "the A-roll index",
        "_ai/transcripts": "the transcripts", "_ai/aroll-transcript.md": "the transcript", "_ai/project-plan.json": "the project plan",
        "_ai/mckay-notes.md": "your notes", "Product Info": "Product Info", "_ai/graphics-rendered.json": "the rendered graphics",
        "_ai/broll-graphics.json": "the fact cards on b-roll", "_ai/graphics-removed.json": "graphics you removed",
        "_ai/graphics-style.json": "the graphics style", "_ai/video-style.json": "the video style",
        "Assets/graphics/cutouts": "the product cutout", "media:.": "files in the project folder", "media:A-Roll": "the A-roll footage",
        "media:B-Roll": "the b-roll footage", "styles": "the graphics style sheets", "config/style-profile.json": "your style profile"}


# ---------------- hashing ----------------
def _strip(x):
    if isinstance(x, dict):
        return {k: _strip(v) for k, v in x.items() if k not in VOLATILE}
    if isinstance(x, list):
        return [_strip(v) for v in x]
    return x


def _file_hash(p):
    try:
        if p.suffix.lower() == ".json":
            try:
                return hashlib.sha1(json.dumps(_strip(json.loads(p.read_text(encoding="utf-8"))), sort_keys=True).encode()).hexdigest()
            except ValueError:
                pass
        return hashlib.sha1(p.read_bytes()).hexdigest()
    except OSError:
        return "missing"


def _content(root):
    """Hash of a file, or of every file in a folder (by content). 'missing' when it doesn't exist."""
    if root.is_file():
        return _file_hash(root)
    if not root.is_dir():
        return "missing"
    h = hashlib.sha1()
    for f in sorted(x for x in root.rglob("*") if x.is_file()):
        h.update(str(f.relative_to(root)).replace("\\", "/").encode()); h.update(_file_hash(f).encode())
    return h.hexdigest()


SKIP_MEDIA = {"_ai", "Assets", "Delete", ".git"}
SKIP_MEDIA_FILES = {"Edit Log.md", "Cut Review.md", "Publishing Info.md", "Review Feedback.md", "desktop.ini", "Thumbs.db"}


def _media(project, rel):
    """Footage: names, sizes and dates (reading hours of video would take too long)."""
    root = project / rel if rel != "." else project
    if not root.is_dir():
        return "missing"
    h = hashlib.sha1()
    for f in sorted(root.rglob("*")):
        parts = f.relative_to(project).parts
        if not f.is_file() or (parts and parts[0] in SKIP_MEDIA) or f.name in SKIP_MEDIA_FILES:
            continue
        st = f.stat()
        h.update(f"{f.relative_to(project).as_posix()}|{st.st_size}|{int(st.st_mtime)}\n".encode())
    return h.hexdigest()


def _prompt(name, project_name, project=None):
    try:
        import directions
        return hashlib.sha1(directions.compose(name, directions.default_text(name), project=project_name,
                                               project_path=project).encode()).hexdigest()
    except Exception as e:  # noqa: BLE001
        return f"error {e.__class__.__name__}"


def _settings(step, project_name):
    try:
        import directions
        old = os.environ.get("AIOPS_PROJECT_NAME")
        os.environ["AIOPS_PROJECT_NAME"] = project_name
        try:
            vals = {s["key"]: directions.setting(step, s["key"]) for s in directions.SETTINGS.get(step, [])}
        finally:
            if old is None:
                os.environ.pop("AIOPS_PROJECT_NAME", None)
            else:
                os.environ["AIOPS_PROJECT_NAME"] = old
        return hashlib.sha1(json.dumps(vals, sort_keys=True, default=str).encode()).hexdigest()
    except Exception as e:  # noqa: BLE001
        return f"error {e.__class__.__name__}"


def _learning(area):
    root = AI_OPS / "learning" / "examples"
    return _content(root / f"{area}.jsonl") if (root / f"{area}.jsonl").exists() else "none"


def _styles(project):
    try:
        import gfx
        style, _o = gfx.look(project)
        return _content(STYLES_ROOT / style) + _content(STYLES_ROOT / "_generator")
    except Exception as e:  # noqa: BLE001
        return f"error {e.__class__.__name__}"


def _engine(step, project=None):
    try:
        import engines
        return engines.engine(step, work_root=project)
    except Exception:
        return "local"


def _version_number(project):
    try:
        import versions
        return versions.version_of_work(project)
    except Exception:  # noqa: BLE001
        return 1


def _model(project):
    """Pinned model for this version: env set by aiops, else version.json."""
    if os.environ.get("AIOPS_LLM_GGUF"):
        return os.environ["AIOPS_LLM_GGUF"]
    try:
        import versions
        return versions.read_version_json(project).get("model") or "default"
    except Exception:  # noqa: BLE001
        return "default"


def compute(project, step):
    """{component: hash} for one step as things stand now."""
    project = Path(project); spec = STEPS[step]
    # Per-video rules key off the source video, not the "version N" folder.
    name = project.parent.name if project.name.startswith("version ") and project.name[8:].isdigit() else project.name
    out = {}
    for f in spec.get("files", []):
        out[f] = _content(project / f)
    for m in spec.get("media", []):
        out["media:" + m] = _media(project, m)
    for p in spec.get("prompts", []):
        out["rules:" + p] = _prompt(p, name, project)
    for s in spec.get("settings", []):
        out["settings:" + s] = _settings(s, name)
    for a in spec.get("learning", []):
        out["examples:" + a] = _learning(a)
    for c in spec.get("config", []):
        out[c] = _content(AI_OPS / c)
    if spec.get("styles"):
        out["styles"] = _styles(project)
    h = hashlib.sha1()
    for c in spec.get("code", []):
        h.update(_content(AI_OPS / c).encode())
    out["code"] = h.hexdigest()
    out["engine"] = _engine(step, project)
    if spec.get("variety"):
        # Variety seed and level (2026-12-19): a new seed re-runs the planners
        # (and the build, so the manifest stamp matches), never transcribe or cutlist.
        # The seed is read from the work root, so each version re-runs on its
        # own seed only. Default keeps the old component shape so existing
        # fingerprints stay valid; Version N adds its number.
        try:
            import variety
            seed = variety.stored(project).get("seed")
            number = _version_number(project)
            out["variety"] = (f"{variety.level(project)}:{seed}" if number == 1
                              else f"v{number}:{variety.level(project)}:{seed}")
        except Exception as e:  # noqa: BLE001
            out["variety"] = f"error {e.__class__.__name__}"
    number = _version_number(project)
    if number >= 2:
        out["version"] = str(number)
    if spec.get("prompts"):   # local AI steps: a different pinned model is a different input
        model = _model(project)
        if model != "default" or number >= 2:
            out["model"] = str(model)
    return out


# ---------------- reasons ----------------
def _prompt_labels():
    try:
        import directions
        return dict(directions.PROMPT_LABEL)
    except Exception:
        return {}


def nice(component):
    if component.startswith("rules:"):
        p = component[6:]
        lab = _prompt_labels().get(p)
        return f"your rules ({lab})" if lab else f"your rules for {p}"
    if component == "variety":
        return "the variety seed or level"
    if component.startswith("settings:"):
        return f"your settings for {component[9:]}"
    if component.startswith("examples:"):
        return f"your learned examples ({component[9:]})"
    if component == "code":
        return "the step's code"
    if component == "engine":
        return "the AI engine choice"
    if component == "version":
        return "the edit version"
    if component == "model":
        return "the local AI model"
    return NICE.get(component, component)


def changed(project, step, stored):
    """Names (plain words) of what differs from the stored fingerprint."""
    now = compute(project, step)
    return [nice(k) for k in now if stored.get(k) != now[k]], now


# ---------------- progress.json ----------------
import threading as _threading
_LOCK = _threading.RLock()   # Cutroom answers several requests at once: one read-change-write at a time


def _progress():
    import progress
    return progress


def _update(project, fn):
    """Read progress.json, change it with fn(stages), write it back, all under the lock (and as late as possible, so
    a step finishing in the edit run at the same moment is not overwritten with an old copy)."""
    with _LOCK:
        pr = _progress(); d = pr.load(project)
        if fn(d["stages"]) is not False:
            pr.save(project, d)


def record(project, step):
    """After a step finished: save what it was made from. Clears 'force'."""
    if step not in STEPS:
        return
    fp = compute(project, step)   # slow part outside the lock

    def fn(stages):
        v = stages.get(step)
        if not v:
            return False
        v["fp"] = fp; v.pop("force", None)
    _update(project, fn)


def set_flag(project, step, flag, on=True):
    """flag: 'force' (Re-run anyway) or 'keep' (Keep as is). Setting one clears the other."""
    def fn(stages):
        v = stages.setdefault(step, {"status": "not started"})
        for f in ("force", "keep"):
            v.pop(f, None)
        if on:
            v[flag] = True
    _update(project, fn)


def status(project, steps=None):
    """Every step's state for Cutroom: up to date / out of date (with why) / affected (a step before it will re-run)
    / not run / kept / forced. Propagates down the chain."""
    project = Path(project)
    try:
        st = _progress().load(project)["stages"]
    except Exception:
        st = {}
    res, will_run, baseline = {}, set(), {}
    for step in ORDER:
        v = st.get(step, {}); s = v.get("status", "not started")
        ups = [u for u in STEPS[step]["up"] if u in will_run]
        info = {"state": "", "why": [], "after": ups}
        if s == "skipped":
            info["state"] = "skipped"
        elif s != "done":
            info["state"] = "not run"; will_run.add(step)
        else:
            why, _now = changed(project, step, v["fp"]) if v.get("fp") else ([], None)
            if v.get("keep"):
                info["state"] = "kept"; info["why"] = why + [f"{u} will re-run" for u in ups] if (why or ups) else []
            elif v.get("force"):
                info["state"] = "forced"; will_run.add(step)
            elif not v.get("fp"):
                if ups:
                    info["state"] = "affected"; will_run.add(step)
                else:   # ran before fingerprints existed: today's state is its baseline, so later changes show up
                    try:
                        baseline[step] = compute(project, step)
                    except Exception:
                        pass
                    info["state"] = "up to date"
            elif why:
                info["state"] = "out of date"; info["why"] = why; will_run.add(step)
            elif ups:
                info["state"] = "affected"; will_run.add(step)
            else:
                info["state"] = "up to date"
        res[step] = info
    if baseline:   # one write for all of them
        def fn(stages):
            for k, fpv in baseline.items():
                if stages.get(k, {}).get("status") == "done" and not stages[k].get("fp"):
                    stages[k]["fp"] = fpv
        try:
            _update(project, fn)
        except Exception:
            pass
    return {k: v for k, v in res.items() if steps is None or k in steps}


def decide(project, step):
    """For the edit run, on a step marked done: ('run', why) or ('skip', why). Steps before it already ran in this
    run, so their new results are on disk and show up as changed files here."""
    if step not in STEPS:
        return "skip", "already done"
    v = _progress().load(project)["stages"].get(step, {})
    if v.get("force"):
        return "run", "you asked to re-run it"
    if not v.get("fp"):
        record(project, step)   # ran before fingerprints existed: take today's state as its baseline
        return "skip", "already done (fingerprint saved now)"
    why, _ = changed(project, step, v["fp"])
    if v.get("keep"):
        return "skip", "kept as is by you" + (f" (out of date: {', '.join(why)})" if why else "")
    if why:
        return "run", "changed: " + ", ".join(why)
    return "skip", "up to date"


if __name__ == "__main__":
    _args = list(sys.argv[1:])
    if "--version" in _args:
        _i = _args.index("--version"); _number = int(_args[_i + 1]); del _args[_i:_i + 2]
        import versions as _versions
        if Path(_args[0]).name != _versions.folder_name(_number):
            _args[0] = str(_versions.work_root(_args[0], _number))
    p = Path(_args[0])
    for k, v in status(p).items():
        if len(_args) < 2 or k == _args[1]:
            print(f"{k:16} {v['state']:12} {'; '.join(v['why'])}" + (f" (after {', '.join(v['after'])})" if v["after"] else ""))
