"""McKay directs the AI (2026-12-17): default rules he can switch off, his own rules, and plain settings per step.

The prompt files in playbooks/*/prompts stay the DEFAULTS. Bullet rules under a "Rules:" style heading are listed as
default rules McKay can switch off or reword; every other line (the task, the JSON answer format) is locked so it
can't break. His own rules are added at the end of the prompt, and win over the defaults. Rules can apply to every
video or to one video only. Everything he changes lives in config/directions.json (defaults are never edited), so
"back to default" always works.

Used by the step scripts:   text = directions.apply("cutlist-intent", text)      (in _local_prompt)
                            directions.setting("cutlist", "repeats")
Used by Cutroom:            panel(step, project) / save(...) / add_rule(...)

Default rules are per destination (2026-12-21): destinations/<destination>/default-rules.json
holds each destination's locked task/format template, default rules with on/deleted/edited
state, and required rules, keyed by prompt. GoTechGeek was seeded verbatim from the shared
prompt files with McKay's current state, and its state is mirrored back to directions.json.
Other destinations never read or write GoTechGeek default state.
"""
import hashlib, json, os, re, sys, time
from pathlib import Path

# Fail-open (audit 2026-12-18): a corrupt directions.json must never silently drop McKay's
# custom rules. load() warns loudly, records a question for McKay when a project is known,
# uses defaults for that run only, and save_all() refuses to overwrite the corrupt file.
LAST_LOAD_ERROR = None
_WARNED = set()


def _warn_once(message):
    """Loud warning on stderr, plus a question for McKay in the project Edit Log when known.
    Once per distinct problem per process: load() is called many times in one step."""
    if message in _WARNED:
        return
    _WARNED.add(message)
    print(f"WARNING: {message}", file=sys.stderr, flush=True)
    try:
        pd = project_dir()
        if pd and (pd / "_ai").is_dir():
            sys.path.insert(0, str(AI_OPS / "scripts"))
            import progress
            progress.question(str(pd), message)
    except Exception as e:  # noqa: BLE001
        print(f"WARNING: could not record that warning as a question for McKay ({e}).",
              file=sys.stderr, flush=True)

AI_OPS = Path(__file__).resolve().parents[1]
FILE = AI_OPS / "config" / "directions.json"
PB = "playbooks/"
DESTINATIONS = ["GoTechGeek", "McKay C", "McKay C - Podcast", "TutorialGeek", "Other"]
SCOPES = list(DESTINATIONS)  # destination-as-mode: no All scope, every rule one destination


def rule_scope(rule):
    """Destination of a custom rule. Legacy All/unknown reads as GoTechGeek
    (where those rules were written) until migrated; imports map All to the
    viewed destination in save()."""
    s = (rule or {}).get("scope")
    return s if s in DESTINATIONS else DESTINATIONS[0]


# Default rules come from shared prompt files written for GoTechGeek product
# reviews. Product/b-roll/banana/spec default rules do not apply to other
# destinations: they are hidden in the popup and left out of the prompt.
_PRODUCT_DEFAULT = re.compile(
    r"\b(products?|b-roll|banana|specs?|specifications?|features?)\b", re.I)


def default_visible(text, destination):
    """True if a shared default rule applies to this destination."""
    if destination == "Other":
        return False   # Other has no rules; the written project prompt directs it
    if destination in (None, DESTINATIONS[0]):
        return True
    return not _PRODUCT_DEFAULT.search(text or "")


def _destination(project_path=None):
    try:
        import destinations as _dest
        return _dest.destination_for(project_path)
    except Exception:  # noqa: BLE001
        return DESTINATIONS[0]


# ---------- per-destination default rules ----------
_DR_CACHE = {}


def default_rules_path(destination):
    dest = destination if destination in DESTINATIONS else DESTINATIONS[0]
    return AI_OPS / "destinations" / dest / "default-rules.json"


def load_default_rules(destination):
    """Parsed default-rules.json for one destination, or None. Cached by mtime."""
    dest = destination if destination in DESTINATIONS else DESTINATIONS[0]
    f = default_rules_path(dest)
    try:
        stamp = f.stat().st_mtime_ns
    except OSError:
        return None
    hit = _DR_CACHE.get(dest)
    if hit and hit[0] == stamp:
        return json.loads(json.dumps(hit[1]))
    try:
        doc = json.loads(f.read_text(encoding="utf-8-sig"))
        if not isinstance(doc, dict) or not isinstance(doc.get("prompts"), dict):
            raise ValueError("not a default-rules object")
    except (OSError, ValueError) as e:
        _warn_once(f"{f} could not be read ({e}); shared default instructions are being used "
                   f"for {dest} instead. Fix or restore that file, then re-run the step.")
        return None
    _DR_CACHE[dest] = (stamp, doc)
    return json.loads(json.dumps(doc))


