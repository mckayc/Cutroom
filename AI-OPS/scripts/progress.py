#!/usr/bin/env python3
"""Per-version progress log: _ai/progress.json (machine) + "Edit Log.md" (human),
both in the work root the caller passes: the project root for the Default
version, project/"version N" for Version N. So each version has its own
progress, Edit Log and timeline history, and the Default layout is unchanged.

Every pipeline step records who ran it, when, how long it took, its result, and its outputs.
The Markdown file shows the stage table, the next step, open blockers, and a short history,
so any AI or McKay can see where an edit stands and pick it up.

Used automatically by aiops.py around every pipeline command. Manual use:
  aiops.py log <project> <stage> <done|failed|running|skipped|waiting> [note] [--by NAME] [--seconds N]
  aiops.py log <project> note "<text>" [--by NAME]
  aiops.py log <project> tokens <running total> [what it covers] --by NAME   (agent's own token use)
"""
import json, os, sys
from datetime import datetime
from pathlib import Path

STAGES = [  # (key, label, who normally does it)
    ("organize", "Organize files into A-Roll / B-Roll / Assets", "script"),
    ("publish-info", "Publishing info: plan (titles, thumbnail text, keywords, outline; no chapters, no description intro)", "local AI"),
    ("transcribe", "Transcribe A-roll (VAD + faster-whisper)", "script"),
    ("project-plan", "Read McKay's instructions into a plan", "local AI"),
    ("broll", "Index B-roll (local Qwen vision)", "local AI"),
    ("aroll-eval", "Evaluate A-roll framing and free zones", "local AI"),
    ("cutlist", "Cut list", "local AI"),
    ("graphics-plan", "Graphics plan", "local AI"),
    ("graphics-approval", "McKay approves graphics plan", "McKay"),
    ("render-graphics", "Render graphics (PNG-in-MOV)", "script"),
    ("broll-plan", "B-roll plan (shot per sentence)", "local AI"),
    ("resolve-build", "Build Resolve timeline", "script"),
    ("claude-review", "Claude review and finishing touches", "Claude"),
    ("mckay-edit", "McKay's final edit", "McKay"),
    ("compare-edit", "Compare McKay's edit with the build, update rules", "script + Claude"),
    ("export-video", "Export video (MP4 H.264 of the open timeline, project root as Video Title - Rendered.mp4)", "script"),
    ("publish-final", "Publishing info: final (chapters, titles and thumbnail text from the exported video)", "local AI"),
    ("export-project", "Export project (.drp of the open Resolve project, into the project folder)", "script"),
]
LABEL = {k: l for k, l, _ in STAGES}


LOG_NAME = "Edit Log.md"  # human-readable log in the project folder root
AGENT = os.environ.get("AIOPS_AGENT", "")  # which AI agent ran the command (Claude, Muse, Unsloth...)


def _who(by):
    return f"{by} via {AGENT}" if AGENT and by not in (AGENT, "McKay") and AGENT not in by else by


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _paths(project):
    ai = Path(project) / "_ai"
    ai.mkdir(parents=True, exist_ok=True)
    return ai / "progress.json", Path(project) / LOG_NAME


def _version_of(project):
    """Version number for a work root, from _ai/version.json or the folder
    name ("version N"), else 1 (Default)."""
    try:
        data = json.loads((Path(project) / "_ai" / "version.json").read_text(encoding="utf-8"))
        if int(data.get("version") or 1) >= 1:
            return int(data["version"])
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    name = Path(project).name
    return int(name[8:]) if name.startswith("version ") and name[8:].isdigit() else 1


def load(project):
    pj, _ = _paths(project)
    if pj.is_file():
        return json.loads(pj.read_text(encoding="utf-8"))
    number = _version_of(project)
    source = Path(project).parent if number >= 2 else Path(project)
    return {"project": source.name, "version": number,
            "version_label": "Default" if number == 1 else f"Version {number}",
            "created": _now(), "stages": {}, "history": [], "blockers": []}


import threading as _threading
_SAVE_LOCK = _threading.Lock()


def _atomic_write(path, text):
    """Write to a temp file, then swap it in: a reader never sees half a file, and two writers can't mix their
    text (2026-12-18: two Cutroom threads saving at once left progress.json with two copies run together)."""
    import os, time as _t
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{_threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    for i in range(20):
        try:
            os.replace(tmp, path); return
        except PermissionError:   # Windows: another program has it open for a moment
            _t.sleep(0.05 * (i + 1))
    os.replace(tmp, path)


def save(project, data):
    pj, pm = _paths(project)
    number = _version_of(project)
    data["version"] = number
    data["version_label"] = "Default" if number == 1 else f"Version {number}"
    if number >= 2 and data.get("project") == Path(project).name:
        data["project"] = Path(project).parent.name
    data["updated"] = _now()
    with _SAVE_LOCK:
        _atomic_write(pj, json.dumps(data, indent=2))
        _atomic_write(pm, render(data))


def fmt_secs(s):
    if s is None:
        return ""
    s = int(round(s))
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h}h {m:02d}m" if h else (f"{m}m {s:02d}s" if m else f"{s}s")


