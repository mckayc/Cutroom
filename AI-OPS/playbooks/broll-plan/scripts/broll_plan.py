#!/usr/bin/env python3
"""B-roll plan: the local AI proposes a b-roll shot for each line McKay says.

Inputs: _ai/cut-list.json (the edit), _ai/transcripts/*.json (words), _ai/broll-index.json,
_ai/products/*.md (product names for name tags).
Layers:
  1. Deterministic: map kept words onto the final timeline, group them into lines (2.5-8 s).
  2. Local LLM (text only, from the index descriptions): pick a segment per line, or "face"
     (disclosure, opinions, jokes, the last line). Opening hero shots are scored from the index.
  3. Deterministic: 2.5-7 s per clip, no reused source ranges, snap to A-roll cuts within 1.5 s,
     merge face gaps under 1.5 s, coverage target about 30 percent landscape (face carries) or 80 percent portrait (b-roll heavy), banana holds left empty.
Outputs: _ai/broll-plan.json (machine) and _ai/broll-plan.md (review). Claude adjusts, then
resolve_build.py places it.

Usage: aiops.py broll-plan <project> [--no-llm]
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, urllib.request
from pathlib import Path
import sys as _sys
from pathlib import Path as _P
_sys.path.insert(0, str(_P(__file__).resolve().parents[3] / "scripts"))
from product_files import product_files  # noqa: E402  (Product Info folder, or _ai/products in older projects)
import broll_source  # noqa: E402  (project b-roll source filter, e.g. Pixel 7 Pro only)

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


AI_OPS = Path(__file__).resolve().parents[3]
def _local_prompt(name, default, rules_as=None):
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
        t = _dir.apply(rules_as or name, t)
    except Exception as _e:  # noqa: BLE001
        print(f"Your rules were not added ({_e}); using the default instructions.")
    return t, ("" if t == default else "+" + hashlib.sha1(t.encode()).hexdigest()[:6])


PROMPT_VERSION = "broll-plan-v2-rhythm"
sys.path.insert(0, str(AI_OPS / "scripts"))
try:
    import style as _style
    COVER = int(_style.get("broll.coverage_percent", 30)); MIN_SHOT = float(_style.get("broll.min_shot", 2.5))
    MAX_SHOT = float(_style.get("broll.max_shot", 7.0)); REUSE = bool(_style.get("broll.allow_reuse", False))
    AROLL_MIN = float(_style.get("broll.aroll_min", 1.0)); AROLL_MAX = float(_style.get("broll.aroll_max", 2.0))
    AROLL_TARGET = float(_style.get("broll.aroll_target", 1.5)); MIN_COVER = float(_style.get("broll.min_cover_shot", 2.5))
    COVER_CUTS = bool(_style.get("broll.cover_cuts", True))
    COVER_SOURCE = "style broll.coverage_percent"
except Exception:
    COVER, MIN_SHOT, MAX_SHOT, REUSE = 30, 2.5, 7.0, False
    COVER_SOURCE = "built-in default"
    AROLL_MIN, AROLL_MAX, AROLL_TARGET, MIN_COVER, COVER_CUTS = 1.0, 2.0, 1.5, 2.5, True
RULES_DEFAULT = """You plan b-roll for McKay's product-review video (YouTube channel GoTechGeek).
You get: PRODUCTS, a CATALOG of b-roll segments (id | clip | seconds | shot type | description),
and LINES he says on the final timeline (id | start-end | A-roll file | CAMERA: what the A-roll camera shows | text).
CAMERA tells you what the viewer already sees without b-roll (he holds the phone with the app open, a top-down of the
product, or just him talking): b-roll must add something, never repeat or hide what the camera already shows.
Return ONLY JSON:
{"assign":[{"line":"L3","segment":"c1s4","product":"exact name from PRODUCTS or empty","why":"short","confidence":0.0}],
 "hero":["c0s2","c1s0"]}
Rules:
- About COVER_TARGET percent of the video is b-roll. His face carries the review.
- Use "face" whenever no segment shows the specific feature or action he names. Unrelated b-roll is worse than his face.
- A script adds b-roll over every A-roll cut and keeps the rhythm, so just pick the best matching shot.
- Match what he is saying right now: the product or feature he names, the action he describes.
  Real-use footage for lines about using it; close-up/top-down for feature lines.
- The ON SCREEN column says which product the shot shows (from the vision check). When he talks about one
  product, pick a segment showing THAT product. "several" (all products together) fits intros and comparisons.
