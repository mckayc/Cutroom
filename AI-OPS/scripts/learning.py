"""Learning from McKay's reviews (2026-12-16): feedback library, examples, instruction files, AI calls.

Flow: Cutroom's Review page saves feedback rows (area cuts / broll / graphics) to learning/feedback.json, across
all projects. "Learn" (scripts/learn.py) sends the unapplied feedback plus the area's instruction files to Claude
Code (or the local AI) and gets back proposed instruction edits and examples. McKay approves each one; approved
examples go to learning/examples/<area>.jsonl and the steps put the 3-5 most relevant into their prompts
(examples_block). "Test" (scripts/learn_test.py) re-runs the step on finished projects in a sandbox and scores
how many of his corrections it now gets right; he keeps or undoes the change.
"""
import json, os, re, shutil, subprocess, time
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[1]
ROOT = AI_OPS / "learning"
FEEDBACK = ROOT / "feedback.json"
EXAMPLES = ROOT / "examples"
PROPOSALS = ROOT / "proposals"
NOW = lambda: time.strftime("%Y-%m-%d %H:%M:%S")

AREAS = {
    "cuts": {"label": "A-roll cuts", "steps": ["transcribe", "cutlist"],   # transcribe: a sandbox re-transcribes only if the settings changed
             "files": ["playbooks/aroll-transcript/prompts/cutlist-intent.md"]},
    "broll": {"label": "B-roll placement", "steps": ["broll-plan"],
              "files": ["playbooks/broll-plan/prompts/broll-plan.md"]},
    "graphics": {"label": "Graphics", "steps": ["graphics-plan", "broll-plan"],
                 "files": ["playbooks/video-prep/prompts/graphics-plan.md", "playbooks/video-prep/prompts/broll-graphics.md"]},
}
MAX_EXAMPLES = 5


# ---------- feedback ----------
def load_feedback():
    try:
        return json.loads(FEEDBACK.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_feedback(d):
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = FEEDBACK.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, FEEDBACK)


def fid(project, area, key):
    return f"{project}|{area}|{key}"


def upsert(project, area, rows):
    """rows: [{key, verdict good|bad|'' , chips, note, pieces, ai}]. Empty rows (no verdict, chips, note, marks) are removed."""
    d = load_feedback(); n = 0
    for r in rows:
        k = fid(project, area, r["key"])
        marks = [p for p in r.get("pieces") or [] if p.get("should")]
        if not (r.get("verdict") or r.get("chips") or (r.get("note") or "").strip() or marks):
            d.pop(k, None); continue
        old = d.get(k, {})
        changed = any(old.get(x) != r.get(x) for x in ("verdict", "chips", "note")) or old.get("pieces") != r.get("pieces")
        d[k] = {**old, "project": project, "area": area, "key": r["key"], "verdict": r.get("verdict", ""),
                "chips": r.get("chips") or [], "note": (r.get("note") or "").strip(), "pieces": r.get("pieces") or [],
                "ai": r.get("ai") or old.get("ai") or {}, "from_edit": bool(r.get("from_edit")),
                "updated": NOW(), "created": old.get("created") or NOW(),
                "applied": None if changed else old.get("applied")}
        n += 1
    save_feedback(d)
    return n


def project_feedback(project, area):
    return {v["key"]: v for v in load_feedback().values() if v.get("project") == project and v.get("area") == area}


def unapplied(area):
    return [v for v in load_feedback().values() if v.get("area") == area and not v.get("applied")]


# ---------- examples ----------
def load_examples(area):
    f = EXAMPLES / f"{area}.jsonl"
    out = []
    try:
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
    except OSError:
        pass
    return [e for e in out if not e.get("removed")]


def add_examples(area, exs, proposal_id):
    EXAMPLES.mkdir(parents=True, exist_ok=True)
    with open(EXAMPLES / f"{area}.jsonl", "a", encoding="utf-8") as fh:
        for e in exs:
            fh.write(json.dumps({**e, "proposal": proposal_id, "added": NOW()}, ensure_ascii=False) + "\n")


def remove_examples(area, proposal_id):
    f = EXAMPLES / f"{area}.jsonl"
    if not f.is_file():
        return
    keep = [l for l in f.read_text(encoding="utf-8").splitlines() if l.strip() and json.loads(l).get("proposal") != proposal_id]
    f.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")


_STOP = set("the a an and or but so to of in on it is i you that this with for be are was my me we they".split())


def _toks(t):
    return {w for w in re.findall(r"[a-z0-9']+", str(t).lower()) if w not in _STOP and len(w) > 2}


def examples_block(area, context="", k=MAX_EXAMPLES):
    """The k examples most like `context` (word overlap; newest first on ties), as text for a prompt. '' if none."""
    exs = load_examples(area)
    if not exs:
        return ""
    ct = _toks(context)
    scored = sorted(enumerate(exs), key=lambda ie: (-len(ct & _toks(" ".join(str(ie[1].get(x, "")) for x in ("input", "ai", "correct")))), -ie[0]))
    pick = [e for _, e in scored[:k]]
    lines = ["", "EXAMPLES FROM McKAY'S CORRECTIONS (follow what he wanted):"]
    for e in pick:
        lines.append(f"- Situation: {e.get('input', '')}\n  The AI did: {e.get('ai', '')}\n  McKay wants: {e.get('correct', '')}"
                     + (f"\n  Why: {e['why']}" if e.get("why") else ""))
    return "\n".join(lines)


