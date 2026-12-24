#!/usr/bin/env python3
"""AI-OPS starter CLI. Standard library only.

Commands:
  list-playbooks
  init-project <project_folder> [--dry-run]
  status <project_folder> [--version N]
  summarize <project_folder> [--version N]
  search-broll <project_folder> [--version N] <words...>
  organize <project_folder> [--apply]   (dry-run by default)
  transcribe <project_folder> [--model NAME] [--force] [--dry-run]
  broll <project_folder> [--dry-run] [--force] [--check]
  cutlist <project_folder> [--file STEM] [--profile desk|lav] [--no-llm]
  aroll-eval <project_folder> [--force] [--dry-run]
  graphics-plan <project_folder>
  render-graphics <project_folder> [--dry-run]
  verify-cutlist <project_folder>        (cut-list self-check, report only by default; not in the edit run,
                                          and not automatic at the end of cutlist. --apply-cuts moves cuts)
  broll-plan <project_folder>            (local AI proposes a shot per sentence)
  resolve-build <project_folder>         (builds the Resolve timeline in one run; Resolve open)
  compare-edit <project_folder> [--timeline NAME]  (McKay's final vs the build)
  log <project_folder> <stage> <status> [note] [--by NAME]   (progress log, see progress.py)
  llm start|stop|status

Every pipeline command is timed and recorded in "<project>/Edit Log.md" automatically.
  edit <project_folder> --agent NAME [--background] [--go] [--from STAGE] [--force]   (whole prep and build; rerun to continue)
  Set --agent (or env AIOPS_AGENT) so the log shows which AI agent ran it.

Versions: every pipeline command and edit also accept --version N (default 1,
the Default version at the project root). Version N >= 2 works in
<project>/version N with its own _ai, Assets, Edit Log, seed, model and engine
picks, linked to the shared source footage. edit also accepts --model NAME to
pin the local AI model to that version. Pipeline scripts receive the WORK ROOT
as their project argument, plus env AIOPS_VERSION, AIOPS_SOURCE_ROOT,
AIOPS_WORK_ROOT, AIOPS_PROJECT (source root, for per-video directions rules)
and AIOPS_VARIETY_SEED from the work root variety record.
"""
import json, os
import shutil
import subprocess
import sys
from pathlib import Path

AI_OPS = Path(__file__).resolve().parent.parent
TEMPLATE_AI = AI_OPS / "templates" / "project" / "_ai"


# ---------------- versions ----------------
_VALUE_FLAGS = {"--file", "--profile", "--timeline", "--model", "--agent", "--from",
                "--seed", "--template", "--fresh", "--steps", "--approve-graphics",
                "--version", "--by", "--seconds", "--tokens"}


def _positional_index(args):
    """Index of the project argument, skipping flags that take a value."""
    skip = False
    for i, a in enumerate(args):
        if skip:
            skip = False
            continue
        if a in _VALUE_FLAGS:
            skip = True
        elif not a.startswith("-"):
            return i
    return None


def _extract_flag(args, flag):
    """Remove --flag value (or --flag=value) from args in place; return value or None."""
    for i, a in enumerate(args):
        if a == flag and i + 1 < len(args):
            value = args[i + 1]
            del args[i:i + 2]
            return value
        if a.startswith(flag + "="):
            value = a[len(flag) + 1:]
            del args[i]
            return value
    return None


def _versions():
    sys.path.insert(0, str(AI_OPS / "scripts"))
    import versions
    return versions


def _resolve_version(project, version=None):
    """(source_root, work_root, version) for a project argument that may be
    the source root or already a "version N" work root."""
    versions = _versions()
    path = Path(project)
    if version is None:
        number = versions.version_of_work(path)
        return versions.source_root_of(path), path, number
    number = versions.parse_version(version)
    source = versions.source_root_of(path) if versions.version_of_work(path) >= 2 else path
    return source, versions.work_root(source, number), number


def _apply_model_env(model, env=None):
    """Point the local LLM env at a pinned model. A .gguf path (or any path)
    sets AIOPS_LLM_GGUF, which llm_server.py reads; a bare name sets
    AIOPS_LLM_MODEL and resolves to a gguf under D:\\AI\\LLMs\\gguf when one
    exists there. Returns a short note for the Edit Log."""
    if not model:
        return None
    target = env if env is not None else os.environ
    model = str(model)
    if model.lower().endswith(".gguf") or "\\" in model or "/" in model:
        target["AIOPS_LLM_GGUF"] = model
        return Path(model).parent.name or model
    target["AIOPS_LLM_MODEL"] = model
    for base in (Path(r"D:\AI\LLMs\gguf") / model, Path(r"D:\AI\LLMs") / model):
        try:
            found = sorted(base.rglob("*.gguf")) if base.is_dir() else []
        except OSError:
            found = []
        if found:
            target["AIOPS_LLM_GGUF"] = str(found[0])
            break
    return model