- Prefer segments with a product on screen and no quality issues. Never use a segment twice if another fits.
- hero: pick the two best hero segments. Standard opening is hero b-roll, his face, hero b-roll.
- Product names come only from PRODUCTS. The catalog descriptions may contain invented model names: ignore those.
- When unsure, still pick the closest segment but set confidence below 0.6."""
# McKay 2026-12-18: "slots" (default): the script lays out where b-roll goes, the AI picks every shot (prompt
# broll-plan.md). "rhythm": the old way, the AI picks per line and the rhythm pass fills the rest with any free
# shot (prompt broll-plan-rhythm.md). Style key broll.mode.
BROLL_MODE = "slots"
try:
    BROLL_MODE = str(_style.get("broll.mode", "slots"))
except Exception:
    pass
if BROLL_MODE == "slots":
    PROMPT_VERSION = "broll-plan-v3-slots"
    RULES, _PV = _local_prompt("broll-plan", "", rules_as="broll-plan")
else:
    RULES, _PV = _local_prompt("broll-plan-rhythm", RULES_DEFAULT, rules_as="broll-plan")
PROMPT_VERSION += _PV



def _u(d):
    """Record local-LLM token usage for the edit log (AIOPS_USAGE_FILE is set by aiops.py)."""
    try:
        f = os.environ.get("AIOPS_USAGE_FILE")
        if f and isinstance(d, dict) and d.get("usage"):
            u = d["usage"]
            with open(f, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"stage": os.environ.get("AIOPS_STAGE", ""),
                                     "in": u.get("prompt_tokens", 0), "out": u.get("completion_tokens", 0)}) + "\n")
    except Exception:
        pass
    return d

def hms(s):
    if isinstance(s, (int, float)):
        return float(s)
    p = [float(x) for x in str(s).split(":")]
    return p[0] * 3600 + p[1] * 60 + p[2] if len(p) == 3 else (p[0] * 60 + p[1] if len(p) == 2 else p[0])


def fmt(s):
    m, sec = divmod(max(0.0, s), 60)
    return f"{int(m):02d}:{sec:05.2f}"


def products(ai):
    out = []
    for f in product_files(source_root(ai.parent)):
        title = re.sub(r"^[A-Z0-9]{10} - ", "", f.stem)
        title = re.split(r"[,.(]| - 20\d\d", title)[0].strip()
        out.append(" ".join(title.split()[:6]))
    return out


def timeline_lines(project, cut):
    """Kept words on the final timeline (shared order from scripts/assembly.py), grouped into lines."""
    sys.path.insert(0, str(AI_OPS / "scripts"))
    import assembly
    pieces = assembly.build(project, cut)
    tdir = project / "_ai" / "transcripts"
    words_by = {}
    for f in {pc["file"] for pc in pieces}:
        cands = list(tdir.rglob(Path(f).stem + ".json"))
        words_by[f] = json.loads(cands[0].read_text(encoding="utf-8"))["words"] if cands else []
    lines, cur = [], None
    for pc in pieces:
        if pc["kind"] == "hold":
            if cur:
                lines.append(cur); cur = None
            continue
        for w in words_by[pc["file"]]:
            mid = (w["start"] + w["end"]) / 2
            if not (pc["start"] <= mid <= pc["end"]):
                continue
            t0 = pc["tl_start"] + (w["start"] - pc["start"]); t1 = pc["tl_start"] + (w["end"] - pc["start"])
            if cur and (t0 - cur["end"] > 0.6 or cur["end"] - cur["start"] > 8 or cur["file"] != pc["file"]):
                lines.append(cur); cur = None
            if cur is None:
                cur = {"start": t0, "end": t1, "text": w["word"].strip(), "file": pc["file"], "w": [(t0, t1, w["word"].strip())]}
            else:
                cur["end"] = t1; cur["text"] += " " + w["word"].strip(); cur["w"].append((t0, t1, w["word"].strip()))
            if re.search(r"[.!?]$", w["word"].strip()) and cur["end"] - cur["start"] >= 2.5:
                lines.append(cur); cur = None
    if cur:
        lines.append(cur)
    holds = [(pc["tl_start"], pc["tl_end"]) for pc in pieces if pc["kind"] == "hold"]
    cuts = sorted({0.0} | {round(pc["tl_end"], 3) for pc in pieces})
    total = pieces[-1]["tl_end"] if pieces else 0.0
    for i, l in enumerate(lines):
        l["id"] = f"L{i}"
        l["hold"] = any(a - 0.1 <= l["start"] <= b for a, b in holds)
    return lines, cuts, holds, total


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "broll-index" / "scripts"))
import evaluate_broll as _eb  # noqa: E402  (product names and empty zones, same rules as the index)
PRODS = []            # filled in main(); exact product names that may appear on a name tag
TAG_MIN_CONF = 0.7    # name tag only when the vision check is at least this sure which product is on screen


FOCUS_RE = re.compile(r"setup|set[ -]up|mic[ _-]?(test|check)|microphone[ _-]?test", re.I)
try:
    import style as _st
    FOCUS_RE = re.compile(_st.get("broll.focus_files", FOCUS_RE.pattern), re.I)
except Exception:
    pass
FOCUS_MODE, DEMO_CUES = "cuts", True
try:  # McKay's settings from Cutroom "Direct the AI" (2026-12-17)
    import directions as _dir, hashlib as _hl
    # Audit fix: coverage is read in two places (style above, directions here). Directions wins.
    COVER = int(_dir.setting("broll-plan", "coverage")); COVER_SOURCE = "directions settings (wins over style)"
    _fw = [w.strip() for w in str(_dir.setting("broll-plan", "focus_files")).split(",") if w.strip()]
    if _fw:
        FOCUS_RE = re.compile("|".join(re.escape(w).replace(r"\ ", "[ _-]?") for w in _fw), re.I)
    FOCUS_MODE = str(_dir.setting("broll-plan", "focus_broll")); DEMO_CUES = _dir.setting("broll-plan", "demo_cues") != "off"
    PROMPT_VERSION += "+s" + _hl.sha1(f"{COVER}|{FOCUS_RE.pattern}|{FOCUS_MODE}|{DEMO_CUES}|demo-by-file".encode()).hexdigest()[:4]
except Exception as _e:  # noqa: BLE001
    print(f"B-roll settings not read ({_e}); using defaults")


# Orientation profile (McKay 2026-12-23): vertical videos are b-roll heavy by default,
# little or no A-roll face except a brief hook and end, narration over b-roll. Landscape
# keeps the face-carries-review profile above. Explicit project notes can override.
PROFILE = {"orientation": "landscape", "broll_heavy": False}


def _explicit_face_heavy(project):
    try:
        notes = (Path(project) / "_ai" / "mckay-notes.md").read_text(encoding="utf-8-sig")
    except OSError:
        return False
    return bool(re.search(r"face[- ]heavy|mostly (a-?roll|face)|keep (me|my face) on screen|"
                          r"more a-?roll than b-?roll|do not cover (me|my face)", notes, re.I))


def apply_orientation_profile(project):
    global COVER, COVER_SOURCE, MIN_SHOT, MAX_SHOT, AROLL_MIN, AROLL_MAX, AROLL_TARGET, MIN_COVER
    orient = _project_orientation(project)
    heavy = orient == "portrait" and not _explicit_face_heavy(project)
    PROFILE.update(orientation=orient, broll_heavy=heavy)
    if heavy:
        COVER, COVER_SOURCE = 80, "portrait orientation profile (b-roll heavy)"
        MIN_SHOT, MAX_SHOT = 1.8, 5.0
        AROLL_MIN, AROLL_MAX, AROLL_TARGET, MIN_COVER = 0.6, 1.6, 1.0, 1.8
        print("Orientation profile: portrait, b-roll heavy. Target 80 percent b-roll, brief face hook/end, narration over b-roll.")
    else:
        print(f"Orientation profile: {orient}, coverage target {COVER} percent from {COVER_SOURCE}.")
    return PROFILE


def orientation_prompt_override():
    if not PROFILE.get("broll_heavy"):
        return ""
    return ("\n\nORIENTATION PROFILE OVERRIDE (portrait/vertical): This overrides any face-carries or "
            "30 percent coverage rule above. Vertical videos are b-roll heavy: about 80 percent b-roll, "
            "little or no A-roll face except a brief hook and end, narration over b-roll. Do not choose "
            "[\"face\"] for regular middle slots; pick the most specific relevant portrait b-roll. "
            "Variety still matters, prefer unused segments and different angles.")


def is_screen(seg):
    """A phone/computer screen recording: it is shown beside McKay (resolve_build puts tall clips on the left), so it
    may go on Setup / Mic Test and demo stretches too (McKay 2026-12-17: "the screencast footage is on the left").
    Also the app-screencast exception to the orientation rule (McKay 2026-12-23)."""
    clip = str(seg.get("clip", "")).replace("\\", "/").lower()
    text = " ".join(str(seg.get(k, "")) for k in ("shot", "desc", "subject", "action", "tags")).lower()
    return (seg.get("shot") == "screen" or "/screencast/" in clip or Path(clip).name.startswith("screen-")
            or bool(re.search(r"screencast|screen recording|app screen|phone screen|smartphone screen|"
                              r"mobile app (screen|interface)|app interface", text)))


def _project_orientation(project):
    """Project orientation: Cutroom graphics-style setting, else destination default, else landscape."""
    if project:
        ai = Path(project) / "_ai"
        try:
            o = json.loads((ai / "graphics-style.json").read_text(encoding="utf-8-sig")).get("orientation")
            if o in ("landscape", "portrait"):
                return o
        except (OSError, ValueError, AttributeError):
            pass
        try:
            import destinations as _dest
            o = _dest.config(_dest.destination_for(project))["defaults"].get("orientation")
            if o in ("landscape", "portrait"):
                return o
        except Exception:
            pass
    return "landscape"


def _orientation_override(project, opposite):
    """McKay explicitly asked for opposite-orientation footage in the project notes.

    Both directions count (landscape footage in a portrait project and portrait
    footage in a landscape project). A negated line ("do not use landscape
    footage", "never use portrait clips") is the opposite of an allow and must
    never open the filter."""
    if not project:
        return False
    words = "portrait|vertical|9:16" if opposite == "portrait" else "landscape|horizontal|widescreen|16:9"
    try:
        notes = (Path(project) / "_ai" / "mckay-notes.md").read_text(encoding="utf-8-sig")
    except OSError:
        return False
    allow = (r"(use|allow|include|keep|okay to use|ok to use|you can use|feel free to use)"
             r"[^.\n]{0,60}\b(" + words + r")\b[^.\n]{0,40}(footage|b-?roll|clips?|video)"
             r"|\b(" + words + r")\b[^.\n]{0,30}(footage|b-?roll|clips?|video)"
             r"[^.\n]{0,30}\b(allowed|okay|ok|fine|permitted)\b")
    for m in re.finditer(allow, notes, re.I):
        before = notes[max(0, m.start() - 40):m.start()].lower()
        clause = before.rsplit(".", 1)[-1].rsplit("\n", 1)[-1]
        if re.search(r"\b(do not|don't|dont|never|no|not|avoid|without)\b[^.\n]{0,25}$", clause):
            continue   # negated allow: keep filtering
        return True
    return False


def _clip_orientation(project, clip_meta):
    """Display orientation from index dimensions if present, else ffprobe (rotation metadata counts:
    phone portrait clips are often stored 1920x1080 with rotation -90). None if unknown."""
    w = clip_meta.get("width") or clip_meta.get("display_width")
    h = clip_meta.get("height") or clip_meta.get("display_height")
    rot = clip_meta.get("rotation") or clip_meta.get("rotate") or 0
    if not (w and h) and project:
        f = resolve_source(project, clip_meta.get("source_file", ""))
        probe = r"D:\AI\ffmpeg\ffprobe.exe" if Path(r"D:\AI\ffmpeg\ffprobe.exe").is_file() else shutil.which("ffprobe")
        if probe and f.is_file():
            try:
                out = subprocess.check_output(
                    [probe, "-v", "error", "-select_streams", "v:0",
                     "-show_entries", "stream=width,height:stream_tags=rotate:stream_side_data=rotation",
                     "-of", "json", str(f)], text=True, timeout=30)
                st = (json.loads(out).get("streams") or [{}])[0]
                w, h = st.get("width"), st.get("height")
                rot = (st.get("tags") or {}).get("rotate", 0)
                for sd in st.get("side_data_list") or []:
                    if sd.get("rotation") is not None:
                        rot = sd["rotation"]
            except Exception:
                return None
    try:
        w, h, rot = float(w), float(h), abs(float(rot)) % 180
    except (TypeError, ValueError):
        return None
    if rot == 90:
        w, h = h, w
    return "portrait" if h > w else "landscape" if w > h else None


def catalog(idx, project=None):
    cat = {}
    filtered_private = 0
    # Orientation rule (McKay 2026-12-23): a landscape video never uses portrait footage, and a
    # portrait video never uses landscape footage, unless it is an app screencast or McKay
    # explicitly said so in the project notes. Portrait footage is shot for Shorts.
    proj_orient = _project_orientation(project)
    opposite = "portrait" if proj_orient == "landscape" else "landscape"
    orient_override = _orientation_override(project, opposite)
    filtered_orient, orient_cache, unknown_orient = 0, {}, set()
    source_models = broll_source.allowed_models(project)
    filtered_source, source_cache = 0, {}
    for ci, c in enumerate(idx.get("clips", [])):
        for si, s in enumerate(c.get("segments", [])):
            a, b = hms(s["start"]), hms(s["end"])
            if b - a < 1.0:
                continue
            # Audit fix: private segments (personal info on a screen, 2026-12-17) are filtered out
            # before any planning, at clip or segment level, however the flag was written.
            priv = s.get("private", s.get("contains_private", s.get("personal_info", c.get("private"))))
            if priv is True or str(priv).strip().lower() in ("true", "yes", "1"):
                filtered_private += 1
                continue
            if s.get("usable") is False:
                continue
            if source_models:
                src0 = c.get("source_file", "")
                if src0 not in source_cache:
                    source_cache[src0] = broll_source.allowed(project, resolve_source(project, src0))
                if not source_cache[src0]:
                    filtered_source += 1
                    continue
            prod, pconf = _eb.normalize_product(s.get("product"), PRODS) if s.get("product") else "", s.get("product_confidence")
            try:
                pconf = float(pconf)
            except (TypeError, ValueError):
                pconf = 0.0
            issues = s.get("quality_issues") or ([s["quality_notes"]] if s.get("quality_notes") else [])
            if not orient_override:
                src = c.get("source_file", "")
                if src not in orient_cache:
                    orient_cache[src] = _clip_orientation(project, c)
                if orient_cache[src] is None:
                    unknown_orient.add(src)
                if orient_cache[src] == opposite:
                    probe_seg = {"clip": src, "shot": s.get("shot_type", ""),
                                 "desc": s.get("description") or "", "subject": s.get("subject", ""),
                                 "action": s.get("action", ""), "tags": " ".join(map(str, s.get("tags") or []))}
                    if not is_screen(probe_seg):
                        filtered_orient += 1
                        continue
            cat[f"c{ci}s{si}"] = {"clip": c["source_file"], "start": a, "end": b,
                                  "desc": (s.get("description") or "")[:160],
                                  "shot": s.get("shot_type", ""),
                                  "pv": bool(prod) and prod.lower() != "none",
                                  "on_screen": prod or "?", "on_screen_conf": pconf,
                                  "tag": prod if prod in PRODS and pconf >= TAG_MIN_CONF else "",
                                  "empty_zones": _eb.empty_from_detail(s["zone_texture_motion"]) if s.get("zone_texture_motion") else [],
                                  "motion": s.get("motion"),
                                  "sharpness": s.get("sharpness"), "brightness": s.get("brightness"),
                                  "action": s.get("action", ""), "subject": s.get("subject", ""), "tags": " ".join(map(str, s.get("tags") or [])),
                                  "keyframe_time": s.get("keyframe_time"),
                                  "interest": s.get("interest"), "hero_worthy": s.get("hero_worthy"),
                                  "issues": [str(x) for x in issues] if isinstance(issues, list) else [str(issues)],
                                  "conf": s.get("confidence"),
                                  "thumb": s.get("thumbnail_candidate", s.get("thumbnail_potential", ""))}
    if filtered_private:
        print(f"Private segments filtered out before planning: {filtered_private}")
    if source_models:
        print(f"B-roll source filter: only {', '.join(source_models)} by com.android.model metadata; "
              f"filtered {filtered_source} segment(s) from other sources before planning.")
    if filtered_orient:
        print(f"Orientation rule ({proj_orient} project): filtered {filtered_orient} {opposite} segments "
              f"before planning (app screencasts exempt).")
    elif orient_override:
        print(f"Orientation rule: project notes explicitly allow {opposite} footage, nothing filtered.")
    if unknown_orient:
        print(f"Orientation rule: could not read dimensions for {len(unknown_orient)} clip(s), "
              f"kept unfiltered: {sorted(unknown_orient)}")
    return cat


_SEVERE_ISSUE_RE = re.compile(r"blur|out of focus|shak|too dark|overexpos|underexpos|blocked|obstruct|"
                              r"private|personal|unusable|corrupt|black frame", re.I)


def seg_gate(seg):
    """Audit fix: gate placement on vision confidence and quality issues. Returns a reason to
    refuse the segment, or None. Missing confidence is not a refusal (older indexes have none);
    a present-but-low confidence, or a severe quality issue, is."""
    if not seg:
        return "unknown segment"
    try:
        conf = float(seg["conf"]) if seg.get("conf") is not None else None
    except (TypeError, ValueError):
        conf = None
    if conf is not None and 0 < conf < 0.4:
        return f"vision confidence {conf:.2f}"
    if seg.get("pv") and 0 < (seg.get("on_screen_conf") or 0) < 0.35:
        return f"product confidence {seg['on_screen_conf']:.2f}"
    severe = [i for i in seg.get("issues", []) if _SEVERE_ISSUE_RE.search(str(i))]
    if severe:
        return f"quality issue: {severe[0]}"
    return None


def hero_conf(seg):
    """Hero confidence from the segment itself, never forced to 1.0 (audit fix)."""
    for v in (seg.get("conf"), seg.get("on_screen_conf") if seg.get("pv") else None):
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if v > 0:
            return round(min(v, 1.0), 2)
    return 0.5


def _sharp_band(v):
    try:
        s = float(v)
    except (TypeError, ValueError):
        return "?"
    return "sharp" if s >= 1200 else "ok" if s >= 500 else "soft"


# Variety state for this run (2026-12-19), set in main() from scripts/variety.py.
VAR = {"level": "off", "params": {}, "rng": None, "seed": None, "sampled": 0, "top": 0, "prev": set()}


def _var_init(project, ai):
    try:
        import variety
        lv, prm = variety.params(project)
        VAR.update(level=lv, params=prm, seed=variety.seed_for(project),
                   rng=variety.rng(project, "broll-plan"))
        if prm.get("avoid_repeat"):
            try:
                prev = json.loads((ai / "broll-plan.json").read_text(encoding="utf-8"))
                VAR["prev"] = {i.get("segment") for i in prev.get("items", []) if i.get("segment")}
            except (OSError, ValueError):
                VAR["prev"] = set()
        print(f"Variety: {lv}, seed {VAR['seed']}")
    except Exception as e:  # noqa: BLE001
        print(f"Variety unavailable ({e}); planning deterministically.")


def catalog_text(cat):
    """Catalog for the planner, now with the quality fields the index already measures
    (2026-12-19: motion, sharpness band, action, thumbnail flag were collected and discarded)."""
    rows = []
    keys = list(cat)
    if VAR["params"].get("shuffle") and VAR["rng"] is not None:
        VAR["rng"].shuffle(keys)   # seeded catalog shuffle: breaks clip-order primacy, ids unchanged
    for k in keys:
        v = cat[k]
        motion = v.get("motion")
        rows.append(
            f"{k} | {v['clip']} | {v['start']:.0f}-{v['end']:.0f}s | {v['shot']} | "
            f"{v['on_screen']}{' (unsure)' if v['pv'] and v['on_screen_conf'] < TAG_MIN_CONF else ''} | "
            f"motion {motion if motion is not None else '?'} | {_sharp_band(v.get('sharpness'))} | "
            f"action: {v.get('action') or '?'} | {'thumbnail' if v.get('thumb') else ''} | "
            f"{'issues:' + ','.join(v['issues']) if v['issues'] else ''} | {v['desc']}")
    return ("id | clip | seconds | shot | ON SCREEN | motion | sharpness | action | thumbnail | issues | description\n"
            + "\n".join(rows))


# Opening pattern (McKay, 2026-12-19): interesting shot, his face, interesting shot.
# First b-roll about 1.5 s at 0:00, face gap about 1.5 s, second b-roll about 2.5 s,
# then normal slots. Exact seconds are flexible; the shape is the point: show
# interesting things, establish a real person, set the tone, not a voiceover video.
OPENING = [(0.0, 1.5), (3.0, 5.5)]
OPENING_END = 5.5
_STATIC_RE = re.compile(r"\bstatic\b|holding [^.]{0,24}steady|holding still|no movement|motionless", re.I)
_STOP = set("the a an and or of to in on for with is it this that i you he she we they my your his her our "
            "are was were be been have has had do does did will would can could should just really very "
            "so but if then than too also about into over under out up down off again once here there "
            "when where which who what how all any some no not only own same don should now".split())


def hero_score(seg, sharp_pct, opening_words, llm_hero=()):
    """Deterministic hero score from index data (2026-12-19). The text model picking two
    ids from descriptions chose the first clean product shot every time; measurement is
    what 'best looking' needs. Returns (score, reasons)."""
    score, why = 0.0, []
    if seg.get("thumb"):
        score += 25; why.append("thumbnail candidate")
    if seg.get("hero_worthy"):
        score += 20; why.append("hero worthy")
    try:
        interest = float(seg.get("interest"))
        score += max(0.0, min(10.0, interest)) * 2; why.append(f"interest {interest:.0f}")
    except (TypeError, ValueError):
        pass
    try:
        motion = float(seg.get("motion"))
        m = max(0.0, 20.0 - abs(motion - 25.0) * 0.35)
        score += m
        if motion < 5:
            score -= 10; why.append("near static motion")
        elif m >= 12:
            why.append(f"motion {motion:.0f}")
        if motion > 70:
            score -= 10; why.append("chaotic motion")
    except (TypeError, ValueError):
        pass
    if sharp_pct is not None:
        score += sharp_pct * 15
        if sharp_pct >= 0.75:
            why.append("sharp")
    try:
        bright = float(seg.get("brightness"))
        score += max(0.0, 10.0 - abs(bright - 128.0) / 10.0)
    except (TypeError, ValueError):
        pass
    if seg.get("pv"):
        score += 10; why.append("product on screen")
    action = f"{seg.get('action') or ''} {seg.get('desc') or ''}"
    if _STATIC_RE.search(action):
        score -= 20; why.append("static hold")
    if seg.get("shot") == "screen":
        score -= 15; why.append("screen recording")
    dur = seg["end"] - seg["start"]
    score += 5 if dur >= 2.5 else dur * 2
    score -= 8 * len(seg.get("issues") or [])
    seg_words = {w for w in re.findall(r"[a-z0-9]+", action.lower()) if w not in _STOP and len(w) > 2}
    hits = sorted(seg_words & opening_words)
    if hits:
        score += min(24, 6 * len(hits)); why.append("matches opening: " + ", ".join(hits[:4]))
    return score, why


def pick_heroes(cat, opening_text, llm_hero=(), rng=None, margin=0.0):
    """Top two hero segments: different clips preferred, then different shot or action.
    The LLM hero ids are only a small tiebreak, they no longer decide."""
    opening_words = {w for w in re.findall(r"[a-z0-9]+", (opening_text or "").lower())
                     if w not in _STOP and len(w) > 2}
    eligible = {k: v for k, v in cat.items()
                if v["end"] - v["start"] >= 1.5 and not seg_gate(v)}
    pool = {k: v for k, v in eligible.items() if v.get("pv") and v.get("shot") != "screen"} or eligible
    if not pool:
        return []
    sharps = sorted(float(v["sharpness"]) for v in pool.values()
                    if isinstance(v.get("sharpness"), (int, float)))
    def pct(v):
        s = v.get("sharpness")
        if not sharps or not isinstance(s, (int, float)):
            return None
        return sum(1 for x in sharps if x <= s) / len(sharps)
    ranked = []
    for k, v in pool.items():
        score, why = hero_score(v, pct(v), opening_words)
        if k in (llm_hero or ()):
            score += 2; why.append("AI also picked it")
        ranked.append((score, k, why))
    ranked.sort(key=lambda r: (-r[0], r[1]))
    print("Hero candidates: " + "; ".join(
        f"{k} {s:.0f} ({', '.join(w[:3])})" for s, k, w in ranked[:6]))
    def _weighted(cands):
        # Variety: weighted pick among top scored shots within the margin, so the
        # hero can differ between runs but is always one of the best looking shots.
        if not cands:
            return None
        if rng is None or margin <= 0:
            return cands[0]
        top = cands[0][0]
        pool = [c for c in cands if c[0] >= top - margin][:6]
        if len(pool) == 1:
            return pool[0]
        import variety as _variety
        pick = _variety.weighted_choice(rng, [(c, max(1.0, c[0] - (top - margin))) for c in pool])
        if pick[1] != cands[0][1]:
            pick = (pick[0], pick[1], pick[2] + ["variety pick among top scored"])
            VAR["sampled"] += 1
        else:
            VAR["top"] += 1
        return pick
    picks = [_weighted(ranked)]
    rest = [c for c in ranked if c[1] != picks[0][1]]
    diff_clip = [c for c in rest if cat[c[1]]["clip"] != cat[picks[0][1]]["clip"]]
    second = _weighted(diff_clip) if diff_clip else None
    if second is None:
        diff_shot = [c for c in rest
                     if cat[c[1]].get("shot") != cat[picks[0][1]].get("shot")
                     or cat[c[1]].get("action") != cat[picks[0][1]].get("action")]
        second = _weighted(diff_shot) if diff_shot else (rest[0] if rest else None)
    if second is not None:
        picks.append(second)
    return [(k, round(s, 1), why) for s, k, why in picks]


def hero_window_start(seg, need):
    """Start the hero window centered on the keyframe moment the vision model judged,
    clamped inside the segment, instead of segment start (hands still settling)."""
    kf = seg.get("keyframe_time")
    try:
        kf = float(kf)
    except (TypeError, ValueError):
        return seg["start"]
    return max(seg["start"], min(kf - need / 2, max(seg["start"], seg["end"] - need)))


def coverage_budget(total, holds, fillable_seconds, cat, label):
    """Audit fix: print the coverage budget BEFORE picking, and say loudly when 80 percent
    cannot be reached with the slots and footage available."""
    hold_t = sum(b - a for a, b in holds)
    denom = max(1.0, total - hold_t)
    needed = COVER / 100.0 * denom
    catalog_seconds = sum(v["end"] - v["start"] for v in cat.values())
    max_cov = 100.0 * min(fillable_seconds, catalog_seconds) / denom
    print(f"Coverage budget ({label}): target {COVER} percent from {COVER_SOURCE}; timeline {fmt(total)}"
          f" minus {hold_t:.0f}s banana holds = {denom:.0f}s, so {needed:.0f}s of b-roll needed;"
          f" fillable {fillable_seconds:.0f}s, catalog footage {catalog_seconds:.0f}s,"
          f" best possible about {max_cov:.0f} percent")
    if max_cov < COVER:
        print("=" * 78)
        print(f"WARNING: target b-roll coverage is UNREACHABLE in {label} mode on this video"
              f" (best possible about {max_cov:.0f} percent). Expect long A-roll stretches.")
        print("=" * 78, flush=True)
    return max_cov


def _examples(area, context):
    """McKay's approved examples for this area (AI-OPS/learning, Review page in Cutroom), most relevant first."""
    try:
        import learning
        return learning.examples_block(area, context)
    except Exception:
        return ""


def llm(base, model, system, user):
    payload = {"model": model, "temperature": VAR["params"].get("broll_temp", 0.2), "max_tokens": 4000,
               "chat_template_kwargs": {"enable_thinking": False},
               "messages": [{"role": "system", "content": system + _examples("broll", user[:6000])}, {"role": "user", "content": user}]}
    if VAR.get("seed") is not None and VAR["level"] != "off":
        payload["seed"] = int(VAR["seed"])   # llama.cpp seed: best effort reproducibility
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        text = _u(json.loads(r.read()))["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0)) if m else {}


def focus_and_demo(ai, project, cut, lines):
    """Setup / Mic Test stretches (focus) and his on-camera demos (demo; active_demo: jump cuts stay visible)."""
    import assembly as _asm
    pieces_all = _asm.build(project, cut)
    demo = demo_windows(ai, pieces_all)
    active_demo = list(demo)   # he is demonstrating on camera in a demo file: jump cuts there stay visible (below)
    # McKay 2026-12-17: A-roll files named Setup or Mic Test are about what he does on camera: no b-roll on them at
    # all (not even over the cuts, not the hero open). Names: style key broll.focus_files (regex).
    focus = []
    for pc in pieces_all:
        if pc.get("kind") != "hold" and FOCUS_RE.search(Path(pc["file"]).stem):
            if focus and pc["tl_start"] - focus[-1][1] < 0.5:
                focus[-1] = (focus[-1][0], pc["tl_end"])
            else:
                focus.append((pc["tl_start"], pc["tl_end"]))
    if FOCUS_MODE == "normal":
        focus = []
    if focus:
        print(f"Setup / mic test A-roll stays on screen: {len(focus)} stretches, {sum(b - a for a, b in focus):.0f}s, "
              + ("no b-roll there" if FOCUS_MODE == "none" else "b-roll only over the jump cuts"))
    # spoken cues: he demonstrates on camera (sound, a close look) even when the frame check can't see it
    cue = re.compile(r"\b(hold it (up )?to the (mic|microphone|camera)|(you can|can you|so you can) (kind of )?(hear|see)|"
                     r"listen to|watch this|watch how|let me show you|i'?ll show you|look at (this|how)|see how|"
                     r"if you come (here|in here|over here)|let'?s (go|see|change|click|try|open|turn|do|check)|we'?ll go (to|into)|"
                     r"(click|tap|press) (on |that |the |this )|see if|scroll (down|up|over))\b", re.I)   # hands-on cues (2026-12-17)
    if DEMO_CUES:
        _cue_w = [(l["start"], l["end"]) for l in lines if cue.search(l["text"]) and is_demo_file(l["file"])]
        demo += _cue_w; active_demo += _cue_w
    demo += focus
    demo.sort()
    return pieces_all, demo, active_demo, focus


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("project"); ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--no-broll-graphics", action="store_true", help="skip the fact cards over quiet b-roll")
    args = ap.parse_args(); project = Path(args.project); ai = project / "_ai"
    cut = json.loads((ai / "cut-list.json").read_text(encoding="utf-8"))
    idx = json.loads((ai / "broll-index.json").read_text(encoding="utf-8"))
    prods = products(ai); PRODS[:] = prods
    lines, cuts, holds, total = timeline_lines(project, cut); cat = catalog(idx, project)
    apply_orientation_profile(project)
    _var_init(project, ai)
    if not any(v["on_screen"] != "?" for v in cat.values()):
        print("Note: the b-roll index has no product check yet (old index). Name tags stay empty; rerun 'Index b-roll'.")
    print(f"{len(lines)} lines over {fmt(total)}, {len(cat)} b-roll segments, products: {prods}")
    if BROLL_MODE != "slots":
        coverage_budget(total, holds, total - sum(b - a for a, b in holds), cat, "rhythm")
    assign, hero = {}, []
    import assembly as _asm0
    AROLL_VIEW[:] = aroll_view(ai, _asm0.build(project, cut))
    if BROLL_MODE == "slots":
        return slots_main(args, project, ai, cut, prods, lines, cuts, holds, total, cat)
    if not args.no_llm:
        base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1"); model = os.environ.get("AIOPS_LLM_MODEL", "qwen4")
        try:
            urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5)
        except Exception:
            subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "start"])
        catalog_txt = catalog_text(cat)
        todo = [l for l in lines if not l["hold"]]
        for i in range(0, len(todo), 40):
            chunk = todo[i:i + 40]
            notes = json.loads((ai / "project-plan.json").read_text(encoding="utf-8")).get("broll_notes", "") if (ai / "project-plan.json").is_file() else ""
            user = (f"PRODUCTS: {prods}\n\n" + (f"McKAY'S B-ROLL WISHES (follow them): {notes}\n\n" if notes else "") + f"CATALOG:\n{catalog_txt}\n\nLINES:\n" +
                    "\n".join(f"{l['id']} | {fmt(l['start'])}-{fmt(l['end'])} | {Path(l['file']).stem} | CAMERA: {aroll_label(l['start'], l['end'])} | {l['text']}" for l in chunk) +
                    ("\n\nThis chunk contains the LAST line of the video." if i + 40 >= len(todo) else ""))
            try:
                res = llm(base, model, RULES.replace("COVER_TARGET", str(COVER)) + orientation_prompt_override(), user)
            except Exception as e:
                print(f"LLM chunk {i} failed: {e}"); continue
            for a in res.get("assign", []):
                if a.get("line") and (a.get("segment") in cat or a.get("segment") == "face"):
                    assign[a["line"]] = a
            if not hero:
                hero = [h for h in res.get("hero", []) if h in cat][:2]
        subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "stop"])
    # McKay 2026-12-18 (code guard, whatever the AI picked): no phone screen recording where the A-roll camera
    # already shows the phone or the app. The viewer sees it already.
    dup_screen = 0
    for l in lines:
        sg = assign.get(l["id"], {}).get("segment")
        if sg in cat and is_screen(cat[sg]) and aroll_shows_phone(l["start"], l["end"]):
            assign[l["id"]] = {**assign[l["id"]], "segment": "face", "why": "camera already shows the phone"}; dup_screen += 1
    if dup_screen:
        print(f"Screen recordings dropped where the camera already shows the phone: {dup_screen} lines")
    # Lines where the A-roll already shows the product: keep his face (the rhythm pass still covers the cuts)
    pieces_all, demo, active_demo, focus = focus_and_demo(ai, project, cut, lines)
    if demo:
        dropped = 0
        for l in lines:
            mid = (l["start"] + l["end"]) / 2
            sg = assign.get(l["id"], {}).get("segment")
            if any(x <= mid <= y for x, y in demo) and sg not in (None, "face") and not (sg in cat and is_screen(cat[sg])):
                assign[l["id"]] = {**assign[l["id"]], "segment": "demo"}; dropped += 1
        print(f"A-roll shows the product in {len(demo)} stretches ({sum(y - x for x, y in demo):.0f}s): kept {dropped} lines on his demo")
    # Deterministic assembly
    used = {}  # clip -> list of (a,b) source ranges

    def free_window(seg_id, need):
        s = cat[seg_id]
        starts = []
        a = s["start"]
        while a + need <= s["end"] + 0.01 and len(starts) < 200:
            if REUSE or all(a + need <= u0 or a >= u1 for u0, u1 in used.get(s["clip"], [])):
                starts.append(round(a, 3))
            a += 0.5
        if not starts:
            return None
        if VAR["params"].get("window_jitter") and VAR["rng"] is not None and len(starts) > 1:
            return VAR["rng"].choice(starts)   # seeded window jitter: same shot, different seconds
        return starts[0]

    items = []
    t_open = 0.0
    if any(a <= 0.5 < b for a, b in focus):
        hero = []   # the video opens on the setup / mic test: show him, not b-roll
        print("Opening pattern skipped: the video opens on Setup or Mic Test A-roll.")
    else:
        opening_text = " ".join(l["text"] for l in lines if l["start"] < 12)
        heroes = pick_heroes(cat, opening_text, llm_hero=hero, rng=VAR["rng"], margin=VAR["params"].get("hero_margin", 0.0)) if _style.get("broll.hero_open", True) else []  # hero open standard 2026-12-23
        for (h, score, why), (t0, t1) in zip(heroes, OPENING):
            need = t1 - t0
            w = free_window(h, need)
            hint = hero_window_start(cat[h], need)
            seg = cat[h]
            if hint + need <= seg["end"] + 0.01 and (REUSE or all(
                    hint + need <= u0 or hint >= u1 for u0, u1 in used.get(seg["clip"], []))):
                w = hint
            if w is not None:
                items.append({"tl_start": t0, "tl_end": t1, "segment": h, "clip": seg["clip"],
                              "src_start": round(w, 3), "product": prods[0] if len(prods) == 1 else "",
                              "why": f"hero open (score {score}: {', '.join(why[:4])})",
                              "confidence": hero_conf(seg), "desc": seg["desc"]})
                used.setdefault(seg["clip"], []).append((w, w + need))
        if heroes:
            t_open = OPENING_END
            print("Opening pattern: hero 0.0-1.5s, his face 1.5-3.0s, hero 3.0-5.5s")
    for l in lines:
        a = assign.get(l["id"])
        if l["hold"] or not a or a["segment"] in ("face", "demo"):
            continue
        s0, s1 = max(l["start"], t_open), l["end"]
        if s1 - s0 < MIN_SHOT or seg_gate(cat.get(a["segment"])):
            continue
        need = min(MAX_SHOT, s1 - s0)
        w = free_window(a["segment"], need)
        while w is None and need > MIN_SHOT:
            need -= 0.5; w = free_window(a["segment"], need)
        if w is None:
            continue
        seg = cat[a["segment"]]
        items.append({"tl_start": s0, "tl_end": s0 + need, "segment": a["segment"], "clip": seg["clip"],
                      "src_start": round(w, 2), "product": a.get("product", ""), "why": a.get("why", ""),
                      "confidence": a.get("confidence", 0), "desc": seg["desc"], "line": l["text"][:120]})
        used.setdefault(seg["clip"], []).append((w, w + need))
    items.sort(key=lambda x: x["tl_start"])
    # snap to A-roll cuts and merge short face gaps (never into banana holds)
    in_hold = lambda t: any(a <= t <= b for a, b in holds)
    for i, it in enumerate(items):
        prev_end = items[i - 1]["tl_end"] if i else 0.0
        back = [c for c in cuts if it["tl_start"] - 1.5 <= c <= it["tl_start"] and c >= prev_end]
        if back and not it["why"].startswith("hero open"):
            d = it["tl_start"] - back[-1]
            if it["src_start"] - d >= cat[it["segment"]]["start"]:
                it["tl_start"] -= d; it["src_start"] -= d
        nxt = items[i + 1]["tl_start"] if i + 1 < len(items) else total
        fw = [c for c in cuts if it["tl_end"] <= c <= it["tl_end"] + 1.5 and c <= nxt]
        room = cat[it["segment"]]["end"] - (it["src_start"] + (it["tl_end"] - it["tl_start"]))
        if fw and fw[0] - it["tl_end"] <= room and not in_hold(fw[0]):
            it["tl_end"] = fw[0]
        if 0 < nxt - it["tl_end"] < 1.5 and nxt - it["tl_end"] <= room and not in_hold(nxt):
            it["tl_end"] = nxt
        it["tl_start"], it["tl_end"], it["src_start"] = round(it["tl_start"], 3), round(it["tl_end"], 3), round(it["src_start"], 3)
    if COVER_CUTS:
        import assembly
        pieces = assembly.build(project, cut)
        verdicts = [(l["start"], l["end"]) for l in lines if assign.get(l["id"], {}).get("segment") == "face"]
        exempt = holds + verdicts + (focus if FOCUS_MODE == "none" else []) + quote_graphic_windows(ai, pieces) + \
                 overlay_windows(ai, pieces) + \
                 [(p["tl_start"], p["tl_end"]) for p in pieces if p["kind"] == "insert"   # setup / unboxing / screencast A-roll
                  and not (FOCUS_MODE != "none" and FOCUS_RE.search(Path(p["file"]).stem))]   # setting: cover their cuts
        line_at = lambda t: next((l for l in lines if l["start"] - 0.3 <= t <= l["end"] + 0.3), None)
        rhythm(items, cuts, total, exempt, cat, used, free_window, line_at, assign, demo=demo, keep_cuts=active_demo)
    face_lines = [l["text"][:100] for l in lines if assign.get(l["id"], {}).get("segment") == "face"]
    return finish(args, project, ai, items, focus, pieces_all, cat, prods, holds, cuts, total, lines, face_lines)