def save_default_rules(destination, doc):
    dest = destination if destination in DESTINATIONS else DESTINATIONS[0]
    f = default_rules_path(dest)
    f.parent.mkdir(parents=True, exist_ok=True)
    hist = AI_OPS / "logs" / "default-rules-history"; hist.mkdir(parents=True, exist_ok=True)
    if f.is_file():
        (hist / f"{dest}-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(
            f.read_text(encoding="utf-8"), encoding="utf-8")
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, f)
    _DR_CACHE.pop(dest, None)


def default_entry(destination, prompt):
    doc = load_default_rules(destination)
    if not doc:
        return None
    e = doc.get("prompts", {}).get(prompt)
    return e if isinstance(e, dict) and e.get("template") else None


def _rule_lines(entry, ids=None):
    out = []
    for r in entry.get("defaults", []):
        if ids is not None and r.get("id") not in ids:
            continue
        if r.get("deleted") or not r.get("on", True):
            continue
        t = str(r.get("text") or r.get("default") or "").strip()
        if t:
            out.append("- " + t.replace("\n", "\n  "))
    return out


def render_default_template(entry):
    """Locked template with this destination's active default and required rules."""
    text = str(entry.get("template") or "")
    def repl(m):
        ids = m.group(1).split(",") if m.group(1) else None
        lines = _rule_lines(entry, set(ids) if ids else None)
        return "\n".join(lines)
    text = re.sub(r"\{\{DEFAULT_RULES(?::([^}]+))?\}\}", repl, text)
    req = ["- " + str(t).strip().replace("\n", "\n  ")
           for t in entry.get("required", []) if str(t).strip()]
    text = text.replace("{{REQUIRED_RULES}}", "\n".join(req))
    # An empty rule section leaves no placeholder line behind.
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.rstrip("\n")

# prompt name -> (step, file)
PROMPTS = {
    "cutlist-intent": ("cutlist", PB + "aroll-transcript/prompts/cutlist-intent.md"),
    "broll-plan": ("broll-plan", PB + "broll-plan/prompts/broll-plan.md"),
    "graphics-plan": ("graphics-plan", PB + "video-prep/prompts/graphics-plan.md"),
    "broll-graphics": ("graphics-plan", PB + "video-prep/prompts/broll-graphics.md"),
    "graphics-topdown": ("graphics-plan", PB + "video-prep/prompts/graphics-topdown.md"),   # 2026-12-18: local vision callouts
    "aroll-eval": ("aroll-eval", PB + "aroll-transcript/prompts/aroll-eval.md"),
    "broll": ("broll", PB + "broll-index/prompts/broll.md"),
    "project-plan": ("project-plan", PB + "project-plan/prompts/project-plan.md"),
    "publish-info": ("publish-info", PB + "publishing/prompts/publish-info.md"),
}
PROMPT_LABEL = {"broll-graphics": "Fact cards on b-roll", "graphics-plan": "Graphics over the A-roll",
                "graphics-topdown": "Callouts, product labels and dimension lines on steady shots (local vision AI)"}