def _ensure_work(source, number, seed=None, model=None, create=True):
    """Make sure the work root exists with its snapshot before a run, and pin
    a supplied seed or model into version.json. Returns (work, snapshot).
    Default (1) never gains a folder; a pinned model is recorded in
    _ai/version.json, which is derived state."""
    versions = _versions()
    work = versions.work_root(source, number)
    snapshot = versions.read_version_json(work)
    if number >= 2 and create and (not work.is_dir() or not snapshot):
        snapshot = versions.create_version(source, version=number, seed=seed, model=model)
    elif create and (seed is not None or model is not None):
        fields = {}
        if seed is not None:
            fields["seed"] = int(seed)
        if model is not None:
            fields["model"] = str(model)
        snapshot = versions.update_snapshot(work, **fields)
    return work, snapshot


def _version_env(source, work, number, snapshot=None, env=None):
    """Env every child script sees for this version run."""
    target = env if env is not None else os.environ
    target["AIOPS_VERSION"] = str(number)
    target["AIOPS_SOURCE_ROOT"] = str(Path(source).resolve())
    target["AIOPS_WORK_ROOT"] = str(Path(work).resolve())
    target["AIOPS_PROJECT"] = str(Path(source).resolve())
    model = (snapshot or {}).get("model")
    if model:
        _apply_model_env(model, target)   # the version model wins over inherited env
    return target


def list_playbooks():
    playbooks = sorted((AI_OPS / "playbooks").glob("*/PLAYBOOK.md"))
    for p in playbooks:
        print(p.parent.name)
    return 0


def init_project(project, dry_run=False):
    project = Path(project)
    if not project.is_dir():
        print(f"Project folder not found: {project}")
        return 1
    created, skipped = [], []
    for src in sorted(TEMPLATE_AI.rglob("*")):
        if src.is_dir():
            continue
        dest = project / "_ai" / src.relative_to(TEMPLATE_AI)
        if dest.exists():
            skipped.append(str(dest))
            continue
        created.append(str(dest))
        if not dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
    verb = "Would create" if dry_run else "Created"
    for path in created:
        print(f"{verb}: {path}")
    for path in skipped:
        print(f"Skipped, already exists: {path}")
    if not created and not skipped:
        print("Nothing to do.")
    return 0


def status(project, version=None):
    """Print the edit log, and say plainly whether a step is really still running."""
    sys.path.insert(0, str(AI_OPS / "scripts"))
    import progress
    source, project, number = _resolve_version(project, version)
    if number >= 2 and not Path(project).is_dir():
        print(f"{_versions().label(number)} does not exist yet for {source} "
              f"(no \"{_versions().folder_name(number)}\" folder).")
        return 1
    print(f"Version: {_versions().label(number)} (work root {project})")
    d = progress.load(project)
    now = d.get("now")
    if now:
        alive = _pid_alive(now.get("pid"))
        print(f"{now['stage']}: {'STILL RUNNING' if alive else 'NOT RUNNING (the process died)'} "
              f"(pid {now.get('pid')}, last output: {now.get('last') or 'none'})")
        if not alive:
            d["stages"].setdefault(now["stage"], {})["status"] = "failed"
            d["stages"][now["stage"]]["note"] = "process died without reporting (terminal closed or killed)"
            d.pop("now"); progress.save(project, d)
            print("Marked as failed. Rerun the edit command to continue.")
    log = Path(project) / progress.LOG_NAME
    print(log.read_text(encoding="utf-8").split("## History")[0] if log.is_file() else "No Edit Log.md yet.")
    return 0


def search_broll(project, words, version=None):
    _source, project, _number = _resolve_version(project, version)
    index = Path(project) / "_ai" / "broll-index.json"
    if not index.is_file():
        print(f"No b-roll index yet: {index}")
        return 1
    data = json.loads(index.read_text(encoding="utf-8"))
    terms = [w.lower() for w in words]
    matches = 0
    for clip in data.get("clips", []):
        for seg in clip.get("segments", []):
            haystack = " ".join(str(seg.get(k, "")) for k in
                                ("description", "shot_type", "role")).lower()
            if all(t in haystack for t in terms):
                matches += 1
                print(f"{clip.get('source_file')} {seg.get('start')}-{seg.get('end')}: "
                      f"{seg.get('description')} (confidence {seg.get('confidence')})")
    print(f"{matches} matching segment(s).")
    return 0