def summary_text(summary):
    names = {"ai": "the AI's first choice", "ai-alt": "the AI's second choice", "filler": "filler (adjacent segment of the AI's clip)",
             "hero": "hero open (scored from the index)", "face": "his face (AI chose it)", "empty": "left on A-roll (no free footage)",
             "repair": "repair fill for an empty slot"}
    return ", ".join(f"{v} {names.get(k, k)}" for k, v in summary.items() if v)


def finish(args, project, ai, items, focus, pieces_all, cat, prods, holds, cuts, total, lines, face_lines, summary=None):
    """Shared end of both modes: keep Setup / callouts clear, safety net, name tags, write the plan, fact cards."""
    if focus and FOCUS_MODE == "none":   # nothing may end up on a setup / mic test stretch (trim or drop)
        kept = []
        for it in items:
            if is_screen(cat.get(it["segment"], {})):   # shown beside him: allowed on setup / mic test
                kept.append(it); continue
            for a, b in focus:
                if it["tl_start"] < b and it["tl_end"] > a:
                    if it["tl_start"] < a and a - it["tl_start"] >= MIN_SHOT:
                        it["tl_end"] = a
                    elif it["tl_end"] > b and it["tl_end"] - b >= MIN_SHOT:
                        it["src_start"] += b - it["tl_start"]; it["tl_start"] = b
                    else:
                        it = None; break
            if it:
                kept.append(it)
        items[:] = kept
    # Callouts / product labels point at the A-roll: b-roll never covers them (trimmed, or dropped if too short).
    ovw = overlay_windows(ai, pieces_all)
    if ovw:
        kept_items, trimmed = [], 0
        for it in items:
            for a, b in ovw:
                if it["tl_start"] < b and it["tl_end"] > a:
                    trimmed += 1
                    if a - it["tl_start"] >= MIN_SHOT:
                        it["tl_end"] = round(a, 3)
                    elif it["tl_end"] - b >= MIN_SHOT:
                        it["src_start"] = round(it["src_start"] + b - it["tl_start"], 3); it["tl_start"] = round(b, 3)
                    else:
                        it = None; break
            if it:
                kept_items.append(it)
        items[:] = kept_items
        print(f"Callout / label moments kept clear of b-roll: {len(ovw)}" + (f" ({trimmed} shots trimmed or dropped)" if trimmed else ""))
    # Safety net (McKay 2026-12-18): whatever pass put it there, no screen recording over A-roll showing the phone.
    before_n = len(items)
    items[:] = [it for it in items if not (is_screen(cat.get(it["segment"], {})) and aroll_shows_phone(it["tl_start"], it["tl_end"]))]
    if before_n != len(items):
        print(f"Removed {before_n - len(items)} screen recordings that sat over A-roll already showing the phone")
    # Name tags say what is ON SCREEN (from the b-roll index), never what he is talking about.
    for it in items:
        seg = cat.get(it.get("segment"), {})
        it["product"] = seg.get("tag", "")
        it["on_screen"] = seg.get("on_screen", "?")
        it["empty_zones"] = seg.get("empty_zones", [])
        it["motion"] = seg.get("motion")
    cov = sum(i["tl_end"] - i["tl_start"] for i in items)
    hold_t = sum(b - a for a, b in holds)
    try:
        cutlist_sha1 = hashlib.sha1((ai / "cut-list.json").read_bytes()).hexdigest()
    except OSError:
        cutlist_sha1 = ""
    doc = {"source_root": str(source_root(project)), "version": version_number(project), "prompt_version": PROMPT_VERSION, "timeline_seconds": round(total, 2), "products": prods,
           "variety": {"seed": VAR.get("seed"), "level": VAR.get("level"),
                       "sampled_picks": VAR.get("sampled", 0), "top_picks": VAR.get("top", 0)},
           "cutlist_sha1": cutlist_sha1, "coverage_target_percent": COVER, "coverage_source": COVER_SOURCE,
           "orientation": PROFILE.get("orientation"), "broll_heavy": bool(PROFILE.get("broll_heavy")),
           "coverage_percent": round(100 * cov / max(1, total - hold_t)), "holds": holds, "cuts": cuts, "items": items,
           "face_lines": face_lines, "sources": summary or {},
           "lines": [{"start": round(l["start"], 2), "end": round(l["end"], 2), "text": l["text"]} for l in lines]}
    (ai / "broll-plan.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    if doc["coverage_percent"] > COVER + 15:
        print("=" * 78)
        print(f"WARNING: b-roll coverage is {doc['coverage_percent']} percent, above target {COVER} percent"
              f" (target {COVER} percent from {COVER_SOURCE}, mode {BROLL_MODE}).")
        print("=" * 78, flush=True)
    md = [f"# B-roll plan", "", f"Variety: {VAR.get('level')}, seed {VAR.get('seed')} "
          f"({VAR.get('sampled', 0)} sampled picks, {VAR.get('top', 0)} top picks). Same seed reproduces these choices.", "",
          f"{len(items)} clips, coverage {doc['coverage_percent']} percent of {fmt(total)} "
          f"(banana holds excluded). Products: {', '.join(prods)}.", "",
          *([f"WARNING: coverage above target {COVER} percent.", ""] if doc["coverage_percent"] > COVER + 15 else []),
          *([f"Who chose the shots: {summary_text(summary)}", ""] if summary else []),
          "| Timeline | Clip | Source | Product | Why | Conf |", "|---|---|---|---|---|---|"]
    for it in items:
        flag = " (check)" if (it.get("confidence") or 0) < 0.6 else ""
        md.append(f"| {fmt(it['tl_start'])}-{fmt(it['tl_end'])} | {Path(it['clip']).name} | {fmt(it['src_start'])} | "
                  f"{it['product']} | {it['why'][:60]}{flag} | {it.get('confidence', '')} |")
    md += ["", "## Kept on face", ""] + [f"- {t}" for t in doc["face_lines"]]
    (ai / "broll-plan.md").write_text("\n".join(md).replace("\u2014", ",") + "\n", encoding="utf-8")
    print(f"Wrote _ai/broll-plan.json and .md: {len(items)} clips, coverage {doc['coverage_percent']} percent")
    if not args.no_broll_graphics:  # fact cards over quiet b-roll (video-prep/scripts/broll_graphics.py)
        sys.stdout.flush()
        bg = AI_OPS / "playbooks" / "video-prep" / "scripts" / "broll_graphics.py"
        rc = subprocess.call([sys.executable, str(bg), str(project)] + (["--no-llm"] if args.no_llm else [])
                             + (["--no-render"] if os.environ.get("AIOPS_NO_RENDER") else []))   # learn tests: plan only
        if rc:
            print(f"Graphics over b-roll failed (exit {rc}); the b-roll plan itself is fine.")
    return 0


# ---------------- Slots mode (McKay, 2026-12-18) ----------------
# "Remove scripts that are dictating things." The script only measures WHERE b-roll goes (his rhythm: 1-2 s of
# face, then 5-8 s of b-roll, changes on A-roll cuts; short covers over jump cuts on Setup / Mic Test footage).
# The AI picks the shot for EVERY slot. No script chooses a shot on its own: when the AI's first and second
# choice are both used up, the slot continues the AI's own clip (labeled "filler") or stays on A-roll.
SLOT_CHUNK = 30
MIN_PIECE = 1.5   # shortest b-roll piece inside a slot


def _inside(t, R):
    return any(a - 0.01 <= t <= b + 0.01 for a, b in R)


def _overlaps(a, b, R):
    return any(a < y - 0.01 and b > x + 0.01 for x, y in R)


def layout_slots(total, t_open, cuts, no_fill, no_cover, keep_cuts, rng=None, jitter=False):
    """no_fill: stretches that stay A-roll (holds, callouts, Setup / Mic Test, his demos). no_cover: their jump
    cuts stay visible too (holds, graphics, inserts). keep_cuts: on-camera demos (his rule: the demo comes first)."""
    real_cuts = [c for c in cuts if 0.05 < c < total - 0.05]
    slots, pos, guard, last_face_end = [], t_open, 0, 0.0
    while pos < total - 0.05 and guard < 5000:   # 1) regular slots in the free stretches
        guard += 1
        ex = next(((x, y) for x, y in no_fill if x <= pos + 0.01 < y), None)
        if ex:
            pos = ex[1]; continue
        g0, g1 = pos, min([x for x, y in no_fill if x > pos + 0.01] + [total])
        if g1 - g0 <= AROLL_MAX + 0.01:
            pos = g1; continue
        early = [c for c in real_cuts if g0 + 0.01 < c < g0 + 0.8]
        if early and slots and abs(slots[-1]["end"] - g0) < 0.01:
            slots[-1]["end"] = early[-1]; pos = early[-1]; continue   # no half-second face flash: run on to the cut
        if PROFILE.get("broll_heavy"):
            # Brief face hook, then contiguous b-roll with a short face beat about every 9s.
            face_target = 1.0 if (not slots or pos - last_face_end >= 9.0) else 0.0
        else:
            face_target = (rng.uniform(6.0, 9.0) if COVER <= 40 else rng.uniform(1.0, 2.0)) if rng is not None else (5.5 if COVER <= 40 else AROLL_TARGET)
        f_end = g0 + face_target                       # 1-2 s of face first (seeded jitter at Medium+) ...
        cs = [c for c in real_cuts if g0 + AROLL_MIN <= c <= g0 + (9.0 if COVER <= 40 else AROLL_MAX)]
        if cs:
            f_end = min(cs, key=lambda c: abs(c - f_end))  # cut nearest the face target
        elif any(g0 < c < f_end for c in real_cuts):
            f_end = min(c for c in real_cuts if g0 < c < f_end)
        max_shot = rng.uniform(MIN_SHOT, min(MAX_SHOT, 4.5)) if (rng is not None and COVER <= 40) else (rng.uniform(MIN_SHOT, MAX_SHOT) if rng is not None else MAX_SHOT)
        b_end = min(g1, f_end + max_shot)
        if PROFILE.get("broll_heavy") and g1 >= total - 0.01 and b_end > total - 1.2:
            b_end = max(f_end + MIN_COVER, total - 1.2)  # brief face at the end
        if g1 - b_end < AROLL_MIN:
            b_end = g1                                 # no face sliver before the next stretch
        ce = [c for c in real_cuts if f_end + MIN_COVER <= c < b_end and b_end - c < 1.5]
        if ce and b_end < g1:
            b_end = ce[-1]                             # end on a cut too
        if b_end - f_end >= MIN_COVER:
            slots.append({"start": f_end, "end": b_end, "kind": "regular"}); pos = b_end
            if face_target > 0:
                last_face_end = f_end
        else:
            pos = g1
    for c in real_cuts:                                # 2) every other jump cut gets a short cover
        if any(s["start"] - 0.03 <= c <= s["end"] + 0.03 for s in slots) or _inside(c, no_cover) or _inside(c, keep_cuts):
            continue
        prev = max([s for s in slots if s["end"] <= c], key=lambda s: s["end"], default=None)
        nxt = min([s for s in slots if s["start"] >= c], key=lambda s: s["start"], default=None)
        if prev and prev["kind"] == "regular" and c - prev["end"] <= 2.5 and c - prev["start"] <= MAX_SHOT + 1:
            prev["end"] = c; continue                  # the shot before simply runs to the cut
        if nxt and nxt["kind"] == "regular" and nxt["start"] - c <= 2.5 and nxt["end"] - c <= MAX_SHOT + 1:
            nxt["start"] = c; continue                 # or the next shot starts on it
        t0 = max(c - 1.0, prev["end"] if prev else 0.0, t_open)
        t1 = min(c + MIN_COVER, nxt["start"] if nxt else total)
        if t1 - t0 >= 2.0 and not _overlaps(t0, t1, no_cover):
            slots.append({"start": t0, "end": t1, "kind": "cut", "cut": c})
    if COVER <= 40:
        # Face carries the review: keep only every third jump-cut cover, he accepts visible cuts.
        n = 0; kept = []
        for s in sorted(slots, key=lambda x: x["start"]):
            if s["kind"] == "cut":
                n += 1
                if n % 3:
                    continue
            kept.append(s)
        slots = kept
    slots.sort(key=lambda s: s["start"])
    for i, s in enumerate(slots):
        s["id"], s["start"], s["end"] = f"S{i}", round(s["start"], 3), round(s["end"], 3)
    return slots


def slot_words(lines, a, b, pad=0.6):
    ws = [w for l in lines for w in l.get("w", []) if a - pad <= (w[0] + w[1]) / 2 <= b + pad]
    ban = [w for w in ws if re.sub(r"[^a-z]", "", w[2].lower()) == "banana"]
    if ws and len(ban) >= 3:   # his "banana" marker: he wants b-roll here; give the AI the words around it
        allw = [w for l in lines for w in l.get("w", [])]
        before = [w[2] for w in allw if a - 6 <= w[1] <= a and "banana" not in w[2].lower()]
        after = [w[2] for w in allw if b <= w[0] <= b + 6 and "banana" not in w[2].lower()]
        return f"(banana marker: McKay wants b-roll here, sound muted) before: {' '.join(before)} / after: {' '.join(after)}"
    return " ".join(w[2] for w in ws) or "(no words)"


def slot_file(lines, a, b):
    l = next((l for l in lines if l["start"] < b and l["end"] > a), None)
    return Path(l["file"]).stem if l else "?"


STOP = {"the","a","an","and","or","to","of","it","is","this","that","with","for","you","i","in","on","so","but","have","has","are","was","be","at","as","if","when","what","how","can","do","does","just","like","get","got","one","two","really","very","also","then","there","here","will","would","about","into","from","they","them","its","my","your","me","we","he","she","not","no","yes","up","out","all","any","more","most","other","some","such","only","own","same","than","too","s","t","don","now","let","look","see","say","says","said","talk","talking","thing","things","way","lot","bit","kind","sort","pretty","actually","basically","going","go","went","come","came","take","took","make","made","use","using","used"}
def relevance(seg, says):
    """Distinctive word overlap between narration and segment description/action/tags."""
    sw = {w for w in re.findall(r"[a-z0-9]+", (says or "").lower()) if w not in STOP and len(w) > 2}
    dw = {w for w in re.findall(r"[a-z0-9]+", " ".join(str(seg.get(k) or "") for k in ("desc","description","action","subject","shot_type","tags")).lower()) if w not in STOP}
    return len(sw & dw)

def slots_main(args, project, ai, cut, prods, lines, cuts, holds, total, cat):
    pieces_all, demo, active_demo, focus = focus_and_demo(ai, project, cut, lines)
    if PROFILE.get("broll_heavy"):
        # Narration over b-roll is the vertical default; on-camera demo/focus stretches do not
        # keep the face up, and quote graphics can sit over b-roll. Callout overlays stay clear.
        demo, active_demo, focus = [], [], []
        gfx = overlay_windows(ai, pieces_all)
    else:
        gfx = quote_graphic_windows(ai, pieces_all) + overlay_windows(ai, pieces_all)
    inserts = [(p["tl_start"], p["tl_end"]) for p in pieces_all if p["kind"] == "insert"
               and not (FOCUS_MODE != "none" and FOCUS_RE.search(Path(p["file"]).stem))]
    no_cover = sorted(holds + gfx + inserts + (focus if FOCUS_MODE == "none" else []))
    no_fill = sorted(no_cover + demo + focus)
    # Opening pattern: hero, face, hero (see OPENING). The face gap may sit in a
    # no-fill stretch, that is fine, it is his face. The two hero windows may not
    # cover a demo, hold, callout or Setup stretch that must be seen.
    hero_blocked = [w for w in OPENING if _overlaps(w[0], w[1], no_fill)]
    hero_ok = bool(_style.get("broll.hero_open", True)) and not hero_blocked and total > 30  # hero open standard landscape review 2026-12-23, face between heroes
    if hero_blocked and total > 30:
        print(f"Opening pattern skipped: hero window(s) {hero_blocked} overlap a demo, hold or "
              "Setup stretch that must be seen. Question for McKay: opening narration is a demo, "
              "so the video opens on the A-roll instead of hero, face, hero.")
        try:
            sys.path.insert(0, str(AI_OPS / "scripts")); import progress as _prog
            _prog.question(str(project), "Opening hero pattern skipped: the first seconds are a demo, "
                           "hold or Setup stretch that must be seen, so no hero b-roll was placed.")
        except Exception:
            pass
    t_open = OPENING_END if hero_ok else 0.0
    slots = layout_slots(total, t_open, cuts, no_fill, no_cover, active_demo if COVER_CUTS else [],
                         rng=VAR["rng"], jitter=bool(VAR["params"].get("slot_jitter")))
    if not COVER_CUTS:
        slots = [s for s in slots if s["kind"] == "regular"]
    for s in slots:
        s["says"] = slot_words(lines, s["start"], s["end"])
        s["file"] = slot_file(lines, s["start"], s["end"])
    print(f"Slots: {sum(s['kind'] == 'regular' for s in slots)} regular, {sum(s['kind'] == 'cut' for s in slots)} "
          f"jump-cut covers, {sum(s['end'] - s['start'] for s in slots):.0f}s of {fmt(total)}" + (", hero open" if hero_ok else ""))
    coverage_budget(total, holds, sum(s["end"] - s["start"] for s in slots) + (sum(b - a for a, b in OPENING) if hero_ok else 0),
                    cat, "slots")
    picks, hero = {}, []
    if not args.no_llm and slots:
        base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1"); model = os.environ.get("AIOPS_LLM_MODEL", "qwen4")
        try:
            urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5)
        except Exception:
            subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "start"])
        catalog_txt = catalog_text(cat)
        notes = json.loads((ai / "project-plan.json").read_text(encoding="utf-8")).get("broll_notes", "") if (ai / "project-plan.json").is_file() else ""

        def ask(todo, want_hero):
            user = (f"PRODUCTS: {prods}\n\n" + (f"McKAY'S B-ROLL WISHES (follow them): {notes}\n\n" if notes else "")
                    + f"CATALOG:\n{catalog_txt}\n\nSLOTS:\n" + "\n".join(
                        f"{s['id']} | {fmt(s['start'])}-{fmt(s['end'])} | {s['end'] - s['start']:.1f}s | {s['kind']}"
                        f"{', NO SCREEN' if aroll_shows_phone(s['start'], s['end']) else ''} | {s['file']} | "
                        f"CAMERA: {aroll_label(s['start'], s['end'])} | SAYS: {s['says']}" for s in todo)
                    + ("" if want_hero else "\n\nhero is already chosen: leave it empty."))
            try:
                return llm(base, model, RULES + orientation_prompt_override(), user)
            except Exception as e:
                print(f"AI request failed ({e})"); return {}

        for rnd in range(2):   # round 2 asks again only for slots the AI skipped or answered with unknown ids
            todo = [s for s in slots if s["id"] not in picks]
            if not todo:
                break
            if rnd:
                print(f"Asking the AI again for {len(todo)} slots it did not answer")
            for i in range(0, len(todo), SLOT_CHUNK):
                res = ask(todo[i:i + SLOT_CHUNK], not hero)
                ids = {s["id"] for s in todo[i:i + SLOT_CHUNK]}
                for p in res.get("pick", []) if isinstance(res, dict) else []:
                    if not isinstance(p, dict) or p.get("slot") not in ids:
                        continue
                    sq = p.get("segments") if isinstance(p.get("segments"), list) else [p.get("segment"), p.get("alt")]
                    if any(isinstance(x, str) and (x in cat or x == "face") for x in sq):
                        picks[p["slot"]] = p
                if not hero and isinstance(res, dict):
                    hero = [h for h in res.get("hero", []) if h in cat][:2]
        subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "stop"])
    # Place the AI's picks. Source footage: the picked segment, running on into the next segment of the same clip.
    used, items = {}, []
    summary = {"ai": 0, "ai-alt": 0, "filler": 0, "hero": 0, "face": 0, "empty": 0, "repair": 0}
    gated_logged = set()

    def extent(seg_id):
        # Audit fix: a shot stops at its segment boundary unless the next segment of the same clip
        # shows the same product (one continuous shot of the same thing).
        s = cat[seg_id]
        nxt = next((v for v in cat.values() if v["clip"] == s["clip"] and abs(v["start"] - s["end"]) < 0.05), None)
        same_product = bool(nxt) and s.get("on_screen") not in ("", "?", "none", None) \
            and nxt.get("on_screen") == s.get("on_screen")
        return s["start"], (nxt["end"] if same_product else s["end"])

    def window(seg_id, need, start_at=None):
        a0, a1 = extent(seg_id); s_end = cat[seg_id]["end"]
        starts = []
        if start_at is not None:
            starts.append(max(a0, min(start_at, max(a0, a1 - need))))
        a = a0
        while a + need <= a1 + 0.01:
            starts.append(round(a, 3)); a += 0.5
        valid = [a for a in starts
                 if a + need <= a1 + 0.01 and a <= s_end - min(need, 1.0) + 0.01 and
                 (REUSE or all(a + need <= u0 or a >= u1 for u0, u1 in used.get(cat[seg_id]["clip"], [])))]
        if not valid:
            return None
        # Seeded window jitter: same shot, different seconds. A hinted start
        # (hero keyframe) always wins, so the opening stays on the best moment.
        if start_at is None and VAR["params"].get("window_jitter") and VAR["rng"] is not None and len(valid) > 1:
            return VAR["rng"].choice(valid)
        return valid[0]

    def put(seg_id, t0, t1, why, conf, source, says="", src_hint=None, allow_repeat=False):
        gate = seg_gate(cat.get(seg_id))
        if gate:
            if seg_id not in gated_logged:
                gated_logged.add(seg_id)
                print(f"  segment {seg_id} refused: {gate}")
            return False
        variety_window = 6 if PROFILE.get("broll_heavy") else 20
        if not allow_repeat and any(abs(t0 - i["tl_end"]) < variety_window and i["clip"] == cat[seg_id]["clip"] and source not in ("filler",) for i in items):
            return False  # variety guard: same clip again too soon (shorter window for vertical, smaller pool)
        w = window(seg_id, t1 - t0, start_at=src_hint)
        if w is None:
            return False
        s = cat[seg_id]
        items.append({"tl_start": round(t0, 3), "tl_end": round(t1, 3), "segment": seg_id, "clip": s["clip"],
                      "src_start": round(w, 3), "product": "", "why": why, "confidence": conf, "desc": s["desc"],
                      "line": says[:120], "source": source})
        used.setdefault(s["clip"], []).append((w, w + t1 - t0)); summary[source] += 1
        return True

    if hero_ok:
        opening_text = " ".join(l["text"] for l in lines if l["start"] < 12)
        heroes = pick_heroes(cat, opening_text, llm_hero=hero, rng=VAR["rng"],
                             margin=VAR["params"].get("hero_margin", 0.0))
        for (h, score, why), (t0, t1) in zip(heroes, OPENING):
            put(h, t0, t1, f"hero open (score {score}: {', '.join(why[:4])})",
                hero_conf(cat[h]), "hero", opening_text,
                src_hint=hero_window_start(cat[h], t1 - t0))
        print("Opening pattern: hero 0.0-1.5s, his face 1.5-3.0s, hero 3.0-5.5s, then normal slots")
    face_lines = []
    slot_fill = {}   # slot id -> seconds placed (face slots are not repaired)
    def fit(seg_id, need):
        """Longest free piece of this segment, up to need seconds (at least MIN_PIECE)."""
        n = need
        while n >= MIN_PIECE - 0.01:
            if window(seg_id, n) is not None:
                return n
            n = round(n - 0.25, 2)
        return 0

    for s in slots:
        p = picks.get(s["id"])
        seq = [x for x in (p or {}).get("segments", []) if x in cat or x == "face"]
        if p and not seq:   # older answer shape: segment / alt
            seq = [x for x in (p.get("segment"), p.get("alt")) if x in cat or x == "face"]
        if seq[:1] == ["face"]:
            if PROFILE.get("broll_heavy") and s["start"] >= 2.0 and s["end"] <= total - 2.0:
                summary["empty"] += 1; slot_fill[s["id"]] = 0; continue  # vertical: repair fills with b-roll
            face_lines.append(s["says"][:100]); summary["face"] += 1; slot_fill[s["id"]] = -1; continue
        seq = [x for x in dict.fromkeys(seq) if x in cat]
        # Relevance + variety (2026-12-23): specific match first, unused footage preferred,
        # unrelated low-confidence picks stay on his face.
        seq.sort(key=lambda x: (-relevance(cat[x], s["says"]), len(used.get(cat[x]["clip"], []))))
        if seq and not PROFILE.get("broll_heavy") and relevance(cat[seq[0]], s["says"]) == 0 and (p.get("confidence") or 0) < 0.6 and s["kind"] == "regular":
            face_lines.append(s["says"][:100]); summary["face"] += 1; slot_fill[s["id"]] = -1
            print(f"  {s['id']}: no specific b-roll match, kept on face")
            continue
        # Variety sampling: the AI returns its choices in order with one confidence
        # for the pick. Implied confidences step down by rank; at Medium the first
        # shot is sampled among choices within 0.15 of the top (rank weights
        # 0.55/0.30/0.15), at High within 0.30 (0.40/0.35/0.25) with an
        # avoid-repeat penalty against the previous run's segments.
        if len(seq) > 1 and VAR["params"].get("sample_margin") and VAR["rng"] is not None:
            import variety as _variety
            margin = VAR["params"]["sample_margin"]
            weights = [0.55, 0.30, 0.15] if margin <= 0.15 else [0.40, 0.35, 0.25]
            pool = seq[:3]
            cand = []
            for rank, seg_id in enumerate(pool):
                if rank * 0.07 > margin and rank:
                    continue
                w = weights[rank]
                if VAR["params"].get("avoid_repeat") and seg_id in VAR["prev"]:
                    w *= 0.25
                cand.append((seg_id, w))
            chosen = _variety.weighted_choice(VAR["rng"], cand)
            if chosen != seq[0]:
                VAR["sampled"] += 1
                seq = [chosen] + [x for x in seq if x != chosen]
            else:
                VAR["top"] += 1
        if not seq:
            summary["empty"] += 1; slot_fill[s["id"]] = 0; continue
        a, b, why, conf = s["start"], s["end"], (p.get("why") or "")[:100], p.get("confidence", 0)
        lab = ("hide jump cut: " if s["kind"] == "cut" else "") + why
        clip0, st0 = cat[seq[0]]["clip"], cat[seq[0]]["start"]
        # Audit fix: filler is only the segments immediately adjacent to the AI's first pick in the
        # same clip, never any later segment of that clip (which may show something else entirely).
        base_seg = cat[seq[0]]
        more = sorted((k for k, v in cat.items() if v["clip"] == clip0 and k not in seq
                       and (abs(v["start"] - base_seg["end"]) < 0.05 or abs(v["end"] - base_seg["start"]) < 0.05)),
                      key=lambda k: abs(cat[k]["start"] - st0))
        t, placed = a, 0
        for k, seg in enumerate(seq + more):   # the AI's shots in its order, then the rest of its first clip
            if b - t < 0.3:
                break
            left = b - t
            if is_screen(cat[seg]) and aroll_shows_phone(t, b):
                continue   # his rule: no screen recording where the camera already shows the phone; next AI choice
            # Vary piece lengths (2026-12-22): cap each shot at a drawn target
            # so many features can each get a short segment instead of one
            # uniform block. Last piece in the slot may fill the remainder.
            cap = left
            if VAR["rng"] is not None and k < len(seq) + len(more) - 1 and left > 3.0:
                cap = min(left, VAR["rng"].uniform(1.8, 4.5))
            n = fit(seg, cap)
            if not n and cap < left:
                n = fit(seg, left)
            if n and left - n < MIN_PIECE and left - n > 0.3:   # don't leave a sliver: shorter piece, or skip
                n = round(left - MIN_PIECE, 2) if left - MIN_PIECE >= MIN_PIECE else 0
            if not n:
                continue
            src = "filler" if k >= len(seq) else ("ai" if k == 0 else "ai-alt")
            if put(seg, t, t + n, lab if src != "filler" else "filler (rest of the AI's clip): " + why,
                   conf if src != "filler" else min(conf or 0.5, 0.5), src, s["says"]):
                t += n; placed += 1
        slot_fill[s["id"]] = t - a
        if not placed:
            summary["empty"] += 1
        elif b - t >= 0.3:
            print(f"  {s['id']} {fmt(a)}-{fmt(b)}: {b - t:.1f}s left on A-roll (no free footage in the AI's picks)")
    # Audit fix: repair pass for empty (or badly underfilled) slots. Prefer segments adjacent to the
    # neighbouring shots, then the same product as a neighbour, then any product shot. The vision
    # gate in put() and the screen rule still apply; repair shots are labelled and low confidence.
    repaired = 0
    for s in slots:
        filled = slot_fill.get(s["id"], 0)
        if filled < 0:
            continue   # the AI chose his face here
        t0 = s["start"] + filled
        if s["end"] - t0 < MIN_PIECE:
            continue
        neighbours = [i for i in items if i["tl_end"] <= s["start"] + 0.01 or i["tl_start"] >= s["end"] - 0.01]
        neighbours.sort(key=lambda i: min(abs(i["tl_end"] - s["start"]), abs(i["tl_start"] - s["end"])))
        cands = []
        if PROFILE.get("broll_heavy"):
            cands += sorted(cat, key=lambda k: (-relevance(cat[k], s["says"]), not cat[k].get("pv"),
                                                len(used.get(cat[k]["clip"], []))))
        for nb in neighbours[:2]:
            nseg = cat.get(nb.get("segment"), {})
            cands += [k for k, v in cat.items() if v["clip"] == nseg.get("clip")
                      and (abs(v["start"] - nseg.get("end", -9)) < 0.05 or abs(v["end"] - nseg.get("start", -9)) < 0.05)]
            if nseg.get("on_screen") not in ("", "?", "none", None):
                cands += [k for k, v in cat.items() if v.get("on_screen") == nseg["on_screen"]]
        cands += sorted((k for k, v in cat.items() if v.get("pv")),
                        key=lambda k: -(cat[k].get("on_screen_conf") or 0))
        cands += list(cat)
        for seg in dict.fromkeys(cands):
            if s["end"] - t0 < MIN_PIECE:
                break
            if is_screen(cat[seg]) and aroll_shows_phone(t0, s["end"]):
                continue
            left = s["end"] - t0
            n = fit(seg, left)
            if n and 0.3 < left - n < MIN_PIECE:
                n = round(left - MIN_PIECE, 2) if left - MIN_PIECE >= MIN_PIECE else 0
            if n and (put(seg, t0, t0 + n, "repair: filled an empty slot (check this shot)",
                         min(hero_conf(cat[seg]), 0.5), "repair", s["says"])
                      or (PROFILE.get("broll_heavy") and put(seg, t0, t0 + n,
                         "repair: filled an empty vertical slot (check this shot)",
                         min(hero_conf(cat[seg]), 0.5), "repair", s["says"], allow_repeat=True))):
                t0 += n; repaired += 1
                if filled == 0 and summary["empty"]:
                    summary["empty"] -= 1
                filled = t0 - s["start"]
        if s["end"] - t0 >= MIN_PIECE:
            print(f"  {s['id']} {fmt(s['start'])}-{fmt(s['end'])}: still {s['end'] - t0:.1f}s on A-roll after repair (no gated, free footage)")
    if repaired:
        print(f"Repair pass filled {repaired} piece(s) in empty slots")
    items.sort(key=lambda x: x["tl_start"])
    print("Who chose the shots: " + summary_text(summary))
    return finish(args, project, ai, items, focus, pieces_all, cat, prods, holds, cuts, total, lines, face_lines, summary)


