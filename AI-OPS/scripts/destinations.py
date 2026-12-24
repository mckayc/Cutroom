"""Per-destination instructions (2026-12-21).

One editable Markdown file per destination:
    AI-OPS/destinations/<destination>/instructions.md
Every AI step prompt gets three layers: the shared step playbook prompt,
then this destination layer, then the project notes (_ai/mckay-notes.md).
directions.compose() appends the last two, so every step script that calls
directions.apply() gets them. Cutroom edits the files through its
Destination instructions panel.
"""
import json, os, re, sys
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[1]
DESTINATIONS = ["GoTechGeek", "McKay C", "McKay C - Podcast", "TutorialGeek", "Other"]
ROOT = AI_OPS / "destinations"
COLORS = {"GoTechGeek": "#3b82f6", "McKay C": "#a855f7",
          "McKay C - Podcast": "#f59e0b", "TutorialGeek": "#22c55e", "Other": "#e5e7eb"}
_FULL = ["organize","transcribe","broll","aroll-eval","publish-info","project-plan","cutlist",
         "graphics-plan","graphics-approval","render-graphics","broll-plan","resolve-build",
         "claude-review","mckay-edit","export-project","export-video","transcribe-final",
         "publish-final","learn-edit","compare-edit"]
_REDUCED = ["organize","transcribe","publish-info","project-plan","cutlist","graphics-plan",
            "graphics-approval","render-graphics","resolve-build","mckay-edit","export-project",
            "export-video","transcribe-final","publish-final","learn-edit","compare-edit"]
DEFAULT_CONFIG = {
 "GoTechGeek": {"color": COLORS["GoTechGeek"], "steps": _FULL,
   "defaults": {"graphics_style": "glass", "orientation": "landscape", "engine": "local"}},
 "McKay C": {"color": COLORS["McKay C"], "steps": _REDUCED,
   "defaults": {"graphics_style": "editorial", "orientation": "landscape", "engine": "local"}},
 "McKay C - Podcast": {"color": COLORS["McKay C - Podcast"], "steps": _REDUCED,
   "defaults": {"graphics_style": "editorial", "orientation": "landscape", "engine": "local"}},
 "TutorialGeek": {"color": COLORS["TutorialGeek"], "steps": _REDUCED,
   "defaults": {"graphics_style": "showroom", "orientation": "landscape", "engine": "local"}},
 # Other: one-off projects. Full step list, no rules; McKay's written
 # project instructions are the primary direction (see layer_text).
 "Other": {"color": COLORS["Other"], "steps": _FULL,
   "defaults": {"graphics_style": "editorial", "orientation": "landscape", "engine": "local"}},
}

def config(destination):
    """Destination config from destinations/<dest>/steps.json, editable.
    Falls back to DEFAULT_CONFIG. Steps list is the destination pipeline."""
    dest = destination if destination in DESTINATIONS else DESTINATIONS[0]
    base = json.loads(json.dumps(DEFAULT_CONFIG[dest]))
    try:
        d = json.loads((ROOT / dest / "steps.json").read_text(encoding="utf-8-sig"))
        if isinstance(d.get("steps"), list) and d["steps"]:
            base["steps"] = [s for s in d["steps"] if isinstance(s, str)]
        if isinstance(d.get("defaults"), dict):
            base["defaults"].update(d["defaults"])
        if d.get("color"):
            base["color"] = d["color"]
    except (OSError, ValueError, AttributeError):
        pass
    return base

def steps(destination):
    return config(destination)["steps"]

def meta():
    return {d: config(d) for d in DESTINATIONS}



def instructions_path(destination):
    if destination not in DESTINATIONS:
        destination = DESTINATIONS[0]
    return ROOT / destination / "instructions.md"


def read(destination):
    try:
        return instructions_path(destination).read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    except OSError:
        return ""


def _roots(project=None):
    """Candidate project roots, work root first, then source root."""
    out = []
    for p in (project, os.environ.get("AIOPS_WORK_ROOT"), os.environ.get("AIOPS_SOURCE_ROOT"),
              os.environ.get("AIOPS_PROJECT")):
        if p and Path(p) not in out:
            out.append(Path(p))
    if not out:
        out = [Path(a) for a in sys.argv[1:] if not a.startswith("-") and (Path(a) / "_ai").is_dir()]
    extra = []
    for p in out:  # a "version N" work root shares the source project's destination
        if re.fullmatch(r"version \d+", p.name, re.I):
            extra.append(p.parent)
    return out + [p for p in extra if p not in out]