PIPELINE = {
    "organize": ("playbooks/video-prep/scripts/organize_project.py", "script"),
    "publish-info": ("playbooks/publishing/scripts/publish_info.py", "local AI"),
    "transcribe": ("playbooks/aroll-transcript/scripts/transcribe_aroll.py", "script"),
    "project-plan": ("playbooks/project-plan/scripts/project_plan.py", "local AI"),
    "broll": ("playbooks/broll-index/scripts/evaluate_broll.py", "local AI"),
    "aroll-eval": ("playbooks/aroll-transcript/scripts/aroll_eval.py", "local AI"),
    "cutlist": ("playbooks/aroll-transcript/scripts/cutlist.py", "local AI"),
    "verify-cutlist": ("playbooks/aroll-transcript/scripts/verify_cutlist.py", "script"),
    "graphics-plan": ("playbooks/video-prep/scripts/graphics_plan.py", "local AI"),
    "render-graphics": ("playbooks/video-prep/scripts/render_graphics.py", "script"),
    "broll-plan": ("playbooks/broll-plan/scripts/broll_plan.py", "local AI"),
    "resolve-build": ("playbooks/resolve-execution/scripts/resolve_build.py", "script"),
    "compare-edit": ("playbooks/resolve-execution/scripts/compare_edit.py", "script"),
    "export-video": ("playbooks/resolve-execution/scripts/export_video.py", "script"),
    "export-project": ("playbooks/resolve-execution/scripts/export_project.py", "script"),
    "publish-final": ("playbooks/publishing/scripts/publish_final.py", "local AI"),
}
DRY = {"--dry-run", "--check"}


def _safe_print(line):
    try:
        print(line, flush=True)
    except (OSError, ValueError):
        pass  # the agent's terminal went away; the step keeps running and logs to file


def _loud(progress, project, text, by="script", announce=True):
    """Fail-open warning: console, a question for McKay, and an Edit Log history line.
    Never let recording the warning crash the run, but say so if that recording fails."""
    if announce:
        _safe_print("WARNING: " + text)
    if not project:
        return
    try:
        progress.question(project, text)
    except Exception as e:  # noqa: BLE001
        _safe_print(f"WARNING: could not record that warning as a question for McKay ({e}).")
    try:
        progress.event(project, "WARNING: " + text, by)
    except Exception as e:  # noqa: BLE001
        _safe_print(f"WARNING: could not record that warning in the Edit Log ({e}).")


def _pid_alive(pid):
    if not pid:
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                             timeout=15).stdout
        return str(pid) in out
    except Exception:
        return True