# ---------------- Rhythm pass (McKay, 2026-12-15) ----------------
# "Always try to have b-roll covering cuts so the viewer does not see the cuts. Roughly 20% A-roll and
#  80% b-roll: about 5-8 s of b-roll, then 1-2 s of A-roll. Don't show the same thing for too long."
# A-roll may stay longer only: under a graphic, for his opinions/verdicts, and on setup / unboxing /
# screencast A-roll (insert pieces). Everything here is deterministic; the LLM only chose the shots.
def overlay_windows(ai, pieces):
    """Timeline windows of the callouts / product labels (graphics-plan.json "overlays"): they point at things in
    the A-roll, so no b-roll may cover them (2026-12-18)."""
    f = ai / "graphics-plan.json"
    out = []
    try:
        import assembly
        for ov in json.loads(f.read_text(encoding="utf-8")).get("overlays") or []:
            if ov.get("approved") is False:
                continue
            t = assembly.src_to_tl(pieces, ov["source_file"], float(ov["src_start"]))
            if t is not None:
                out.append((t - 0.3, t + float(ov.get("hold_seconds") or 3) + 0.3))
    except (OSError, ValueError, KeyError):
        pass
    return out


def quote_graphic_windows(ai, pieces):
    """Where resolve_build.py really puts the quote-anchored graphics (by anchor quote, not anchor time)."""
    try:
        sys.path.insert(0, str(AI_OPS / "playbooks" / "video-prep" / "scripts"))
        import broll_graphics
        w = broll_graphics.existing_windows(ai)
        return w if w else graphic_windows(ai, pieces)
    except Exception:
        return graphic_windows(ai, pieces)