# ---------- AI ----------
def claude_exe():
    for c in (shutil.which("claude"), Path.home() / ".local" / "bin" / "claude.exe", Path(os.environ.get("APPDATA", "")) / "npm" / "claude.cmd"):
        if c and Path(c).is_file():
            return str(c)
    return None


def ask(prompt, engine="claude", cwd=None, timeout=900):
    """Text answer from Claude Code (headless, no tools) or the local AI (llama-server)."""
    if engine == "claude":
        exe = claude_exe()
        if not exe:
            raise RuntimeError("Claude Code is not installed on this PC. Pick Local AI.")
        r = subprocess.run([exe, "-p", "--output-format", "json", "--max-turns", "2"],
                           input=prompt + "\n\nReply with the JSON only. Do not use any tools.", cwd=str(cwd or AI_OPS),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        try:
            return json.loads(r.stdout).get("result", "") or r.stderr
        except ValueError:
            return r.stdout or r.stderr
    import urllib.request
    base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1")
    try:
        urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5)
    except Exception:
        subprocess.call([os.sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "start"])
    payload = {"model": os.environ.get("AIOPS_LLM_MODEL", "qwen4"), "temperature": 0.2, "max_tokens": 6000,
               "chat_template_kwargs": {"enable_thinking": False}, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())["choices"][0]["message"]["content"]


def parse_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("no JSON in the answer: " + (text or "")[:300])
    try:
        return json.loads(m.group(0))
    except ValueError:
        return json.loads(re.sub(r",\s*([}\]])", r"\1", m.group(0)))


# ---------- apply / undo a proposal ----------
def _pfile(pid):
    return PROPOSALS / f"{pid}.json"


def load_proposal(pid):
    return json.loads(_pfile(pid).read_text(encoding="utf-8"))


def save_proposal(doc):
    PROPOSALS.mkdir(parents=True, exist_ok=True)
    _pfile(doc["id"]).write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")


def apply_proposal(pid, accept):
    """Apply the accepted changes (indices). Instruction files are backed up first; undo_proposal restores them."""
    doc = load_proposal(pid)
    if doc.get("status") != "proposed":
        raise ValueError(f"This proposal is {doc.get('status')}, not waiting for approval.")
    area, changes = doc["area"], doc.get("changes") or []
    acc = [changes[i] for i in sorted(set(int(i) for i in accept)) if 0 <= int(i) < len(changes)]
    bdir = PROPOSALS / f"{pid}.backup"
    for c in acc:
        if c["type"] == "edit":
            src = AI_OPS / c["file"]; dst = bdir / c["file"]
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)
            text = src.read_text(encoding="utf-8")
            if c.get("find") and c["find"] in text:
                text = text.replace(c["find"], c["replace"], 1)
            elif not c.get("find"):
                text = text.rstrip("\n") + "\n" + c["replace"].strip("\n") + "\n"
            else:
                c["skipped"] = "the text to replace was no longer in the file"; continue
            src.write_text(text, encoding="utf-8"); c["applied"] = True
    for c in acc:
        if c["type"] == "rule":   # 2026-12-17: Learn adds to McKay's own rule list (Direct the AI), never edits the defaults
            import directions as _dir
            _dir.add_rule(c["prompt"], c["rule"], source=f"Learn {pid}", off_default=c.get("turn_off_id") or None)
            c["applied"] = True
    exs = [c for c in acc if c["type"] == "example"]
    add_examples(area, [{k: c.get(k, "") for k in ("input", "ai", "correct", "why")} for c in exs], pid)
    for c in exs:
        c["applied"] = True
    ids = {i for c in acc for i in c.get("feedback_ids") or []} | set(doc.get("no_change") or [])
    fb = load_feedback()
    for i in ids:
        if i in fb:
            fb[i]["applied"] = pid
    save_feedback(fb)
    doc.update(status="applied", applied=NOW(), accepted=sorted(set(int(i) for i in accept)))
    save_proposal(doc)
    return sum(1 for c in acc if c.get("applied"))


def undo_proposal(pid):
    doc = load_proposal(pid)
    bdir = PROPOSALS / f"{pid}.backup"
    if bdir.is_dir():
        for f in bdir.rglob("*"):
            if f.is_file():
                shutil.copy2(f, AI_OPS / f.relative_to(bdir))
    remove_examples(doc["area"], pid)
    try:
        import directions as _dir; _dir.remove_source(f"Learn {pid}")
    except Exception:  # noqa: BLE001
        pass
    fb = load_feedback()
    for v in fb.values():
        if v.get("applied") == pid:
            v["applied"] = None
    save_feedback(fb)
    doc.update(status="undone", undone=NOW())
    save_proposal(doc)