def run_pipeline(cmd, args, version=None, source=None):
    """Run a pipeline script, tee its output to _ai/logs/<stage>.log, record it in the edit log.
    While it runs, the edit log shows the latest output line (heartbeat every 20 s)."""
    import threading, time
    rel, by = PIPELINE[cmd]
    script = AI_OPS / rel
    args = list(args)
    if cmd == "verify-cutlist" and "--apply-cuts" not in args and "--report-only" not in args:
        args.append("--report-only")
        _safe_print("verify-cutlist: report only by default (no cuts moved, Cut Review.md not "
                    "touched). Pass --apply-cuts to move cuts.")
    version_flag = _extract_flag(args, "--version")
    if version is None and version_flag is not None:
        version = version_flag
    pos = _positional_index(args)
    raw_project = args[pos] if pos is not None else None
    project = raw_project
    number = 1
    snapshot = {}
    if raw_project:
        source, work, number = _resolve_version(source or raw_project, version)
        dry_pre = any(a in DRY for a in args) or (cmd == "organize" and "--apply" not in args)
        work, snapshot = _ensure_work(source, number, create=not dry_pre)
        project = str(work)
        args[pos] = project   # pipeline scripts always receive the work root
    dry = any(a in DRY for a in args) or (cmd == "organize" and "--apply" not in args)
    # verify-cutlist gets its own stage (audit 2026-12-18): it must never overwrite the
    # cutlist stage status or fingerprint, which could make a needed recut look up to date.
    stage = cmd
    sys.path.insert(0, str(AI_OPS / "scripts"))
    import progress
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", HF_HOME=r"D:\AI\LLMs")
    venv = Path(sys.executable).resolve().parents[1] / "Lib" / "site-packages" / "nvidia"
    for sub in ("cublas", "cudnn"):  # CUDA DLLs for every GPU step (faster-whisper, torch)
        for cand in (venv / sub / "bin", Path(r"C:\claude-gpu\venv\Lib\site-packages\nvidia") / sub / "bin"):
            if cand.is_dir():
                env["PATH"] = str(cand) + os.pathsep + env.get("PATH", "")
                break
    usage = logf = None
    if project and not dry:
        ai = Path(project) / "_ai"; (ai / "logs").mkdir(parents=True, exist_ok=True)
        usage = ai / "llm-usage.jsonl"; logf = ai / "logs" / f"{stage}.log"
        env.update({"AIOPS_USAGE_FILE": str(usage), "AIOPS_STAGE": stage})
        _version_env(source, project, number, snapshot, env)
        try:   # variety seed from the work root record (2026-12-19)
            import variety as _variety
            env["AIOPS_VARIETY_SEED"] = str(_variety.seed_for(project))
        except Exception:
            pass
    elif project:   # dry run: child still gets the version identity, no seed is written
        _version_env(source, project, number, snapshot, env)
    pos = usage.stat().st_size if usage and usage.is_file() else 0
    t0 = time.time()
    cmdline = [sys.executable, str(script), *args]
    engine_line = f"Engine {stage}: requested='local' actual='local' (not checked)"
    try:                       # McKay's engine choice for this step (Cutroom dropdown): local, claude or muse
        import engines
        info = engines.resolve(stage, announce=False, work_root=project)
        eng = info["actual"]
        if eng not in ("local", "claude", "muse"):
            _loud(progress, project if not dry else None,
                  f"Engine for {stage} resolved to unknown value {eng!r} "
                  f"(requested {info['requested']!r}); running locally instead. "
                  f"Check config/engines.json and config/engine-choices.json.", by)
            eng = "local"
        actual = eng if not dry else "local"
        source = info["source"] + (", dry run so the engine step is not used" if dry and eng != "local" else "")
        engine_line = (f"Engine {stage}: requested={info['requested']!r} "
                       f"actual={actual!r} ({source})")
        _safe_print(engine_line)
        if info.get("warning"):
            # engines.resolve already printed the WARNING; record it where McKay will see it.
            _loud(progress, project if not dry else None, info["warning"], by, announce=False)
        if not dry and eng in ("claude", "muse"):
            cmdline = [sys.executable, str(AI_OPS / "scripts" / f"{eng}_step.py"), stage, str(script), *args]
            by = "Claude (after local)" if eng == "claude" else "Muse (after local)"
    except Exception as _e:  # noqa: BLE001
        engine_line = f"Engine {stage}: requested='unknown' actual='local' (engine setting unreadable)"
        _safe_print(engine_line)
        _loud(progress, project if not dry else None,
              f"Engine setting for {stage} could not be read ({_e}); {stage} is running "
              f"locally. If Claude or Muse was picked for this step, that pick was not used.", by)
    if cmd == "organize" and number >= 2:
        # Shared footage is already organized in the source project; a version
        # never reorganizes it. The work root, _ai, Assets and source links
        # were ensured above.
        note = "source already organized, version uses shared footage"
        _safe_print(f"organize: {note} ({_versions().label(number)}, work root {project})")
        if not dry:
            (Path(project) / "_ai").mkdir(parents=True, exist_ok=True)
            (Path(project) / "Assets").mkdir(parents=True, exist_ok=True)
            progress.finish(project, "organize", "done", by, note)
            progress.event(project, f"organize done: {note}.", by)
        return 0
    proc = subprocess.Popen(cmdline, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True,
                            encoding="utf-8", errors="replace",
                            creationflags=0x08000000 if os.name == "nt" else 0)  # no window
    if project and not dry:
        progress.start(project, stage, by, note=engine_line, pid=proc.pid,
                       log=str(logf.relative_to(Path(project))))
    last = {"line": "", "beat": 0.0}
    tail = []

    def beat():
        while proc.poll() is None:
            time.sleep(20)
            if project and not dry and proc.poll() is None:
                try:
                    progress.heartbeat(project, stage, last["line"], time.time() - t0)
                except Exception:
                    pass
    if project and not dry:
        threading.Thread(target=beat, daemon=True).start()
    fh = open(logf, "a", encoding="utf-8") if logf else None
    if fh:
        fh.write(f"\n===== {progress._now()} {cmd} {' '.join(args)} =====\n{engine_line}\n")
    for line in proc.stdout:
        line = line.rstrip("\n")
        if fh:
            fh.write(line + "\n"); fh.flush()
        if line.strip():
            last["line"] = line.strip()[:200]; tail.append(line.strip()); tail[:] = tail[-15:]
        _safe_print(line)
    rc = proc.wait()
    if fh:
        fh.write(f"===== exit {rc} after {time.time() - t0:.0f} s =====\n"); fh.close()
    if project and not dry:
        tin = tout = calls = 0
        if usage.is_file():
            with open(usage, encoding="utf-8") as uf:
                uf.seek(pos)
                for line in uf:
                    try:
                        u = json.loads(line); tin += u.get("in", 0); tout += u.get("out", 0); calls += 1
                    except ValueError:
                        pass
        why = "" if rc == 0 else f"exit {rc}. Last output: " + " / ".join(tail[-3:])[:300] + f" (full log: _ai/logs/{stage}.log)"
        progress.finish(project, stage, "done" if rc == 0 else "failed", by, why,
                        seconds=time.time() - t0, llm=(tin, tout, calls) if calls else None)
        if rc == 0 and cmd == "verify-cutlist":
            _safe_print("verify-cutlist: cutlist stage and fingerprint left untouched, so a "
                        "needed recut cannot be skipped because the self-check ran.")
        elif rc == 0:
            try:   # what this result was made from, so later runs can skip it while nothing changed (2026-12-18)
                import fingerprint
                fingerprint.record(project, stage)
            except Exception as _e:  # noqa: BLE001
                _loud(progress, project,
                      f"Fingerprint for {stage} could not be saved ({_e}). {stage} is marked "
                      f"to re-run on the next Continue instead of being skipped on a stale "
                      f"fingerprint. If this keeps happening, the up-to-date check is broken.", by)
                try:
                    _d = progress.load(project)
                    _d["stages"].setdefault(stage, {})["force"] = True
                    progress.save(project, _d)
                except Exception as _e2:  # noqa: BLE001
                    _safe_print(f"WARNING: could not mark {stage} to re-run either ({_e2}). "
                                f"Re-run {stage} by hand before trusting a skip.")
        try:   # Edit Log: every step's result, every problem with a plain explanation and its last log lines
            took = progress.fmt_secs(time.time() - t0)
            ai_note = f", local AI {calls} calls ({tin:,} in / {tout:,} out tokens)" if calls else ""
            if rc == 0:
                progress.event(project, f"{stage} done in {took}{ai_note}. {engine_line}. "
                                        f"Result: {tail[-1] if tail else '(no output)'}", by)
            else:
                import failhelp
                what, steps, _ = failhelp.explain("\n".join(tail))
                progress.event(project, f"PROBLEM: {stage} failed after {took} (exit {rc}). {engine_line}. {what} What to do: "
                               + " ".join(f"{i}. {x}" for i, x in enumerate(steps, 1))
                               + f" Full log: _ai/logs/{stage}.log", by, detail=tail[-15:])
        except Exception:
            pass
    return rc