# Rules that used to live only in code, as plain settings. "style" = the old style-profile key it replaces.
SETTINGS = {
    "cutlist": [
        {"key": "repeats", "label": "When I say a phrase again right away", "type": "choice", "default": "retakes",
         "choices": [["retakes", "Cut the first take, keep the last (recommended)"],
                     ["stutters", "Cut only exact stutters, flag the rest for me"],
                     ["flag", "Never cut, only flag for me"]],
         "help": "\"I can use this to control. I can use this to control music.\" A sound effect said 3+ times "
                 "(\"pew pew pew\") is never cut."},
        {"key": "when_unsure", "label": "When a cut is uncertain", "type": "choice", "default": "cut",
         "choices": [["cut", "Cut it and leave a marker for me to check (recommended)"],
                     ["keep", "Keep the words and leave a marker"]],
         "help": "Uncertain: the AI marked it unsure, left words out without a reason, wants to cut a single word or a "
                 "full sentence you don't say again, or a phrase is repeated with other words between. Markers say \"Cut, check\"."},
        {"key": "max_pause", "label": "Longest pause left between words", "type": "number", "default": 0.45,
         "min": 0.2, "max": 1.5, "step": 0.05, "unit": "s", "style": "cut.max_pause"},
    ],
    "broll-plan": [
        {"key": "coverage", "label": "How much of the video is b-roll", "type": "number", "default": 85, "min": 20,
         "max": 95, "step": 5, "unit": "%", "style": "broll.coverage_percent"},
        {"key": "focus_files", "label": "A-roll files that are about what I do on camera", "type": "text",
         "default": "setup, set up, mic test, mic check, microphone test",
         "help": "File names containing any of these words (comma separated). A space also matches - or _."},
        {"key": "focus_broll", "label": "B-roll on those files", "type": "choice", "default": "cuts",
         "choices": [["cuts", "Only short shots to hide the jump cuts (recommended)"],
                     ["none", "None: show me the whole time"],
                     ["normal", "Treat them like the rest of the video"]]},
        {"key": "demo_cues", "label": "Stay on my face when I say \"let me show you\", \"you can hear\"...", "type": "choice",
         "default": "on", "choices": [["on", "Yes"], ["off", "No, b-roll as usual"]]},
        {"key": "variety", "label": "Variety between runs (b-roll and graphics choices)", "type": "choice",
         "default": "medium",
         "choices": [["off", "Off: same choices every run"],
                     ["low", "Low: shuffled catalog and different seconds of each shot"],
                     ["medium", "Medium: different good shots, rhythm and borderline graphics each run (recommended)"],
                     ["high", "High: stronger variety, avoids last run's shots"]],
         "help": "Only equivalent choices vary: which good b-roll shot, which seconds of it, slot rhythm, "
                 "borderline graphics. Cuts, disclosure, structure and facts never vary. The seed lives on "
                 "the main screen: same seed, same choices; press the dice for fresh choices."},
    ],
    "resolve-build": [
        {"key": "screencast", "label": "Phone screen recordings in a landscape video (tall video)", "type": "choice", "default": "left",
         "choices": [["left", "On the left, my A-roll shows on the right"], ["right", "On the right"],
                     ["center", "In the middle"]],
         "help": "Landscape timelines only. In a portrait/vertical video, tall b-roll is normal full-frame "
                 "footage and always stays centered. Orientation rule: a landscape video never uses portrait "
                 "footage and a portrait video never uses landscape footage, unless it is an app screencast "
                 "or McKay explicitly says so for that video."},
        {"key": "tags_single", "label": "Name tag at most this often in a one-product video", "type": "number",
         "default": 3, "min": 0, "max": 20, "step": 1, "unit": "times"},
        {"key": "versions", "label": "Each new build in Resolve", "type": "choice", "default": "new",
         "choices": [["new", "New timeline: Rendered, Rendered v2, v3... (compare side by side)"],
                     ["replace", "Replace it (the old one is renamed with the date)"]],
         "help": "Older builds are never deleted either way."},
    ],
    "graphics-plan": [
        {"key": "per_minute", "label": "Graphics per minute at most", "type": "number", "default": 1.7, "min": 0.5,
         "max": 4, "step": 0.1, "unit": "/min"},
        {"key": "topdown_max", "label": "Callout / label shots per video at most", "type": "number", "default": 4,
         "min": 0, "max": 15, "step": 1, "unit": "shots",
         "help": "Steady top-down or close shots that get callouts, product labels or a dimension line. 0 turns them off."},
        {"key": "topdown_min", "label": "Shortest steady shot that gets callouts", "type": "number", "default": 3.0,
         "min": 1.5, "max": 10, "step": 0.5, "unit": "s"},
        {"key": "cutouts", "label": "Product cutout picture on spec panels", "type": "choice", "default": "on",
         "choices": [["on", "Yes, cut the product out of a clean shot (local GPU)"], ["off", "No"]]},
    ],
}


def _now():
    return time.strftime("%Y-%m-%d %H:%M")