def graphic_windows(ai, pieces):
    f = ai / "graphics-plan.json"
    out = []
    if not f.is_file():
        return out
    main_file = next((p["file"] for p in pieces if p["kind"] != "hold"), None)
    import assembly
    def walk(x):
        if isinstance(x, dict):
            if "anchor_time_seconds" in x and x.get("graphic", True):
                t = assembly.src_to_tl(pieces, x.get("source_file") or main_file, float(x["anchor_time_seconds"] or 0))
                if t is not None:
                    out.append((t, t + float(x.get("hold_seconds") or 5)))
            for v in x.values(): walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    try:
        walk(json.loads(f.read_text(encoding="utf-8")))
    except Exception:
        pass
    return out


# McKay 2026-12-18: what the A-roll camera shows at each moment (aroll-index), so the AI and the fixed passes can
# follow his rules ("don't add a phone screencast when I'm already showing the phone").
AROLL_VIEW = []   # [(tl_start, tl_end, segment, file)], filled in main()
PHONE_RE = re.compile(r"\b(smart ?phones?|phones?|iphone|android phone|tablet|ipad|laptop|computer|monitor)\b", re.I)


def aroll_view(ai, pieces):
    f = ai / "aroll-index.json"
    out = []
    if not f.is_file():
        return out
    for c in json.loads(f.read_text(encoding="utf-8")).get("clips", []):
        for s in c.get("segments", []):
            a, b = hms(s["start"]), hms(s["end"])
            for pc in pieces:
                if pc["kind"] == "hold" or pc["file"].replace("\\", "/") != c["source_file"]:
                    continue
                x, y = max(a, pc["start"]), min(b, pc["end"])
                if y - x > 0.05:
                    out.append((pc["tl_start"] + x - pc["start"], pc["tl_start"] + y - pc["start"], s, pc["file"]))
    return sorted(out, key=lambda v: v[0])