def destination_for(project=None):
    """The project's destination from _ai/video-style.json, GoTechGeek if unset."""
    for root in _roots(project):
        try:
            s = json.loads((root / "_ai" / "video-style.json").read_text(encoding="utf-8-sig")).get("style")
            if s in DESTINATIONS:
                return s
        except (OSError, ValueError, AttributeError):
            pass
    return DESTINATIONS[0]


def project_notes(project=None):
    for root in _roots(project):
        try:
            t = (root / "_ai" / "mckay-notes.md").read_text(encoding="utf-8").strip()
            if t:
                return t
        except OSError:
            pass
    return ""


def layer_text(project=None, destination=None):
    """Destination instructions plus project notes, labeled, for a prompt."""
    dest = destination if destination in DESTINATIONS else destination_for(project)
    parts = []
    if dest == "Other":
        # No destination rules for Other: McKay's written prompt for this
        # video is the primary direction and wins over everything else.
        notes = project_notes(project)
        if notes:
            parts.append("PRIMARY DIRECTION FOR THIS VIDEO (destination Other has no rules; "
                         "McKay wrote this prompt in Instructions for this video, "
                         "_ai/mckay-notes.md. It determines how this video is built and "
                         "wins over the shared step instructions above when they disagree):\n" + notes)
        text = read(dest)
        if text:
            parts.append("About destination Other:\n" + text)
        return "\n\n".join(parts)
    text = read(dest)
    if text:
        parts.append(f"Destination instructions for {dest} (McKay's standing instructions for this "
                     f"channel; they win over the shared step instructions above when they disagree):\n{text}")
    notes = project_notes(project)
    if notes:
        parts.append("Instructions for this video only (McKay's project notes, _ai/mckay-notes.md; "
                     "they win over everything above for this video):\n" + notes)
    return "\n\n".join(parts)


def append_layers(prompt, project=None, destination=None):
    layer = layer_text(project, destination)
    return prompt.rstrip("\n") + "\n\n" + layer if layer else prompt


def requirements(destination, prompt):
    """Rule-based step requirements from destinations/<dest>/default-rules.json.

    Each prompt entry may carry a "requirements" object, for example
    {"requires_product_file": true, "output_sections": [...]} for
    publish-info. Code reads this config instead of hardcoding a
    destination name, so McKay can change a requirement by editing the
    destination rules file. The matching visible default rule in the
    popup states the same requirement in plain words.
    Fallback keeps the old behavior: GoTechGeek requires a product
    file, other destinations do not.
    """
    dest = destination if destination in DESTINATIONS else DESTINATIONS[0]
    fallback = {"requires_product_file": dest == DESTINATIONS[0]}
    try:
        doc = json.loads((ROOT / dest / "default-rules.json").read_text(encoding="utf-8-sig"))
        req = doc.get("prompts", {}).get(prompt, {}).get("requirements")
        if isinstance(req, dict):
            out = dict(fallback)
            out.update(req)
            return out
    except (OSError, ValueError, AttributeError):
        pass
    return fallback


CUT_SETTINGS = {
 # Deterministic cut layer per destination (2026-12-22). Prompt rules alone
 # did not stop the silence/repeat layers on the podcast video.
 "GoTechGeek": {"max_pause": None, "silence_audit": 0.6, "when_unsure": None, "auto_repeats": True},
 "McKay C": {"max_pause": 0.7, "silence_audit": 0.7, "when_unsure": "keep", "auto_repeats": False},
 "McKay C - Podcast": {"max_pause": 1.0, "silence_audit": 1.0, "when_unsure": "keep", "auto_repeats": False},
 "TutorialGeek": {"max_pause": 0.7, "silence_audit": 0.7, "when_unsure": "keep", "auto_repeats": False},
 "Other": {"max_pause": 1.0, "silence_audit": 1.0, "when_unsure": "keep", "auto_repeats": False},
}