def next_step(data):
    for k, label, who in STAGES:
        st = data["stages"].get(k, {}).get("status")
        if st not in ("done", "skipped"):
            return k, label, who, st
    return None, "Finished", "", "done"


def render(data):
    k, label, who, st = next_step(data)
    total = sum(v.get("seconds") or 0 for v in data["stages"].values())
    lin = sum(v.get("llm_in") or 0 for v in data["stages"].values())
    lout = sum(v.get("llm_out") or 0 for v in data["stages"].values())
    agents = data.get("agent_tokens", {})
    version_line = ""
    if int(data.get("version") or 1) >= 2:
        version_line = (f"**Version:** {data.get('version_label') or 'Version ' + str(data['version'])} "
                        f"(work folder \"version {data['version']}\", shared source footage).\n\n")
    out = [f"# Edit log: {data['project']}", "",
           "Written by AI-OPS after every step (machine copy: _ai/progress.json). "
           "Read the Next step line to see where to continue.", "",
           f"Updated {data.get('updated', '')}. Total recorded step time {fmt_secs(total)}.", "",
           f"**Tokens:** local AI (Qwen, free) {fmt_tok(lin + lout) or '0'} ({fmt_tok(lin) or '0'} in, {fmt_tok(lout) or '0'} out)"
           + "".join(f"; {k} {fmt_tok(t)} (agent-reported)" for k, t in agents.items()) + ".", "",
           version_line +
           (f"**Variety:** {data['variety'].get('level', 'medium')}, seed {data['variety'].get('seed')} "
            f"({data['variety'].get('source', '')}). Same seed reproduces the b-roll and graphics choices.\n\n"
            if isinstance(data.get("variety"), dict) and data["variety"].get("seed") else "") +
           f"**Next step:** {label}" + (f" ({who})" if who else "") +
           (f". Current status: {st}." if st else ".") +
           (f" Reason: {data['stages'].get(k, {}).get('note', '')}" if st == "failed" else ""), ""]
    now = data.get("now")
    if now:
        out += [f"**Running now:** {now['stage']} for {fmt_secs(now.get('elapsed'))} (pid {now.get('pid')}). "
                f"Last heartbeat {now.get('beat', '')[11:16]}; it updates every 20 s, so an older time means the run died. "
                f"Latest output: {now.get('last') or '(none yet)'}. Full output: {now.get('log')}", ""]
    if data.get("questions"):
        ans = data.get("answers", {})
        out += ["**Questions for McKay (the run continued with these assumptions; answer at the final step):**", ""] + \
               [f"- {q}" + (f"\n  - **McKay:** {ans[q]['answer']}" if q in ans else "") for q in data["questions"]] + [""]
    if data.get("blockers"):
        out += ["**Blockers:**", ""] + [f"- {b}" for b in data["blockers"]] + [""]
    out += ["| # | Stage | Status | By | Finished | Took | Local AI tokens | Running total | Notes |",
            "|---|---|---|---|---|---|---|---|---|"]
    run = 0
    for i, (key, lab, _) in enumerate(STAGES, 1):
        v = data["stages"].get(key, {})
        t = (v.get("llm_in") or 0) + (v.get("llm_out") or 0); run += t
        out.append(f"| {i} | {lab} | {v.get('status', 'not started')} | {v.get('by', '')} | "
                   f"{(v.get('ended') or '')[:16].replace('T', ' ')} | {fmt_secs(v.get('seconds'))} | "
                   f"{fmt_tok(t)} | {fmt_tok(run) if t else ''} | "
                   f"{(v.get('note') or '').replace('|', '/')[:120]} |")
    out += ["", "## History (newest first)", "",
            "Everything that happened on this video: runs and their settings, each step's result, every problem with "
            "its last log lines, and what McKay did in Cutroom. Full step output: _ai/logs/<step>.log.", ""]
    for h in reversed(data["history"][-400:]):
        out.append(f"- {h['time'][:16].replace('T', ' ')} {h['by']}: {h['text']}")
        if h.get("detail"):
            out += ["  ```"] + [f"  {l}" for l in h["detail"]] + ["  ```"]
    return "\n".join(out) + "\n"


def event(project, text, by="script", detail=None):
    """A history line for the Edit Log, optionally with a block of detail lines (log tail, plan, settings)."""
    by = _who(by)
    d = load(project)
    e = {"time": _now(), "by": by, "text": text}
    if detail:
        e["detail"] = [str(l)[:300] for l in detail][:40]
    d["history"].append(e)
    d["history"] = d["history"][-2000:]
    save(project, d)