def _directions_error():
    """Error text if directions.json exists but cannot be used, else None. Missing is normal
    (no changes saved yet); corrupt or unreadable is not, and must be loud."""
    try:
        d = json.loads(FILE.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        return f"{FILE} could not be read ({e})"
    if not isinstance(d, dict):
        return f"{FILE} is not a JSON object"
    bad = [k for k in ("prompts", "settings", "project_settings")
           if k in d and not isinstance(d[k], dict)]
    if bad:
        return f"{FILE} has malformed section(s): {', '.join(bad)}"
    return None


def load():
    global LAST_LOAD_ERROR
    error = _directions_error()
    if error:
        LAST_LOAD_ERROR = error
        _warn_once(error + ". McKay's custom rules and settings are NOT being used for this "
                           "run; default instructions and settings are being used instead. "
                           "The file was left untouched. Fix or restore config/directions.json, "
                           "then re-run the step so his rules apply.")
        d = {}
    else:
        LAST_LOAD_ERROR = None
        try:
            d = json.loads(FILE.read_text(encoding="utf-8"))
        except FileNotFoundError:
            d = {}
        except (OSError, ValueError) as e:  # file changed between the check and this read
            LAST_LOAD_ERROR = f"{FILE} could not be read ({e})"
            _warn_once(LAST_LOAD_ERROR + ". McKay's custom rules and settings are NOT being "
                                         "used for this run; defaults are being used instead. "
                                         "Fix or restore config/directions.json, then re-run.")
            d = {}
    d.setdefault("prompts", {}); d.setdefault("settings", {}); d.setdefault("project_settings", {})
    try:
        _migrate(d)
    except Exception as e:  # noqa: BLE001
        LAST_LOAD_ERROR = f"{FILE} could not be applied ({e})"
        _warn_once(LAST_LOAD_ERROR + ". McKay's custom rules and settings are NOT being used "
                                     "for this run; defaults are being used instead. The file "
                                     "was left untouched. Fix or restore config/directions.json, "
                                     "then re-run the step so his rules apply.")
        d = {"prompts": {}, "settings": {}, "project_settings": {}}
    return d


def _migrate(d):
    """When a default rule changed or became Required, McKay's rewording of it would be lost: keep it as his own rule
    (unless it just repeats a locked line). Switched-off / deleted ids that no longer exist are dropped."""
    import difflib
    for name, cfg in d["prompts"].items():
        if name not in PROMPTS:
            continue
        blocks = parse(default_text(name)); valid = {b[1] for b in blocks if b[0] == "rule"}
        locked = [" ".join(b[1].lstrip("- ").split()).lower() for b in blocks if b[0] == "text" and b[1].strip()]
        for i, t in list((cfg.get("edits") or {}).items()):
            if i in valid:
                continue
            cfg["edits"].pop(i)
            tn = " ".join(t.split()).lower()
            if any(difflib.SequenceMatcher(None, tn, l).ratio() > 0.85 for l in locked):
                continue
            mine = cfg.setdefault("mine", [])
            if not any(" ".join(r.get("text", "").split()).lower() == tn for r in mine):
                mine.append({"id": "m" + hashlib.sha1(tn.encode()).hexdigest()[:6], "text": t.strip(), "on": True,
                             "project": "", "scope": DESTINATIONS[0], "source": "you", "added": _now()})
        for k in ("off", "deleted"):
            if cfg.get(k):
                cfg[k] = [i for i in cfg[k] if i in valid]


def save_all(d):
    error = _directions_error() or LAST_LOAD_ERROR
    if error:
        # Saving the empty fallback over a corrupt file would permanently drop custom rules.
        raise RuntimeError("WARNING: " + error + ". Not saving, so the file is left untouched "
                           "for repair. Fix or restore config/directions.json first.")
    FILE.parent.mkdir(parents=True, exist_ok=True)
    hist = AI_OPS / "logs" / "directions-history"; hist.mkdir(parents=True, exist_ok=True)
    if FILE.is_file():   # keep every earlier version (small file)
        (hist / f"directions-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(FILE.read_text(encoding="utf-8"), encoding="utf-8")
    tmp = FILE.with_suffix(".tmp"); tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, FILE)


# ---------- default rules from a prompt file ----------
HEAD = re.compile(r"^(rules|product rules|rules, in priority order|how mckay[^:]*)\s*:\s*$", re.I)


def rid(text):
    return "d" + hashlib.sha1(" ".join(text.split()).lower().encode()).hexdigest()[:6]


def parse(text):
    """Blocks in order: ("text", str) locked lines, ("rule", id, text) default rules."""
    blocks, in_rules, cur = [], False, None
    for ln in text.replace("\r\n", "\n").split("\n"):
        if HEAD.match(ln.strip()):
            in_rules = True; cur = None; blocks.append(["text", ln]); continue
        if in_rules and ln.startswith("- "):
            cur = ["rule", None, ln[2:]]; blocks.append(cur); continue
        if in_rules and cur is not None and ln.startswith((" ", "\t")) and ln.strip():
            cur[2] += "\n" + ln.strip(); continue
        in_rules = False   # any other line (or a blank one) ends the rules section
        cur = None
        blocks.append(["text", ln])
    for b in blocks:
        if b[0] == "rule":
            b[1] = rid(b[2])
    return blocks


def default_text(prompt):
    try:
        return (AI_OPS / PROMPTS[prompt][1]).read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n")
    except (OSError, KeyError):
        return ""


# ---------- which project is running ----------
def _source_name(path):
    """Video name for a project or work root path. A "version N" work folder
    belongs to the video named by its parent, so per-video rules keep
    matching the source project for every version."""
    p = Path(path)
    if re.fullmatch(r"version \d+", p.name):
        return p.parent.name
    return p.name


def project_name():
    if os.environ.get("AIOPS_PROJECT_NAME"):
        return os.environ["AIOPS_PROJECT_NAME"]
    # AIOPS_PROJECT and AIOPS_SOURCE_ROOT name the source project (aiops.py
    # sets both); the work root only identifies the version.
    p = os.environ.get("AIOPS_SOURCE_ROOT") or os.environ.get("AIOPS_PROJECT")
    if not p:
        p = next((a for a in sys.argv[1:] if not a.startswith("-") and (Path(a) / "_ai").is_dir()), "")
    return _source_name(p) if p else ""


def project_dir():
    """The work root: where _ai/directions-used.json and Edit Log questions
    belong. That is the version folder for version runs, the project root
    for the Default version."""
    p = os.environ.get("AIOPS_WORK_ROOT") or os.environ.get("AIOPS_PROJECT") or next((a for a in sys.argv[1:] if not a.startswith("-") and (Path(a) / "_ai").is_dir()), "")
    return Path(p) if p else None


# ---------- composing what the AI gets ----------
def mine_for(d, prompt, project, destination=None):
    """On rules for this project and destination only. No overlap: a rule
    belongs to exactly one destination, this-video rules included."""
    dest = destination if destination in DESTINATIONS else DESTINATIONS[0]
    if dest == "Other":
        return []   # no rules for Other; project instructions are the prompt
    out = []
    for r in d["prompts"].get(prompt, {}).get("mine", []):
        if not r.get("on", True) or not r.get("text", "").strip():
            continue
        if r.get("project") and r["project"] != project:
            continue
        if rule_scope(r) != dest:
            continue
        out.append(r)
    return out


def compose(prompt, text, project=None, d=None, project_path=None, destination=None):
    d = d or load(); project = project_name() if project is None else project
    cfg = d["prompts"].get(prompt, {})
    off, edits = set(cfg.get("off", [])) | set(cfg.get("deleted", [])), cfg.get("edits", {})
    dest = destination or _destination(project_path)
    entry = default_entry(dest, prompt)
    if entry is not None:
        res = render_default_template(entry)
    else:
        out = []
        for b in parse(text):
            if b[0] == "text":
                out.append(b[1])
            elif b[1] not in off and default_visible(b[2], dest):
                t = edits.get(b[1], b[2]).strip()
                out.append("- " + t.replace("\n", "\n  "))
        res = "\n".join(out).rstrip("\n")
    mine = mine_for(d, prompt, project, destination=dest)
    if mine:
        allv = [r for r in mine if not r.get("project")]; one = [r for r in mine if r.get("project")]
        res += ("\n\nMcKay's own rules (he wrote these himself; follow them exactly, and when one disagrees with a rule "
                "above, his rule wins):\n" + "\n".join("- " + " ".join(r["text"].split()) for r in allv))
        if one:
            res += ("\n" if allv else "") + "For this video only:\n" + "\n".join("- " + " ".join(r["text"].split()) for r in one)
        res = res.replace(":\n\nFor this", ":\nFor this")
    # Three layers (2026-12-21): shared step prompt above, then destination
    # instructions, then project notes. Every directions.apply() caller gets
    # them, so no step script can forget the destination layer.
    try:
        import destinations as _dest
        res = _dest.append_layers(res, project=project_path, destination=destination)
    except Exception as e:  # noqa: BLE001
        _warn_once(f"Destination instructions could not be added ({e}); the shared step "
                   f"instructions are being used without them.")
    return res


def apply(prompt, text):
    """Called by every step script on its prompt. Never fails: on any problem the default text is used."""
    if prompt == "cutlist":
        return text   # retired rules-mode prompt; his cutlist rules live on cutlist-intent
    if prompt not in PROMPTS:
        _warn_once(f"unknown directions prompt {prompt!r}; McKay's rules for it cannot apply, "
                   f"so the default instructions are being used unchanged. Check the prompt name.")
        return text
    try:
        d = load()
        res = compose(prompt, text, d=d)
        _snapshot(prompt, d, res != text)
        return res
    except Exception as e:  # noqa: BLE001
        _warn_once(f"Your rules for {prompt} could not be read ({e}); McKay's custom rules are "
                   f"NOT being used for this run and the default instructions are being used "
                   f"instead. Fix config/directions.json, then re-run the step.")
        return text


def setting(step, key, default=None):
    d = load(); proj = project_name()
    spec = next((s for s in SETTINGS.get(step, []) if s["key"] == key), None)
    v = d["project_settings"].get(proj, {}).get(step, {}).get(key)
    if v is None:
        v = d["settings"].get(step, {}).get(key)
    if v is None and spec and spec.get("style"):
        try:
            sys.path.insert(0, str(AI_OPS / "scripts")); import style as _st
            v = _st.get(spec["style"], None)
        except Exception:  # noqa: BLE001
            v = None
    if v is None:
        v = spec["default"] if spec else default
    if spec and spec["type"] == "number":
        try:
            v = float(v)
        except (TypeError, ValueError):
            v = spec["default"]
    return v


def _snapshot(prompt, d, changed):
    """What the AI was told this run: _ai/directions-used.json (Edit Log and Review can show it)."""
    pd = project_dir()
    if not pd or not (pd / "_ai").is_dir():
        return
    f = pd / "_ai" / "directions-used.json"
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    cfg = d["prompts"].get(prompt, {}); proj = project_name()
    step = PROMPTS.get(prompt, ("", ""))[0]
    entry = default_entry(_destination(pd), prompt)
    if entry is not None:
        defaults_off = [r.get("default", "") for r in entry.get("defaults", [])
                        if not r.get("on", True) and not r.get("deleted")]
        defaults_reworded = sum(1 for r in entry.get("defaults", [])
                                if str(r.get("text") or "") != str(r.get("default") or ""))
    else:
        defaults_off = [t for b in parse(default_text(prompt)) if b[0] == "rule" and b[1] in set(cfg.get("off", []))
                        for t in [b[2]]]
        defaults_reworded = len(cfg.get("edits", {}))
    doc[prompt] = {"time": _now(), "step": step, "changed_from_default": changed,
                   "defaults_off": defaults_off,
                   "defaults_reworded": defaults_reworded,
                   "your_rules": [r["text"] for r in mine_for(d, prompt, proj, destination=_destination(pd))],
                   "directions_error": LAST_LOAD_ERROR,
                   "settings": {s["key"]: setting(step, s["key"]) for s in SETTINGS.get(step, [])}}
    f.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")


# ---------- Cutroom panel ----------
def panel(step, project="", project_path=None, view_destination=None):
    d = load(); prompts = []
    destination = _destination(project_path) if project else DESTINATIONS[0]
    viewed = view_destination if view_destination in DESTINATIONS else destination
    for name, (st, rel) in PROMPTS.items():
        if st != step:
            continue
        cfg = d["prompts"].get(name, {}); text = default_text(name)
        entry = default_entry(viewed, name)
        if entry is not None:
            defaults = [{"id": r.get("id"), "text": r.get("text") or r.get("default", ""),
                         "default": r.get("default", ""), "on": bool(r.get("on", True)),
                         "edited": str(r.get("text") or "") != str(r.get("default") or "")}
                        for r in entry.get("defaults", []) if not r.get("deleted")]
            deleted = [{"id": r.get("id"), "text": r.get("default", "")}
                       for r in entry.get("defaults", []) if r.get("deleted")]
            locked = re.sub(r"\{\{(?:DEFAULT|REQUIRED)_RULES(?::[^}]+)?\}\}", "",
                            str(entry.get("template") or "")).strip()
            required = [str(t) for t in entry.get("required", [])]
            rel = f"destinations/{viewed}/default-rules.json"
        else:
            blocks = parse(text)
            gone = set(cfg.get("deleted", []))
            defaults = [{"id": b[1], "text": cfg.get("edits", {}).get(b[1], b[2]), "default": b[2],
                         "on": b[1] not in set(cfg.get("off", [])), "edited": b[1] in cfg.get("edits", {})}
                        for b in blocks if b[0] == "rule" and b[1] not in gone
                        and default_visible(b[2], viewed)]
            deleted = [{"id": b[1], "text": b[2]} for b in blocks if b[0] == "rule" and b[1] in gone
                       and default_visible(b[2], viewed)]
            locked = "\n".join(b[1] for b in blocks if b[0] == "text").strip()
            required, inreq = [], False
            for b in blocks:
                if b[0] != "text":
                    continue
                if b[1].startswith("Required"):
                    inreq = True; continue
                if inreq and b[1].startswith("- "):
                    required.append(b[1][2:])
                elif inreq and b[1].startswith("  ") and required:
                    required[-1] += " " + b[1].strip()
                elif inreq and b[1].strip():
                    inreq = False
        def _visible(r):
            if rule_scope(r) != viewed:
                return False
            if r.get("project") and (r["project"] != project or viewed != destination):
                return False
            return True
        mine = [] if viewed == "Other" else [{**r, "scope": rule_scope(r)} for r in cfg.get("mine", []) if _visible(r)]
        others = sum(1 for r in cfg.get("mine", []) if r.get("project") and r["project"] != project)
        other_dest = 0  # other destinations are never shown in this popup view
        prompts.append({"name": name, "label": PROMPT_LABEL.get(name, ""), "file": rel, "defaults": defaults,
                        "deleted": deleted, "required": required,
                        "locked": locked, "mine": mine, "other_videos": others, "other_destinations": other_dest,
                        "preview": compose(name, text, project, d, project_path=project_path, destination=viewed)})
    sets = []
    for s in SETTINGS.get(step, []):
        gv = d["settings"].get(step, {}).get(s["key"])
        pv = d["project_settings"].get(project, {}).get(step, {}).get(s["key"]) if project else None
        old = os.environ.get("AIOPS_PROJECT_NAME"); os.environ["AIOPS_PROJECT_NAME"] = project or "-"
        try:
            eff = setting(step, s["key"])
        finally:
            if old is None: os.environ.pop("AIOPS_PROJECT_NAME", None)
            else: os.environ["AIOPS_PROJECT_NAME"] = old
        sets.append({**s, "value": eff, "this_video": pv is not None, "changed": gv is not None or pv is not None})
    return {"step": step, "prompts": prompts, "settings": sets, "project": project,
            "destination": destination, "view_destination": viewed,
            "no_rules_note": ("Other has no rules. Write a prompt in Instructions for this video "
                              "(or the Destination instructions panel) saying what this video is, "
                              "its structure, cuts, graphics and publishing needs. That prompt "
                              "determines how the video is built.") if viewed == "Other" else "",
            "destinations": DESTINATIONS, "scopes": SCOPES,
            "directions_error": LAST_LOAD_ERROR}


def save(step, project, prompts=None, settings=None, destination=None):
    """prompts: {name: {"off": [...], "edits": {...}, "mine": [...]}} (mine: only this video's view is replaced:
    rules of other videos stay). settings: [{"key", "value" or None for default, "this_video": bool}]."""
    d = load()
    dest = destination if destination in DESTINATIONS else _destination()
    dr_doc = load_default_rules(dest)
    dr_changed = False
    for name, p in (prompts or {}).items():
        if name not in PROMPTS or PROMPTS[name][0] != step:
            continue
        cfg = d["prompts"].setdefault(name, {})
        valid = {b[1]: b[2] for b in parse(default_text(name)) if b[0] == "rule"}
        entry = (dr_doc or {}).get("prompts", {}).get(name) if dr_doc else None
        if entry is not None:
            # This destination's own default state, in its default-rules.json.
            off_ids, del_ids = set(p.get("off", [])), set(p.get("deleted", []))
            edits_in = p.get("edits") or {}
            for r in entry.get("defaults", []):
                r["on"] = r.get("id") not in off_ids
                r["deleted"] = r.get("id") in del_ids
                t = str(edits_in.get(r.get("id")) or "").strip()
                r["text"] = t if t and " ".join(t.split()) != " ".join(str(r.get("default") or "").split()) else r.get("default", "")
            dr_changed = True
            if dest == DESTINATIONS[0]:
                # Mirror GoTechGeek state to directions.json, where it lived before.
                cfg["off"] = sorted(i for i in off_ids if i in valid)
                cfg["deleted"] = sorted(i for i in del_ids if i in valid)
                cfg["edits"] = {i: t.strip() for i, t in edits_in.items()
                                if i in valid and t.strip()
                                and " ".join(t.split()) != " ".join(valid[i].split())}
        else:
            hidden = {i for i, t in valid.items() if not default_visible(t, dest)}
            cfg["off"] = sorted({i for i in p.get("off", []) if i in valid}
                                 | {i for i in cfg.get("off", []) if i in hidden})
            cfg["deleted"] = sorted({i for i in p.get("deleted", []) if i in valid}
                                     | {i for i in cfg.get("deleted", []) if i in hidden})
            cfg["edits"] = {**{i: t for i, t in (cfg.get("edits") or {}).items() if i in hidden},
                            **{i: t.strip() for i, t in (p.get("edits") or {}).items()
                               if i in valid and t.strip()
                               and " ".join(t.split()) != " ".join(valid[i].split())}}
        submitted_ids = {r.get("id") for r in p.get("mine", []) if r.get("id")}
        def _hidden(r):
            if rule_scope(r) != dest:
                return True
            if r.get("project") and r["project"] != project:
                return True
            return False
        # Rules the popup did not show (other videos, other destinations) stay untouched.
        keep_other = [{**r, "scope": rule_scope(r)} for r in cfg.get("mine", [])
                      if _hidden(r) and r.get("id") not in submitted_ids]
        mine = []
        for r in ([] if dest == "Other" else p.get("mine", [])):
            t = (r.get("text") or "").strip()
            if not t:
                continue
            mine.append({"id": r.get("id") or "m" + hashlib.sha1(f"{t}{time.time()}".encode()).hexdigest()[:6],
                         "text": t, "on": bool(r.get("on", True)), "project": project if r.get("this_video") or r.get("project") else "",
                         "scope": dest,  # viewed destination; legacy All imports land here
                         "source": r.get("source") or "you", "added": r.get("added") or _now(),
                         **({"copied_from": r["copied_from"]} if r.get("copied_from") else {})})
        cfg["mine"] = mine + keep_other
    for s in settings or []:
        spec = next((x for x in SETTINGS.get(step, []) if x["key"] == s.get("key")), None)
        if not spec:
            continue
        g = d["settings"].setdefault(step, {}); pp = d["project_settings"].setdefault(project, {}).setdefault(step, {}) if project else {}
        v = s.get("value")
        if spec["type"] == "number" and v is not None:
            v = max(spec["min"], min(spec["max"], float(v)))
        if spec["type"] == "choice" and v is not None and v not in [c[0] for c in spec["choices"]]:
            continue
        if s.get("this_video") and project:
            pp[spec["key"]] = v; continue
        if project:
            pp.pop(spec["key"], None)
        if v is None or v == spec["default"]:
            g.pop(spec["key"], None)
        else:
            g[spec["key"]] = v
    for k in [k for k, v in d["project_settings"].items() if not any(v.values())]:
        d["project_settings"].pop(k)
    if dr_changed and dr_doc is not None:
        save_default_rules(dest, dr_doc)
    save_all(d)
    return d


def add_rule(prompt, text, source="you", project="", off_default=None, scope=None):
    if scope == "Other":
        return {"id": "", "text": text.strip(), "on": False, "project": project,
                "scope": "Other", "source": source, "added": _now(),
                "note": "Other has no rules; put this in Instructions for this video instead."}
    d = load(); cfg = d["prompts"].setdefault(prompt, {})
    r = {"id": "m" + hashlib.sha1(f"{text}{time.time()}".encode()).hexdigest()[:6], "text": text.strip(), "on": True,
         "project": project, "scope": scope if scope in DESTINATIONS else DESTINATIONS[0],
         "source": source, "added": _now()}
    cfg.setdefault("mine", []).append(r)
    if off_default:
        dest = r["scope"]
        doc = load_default_rules(dest)
        entry = (doc or {}).get("prompts", {}).get(prompt) if doc else None
        if entry is not None:
            for rule in entry.get("defaults", []):
                if rule.get("id") == off_default:
                    rule["on"] = False; rule["off_by"] = source
            save_default_rules(dest, doc)
        if dest == DESTINATIONS[0]:
            cfg.setdefault("off", []); cfg.setdefault("off_by", {})
            if off_default not in cfg["off"]:
                cfg["off"].append(off_default); cfg["off_by"][off_default] = source
    save_all(d)
    return r


def remove_source(source):
    """Undo: take out every rule (and default switched off) that came from one Learn proposal."""
    d = load(); n = 0
    for cfg in d["prompts"].values():
        before = len(cfg.get("mine", []))
        cfg["mine"] = [r for r in cfg.get("mine", []) if r.get("source") != source]; n += before - len(cfg["mine"])
        for i, s in list((cfg.get("off_by") or {}).items()):
            if s == source:
                cfg["off"] = [x for x in cfg.get("off", []) if x != i]; cfg["off_by"].pop(i); n += 1
    for dest in DESTINATIONS:
        doc = load_default_rules(dest)
        if not doc:
            continue
        changed = False
        for entry in doc.get("prompts", {}).values():
            for rule in entry.get("defaults", []):
                if rule.get("off_by") == source:
                    rule["on"] = True; rule.pop("off_by", None); changed = True; n += 1
        if changed:
            save_default_rules(dest, doc)
    save_all(d)
    return n


def find_default(prompt, quote, destination=None):
    """Id of the default rule that contains this text (Learn names a rule to switch off by quoting it).
    Searches the given destination's defaults, GoTechGeek when none is given."""
    q = " ".join((quote or "").split()).lower()
    if len(q) < 12:
        return None
    entry = default_entry(destination or DESTINATIONS[0], prompt)
    if entry is not None:
        for r in entry.get("defaults", []):
            t = " ".join(str(r.get("default") or "").split()).lower()
            if q in t or t in q:
                return r.get("id")
        return None
    for b in parse(default_text(prompt)):
        if b[0] == "rule" and (q in " ".join(b[2].split()).lower() or " ".join(b[2].split()).lower() in q):
            return b[1]
    return None


if __name__ == "__main__":   # python directions.py cutlist-intent  -> print what the AI gets
    n = sys.argv[1] if len(sys.argv) > 1 else "cutlist-intent"
    print(compose(n, default_text(n), sys.argv[2] if len(sys.argv) > 2 else ""))
