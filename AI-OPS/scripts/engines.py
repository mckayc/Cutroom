"""Engine per step (local, claude or muse). Defaults in config/engines.json, McKay's picks in
config/engine-choices.json. A version can pin its own picks in
<work root>/_ai/engine-choices.json: when that file is present (work root from
the caller or env AIOPS_WORK_ROOT) it wins over the global picks, so each edit
version keeps the engines it was created with.

Fail-open (audit 2026-12-18): every lookup logs the requested engine and the actual engine.
An unknown step, an invalid saved choice, or an unreadable choices/defaults file is a loud
WARNING on stderr, never a silent fall back to local. Script-only pipeline steps have no engine
choice by design, so they log requested=local actual=local without a warning.
"""
import json
import os
import sys
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[1]
DEF = AI_OPS / "config" / "engines.json"
if not DEF.is_file() and (AI_OPS / "engines.json").is_file():
    DEF = AI_OPS / "engines.json"   # flattened local copy layout
CHO = AI_OPS / "config" / "engine-choices.json"

# Pipeline steps that are plain scripts (see aiops.PIPELINE): local is correct, not a fallback.
SCRIPT_ONLY = {
    "organize", "transcribe", "verify-cutlist", "render-graphics", "resolve-build",
    "compare-edit", "export-video", "export-project", "publish-final",
    "graphics-approval", "claude-review", "mckay-edit",
}

_warned = set()


def _warn(message):
    """Loud, but once per distinct problem per process (table() and fingerprint look up many steps)."""
    if message in _warned:
        return
    _warned.add(message)
    print(f"WARNING: {message}", file=sys.stderr, flush=True)


def defaults():
    return json.loads(DEF.read_text(encoding="utf-8"))["steps"]


def choices_path(work_root=None):
    """The picks file that applies: a version's own _ai/engine-choices.json
    when the work root is known and the file is present, else the global
    config/engine-choices.json."""
    root = work_root or os.environ.get("AIOPS_WORK_ROOT")
    if root:
        per_version = Path(root) / "_ai" / "engine-choices.json"
        if per_version.is_file():
            return per_version
    return CHO


def _read_choices(path=None):
    """(choices dict, error text or None). A missing file is normal: no picks saved yet."""
    path = Path(path) if path else CHO
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, None
    except (OSError, ValueError) as e:
        return {}, f"engine choices file {path} could not be read ({e})"
    if not isinstance(data, dict):
        return {}, f"engine choices file {path} is not a JSON object"
    return data, None


def choices(work_root=None):
    data, error = _read_choices(choices_path(work_root))
    if error:
        _warn(error + ". McKay's saved engine picks are NOT being used; recommended defaults "
                      "are being used instead. Fix or restore that file.")
    return data


def resolve(step, announce=True, work_root=None):
    """{step, requested, actual, source, warning} for one step, logging requested vs actual."""
    requested, actual, source, warning = "local", "local", "script only, no engine choice", None
    try:
        spec = defaults().get(step)
    except Exception as e:  # noqa: BLE001
        spec = None
        source = "engine defaults unreadable"
        warning = (f"engine defaults {DEF} could not be read ({e}); step {step!r} will run "
                   f"locally. Fix that file if another engine was wanted.")
    if spec is not None and not isinstance(spec, dict):
        warning = (f"engine setting for step {step!r} in {DEF} is malformed; it will run "
                   f"locally. Fix that file if another engine was wanted.")
        spec = None
        source = "malformed engine setting"
    if isinstance(spec, dict):
        options = spec.get("options") or []
        recommended = spec.get("recommended") or "local"
        saved = choices(work_root)
        requested = saved.get(step, recommended)
        source = "McKay's saved choice" if step in saved else "recommended default"
        if requested in options:
            actual = requested
        else:
            actual = recommended if recommended in options else "local"
            source += ", invalid choice replaced"
            warning = (f"invalid engine choice for step {step!r}: requested {requested!r}, "
                       f"allowed {options!r}; using {actual!r} instead. Fix "
                       f"{choices_path(work_root)} or pick the engine again in Cutroom.")
    elif warning is None:
        saved = choices(work_root)
        requested = saved.get(step, "local")
        if step in SCRIPT_ONLY:
            if step in saved and saved[step] != "local":
                warning = (f"engine choice for script-only step {step!r} is {saved[step]!r}, "
                           f"but this step has no engine choice; it will run locally. "
                           f"Remove that pick from {choices_path(work_root)}.")
        else:
            source = "unknown step"
            warning = (f"unknown step {step!r} has no engine setting in config/engines.json; "
                       f"it will run locally. Check the step name for a typo.")
    info = {"step": step, "requested": requested, "actual": actual, "source": source,
            "warning": warning}
    if warning:
        _warn(warning)
    if announce:
        print(f"Engine {step}: requested={requested!r} actual={actual!r} ({source})",
              file=sys.stderr, flush=True)
    return info


def engine(step, work_root=None):
    return resolve(step, work_root=work_root)["actual"]


def set_engine(step, value, work_root=None):
    """Save one pick. With an explicit work_root the pick is pinned to that
    version (_ai/engine-choices.json, created if needed); without one it goes
    to whichever file currently applies (per-version file if present, else
    the global picks)."""
    d = defaults().get(step)
    if not d or value not in d["options"]:
        raise ValueError(f"{step} can't use {value}")
    if work_root:
        path = Path(work_root) / "_ai" / "engine-choices.json"
        path.parent.mkdir(parents=True, exist_ok=True)
    else:
        path = choices_path()
    c, error = _read_choices(path)
    if error:
        # Never overwrite a corrupt choices file with a near-empty one: that would drop picks.
        raise ValueError(error + ". Not saving, so the file is left untouched for repair.")
    if value == d["recommended"]:
        c.pop(step, None)          # same as the default: nothing to remember
    else:
        c[step] = value
    path.write_text(json.dumps(c, indent=2), encoding="utf-8")


def reset(work_root=None):
    path = Path(work_root) / "_ai" / "engine-choices.json" if work_root else choices_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}\n", encoding="utf-8")


def table(work_root=None):
    c = choices(work_root)
    out = {}
    for k, v in defaults().items():
        info = resolve(k, announce=False, work_root=work_root)
        out[k] = {**v, "chosen": info["actual"], "requested": info["requested"],
                  "actual": info["actual"], "custom": k in c, "warning": info["warning"]}
    return out
