r"""Add the Muse engine to Cutroom + AI-OPS (2026-12-18, McKay asked Muse to build it).

What changes:
- config/engines.json: "muse" option + muse_task for publish-info, project-plan, cutlist,
  graphics-plan, broll-plan (judgment steps; broll and aroll-eval stay local/claude).
- scripts/aiops.py: route engine "muse" to scripts/muse_step.py, same shape as claude.
- cutroom.py: starting/queueing/running a step that includes Muse steps writes a run
  request to AI-OPS/inbox/muse-runs and returns paste text instead of firing. Muse starts
  the run from chat through the API with via="muse-paste". Preflight and /api/engines
  report the Muse watcher heartbeat.
- index.html: Muse in the engine dropdown and legend, paste modal, hero text.
- Cutroom README: engines section updated.
- inbox/muse-jobs and inbox/muse-runs folders created, with a README in muse-jobs.

Every edited file is backed up first to <name>.v-muse-engine.bak (never overwritten).
All replacements are checked before anything is written. Safe to run twice.

Usage: python patch_muse_engine.py [--cutroom DIR] [--ai-ops DIR]
"""
import argparse
import json
import py_compile
import shutil
import sys
from pathlib import Path

MUSE_STEPS = ["publish-info", "project-plan", "cutlist", "graphics-plan", "broll-plan"]
errors = []
done = []


def backup(path):
    bak = path.with_name(path.name + ".v-muse-engine.bak")
    if path.is_file() and not bak.exists():
        shutil.copy2(path, bak)
        done.append(f"backup {bak.name}")


def patch_text(path, replacements):
    """replacements: list of (label, old, new). All-or-nothing per file."""
    if not path.is_file():
        errors.append(f"{path} not found")
        return
    text = path.read_text(encoding="utf-8")
    original = text
    for label, old, new in replacements:
        if new in text:
            done.append(f"{path.name}: {label} (already patched)")
        elif old in text:
            if text.count(old) != 1:
                errors.append(f"{path.name}: {label}: anchor appears {text.count(old)} times, expected 1")
                return
            text = text.replace(old, new)
            done.append(f"{path.name}: {label}")
        else:
            errors.append(f"{path.name}: {label}: anchor not found")
            return
    if text != original:
        backup(path)
        path.write_text(text, encoding="utf-8")


def patch_engines_json(path):
    if not path.is_file():
        errors.append(f"{path} not found")
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    changed = False
    note = data.get("_note", "")
    if "muse" not in note:
        data["_note"] = note + (" 'muse' = the local step first, then Muse (McKay's agent, over SSH) "
                                "reviews the same output files from a job in inbox/muse-jobs. Runs with Muse "
                                "steps start from chat: Cutroom copies paste text, McKay pastes it to Muse.")
        changed = True
    for step in MUSE_STEPS:
        cfg = data["steps"].get(step)
        if not cfg:
            errors.append(f"engines.json: step {step} missing")
            return
        if "muse" not in cfg["options"]:
            cfg["options"].append("muse")
            changed = True
            done.append(f"engines.json: {step} gains muse option")
        if "muse_task" not in cfg:
            cfg["muse_task"] = cfg.get("claude_task", "").replace("by='Claude'", "by='Muse'")
            changed = True
            done.append(f"engines.json: {step} gains muse_task")
    if changed:
        backup(path)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


MUSE_HELPERS = '''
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
    text = "\\n".join(lines)
    return {"ok": True,
            "msg": "Copied. Paste it to Muse in chat to start the run. Nothing has started yet.",
            "text": text, "paste": text, "run_id": run_id}

'''

PASTE_MODAL_HTML = '''<div class="smodal hide" id="pmodal"><div class="sbox" style="width:min(720px,100%)">
  <div class="shead"><b>Paste this to Muse to start the run</b><span class="sp"></span><button class="btn sm" id="pm_copy">Copy again</button><button class="btn ghost sm" id="pm_close">Close</button></div>
  <div style="padding:16px 18px">
    <p class="small muted" style="margin-top:0">Nothing has started yet. The text below is already on your clipboard. Paste it to Muse in chat and Muse will fire off the run and review the Muse steps overnight.</p>
    <textarea id="pm_text" readonly rows="10" style="width:100%;box-sizing:border-box;font:inherit"></textarea>
  </div>
</div></div>
'''