EDIT_STEPS = [
    ("organize", ["--apply"]), ("publish-info", []), ("transcribe", []), ("project-plan", []), ("broll", []), ("aroll-eval", []), ("cutlist", []),
    ("graphics-plan", []), ("render-graphics", []), ("broll-plan", []), ("resolve-build", []),
    ("export-video", []), ("publish-final", []), ("export-project", []),   # Deliver: only when run on their own (play button), never in Continue
]


def summarize(project, version=None):
    """Key numbers for comparing runs, written to the log after an edit.
    Reads the version work root when version is given."""
    _source, project, _number = _resolve_version(project, version)
    ai = Path(project) / "_ai"; out = []
    def j(n):
        f = ai / n
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    c = j("cut-list.json")
    if c:
        ks = sum(k["end"] - k["start"] for f in c["files"] for k in f["keep_ranges"])
        out.append(f"cut list: {ks:.1f} s kept in {sum(len(f['keep_ranges']) for f in c['files'])} ranges, "
                   f"{sum(len(f.get('flags', [])) for f in c['files'])} flags, "
                   f"{sum(len(f.get('broll_inserts', [])) for f in c['files'])} banana holds")
    b = j("broll-index.json")
    if b:
        out.append(f"b-roll index: {len(b.get('clips', []))} clips, {sum(len(x.get('segments', [])) for x in b.get('clips', []))} segments")
    g = Path(project) / "Assets" / "graphics"
    if g.is_dir():
        out.append(f"graphics: {len([x for x in g.glob('*.mov') if not x.name.startswith('unplaced_')])} placed, "
                   f"{len(list(g.glob('unplaced_*.mov')))} unplaced")
    p = j("broll-plan.json")
    if p:
        out.append(f"b-roll plan: {len(p['items'])} clips, {p['coverage_percent']} percent coverage")
    m = j("build-manifest.json")
    if m:
        out.append(f"timeline: {m['timeline']}, {m['length_frames'] / 30:.1f} s, {len(m['aroll'])} A-roll clips, "
                   f"{len(m['broll'])} b-roll, {len(m['graphics'])} graphics")
    return out


def _llm(action):
    return subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), action],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=0x08000000 if os.name == "nt" else 0)


