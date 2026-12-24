#!/usr/bin/env python3
"""Turn McKay's project instructions (and his answers to questions) into a plan every script follows.

Input:  _ai/mckay-notes.md (Instructions box in Cutroom), answers in _ai/progress.json,
        the A-roll files, and where each "banana" placeholder is in each file.
Output: _ai/project-plan.json + _ai/project-plan.md
        aroll_order, banana_fill, never_cut, always_cut, broll_notes, graphics_notes, review_notes.
No instructions and no answers: writes the default plan without calling any AI.
Otherwise local Qwen translates the text to the fixed JSON shape (free); file names are checked,
anything it cannot map becomes a question for McKay instead of a guess.
If the cut list already exists, keep/cut rules are applied to it right away (no re-cut).

Usage: aiops.py project-plan <project>
"""
import json, os, re, subprocess, sys, urllib.request
from datetime import datetime
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(AI_OPS / "scripts"))
import assembly  # noqa: E402
import progress  # noqa: E402

# Version work roots: the project arg is the WORK root. Default version work root is the
# project root; version N>=2 work root is <project>/version N (holds _ai, Assets, Edit Log)
# and source footage stays at the SOURCE root: AIOPS_SOURCE_ROOT if set, else the parent of
# a "version N" work root that has A-Roll/B-Roll, else the work root itself.
def version_number(work):
    try:
        n = int(os.environ.get("AIOPS_VERSION") or 0)
    except ValueError:
        n = 0
    if n >= 1:
        return n
    m = re.fullmatch(r"version (\d+)", Path(work).name, re.I)
    return int(m.group(1)) if m else 1


def source_root(work):
    work = Path(work)
    env = os.environ.get("AIOPS_SOURCE_ROOT")
    if env:
        return Path(env)
    if re.fullmatch(r"version \d+", work.name, re.I) and ((work.parent / "A-Roll").is_dir() or (work.parent / "B-Roll").is_dir()):
        return work.parent
    return work


def resolve_source(work, rel):
    """A relative source path stored in an index/manifest (A-Roll/Review.mkv) against the source root."""
    p = Path(rel)
    if p.is_absolute():
        return p
    src = source_root(work) / p
    return src if src.exists() or not (Path(work) / p).exists() else Path(work) / p


def _local_prompt(name, default):
    """The prompt the local model gets, from playbooks/<playbook>/prompts/<name>.md (editable in
    Cutroom: Instructions on the step). Falls back to the built-in text if the file is missing."""
    import hashlib
    from pathlib import Path as _P
    f = _P(__file__).resolve().parents[1] / "prompts" / f"{name}.md"
    try:
        t = f.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n")
    except OSError:
        return default, ""
    try:  # McKay's rules from Cutroom "Direct the AI" (2026-12-17); default rules switched off are left out
        import sys as _sys
        _sys.path.insert(0, str(_P(__file__).resolve().parents[3] / "scripts")); import directions as _dir
        t = _dir.apply(name, t)
    except Exception as _e:  # noqa: BLE001
        print(f"Your rules were not added ({_e}); using the default instructions.")
    return t, ("" if t == default else "+" + hashlib.sha1(t.encode()).hexdigest()[:6])


PROMPT_VERSION = "project-plan-v1"
SYSTEM, _PV = _local_prompt("project-plan", SYSTEM_DEFAULT := """You turn a video editor's instructions into a JSON plan. Use ONLY these keys:
{"aroll_order": ["file names in the order they should play, only if the editor said an order"],
 "banana_fill": [{"in_file": "file that contains the banana placeholder", "banana_index": 0,
                  "insert_files": ["files that go into that placeholder, in order"]}],
 "never_cut": [{"file": "file name", "quote": "exact words to keep"}],
 "always_cut": [{"file": "file name", "quote": "exact words to remove"}],
 "broll_notes": "b-roll wishes, or empty", "graphics_notes": "graphics wishes, or empty",
 "review_notes": "anything else for the final review, or empty",
 "unclear": ["anything you could not map to these keys, in the editor's words"]}
Rules: use only file names from FILES. Ranges like "1-8" mean every numbered file in that range.
"The banana section" with one banana in the project means that one. Never invent instructions.
Leave a key empty when the editor did not mention it. Return only JSON.""")
PROMPT_VERSION += _PV


def _u(d):
    try:
        f = os.environ.get("AIOPS_USAGE_FILE")
        if f and d.get("usage"):
            with open(f, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"stage": os.environ.get("AIOPS_STAGE", ""), "in": d["usage"].get("prompt_tokens", 0),
                                     "out": d["usage"].get("completion_tokens", 0)}) + "\n")
    except Exception:
        pass
    return d