def start(project, stage, by="script", note="", pid=None, log=None):
    by = _who(by)
    d = load(project)
    prev = {k: v for k, v in d["stages"].get(stage, {}).items()
            if k not in ("seconds", "llm_in", "llm_out", "llm_calls", "note", "ended")}
    d["stages"][stage] = {**prev, "status": "running", "by": by, "started": _now(), "ended": None, "note": note}
    d["now"] = {"stage": stage, "pid": pid, "log": log, "since": _now(), "last": "", "beat": _now(), "elapsed": 0}
    d["history"].append({"time": _now(), "by": by, "text": f"started {stage}" + (f": {note}" if note else "")})
    save(project, d)


def finish(project, stage, status="done", by="script", note="", outputs=None, seconds=None, llm=None, agent_tokens=None):
    by = _who(by)
    d = load(project)
    v = d["stages"].get(stage, {})
    if seconds is None and v.get("started"):
        seconds = (datetime.now() - datetime.fromisoformat(v["started"])).total_seconds()
    v.update({"status": status, "by": by, "ended": _now(), "seconds": seconds,
              "note": note or v.get("note", ""), "outputs": outputs or v.get("outputs", [])})
    d.pop("now", None)
    if llm:
        v["llm_in"], v["llm_out"], v["llm_calls"] = llm
    if agent_tokens:
        v["agent_tokens"] = agent_tokens
    d["stages"][stage] = v
    extra = (f", local AI {fmt_tok(llm[0] + llm[1])} tokens" if llm else "") + \
            (f", agent {fmt_tok(agent_tokens)} tokens" if agent_tokens else "")
    d["history"].append({"time": _now(), "by": by,
                         "text": f"{status} {stage} in {fmt_secs(seconds)}{extra}" + (f": {note}" if note else "")})
    save(project, d)


def fmt_tok(n):
    if not n:
        return ""
    return f"{n / 1e6:.2f}M" if n >= 1e6 else (f"{n / 1e3:.1f}k" if n >= 1e3 else str(int(n)))


def add_agent_tokens(project, tokens, by, text=""):
    """Agent reports its own (cloud or local) token use so far, as a running total."""
    d = load(project)
    d.setdefault("agent_tokens", {})[by] = tokens
    d["history"].append({"time": _now(), "by": by, "text": f"agent tokens so far: {fmt_tok(tokens)}" + (f" ({text})" if text else "")})
    save(project, d)


def heartbeat(project, stage, last, elapsed):
    d = load(project)
    if d.get("now", {}).get("stage") == stage:
        d["now"].update({"last": last, "beat": _now(), "elapsed": elapsed})
        save(project, d)


def question(project, text):
    """Something unclear that did not stop the run: the assumption made, for McKay at the final step."""
    d = load(project)
    q = d.setdefault("questions", [])
    if text not in q:
        q.append(text)
    save(project, d)


def answer(project, question_text, text, by="McKay"):
    """McKay's answer to a question; agents read these in Edit Log.md and _ai/mckay-answers.md."""
    d = load(project)
    d.setdefault("answers", {})[question_text] = {"answer": text, "time": _now(), "by": by}
    d["history"].append({"time": _now(), "by": by, "text": f"answered: {question_text[:60]} -> {text[:120]}"})
    save(project, d)
    lines = ["# McKay's answers", ""] + [f"- Q: {q}\n  A: {a['answer']} ({a['time'][:16]})" for q, a in d["answers"].items()]
    (Path(project) / "_ai" / "mckay-answers.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def blocker(project, text):
    d = load(project)
    if text not in d["blockers"]:
        d["blockers"].append(text)
    save(project, d)


def note(project, text, by="McKay"):
    d = load(project)
    d["history"].append({"time": _now(), "by": by, "text": text})
    save(project, d)


def cli(args):
    if len(args) < 3:
        print(__doc__)
        return 1
    by = "McKay"
    secs = None
    if "--by" in args:
        i = args.index("--by"); by = args[i + 1]; del args[i:i + 2]
    tokens = None
    if "--tokens" in args:
        i = args.index("--tokens"); tokens = int(float(args[i + 1])); del args[i:i + 2]
    if "--seconds" in args:
        i = args.index("--seconds"); secs = float(args[i + 1]); del args[i:i + 2]
    if "--version" in args:   # log into that version's work root, not the source root
        i = args.index("--version"); number = int(args[i + 1]); del args[i:i + 2]
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import versions as _versions
        if Path(args[0]).name != _versions.folder_name(number):
            args[0] = str(_versions.work_root(args[0], number))
    project, stage, rest = args[0], args[1], args[2:]
    if stage == "tokens" or (stage == "note" and tokens):
        add_agent_tokens(project, tokens or int(float(rest[0])), by, " ".join(rest[0 if tokens else 1:]))
    elif stage == "note":
        note(project, " ".join(rest), by)
    elif stage == "question":
        question(project, " ".join(rest))
    elif stage == "blocker":
        d = load(project); d["blockers"].append(" ".join(rest)); save(project, d)
    elif stage == "clear-blockers":
        d = load(project); d["blockers"] = []; save(project, d)
    else:
        status = rest[0] if rest else "done"
        finish(project, stage, status, by, " ".join(rest[1:]), seconds=secs)
    print(render(load(project)).split("## History")[0])
    return 0


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:]))