def _llm_up():
    import urllib.request
    try:
        urllib.request.urlopen(os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1").rstrip("/") + "/models", timeout=3)
        return True
    except Exception:
        return False


def _organize_questions(project, progress, who):
    """Unclear organize results never stop the run: record the assumption as a question for McKay."""
    ai = Path(project) / "_ai"
    man = ai / "organize-manifest.md"
    if man.is_file():
        for l in man.read_text(encoding="utf-8").splitlines():
            if ", low," in l and "stay)" not in l:
                progress.question(project, "Organize: " + l.strip("- ")[:200])
    aroll = Path(project) / "A-Roll"
    if aroll.is_dir():
        vids = [q.name for q in aroll.iterdir() if q.is_file() and q.suffix.lower() in {".mkv", ".mp4", ".mov"}]
        vids.sort(key=lambda n: [int(t) if t.isdigit() else t.lower() for t in __import__("re").split(r"(\d+)", n)])
        if len(vids) > 1:
            progress.question(project, "A-roll order assumed: " + ", ".join(vids) + " (name order). Say if it should differ.")
    return False


LOCK = AI_OPS / "logs" / "edit-run.lock"
NO_LLM_STEPS = {"render-graphics", "resolve-build", "export-video", "export-project"}  # free the GPU before these


def run_edit(args):
    """Whole prep and build in fixed order. Skips steps already done (use --force to redo),
    one run at a time on this PC, always stops llama-server it started, even on failure."""
    import time
    sys.path.insert(0, str(AI_OPS / "scripts"))
    if "--agent" in args:
        i = args.index("--agent"); os.environ["AIOPS_AGENT"] = args[i + 1]; del args[i:i + 2]
    start_at = None
    if "--from" in args:
        i = args.index("--from"); start_at = args[i + 1]; del args[i:i + 2]
    go, force = "--go" in args, "--force" in args
    approve_mode = "auto"
    if "--approve-graphics" in args:
        i = args.index("--approve-graphics"); approve_mode = args[i + 1]; del args[i:i + 2]
    fresh = None    # --fresh STEP: that step ignores its saved partial work (Cutroom: "Start this step over")
    if "--fresh" in args:
        i = args.index("--fresh"); fresh = args[i + 1]; del args[i:i + 2]
    only = None
    if "--steps" in args:
        i = args.index("--steps"); only = set(args[i + 1].split(",")); del args[i:i + 2]
    version_arg = _extract_flag(args, "--version")
    model_arg = _extract_flag(args, "--model")   # pin the local AI model to this version
    project = args[_positional_index(args)]
    seed_arg = None
    if "--seed" in args:
        i = args.index("--seed"); seed_arg = int(args[i + 1]); del args[i:i + 2]
    template = None
    if "--template" in args:
        i = args.index("--template"); template = args[i + 1]; del args[i:i + 2]
    # Default version works at the project root; Version N in project/"version N",
    # created here with its snapshot when missing. Everything below (progress,
    # Edit Log, seed, pause flag, summaries) uses the work root.
    source, _work, number = _resolve_version(project, version_arg)
    work, snapshot = _ensure_work(source, number, seed=seed_arg, model=model_arg)
    project = str(work)
    _version_env(source, work, number, snapshot)
    version_label = _versions().label(number)
    if "--background" in args:
        # detach so an agent's command timeout or closed terminal cannot kill the run
        rest = [a for a in sys.argv[1:] if a != "--background"]
        logs = Path(project) / "_ai" / "logs"; logs.mkdir(parents=True, exist_ok=True)
        out = open(logs / "edit-run.log", "a", encoding="utf-8")
        cmdline = [sys.executable, str(Path(__file__).resolve()), *rest]
        # NO_WINDOW (not DETACHED): the run gets a hidden console that every step and ffmpeg inherit,
        # so no blank windows pop up. NEW_GROUP keeps Ctrl+C in the agent's terminal from reaching it.
        base = 0x00000200 | 0x08000000 if os.name == "nt" else 0
        try:  # BREAKAWAY_FROM_JOB: an SSH session (Muse) kills its job's children when the command returns
            p = subprocess.Popen(cmdline, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                 creationflags=base | (0x01000000 if os.name == "nt" else 0), close_fds=True)
        except OSError:
            p = subprocess.Popen(cmdline, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                 creationflags=base, close_fds=True)
        print(f"Edit run started in the background (pid {p.pid}, {version_label}). "
              f"Watch \"{Path(project) / 'Edit Log.md'}\" "
              f"or run: aiops.py status \"{source}\" --version {number}")
        return 0
    import progress
    progress.AGENT = os.environ.get("AIOPS_AGENT", "")
    who = progress.AGENT or "script"
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    if LOCK.is_file():
        try:
            info = json.loads(LOCK.read_text(encoding="utf-8"))
        except ValueError:
            info = {}
        lock_fresh = time.time() - LOCK.stat().st_mtime < 90  # other Windows accounts cannot see each other's pids
        if lock_fresh or _pid_alive(info.get("pid")):
            msg = (f"Another edit run is active: {info.get('project')} "
                   f"({info.get('version_label') or 'Default'}) by {info.get('agent')} "
                   f"(pid {info.get('pid')}). Wait for it.")
            _safe_print(msg); progress.note(project, "not started: " + msg, who); return 3
    LOCK.write_text(json.dumps({"pid": os.getpid(), "project": str(source), "version": number,
                                "version_label": version_label, "source_root": str(source),
                                "work_root": project, "agent": who,
                                "started": progress._now()}), encoding="utf-8")

    def _touch_lock():
        import threading
        def loop():
            while LOCK.is_file():
                try:
                    os.utime(LOCK, None)
                except OSError:
                    pass
                time.sleep(20)
        threading.Thread(target=loop, daemon=True).start()
    _touch_lock()
    server_was_up = _llm_up()
    model_note = (snapshot.get("model") or os.environ.get("AIOPS_LLM_MODEL")
                  or (Path(os.environ["AIOPS_LLM_GGUF"]).parent.name
                      if os.environ.get("AIOPS_LLM_GGUF") else "default model"))
    def _setting(name, key):
        try:
            return json.loads((Path(project) / "_ai" / name).read_text(encoding="utf-8")).get(key) or "default"
        except Exception:
            return "default"
    run_steps = [c for c, _ in EDIT_STEPS if (only is None or c in only)]
    # Variety seed (2026-12-19): one persistent seed per version work root, shown on the
    # Cutroom main screen. It only changes when McKay presses the dice, edits
    # the field, or passes --seed (queue item). Start / Start over keep it.
    variety_line = ""
    try:
        import variety as _variety
        _seed, _src = _variety.ensure_seed(project, supplied=seed_arg)
        variety_line = f"Variety: {_variety.level(project)}, seed {_seed} ({_src})"
        os.environ["AIOPS_VARIETY_SEED"] = str(_seed)
    except Exception as _e:  # noqa: BLE001
        variety_line = f"Variety seed could not be set ({_e}); planners use their stored seed or defaults"
    progress.event(project, f"edit run started (pid {os.getpid()})" + (f" from {start_at}" if start_at else ""), who, detail=[
        f"Version: {version_label} (work root {project}, source {source})",
        f"Steps: {', '.join(run_steps)}" + (" (forced re-run)" if force else ""),
        f"Local AI model: {model_note}",
        f"Destination: {_setting('video-style.json', 'style')}; graphics style: {_setting('graphics-style.json', 'style')}"
        f" ({_setting('graphics-style.json', 'orientation')})",
        variety_line,
        f"Graphics approval: {approve_mode}; build in Resolve: {'yes' if go else 'plan only'}"
        + (f"; template {template}" if template else "")])
    t0 = time.time(); started = start_at is None; rc = 0; ran_n = 0
    try:
        for cmd, extra in EDIT_STEPS:
            started = started or cmd == start_at
            if not started:
                continue
            pause = Path(project) / "_ai" / "pause.flag"
            if pause.is_file():
                pause.unlink()
                progress.note(project, f"paused by McKay before {cmd}. Press Start (or rerun) to continue.", who)
                _safe_print(f"Paused before {cmd}."); rc = 5; return rc
            if only is not None and cmd not in only:
                continue
            if cmd in ("export-video", "export-project", "publish-final") and (only is None or cmd not in only):
                continue   # exports run only when asked for by name
            st = progress.load(project)["stages"].get(cmd, {}).get("status")
            if st == "skipped" and cmd != start_at:
                _safe_print(f"=== {cmd}: skipped by McKay ==="); continue
            if st == "done" and not force and cmd != start_at and cmd != fresh:
                # 2026-12-18: a done step re-runs when what it is made from changed (rules, settings, code, the
                # results of the steps before it), or when McKay pressed "Re-run anyway"; "Keep as is" always skips.
                try:
                    import fingerprint
                    if cmd not in fingerprint.STEPS:
                        what, why = "run", "no fingerprint is kept for this step, so it runs again instead of being skipped"
                    else:
                        what, why = fingerprint.decide(project, cmd)
                except Exception as _e:  # noqa: BLE001
                    what, why = "run", f"up-to-date check failed ({_e}), so it runs again instead of being skipped"
                    _loud(progress, project,
                          f"Up-to-date check for {cmd} failed ({_e}). {cmd} will run again "
                          f"instead of being skipped, so a needed re-run cannot be missed. "
                          f"If this keeps happening, the fingerprint check is broken.", who)
                if what == "skip":
                    _safe_print(f"=== {cmd}: {why}, skipped ===")
                    if "out of date" in why:
                        progress.note(project, f"{cmd} kept as is although {why.split('(out of date: ')[-1].rstrip(')')} changed", who)
                    if cmd == "organize" and number == 1 and _organize_questions(project, progress, who):
                        rc = 4; return rc
                    continue
                _safe_print(f"=== {cmd}: re-running, {why} ===")
                progress.note(project, f"re-running {cmd}: {why}", who)
            if cmd in NO_LLM_STEPS and not server_was_up and _llm_up():
                _llm("stop")
            if cmd == "render-graphics":
                appr = progress.load(project)["stages"].get("graphics-approval", {}).get("status")
                if appr not in ("done", "skipped"):
                    if approve_mode == "wait":
                        progress.finish(project, "graphics-approval", "waiting", "McKay",
                                        "approve the graphics plan in Cutroom, then press Continue")
                        progress.note(project, "waiting for McKay to approve the graphics plan", who)
                        _safe_print("Waiting for graphics approval."); rc = 6; return rc
                    progress.finish(project, "graphics-approval", "skipped", "script",
                                    "auto: rendered without approval (unwanted graphics can be removed later)")
            more = ["--go"] if (cmd == "resolve-build" and go) else []
            if cmd == fresh and "--force" in (AI_OPS / PIPELINE[cmd][0]).read_text(encoding="utf-8", errors="ignore"):
                more.append("--force")
            _safe_print(f"\n=== {cmd} ===")
            rc = run_pipeline(cmd, [str(source), *extra, *more], version=number, source=source); ran_n += 1
            if rc != 0:
                progress.note(project, f"edit run stopped at {cmd} (exit {rc}). Rerun the same command to continue from there.", who)
                _safe_print(f"Stopped at {cmd}. Rerun the same command to continue (finished steps are skipped).")
                return rc
            if cmd == "organize" and number == 1 and _organize_questions(project, progress, who):
                rc = 4; return rc
        for line in summarize(project):
            if ran_n > 1:      # one play-button step already logged its own result line
                progress.note(project, "result: " + line, who)
            _safe_print(line)
        progress.note(project, f"edit run finished in {progress.fmt_secs(time.time() - t0)}", who)
        return 0
    except BaseException as e:
        progress.note(project, f"edit run crashed: {e!r}", who); rc = 1
        raise
    finally:
        if not server_was_up and _llm_up():
            _llm("stop"); progress.note(project, "llama-server stopped by the edit run (cleanup)", who)
        try:
            LOCK.unlink()
        except OSError:
            pass


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    cmd, args = argv[0], argv[1:]
    if cmd == "list-playbooks":
        return list_playbooks()
    if cmd == "init-project" and args:
        return init_project(args[0], dry_run="--dry-run" in args)
    if cmd == "status" and args:
        version = _extract_flag(args, "--version")
        return status(args[0], version=version)
    if cmd == "summarize" and args:
        version = _extract_flag(args, "--version")
        for line in summarize(args[0], version=version):
            print(line)
        return 0
    if cmd == "search-broll" and len(args) >= 2:
        version = _extract_flag(args, "--version")
        return search_broll(args[0], args[1:], version=version)
    if cmd == "edit" and args:
        return run_edit(list(args))
    if cmd in PIPELINE and args:
        if "--agent" in args:
            i = args.index("--agent"); os.environ["AIOPS_AGENT"] = args[i + 1]; args = args[:i] + args[i + 2:]
        return run_pipeline(cmd, args)
    if cmd == "log" and args:
        sys.path.insert(0, str(AI_OPS / "scripts"))
        import progress
        return progress.cli(args)   # progress.cli resolves --version itself
    if cmd == "llm" and args:
        script = AI_OPS / "scripts" / "llm_server.py"
        return subprocess.call([sys.executable, str(script), *args])
    if cmd == "broll" and args:
        script = AI_OPS / "playbooks" / "broll-index" / "scripts" / "evaluate_broll.py"
        return subprocess.call([sys.executable, str(script), *args])
    if cmd == "transcribe" and args:
        script = AI_OPS / "playbooks" / "aroll-transcript" / "scripts" / "transcribe_aroll.py"
        return subprocess.call([sys.executable, str(script), *args])
    if cmd == "cutlist" and args:
        script = AI_OPS / "playbooks" / "aroll-transcript" / "scripts" / "cutlist.py"
        return subprocess.call([sys.executable, str(script), *args])
    if cmd == "aroll-eval" and args:
        script = AI_OPS / "playbooks" / "aroll-transcript" / "scripts" / "aroll_eval.py"
        return subprocess.call([sys.executable, str(script), *args])
    if cmd == "graphics-plan" and args:
        script = AI_OPS / "playbooks" / "video-prep" / "scripts" / "graphics_plan.py"
        return subprocess.call([sys.executable, str(script), *args])
    if cmd == "render-graphics" and args:
        script = AI_OPS / "playbooks" / "video-prep" / "scripts" / "render_graphics.py"
        return subprocess.call([sys.executable, str(script), *args])
    if cmd == "organize" and args:
        script = AI_OPS / "playbooks" / "video-prep" / "scripts" / "organize_project.py"
        return subprocess.call([sys.executable, str(script), *args])
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
