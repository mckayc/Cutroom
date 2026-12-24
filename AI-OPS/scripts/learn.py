"""Learn from McKay's review feedback: propose instruction edits and examples for one area (2026-12-16).

Usage: python learn.py <area cuts|broll|graphics> <id> [--engine claude|local]
Writes learning/proposals/<id>.json (status, steps, changes). Nothing is changed until McKay approves in Cutroom
(apply/undo/test live in learn_apply.py and learn_test.py).
"""
import json, re, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learning as L  # noqa: E402

PROMPT = """You improve the instructions a small local AI model follows when it edits McKay's YouTube product
review videos (channel GoTechGeek). Area: {label}.

McKay reviewed the AI's work and left the FEEDBACK below (verdict good/bad, reason chips, his notes; "AI" shows what
the AI did and why). For cuts, "marked_pieces" are exact words with "should": "keep" (the AI cut them, he wants them
back), "cut" (the AI kept them, he wants them out) or "ok" (the AI cut them and was right). When one AI cut has both
"keep" and "ok" words, the AI was partly right: learn where the cut should have started or ended. Turn it into the smallest set of changes that would make the AI do what he wants next time.

Two kinds of change:
1. "examples": concrete before/after cases. Small models follow examples better than rules, so prefer these for
   specific mistakes. Each: {{"input": "the situation, short, with the real words", "ai": "what the AI did",
   "correct": "what McKay wants", "why": "his reason, short", "feedback_ids": ["..."]}}
2. "rules": a new rule for McKay's own rule list of that step (he sees every rule in Cutroom and can switch it off),
   only for a pattern that shows up more than once or a clear general rule. Each: {{"file": "one of the files below",
   "rule": "one short rule in plain words", "turn_off": "if it replaces a default rule (a line starting with '- '
   in the file): copy that rule's words exactly, else empty", "why": "which feedback and why", "feedback_ids": ["..."]}}
   Few and short: one clear sentence each. Never turn off a rule McKay's feedback does not contradict.
Also mark feedback that needs no change ("ok": AI was right / already covered) in "no_change": ["feedback_id", ...].

Reply with JSON only:
{{"summary": "2-3 sentences for McKay: what you learned", "examples": [...], "rules": [...], "no_change": [...]}}

INSTRUCTION FILES:
{files}

CURRENT EXAMPLES (already used, don't repeat):
{examples}

FEEDBACK:
{feedback}
"""


def build_prompt(area):
    """(prompt text, feedback rows) for all new feedback of one area."""
    cfg = L.AREAS[area]
    fb = L.unapplied(area)
    import directions as _dir   # show what the AI really gets: defaults left on + McKay's own rules
    by_file = {rel: n for n, (_, rel) in _dir.PROMPTS.items()}
    files = "\n\n".join(f"=== {f} ===\n" + (_dir.compose(by_file[f], _dir.default_text(by_file[f]), "") if f in by_file
                                             else (L.AI_OPS / f).read_text(encoding="utf-8")) for f in cfg["files"])
    exs = "\n".join(json.dumps(e, ensure_ascii=False) for e in L.load_examples(area)[-30:]) or "(none yet)"
    rows = "\n".join(json.dumps({"id": L.fid(v["project"], area, v["key"]), "project": v["project"][13:],
                                 "verdict": v.get("verdict"), "chips": v.get("chips"), "note": v.get("note"),
                                 "marked_pieces": [p for p in v.get("pieces") or [] if p.get("should")],
                                 "ai": v.get("ai"), "from_his_edit": v.get("from_edit")}, ensure_ascii=False) for v in fb)
    import destinations as _dest
    dest_files = "\n\n".join(f"=== destinations/{d}/instructions.md ===\n" + _dest.read(d)
                               for d in _dest.DESTINATIONS)
    return PROMPT.format(label=cfg["label"], files=files + "\n\nDESTINATION INSTRUCTIONS "
                         "(standing per-channel instructions; do not propose rules that contradict "
                         "them, and say so if feedback belongs in a destination file instead):\n" + dest_files,
                         examples=exs, feedback=rows), fb


def changes_from(area, ans):
    """Checked changes from an answer: examples, and edits whose 'find' text really is in the file."""
    cfg = L.AREAS[area]; changes = []
    for e in ans.get("examples") or []:
        if e.get("input") and e.get("correct"):
            changes.append({"type": "example", **{k: e.get(k, "") for k in ("input", "ai", "correct", "why")},
                            "feedback_ids": e.get("feedback_ids") or []})
    import directions as _dir
    by_file = {rel: n for n, (_, rel) in _dir.PROMPTS.items()}
    for e in ans.get("rules") or []:
        f = str(e.get("file", "")).replace("\\", "/")
        if f not in cfg["files"] or f not in by_file or not str(e.get("rule", "")).strip():
            continue
        off = _dir.find_default(by_file[f], e.get("turn_off") or "")
        changes.append({"type": "rule", "file": f, "prompt": by_file[f], "rule": e["rule"].strip(),
                        "turn_off": e.get("turn_off", "") if off else "", "turn_off_id": off or "",
                        "why": e.get("why", ""), "feedback_ids": e.get("feedback_ids") or []})
    for e in ans.get("edits") or []:
        f = str(e.get("file", "")).replace("\\", "/")
        if f not in cfg["files"] or not e.get("replace"):
            continue
        find = e.get("find") or ""
        if find and find not in (L.AI_OPS / f).read_text(encoding="utf-8"):
            continue          # misquoted the file: drop rather than guess
        changes.append({"type": "edit", "file": f, "find": find, "replace": e["replace"], "why": e.get("why", ""),
                        "feedback_ids": e.get("feedback_ids") or []})
    return changes


AUTH_HELP = ("Claude Code on this PC is signed out (its login expired). Open a terminal (PowerShell) and run: "
             "claude auth login, sign in, then press Learn again. Or pick 'Copy for Claude chat' or Local AI.")


def main():
    area, pid = sys.argv[1], sys.argv[2]
    engine = sys.argv[sys.argv.index("--engine") + 1] if "--engine" in sys.argv else "claude"
    pf = L.PROPOSALS / f"{pid}.json"
    doc = json.loads(pf.read_text(encoding="utf-8"))

    def step(t, status="running", **kw):
        doc.setdefault("steps", []).append({"time": time.strftime("%H:%M:%S"), "text": t})
        doc.update(status=status, **kw); pf.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8"); print(t, flush=True)

    try:
        prompt, fb = build_prompt(area)
        if not fb:
            step("No new feedback for this area. Review some items first.", "done", changes=[]); return 0
        step(f"Reading {len(fb)} feedback rows with {'Claude (Claude Code on this PC)' if engine == 'claude' else 'the local AI'}")
        text = L.ask(prompt, engine)
        if engine == "claude" and re.search(r"Failed to authenticate|auth login|not logged in|Invalid API key", text or "", re.I):
            step(AUTH_HELP, "failed", error="claude-auth"); return 1
        ans = L.parse_json(text)
        changes = changes_from(area, ans)
        step(f"Proposed {sum(c['type'] == 'example' for c in changes)} examples and "
             f"{sum(c['type'] == 'edit' for c in changes)} instruction changes. Review them and apply what you agree with.",
             "proposed", changes=changes, summary=ans.get("summary", ""), no_change=ans.get("no_change") or [],
             feedback_ids=[L.fid(v["project"], area, v["key"]) for v in fb])
        return 0
    except Exception as e:
        step(f"Stopped: {e}", "failed", error=str(e)); return 1


if __name__ == "__main__":
    sys.exit(main())