def aroll_at(t):
    return next((v for v in AROLL_VIEW if v[0] - 0.01 <= t < v[1] + 0.01), None)


def aroll_shows_phone(t0, t1=None):
    """True when the A-roll camera shows a phone/screen anywhere in [t0, t1]."""
    t1 = t0 if t1 is None else t1
    for a, b, s, _f in AROLL_VIEW:
        if a < t1 + 0.01 and b > t0 - 0.01 and (s.get("shot_type") == "screencast" or PHONE_RE.search(s.get("description") or "")):
            return True
    return False


def aroll_label(t0, t1):
    """Short text of what the camera shows over a line, for the AI."""
    seen = []
    for a, b, s, f in AROLL_VIEW:
        if a < t1 and b > t0:
            d = f"{s.get('shot_type') or '?'}: {(s.get('description') or '').strip()[:90]}"
            if d not in seen:
                seen.append(d)
    return " / ".join(seen[:2]) or "?"


# McKay 2026-12-18: whether he is demonstrating goes by the FILE NAME, not by what the frame shows. A review
# is almost always him holding the product while he talks; that is not a demo. Only demo-type files (the focus
# files: Setup, Mic Test, ... plus anything named Test or Demo) count as demos. Style key broll.demo_files (regex).
DEMO_FILE_RE = re.compile(r"\btest|demo", re.I)
try:
    import style as _st2
    DEMO_FILE_RE = re.compile(_st2.get("broll.demo_files", DEMO_FILE_RE.pattern), re.I)