def bananas(project):
    out = []
    for t in sorted((project / "_ai" / "transcripts").rglob("*.json"), key=assembly.natural):
        d = json.loads(t.read_text(encoding="utf-8"))
        w = d.get("words", [])
        idx = [i for i, x in enumerate(w) if re.sub(r"[^a-z]", "", x["word"].lower()) == "banana"]
        groups = []
        for i in idx:
            if groups and i - groups[-1][-1] <= 3:
                groups[-1].append(i)
            else:
                groups.append([i])
        for n, g in enumerate(groups):
            before = " ".join(x["word"] for x in w[max(0, g[0] - 12):g[0]])
            after = " ".join(x["word"] for x in w[g[-1] + 1:g[-1] + 12])
            out.append({"file": Path(d["source_file"]).name, "banana_index": n, "time": round(w[g[0]]["start"], 1),
                        "context": f"...{before} [BANANA] {after}..."})
    return out


def files(project):
    a = source_root(project) / "A-Roll"   # source footage; transcripts/plan stay in the work root
    return sorted([p.name for p in a.rglob("*") if p.is_file() and p.suffix.lower() in {".mkv", ".mp4", ".mov"}],
                  key=assembly.natural) if a.is_dir() else []


def ask_llm(text):
    base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1")
    try:
        urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5)
    except Exception:
        subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "start"])
    payload = {"model": os.environ.get("AIOPS_LLM_MODEL", "qwen4"), "temperature": 0.0, "max_tokens": 2000,
               "chat_template_kwargs": {"enable_thinking": False},
               "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]}
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        out = _u(json.loads(r.read()))["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", out, re.S)
    return json.loads(m.group(0)) if m else {}


def _quarantine_stale(project, ai, notes, answers, exc):
    """A failed run must not leave the previous plan silently in force: move the old
    plan aside as .stale, write a loud FAILED plan in its place, and ask McKay."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    for name in ("project-plan.json", "project-plan.md"):
        old = ai / name
        if old.is_file():
            try:
                old.replace(ai / f"{old.stem}.stale-{stamp}{old.suffix}")
            except OSError as e:
                print(f"WARNING project-plan: could not move stale {old} aside ({e}).", file=sys.stderr)
    msg = (f"Project plan FAILED ({type(exc).__name__}: {exc}). The previous plan was moved aside "
           "as project-plan.stale-*.json and is no longer in force. Re-run project-plan; "
           "do not build from the stale plan.")
    plan = {"generated_at": datetime.now().isoformat(timespec="seconds"), "prompt_version": PROMPT_VERSION,
            "source": "FAILED, no plan in force", "aroll_order": [], "banana_fill": [], "never_cut": [],
            "always_cut": [], "broll_notes": "", "graphics_notes": "", "review_notes": "",
            "unclear": [msg], "notes_text": notes, "answers": answers}
    try:
        ai.mkdir(parents=True, exist_ok=True)
        (ai / "project-plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        (ai / "project-plan.md").write_text("# Project plan\n\nFAILED: " + msg + "\n", encoding="utf-8")
    except OSError as e:
        print(f"WARNING project-plan: could not write the FAILED plan ({e}); "
              "any project-plan.json present may be stale.", file=sys.stderr)
    try:
        progress.question(project, "Instructions: " + msg[:200])
    except Exception:
        pass
    print("ERROR project-plan: " + msg, file=sys.stderr)


def main():
    project = Path(sys.argv[1])
    try:
        return _main(project)
    except Exception as exc:  # noqa: BLE001
        ai = project / "_ai"
        notes = ""
        answers = {}
        try:
            notes = (ai / "mckay-notes.md").read_text(encoding="utf-8").strip() if (ai / "mckay-notes.md").is_file() else ""
            answers = progress.load(project).get("answers", {})
        except Exception:
            pass
        _quarantine_stale(project, ai, notes, answers, exc)
        return 1


def _main(project):
    ai = project / "_ai"
    notes = (ai / "mckay-notes.md").read_text(encoding="utf-8").strip() if (ai / "mckay-notes.md").is_file() else ""
    answers = progress.load(project).get("answers", {})
    fl, bn = files(project), bananas(project)
    plan = {"generated_at": datetime.now().isoformat(timespec="seconds"), "prompt_version": PROMPT_VERSION,
            "source": "default", "aroll_order": [], "banana_fill": [], "never_cut": [], "always_cut": [],
            "broll_notes": "", "graphics_notes": "", "review_notes": "", "unclear": [], "notes_text": notes,
            "answers": answers}
    standing = []
    try:  # McKay's standing custom rules count as instructions (2026-12-18), so they always apply
        import directions as _dir
        standing = _dir.mine_for(_dir.load(), "project-plan", source_root(project).name)
    except Exception:
        standing = []
    if notes or answers or standing:
        text = (f"FILES (A-roll, he named these): {', '.join(fl)}\n\nBANANA PLACEHOLDERS:\n" +
                ("\n".join(f"- {b['file']} banana_index {b['banana_index']} at {b['time']}s: {b['context']}" for b in bn) or "none") +
                f"\n\nINSTRUCTIONS FROM THE EDITOR:\n{notes or '(none for this project; apply his standing rules)'}\n\nANSWERS FROM THE EDITOR:\n" +
                ("\n".join(f"- Q: {q}\n  A: {a['answer']}" for q, a in answers.items()) or "(none)"))
        try:
            got = ask_llm(text)
        finally:  # always stop the LLM server, even when ask_llm fails
            try:
                subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "stop"])
            except Exception as e:  # noqa: BLE001
                print(f"WARNING project-plan: could not stop the LLM server ({e}).", file=sys.stderr)
        if not isinstance(got, dict) or not got:
            raise ValueError("local AI returned no usable JSON plan")
        plan["source"] = "local AI from McKay's instructions" if (notes or answers) else "local AI from McKay's standing rules"
        names = {n.lower(): n for n in fl} | {Path(n).stem.lower(): n for n in fl}
        fix = lambda x: names.get(Path(str(x)).name.lower()) or names.get(Path(str(x)).stem.lower())
        # aroll_order: unknown and duplicate entries become questions, never silent drops.
        seen_order = set()
        raw_order = got.get("aroll_order", []) or []
        if not isinstance(raw_order, list):
            plan["unclear"].append(f"aroll_order {raw_order!r} is not a list; ignored.")
            raw_order = []
        for x in raw_order:
            f = fix(x)
            if not f:
                plan["unclear"].append(f"aroll_order entry {x!r} matches no A-roll file; left out of the order.")
            elif f in seen_order:
                plan["unclear"].append(f"aroll_order lists {f} more than once; kept only the first occurrence.")
            else:
                seen_order.add(f)
                plan["aroll_order"].append(f)
        # banana_fill: validate host, banana_index bounds, and duplicate inserts.
        banana_counts = {}
        for b in bn:
            banana_counts[b["file"]] = banana_counts.get(b["file"], 0) + 1
        inserted_once = {}   # insert file -> (host, banana_index) that claimed it
        fills_by_key = {}
        raw_fills = got.get("banana_fill", []) or []
        if not isinstance(raw_fills, list):
            plan["unclear"].append(f"banana_fill {raw_fills!r} is not a list; ignored.")
            raw_fills = []
        for bf in raw_fills:
            if not isinstance(bf, dict):
                plan["unclear"].append(f"Banana fill entry {bf!r} is not an object; skipped.")
                continue
            host = fix(bf.get("in_file", ""))
            if not host:
                plan["unclear"].append(f"Could not place banana fill {bf}: in_file matches no A-roll file.")
                continue
            try:
                idx = int(bf.get("banana_index", 0))
            except (TypeError, ValueError):
                plan["unclear"].append(f"Banana fill for {host} has a non-numeric banana_index "
                                        f"{bf.get('banana_index')!r}; skipped.")
                continue
            count = banana_counts.get(host, 0)
            if not 0 <= idx < count:
                plan["unclear"].append(f"Banana fill for {host} asks for banana_index {idx}, but {host} has "
                                        f"{count} banana placeholder(s) (valid indices 0 to {count - 1}); skipped.")
                continue
            ins = []
            for x in bf.get("insert_files", []) or []:
                f = fix(x)
                if not f:
                    plan["unclear"].append(f"Banana fill insert {x!r} for {host} matches no A-roll file; skipped.")
                elif f == host:
                    plan["unclear"].append(f"Banana fill for {host} lists the host file itself as an insert; skipped.")
                elif f in inserted_once:
                    plan["unclear"].append(f"Insert file {f} is claimed more than once (first by "
                                            f"{inserted_once[f][0]} banana_index {inserted_once[f][1]}, again by "
                                            f"{host} banana_index {idx}); kept only the first placement.")
                else:
                    inserted_once[f] = (host, idx)
                    ins.append(f)
            if not ins:
                plan["unclear"].append(f"Banana fill for {host} banana_index {idx} has no usable insert files; skipped.")
                continue
            if (host, idx) in fills_by_key:
                plan["unclear"].append(f"Duplicate banana fill for {host} banana_index {idx}; "
                                        "merged its insert files into the first fill in order.")
                fills_by_key[(host, idx)]["insert_files"] += ins
            else:
                entry = {"in_file": host, "banana_index": idx, "insert_files": ins}
                fills_by_key[(host, idx)] = entry
                plan["banana_fill"].append(entry)
        # Deterministic banana rule (2026-12-23): the standing rule is review starts
        # and finishes, all other A-roll goes in the banana section. The local model
        # sometimes copies that rule into review_notes instead of applying it, leaving
        # banana_fill empty and the other A-roll appended after the review. When a
        # banana placeholder exists and no fill was planned, apply the rule in code.
        if bn and not plan["banana_fill"] and len(fl) > 1 \
                and "no banana" not in notes.lower():
            host = bn[0]["file"]
            inserts = [f for f in fl if f != host and f not in plan["aroll_order"]]
            if inserts and (not plan["aroll_order"] or host in plan["aroll_order"]):
                plan["banana_fill"].append(
                    {"in_file": host, "banana_index": bn[0]["banana_index"],
                     "insert_files": inserts})
                inserted_once.update({f: (host, bn[0]["banana_index"]) for f in inserts})
                if not plan["aroll_order"]:
                    plan["aroll_order"] = [host]
                print(f"Banana rule applied in code: {', '.join(inserts)} into "
                      f"{host} banana {bn[0]['banana_index'] + 1}.")
        # aroll_order completeness: every A-roll file must be accounted for, either in
        # aroll_order or as a banana insert. Anything else would silently fall back to
        # name order at the end, so name it as a question instead.
        if plan["aroll_order"]:
            accounted = set(plan["aroll_order"]) | set(inserted_once)
            # A file listed in both places plays only as an insert (assembly drops it from
            # the order); flag that instead of letting the order entry vanish silently.
            both = [f for f in plan["aroll_order"] if f in inserted_once]
            for f in both:
                plan["unclear"].append(f"{f} is in aroll_order and also a banana insert; it will play "
                                        "only inside the banana section, not in the main order.")
            missing = [f for f in fl if f not in accounted]
            if missing:
                plan["unclear"].append("aroll_order does not account for these A-roll files, so they would "
                                        "play after the ordered files in name order: " + ", ".join(missing) +
                                        ". Should they go in the order or into a banana section?")
        for key in ("never_cut", "always_cut"):
            for r in got.get(key, []) or []:
                f = fix(r.get("file", ""))
                if f and r.get("quote"):
                    plan[key].append({"file": f, "quote": r["quote"]})
                elif r.get("quote"):
                    plan["unclear"].append(f"{key}: no file for quote '{r.get('quote')}'")
        for key in ("broll_notes", "graphics_notes", "review_notes"):
            plan[key] = str(got.get(key) or "")
        plan["unclear"] += [str(u) for u in got.get("unclear", []) or []]
        for u in plan["unclear"]:
            progress.question(project, "Instructions: " + u[:200])
    (ai / "project-plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    md = ["# Project plan", "", f"From: {plan['source']}.", ""]
    if plan["aroll_order"]:
        md.append("A-roll order: " + ", ".join(plan["aroll_order"]))
    for bf in plan["banana_fill"]:
        md.append(f"Banana {bf['banana_index'] + 1} in {bf['in_file']} is filled with: {', '.join(bf['insert_files'])}")
    for r in plan["never_cut"]:
        md.append(f"Never cut in {r['file']}: \"{r['quote']}\"")
    for r in plan["always_cut"]:
        md.append(f"Always cut in {r['file']}: \"{r['quote']}\"")
    for k in ("broll_notes", "graphics_notes", "review_notes"):
        if plan[k]:
            md.append(f"{k.replace('_', ' ').capitalize()}: {plan[k]}")
    md += [f"Unclear: {u}" for u in plan["unclear"]]
    (ai / "project-plan.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    if (ai / "cut-list.json").is_file() and (plan["never_cut"] or plan["always_cut"]):
        sys.path.insert(0, str(AI_OPS / "playbooks" / "aroll-transcript" / "scripts"))
        import cutlist
        print(cutlist.apply_plan_rules(project))
    seq = assembly.build(project) if (ai / "cut-list.json").is_file() else []
    if seq:
        print(f"Timeline order: {len(seq)} pieces, {seq[-1]['tl_end']:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