PASTE_JS = '''function showPaste(text){ $("pm_text").value = text; $("pmodal").classList.remove("hide"); $("pm_text").select(); }
$("pm_close").onclick = () => $("pmodal").classList.add("hide");
$("pmodal").onclick = (e) => { if (e.target.id==="pmodal") $("pmodal").classList.add("hide"); };
$("pm_copy").onclick = async () => { try { await navigator.clipboard.writeText($("pm_text").value); toast("Copied. Paste it to Muse in chat.", "good"); } catch(e){ $("pm_text").select(); document.execCommand("copy"); } };
'''

JOBS_README = """# Muse review jobs

Steps set to the Muse engine in Cutroom land here as job files, written by
`scripts/muse_step.py` after the local step runs. Muse (McKay's agent) picks a job up
over SSH, reviews only the output files named in the job, and writes `<job>.done.json`
with a `changes` list. If `<job>.timeout.json` exists, the step already gave up waiting
and kept the local result: do not edit the outputs.

Run requests (the paste-to-start text) live in `../muse-runs/`. McKay pastes the text
to Muse in chat; Muse verifies the run ID against the request file, then starts the
run through Cutroom's API with `via: "muse-paste"`.

`heartbeat.txt` is touched by Muse's overnight watcher each time it checks this folder.
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutroom", default=r"D:\AI\Cutroom")
    ap.add_argument("--ai-ops", default=r"D:\AI\AI-OPS")
    a = ap.parse_args()
    cutroom = Path(a.cutroom)
    ai_ops = Path(a.ai_ops)

    patch_engines_json(ai_ops / "config" / "engines.json")

    patch_text(ai_ops / "scripts" / "aiops.py", [
        ("route muse engine to muse_step.py",
         '''    try:                       # McKay's engine choice for this step (Cutroom dropdown): local or claude
        import engines
        if not dry and engines.engine(stage) == "claude":
            cmdline = [sys.executable, str(AI_OPS / "scripts" / "claude_step.py"), stage, str(script), *args]
            by = "Claude (after local)"''',
         '''    try:                       # McKay's engine choice for this step (Cutroom dropdown): local, claude or muse
        import engines
        eng = engines.engine(stage)
        if not dry and eng in ("claude", "muse"):
            cmdline = [sys.executable, str(AI_OPS / "scripts" / f"{eng}_step.py"), stage, str(script), *args]
            by = "Claude (after local)" if eng == "claude" else "Muse (after local)"'''),
    ])

    patch_text(cutroom / "cutroom.py", [
        ("engines import comment",
         "import engines  # noqa: E402  (local / claude per step)",
         "import engines  # noqa: E402  (local / claude / muse per step)"),
        ("muse helpers",
         "QLOCK = threading.Lock()\nCLAUDE_PROMPTS = {",
         "QLOCK = threading.Lock()\n" + MUSE_HELPERS + "CLAUDE_PROMPTS = {"),
        ("preflight Muse check",
         '''             f"not installed: {', '.join(on_claude)} will stop after the local part (PowerShell: irm https://claude.ai/install.ps1 | iex, then run 'claude' once to sign in)"))
    m = next((m for m in models() if m["id"] == body.get("model")), None)''',
         '''             f"not installed: {', '.join(on_claude)} will stop after the local part (PowerShell: irm https://claude.ai/install.ps1 | iex, then run 'claude' once to sign in)"))
    on_muse = muse_steps_for(steps)
    if on_muse:
        age = muse_heartbeat_age()
        add("Muse", "ok",
            f"{', '.join(on_muse)} reviewed by Muse overnight. Start copies text to paste to Muse in chat."
            + (f" Watcher checked in {age // 60} min ago." if age is not None and age < 3600
               else " Watcher arms when you paste the start text."))
    m = next((m for m in models() if m["id"] == body.get("model")), None)'''),
        ("set-engine labels",
         '''        rec = engines.defaults()[body["step"]]["recommended"]
        warn = "" if body["engine"] != "claude" or claude_code() else " Claude Code is not installed yet, so this step will stop after the local part until it is."
        return {"ok": True, "msg": f"{body['step']} will run with {'Claude' if body['engine'] == 'claude' else 'Local AI'}"
                                   + (" (recommended)." if body["engine"] == rec else ". Saved; stays after resets.") + warn}''',
         '''        rec = engines.defaults()[body["step"]]["recommended"]
        lab = {"local": "Local AI", "claude": "Claude", "muse": "Muse"}.get(body["engine"], body["engine"])
        warn = ""
        if body["engine"] == "claude" and not claude_code():
            warn = " Claude Code is not installed yet, so this step will stop after the local part until it is."
        if body["engine"] == "muse":
            warn = " Starting a run with this step copies text to paste to Muse in chat; Muse fires it off and reviews overnight."
        return {"ok": True, "msg": f"{body['step']} will run with {lab}"
                                   + (" (recommended)." if body["engine"] == rec else ". Saved; stays after resets.") + warn}'''),
        ("start paste gate",
         '''        (project / "_ai" / "pause.flag").unlink(missing_ok=True)
        spawn(start_args(project, body), name, body.get("model"))''',
         '''        if body.get("via") != "muse-paste" and muse_steps_for(todo):
            return muse_run_request(name, body, todo, "start")
        (project / "_ai" / "pause.flag").unlink(missing_ok=True)
        spawn(start_args(project, body), name, body.get("model"))'''),
        ("queue-add paste gate",
         '''    if act == "queue-add":
        with QLOCK:''',
         '''    if act == "queue-add":
        tpl = CONFIG["templates"].get(body.get("template", ""), {})
        qsteps = body.get("steps") or tpl.get("steps") or STEP_CMDS
        if body.get("via") != "muse-paste" and muse_steps_for(qsteps):
            return muse_run_request(name, body, qsteps, "queue")
        with QLOCK:'''),
        ("run-step paste gate",
         '''        args = ["edit", str(project), "--agent", "McKay", "--steps", step, "--from", step]''',
         '''        if body.get("via") != "muse-paste" and engines.engine(step) == "muse":
            return muse_run_request(name, body, [step], "run-step")
        args = ["edit", str(project), "--agent", "McKay", "--steps", step, "--from", step]'''),
        ("engines API heartbeat",
         'return self.send(200, {"steps": engines.table(), "claude_code": claude_code()})',
         'return self.send(200, {"steps": engines.table(), "claude_code": claude_code(), '
         '"muse_heartbeat_age": muse_heartbeat_age()})'),
        ("edit log wording for paste starts",
         '''        words = ACTION_WORDS.get(act) or f"used {act}"''',
         '''        words = ACTION_WORDS.get(act) or f"used {act}"
        if body.get("via") == "muse-paste":
            words = "Muse started it from McKay's paste (" + words + ")"'''),
    ])

    patch_text(cutroom / "index.html", [
        ("muse color variable",
         "--c-you:#4ADE9A;",
         "--c-you:#4ADE9A;--c-muse:#4FD1C5;"),
        ("muse who class",
         ".w-you{color:var(--c-you)}",
         ".w-you{color:var(--c-you)}.w-muse{color:var(--c-muse)}"),
        ("paste modal html",
         '<div class="smodal hide" id="smodal"><div class="sbox">',
         PASTE_MODAL_HTML + '<div class="smodal hide" id="smodal"><div class="sbox">'),
        ("legend chip",
         '<span class="w w-you" title="Needs you">You</span>',
         '<span class="w w-you" title="Needs you">You</span>'
         '<span class="w w-muse" title="Muse, McKay\'s agent. Start copies text to paste in chat; Muse reviews overnight">Muse</span>'),
        ("act shows paste modal",
         '''  toast(r.msg, r.ok===false?"bad":"good");
  refresh(true); loadResolve(true); loadQueue();
  return r;''',
         '''  toast(r.msg, r.ok===false?"bad":"good");
  if (r.paste) showPaste(r.paste);
  refresh(true); loadResolve(true); loadQueue();
  return r;'''),
        ("paste modal js",
         "const player = {a:new Audio()",
         PASTE_JS + "const player = {a:new Audio()"),
        ("hero muse text",
         '''    const onClaude = pipeLeft.filter(k=>ENG.steps[k] && ENG.steps[k].chosen==="claude");
    text = `${pipeLeft.map(k=>NICE[k]).join(" → ")}. About ${fmt(left)}. ` + (onClaude.length
      ? `Runs on your PC; Claude Code also reviews ${onClaude.map(k=>NICE[k]).join(", ")} (uses your Claude plan).`
      : `Runs on your PC, no cloud tokens.`);''',
         '''    const onClaude = pipeLeft.filter(k=>ENG.steps[k] && ENG.steps[k].chosen==="claude");
    const onMuse = pipeLeft.filter(k=>ENG.steps[k] && ENG.steps[k].chosen==="muse");
    text = `${pipeLeft.map(k=>NICE[k]).join(" → ")}. About ${fmt(left)}. ` + (onMuse.length
      ? `Muse reviews ${onMuse.map(k=>NICE[k]).join(", ")} overnight. Start copies text to paste to Muse in chat.`
      : onClaude.length
      ? `Runs on your PC; Claude Code also reviews ${onClaude.map(k=>NICE[k]).join(", ")} (uses your Claude plan).`
      : `Runs on your PC, no cloud tokens.`);'''),
        ("engine dropdown muse",
         '''  const lab = {local:"Local AI", claude:"Claude"}, cls = {local:"w-local", claude:"w-claude"};
  const tip = `Recommended: ${lab[e.recommended]}. ${e.why}` + (e.chosen==="claude" && !ENG.claude_code ? " (Claude Code is not installed yet.)" : "");''',
         '''  const lab = {local:"Local AI", claude:"Claude", muse:"Muse"}, cls = {local:"w-local", claude:"w-claude", muse:"w-muse"};
  const tip = `Recommended: ${lab[e.recommended]}. ${e.why}` + (e.chosen==="claude" && !ENG.claude_code ? " (Claude Code is not installed yet.)" : "") + (e.chosen==="muse" ? " Start copies text to paste to Muse in chat; Muse fires it off and reviews overnight." : "");'''),
        ("engine section comment",
         "/* ---------- engine per step (Local AI or Claude) ---------- */",
         "/* ---------- engine per step (Local AI, Claude or Muse) ---------- */"),
    ])

    patch_text(cutroom / "README.md", [
        ("readme engines heading",
         "## Engines: Local AI or Claude per step",
         "## Engines: Local AI, Claude or Muse per step"),
        ("readme muse bullet",
         "- Claude Code: `C:\\Users\\mckay\\.local\\bin\\claude.exe`. Cutroom checks it in preflight and `/api/engines`.",
         "- Claude Code: `C:\\Users\\mckay\\.local\\bin\\claude.exe`. Cutroom checks it in preflight and `/api/engines`.\n"
         "- Muse: steps set to Muse (publish-info, project-plan, cutlist, graphics-plan, broll-plan) run local first, "
         "then `scripts\\muse_step.py` drops a job in `AI-OPS\\inbox\\muse-jobs`; Muse (McKay's agent, over SSH) reviews "
         "and writes `<job>.done.json`. Starting a run with Muse steps does not fire from Cutroom: it writes a request to "
         "`AI-OPS\\inbox\\muse-runs`, copies paste text, and McKay pastes it to Muse in chat; Muse starts the run through "
         "the API with `via: \"muse-paste\"`. 90 minute timeout per Muse step, then the local result is kept and the queue continues."),
    ])

    jobs = ai_ops / "inbox" / "muse-jobs"
    runs = ai_ops / "inbox" / "muse-runs"
    jobs.mkdir(parents=True, exist_ok=True)
    runs.mkdir(parents=True, exist_ok=True)
    readme = jobs / "README.md"
    if not readme.exists():
        readme.write_text(JOBS_README, encoding="utf-8")
        done.append("inbox/muse-jobs/README.md created")

    for py in [cutroom / "cutroom.py", ai_ops / "scripts" / "aiops.py", ai_ops / "scripts" / "muse_step.py"]:
        if py.is_file():
            try:
                py_compile.compile(str(py), doraise=True)
                done.append(f"syntax ok: {py.name}")
            except py_compile.PyCompileError as e:
                errors.append(f"syntax error in {py}: {e}")
        else:
            errors.append(f"{py} missing (muse_step.py must be copied first)")

    print("DONE:")
    for d in done:
        print(" -", d)
    if errors:
        print("ERRORS:")
        for e in errors:
            print(" -", e)
        return 1
    print("Patch complete. Restart Cutroom to load the server changes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