except Exception:
    pass


def is_demo_file(path):
    stem = Path(str(path).replace("\\", "/")).stem
    return bool(FOCUS_RE.search(stem) or DEMO_FILE_RE.search(stem))


def demo_windows(ai, pieces):
    """Timeline windows where the A-roll itself shows a product (aroll-index showing_product): he holds it up
    or demonstrates it on camera. McKay 2026-12-16: less b-roll there, but still cover the cuts."""
    f = ai / "aroll-index.json"
    out = []
    if not f.is_file():
        return out
    for c in json.loads(f.read_text(encoding="utf-8")).get("clips", []):
        for s in c.get("segments", []):
            if s.get("showing_product") is not True or not is_demo_file(c["source_file"]):
                continue   # Review and other talking-head files are never a demo (2026-12-18)
            a, b = hms(s["start"]), hms(s["end"])
            for pc in pieces:
                if pc["kind"] == "hold" or pc["file"].replace("\\", "/") != c["source_file"]:
                    continue
                x, y = max(a, pc["start"]), min(b, pc["end"])
                if y - x > 0.3:
                    out.append((pc["tl_start"] + x - pc["start"], pc["tl_start"] + y - pc["start"]))
    return sorted(out)


def rhythm(items, cuts, total, exempt, cat, used, free_window, line_at, assign, log=print, demo=None, keep_cuts=None):
    fill_ex = exempt + list(demo or [])   # no long-A-roll fill where he demonstrates on camera (cuts are still hidden)
    inside = lambda t, R: any(a <= t <= b for a, b in R)
    covered = lambda t: any(i["tl_start"] - 0.02 <= t <= i["tl_end"] + 0.02 for i in items)
    real_cuts = [c for c in cuts if 0.05 < c < total - 0.05]

    def pick(t, near=None):
        """A shot for time t: the line's own shot, else more of a neighbour's clip, else any free product shot."""
        l = line_at(t); a = assign.get(l["id"]) if l else None
        cands = []
        if a and a.get("segment") in cat: cands.append(a["segment"])
        talked = (a or {}).get("product") or (cat.get((a or {}).get("segment"), {}) or {}).get("tag", "")
        if talked:  # footage of the product he is talking about right now comes first
            same = [k for k, v in cat.items() if v.get("tag") == talked]
            if near: same.sort(key=lambda k: cat[k]["clip"] != near["clip"])
            cands += same
        if near: cands += [k for k, v in cat.items() if v["clip"] == near["clip"]]
        cands += [k for k, v in cat.items() if v.get("pv")] + list(cat)
        return cands

    def add(t0, t1, why, near=None):
        need = t1 - t0
        no_screen = aroll_shows_phone(t0, t1)
        for seg in pick(t0, near):
            if seg_gate(cat.get(seg)):
                continue   # audit fix: low vision confidence / severe quality issue
            if no_screen and is_screen(cat[seg]):
                continue   # McKay 2026-12-18: the camera already shows the phone
            w = free_window(seg, need)
            if w is not None:
                s = cat[seg]
                it = {"tl_start": round(t0, 3), "tl_end": round(t1, 3), "segment": seg, "clip": s["clip"], "src_start": round(w, 3),
                      "product": (assign.get((line_at(t0) or {}).get("id"), {}) or {}).get("product", ""), "why": why,
                      "confidence": 0.5, "desc": s["desc"]}
                items.append(it); used.setdefault(s["clip"], []).append((w, w + need)); items.sort(key=lambda x: x["tl_start"])
                return it
        return None

    # 1) Fill long A-roll stretches: leave 1-2 s of face (never across a cut), b-roll 5-8 s in between.
    filled, pos, guard = 0, 0.0, 0
    while pos < total - 0.05 and guard < 2000:
        guard += 1
        on = next((i for i in items if i["tl_start"] <= pos + 0.01 < i["tl_end"]), None)
        if on:
            pos = on["tl_end"]; continue
        ex = next(((x, y) for x, y in fill_ex if x <= pos + 0.01 < y), None)
        if ex:
            pos = ex[1]; continue
        gap0 = pos
        gap1 = min([i["tl_start"] for i in items if i["tl_start"] > pos + 0.01] + [x for x, y in fill_ex if x > pos + 0.01] + [total])
        done = False
        if gap1 - gap0 > AROLL_MAX + 0.01:
            f_end = gap0 + AROLL_TARGET                     # 1-2 s of face first ...
            cs = [c for c in real_cuts if gap0 + AROLL_MIN <= c <= gap0 + AROLL_MAX]
            if cs:
                f_end = cs[0]                               # ... ending on a cut (the shot change hides it)
            elif any(gap0 < c < f_end for c in real_cuts):
                f_end = min(c for c in real_cuts if gap0 < c < f_end)
            b_end = min(gap1, f_end + MAX_SHOT)
            if gap1 - b_end < AROLL_MIN:
                b_end = gap1                                # no face sliver before the next shot
            ce = [c for c in real_cuts if f_end + MIN_COVER <= c < b_end and b_end - c < 1.5]
            if ce and b_end < gap1:
                b_end = ce[-1]                              # end on a cut too
            if b_end - f_end >= MIN_COVER:
                prev = max([i for i in items if i["tl_end"] <= gap0 + 0.01], key=lambda i: i["tl_end"], default=None)
                if add(f_end, b_end, "rhythm: no long A-roll", prev):
                    filled += 1; pos = b_end; done = True
        if not done:
            pos = gap1
    def src_floor(seg_id):
        """Earliest source time a shot may reach back to: its segment start, or the start of the segment
        right before it in the same clip when that one shows the same product (one continuous shot)."""
        s0 = cat[seg_id]
        prev_seg = next((v for v in cat.values() if v["clip"] == s0["clip"] and abs(v["end"] - s0["start"]) < 0.05), None)
        if prev_seg and prev_seg.get("tag") and prev_seg.get("tag") == s0.get("tag"):
            return prev_seg["start"]
        return s0["start"]

    # 2) Hide every jump cut: A-roll must never be on screen on both sides of a cut.
    hidden, kept_demo = 0, 0
    for c in real_cuts:
        if covered(c - 0.03) or covered(c + 0.03) or inside(c, exempt):
            continue
        if keep_cuts and inside(c, keep_cuts):
            kept_demo += 1   # McKay 2026-12-18: "when a jump cut occurs during an important product demonstration,
            continue         # prioritize preserving the demonstration over hiding the edit"
        prev = max([i for i in items if i["tl_end"] <= c], key=lambda i: i["tl_end"], default=None)
        nxt = min([i for i in items if i["tl_start"] >= c], key=lambda i: i["tl_start"], default=None)
        room = lambda i, d: cat[i["segment"]]["end"] - (i["src_start"] + i["tl_end"] - i["tl_start"]) >= d
        if prev and c - prev["tl_end"] <= 2.5 and room(prev, c - prev["tl_end"]) and c - prev["tl_start"] <= MAX_SHOT + 1:
            prev["tl_end"] = round(c, 3); hidden += 1; continue
        if nxt and nxt["tl_start"] - c <= 2.5 and nxt["src_start"] - (nxt["tl_start"] - c) >= src_floor(nxt["segment"]) and nxt["tl_end"] - c <= MAX_SHOT + 1:
            nxt["src_start"] = round(nxt["src_start"] - (nxt["tl_start"] - c), 3); nxt["tl_start"] = round(c, 3); hidden += 1; continue
        if nxt and 0 < nxt["tl_start"] - c <= 1.0:  # its source can't reach back: slide the whole shot earlier instead
            d = nxt["tl_start"] - c; new_end = nxt["tl_end"] - d
            if new_end - c >= MIN_COVER and not any(new_end - 0.03 < x <= nxt["tl_end"] + 0.03 for x in real_cuts):
                nxt["tl_start"], nxt["tl_end"] = round(c, 3), round(new_end, 3); hidden += 1; continue
        t0 = max(c - 1.0, prev["tl_end"] if prev else 0.0); t1 = min(c + MIN_COVER, nxt["tl_start"] if nxt else total)
        if t1 - t0 >= 2.0 and add(t0, t1, "rhythm: hide jump cut", prev):
            hidden += 1
    # 3) Don't stay on b-roll too long: after ~MAX_SHOT+4 s of back-to-back b-roll, show 1-1.5 s of face
    #    at a clip boundary, as long as no cut falls inside that face moment.
    broke = 0
    items.sort(key=lambda x: x["tl_start"])
    run_start = None
    for k, it in enumerate(items):
        if k == 0 or it["tl_start"] - items[k - 1]["tl_end"] > 0.05:
            run_start = it["tl_start"]
        if it["tl_end"] - run_start > MAX_SHOT + 4 and k + 1 < len(items) and items[k + 1]["tl_start"] - it["tl_end"] <= 0.05:
            a, b = it["tl_end"] - AROLL_TARGET, it["tl_end"]
            if a - it["tl_start"] >= MIN_COVER and not any(a - 0.05 <= c <= b + 0.05 for c in real_cuts):
                it["tl_end"] = round(a, 3); broke += 1; run_start = items[k + 1]["tl_start"]
    # report
    vis = [c for c in real_cuts if not covered(c - 0.03) and not covered(c + 0.03) and not inside(c, exempt)
           and not (keep_cuts and inside(c, keep_cuts))]
    if kept_demo:
        log(f"rhythm: left {kept_demo} jump cuts visible during his on-camera demos (your rule: the demo comes first)")
    cov = sum(i["tl_end"] - i["tl_start"] for i in items) / max(1.0, total)
    log(f"rhythm: filled {filled} long A-roll stretches, hid {hidden} jump cuts, broke {broke} long b-roll runs; "
        f"b-roll {100 * cov:.0f}%, visible jump cuts left {len(vis)}" + (f" at {[round(c, 1) for c in vis]}" if vis else ""))
    return vis


if __name__ == "__main__":
    sys.exit(main())