# Audio-level base cut per destination (2026-12-23). ffmpeg silencedetect at
# threshold_db for at least min_silence_s defines whole clips; pad_before_s and
# pad_after_s of the silence next to each clip stay with it. GoTechGeek values
# are McKay's ACEMAGIC test settings with the approved 0.20 s pad after. The
# podcast stays lighter (lower threshold, longer minimum silence), matching
# its light-cut settings above. The same values live in each destination
# default-rules.json under prompts.cutlist-intent.requirements.cut_settings,
# and a project can override them in _ai/cut-settings.json.
AUDIO_CUT_DEFAULTS = {
 "GoTechGeek": {"threshold_db": -25, "min_silence_s": 0.35, "pad_before_s": 0.12, "pad_after_s": 0.20},
 "McKay C": {"threshold_db": -28, "min_silence_s": 0.45, "pad_before_s": 0.12, "pad_after_s": 0.20},
 "McKay C - Podcast": {"threshold_db": -30, "min_silence_s": 0.5, "pad_before_s": 0.12, "pad_after_s": 0.20},
 "TutorialGeek": {"threshold_db": -28, "min_silence_s": 0.45, "pad_before_s": 0.12, "pad_after_s": 0.20},
 "Other": {"threshold_db": -25, "min_silence_s": 0.35, "pad_before_s": 0.12, "pad_after_s": 0.20},
}
AUDIO_CUT_RANGES = {"threshold_db": (-60, -10), "min_silence_s": (0.1, 2),
                    "pad_before_s": (0, 1), "pad_after_s": (0, 1)}


def validate_audio_cut_settings(settings, base=None):
    """Clean audio cut settings or raise ValueError naming the bad field.

    Only the four known fields are kept. Missing fields come from base when
    given, else they are an error. Booleans, text, NaN and infinity are
    rejected, and every value must sit inside AUDIO_CUT_RANGES.
    """
    if not isinstance(settings, dict):
        raise ValueError("settings must be an object")
    out = {}
    for key, (lo, hi) in AUDIO_CUT_RANGES.items():
        value = settings.get(key, (base or {}).get(key))
        if value is None:
            raise ValueError(f"{key} is missing")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{key} must be a number")
        value = float(value)
        if value != value or value in (float("inf"), float("-inf")) or not lo <= value <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}")
        out[key] = int(value) if key == "threshold_db" and value == int(value) else round(value, 3)
    return out


def audio_cut_settings(destination):
    """Destination default audio cut settings, from default-rules.json when
    it carries valid values, else AUDIO_CUT_DEFAULTS."""
    dest = destination if destination in DESTINATIONS else DESTINATIONS[0]
    base = dict(AUDIO_CUT_DEFAULTS[dest])
    req = requirements(dest, "cutlist-intent")
    stored = req.get("cut_settings") if isinstance(req, dict) else None
    if isinstance(stored, dict):
        try:
            return validate_audio_cut_settings(stored, base)
        except ValueError:
            pass
    return base


def effective_audio_cut_settings(project=None, destination=None):
    """Settings the cutlist step uses: the project override in
    _ai/cut-settings.json when present and valid, else the destination
    default. Returns (settings, defaults, destination, source) where source
    is "project" or "destination"."""
    dest = destination if destination in DESTINATIONS else destination_for(project)
    defaults = audio_cut_settings(dest)
    for root in _roots(project):
        try:
            stored = json.loads((root / "_ai" / "cut-settings.json").read_text(encoding="utf-8-sig"))
            if isinstance(stored, dict) and isinstance(stored.get("settings"), dict):
                stored = stored["settings"]
            return validate_audio_cut_settings(stored, defaults), defaults, dest, "project"
        except (OSError, ValueError, AttributeError):
            continue
    return dict(defaults), defaults, dest, "destination"

def cut_settings(destination):
    dest = destination if destination in DESTINATIONS else DESTINATIONS[0]
    out = dict(CUT_SETTINGS[dest])
    req = requirements(dest, "cutlist-intent")
    if isinstance(req.get("cut_settings"), dict):
        out.update(req["cut_settings"])
    out.update(audio_cut_settings(dest))
    return out

def publish_requirements(destination):
    """publish-info requirements with the simple output scope default."""
    req = requirements(destination, "publish-info")
    if "output_sections" not in req:
        req["output_sections"] = (["chapters", "titles", "thumbnail_text",
                                   "keywords", "fact_checks", "outline"]
                                  if req.get("requires_product_file") else
                                  ["chapters", "titles", "thumbnail_text"])
    return req
