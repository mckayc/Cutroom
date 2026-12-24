"""Controlled variety for planner steps (McKay, 2026-12-19).

Reruns looked identical because every planner layer was deterministic. This module
adds seeded variety where choices are equivalent (which good b-roll shot, which
seconds of it, slot rhythm, borderline graphics) and nowhere else. Cut decisions,
disclosure, structure, banana fill, fact accuracy, privacy filtering, section
anchors and no-fill windows stay deterministic at every level.

One persistent seed per project version, stored in the work root's
_ai/progress.json under "variety" (callers pass the work root, so the Default
version keeps its seed at the project root and Version N keeps its own),
shown on the Cutroom main screen with a dice button, stamped into
broll-plan.json, graphics-plan.json and build-manifest.json, and shown in the
Edit Log. The seed is generated once for a new project and only changes when
McKay presses the dice, edits the field, or passes aiops.py edit --seed N
(2026-12-19 seed UX). Same seed reproduces the planner choices.
All randomness comes from random.Random(seed + step name), never global random.

Levels (directions setting broll-plan/variety, default medium):
  off    exact pre-variety behaviour: no shuffle, jitter or sampling, old temps
  low    catalog shuffle and source window jitter only, temps unchanged
  medium shuffle, weighted sampling among top candidates, window and slot
         jitter, hero varies among top scored shots, graphics cap rotation,
         planner temperatures broll 0.5 / graphics 0.35 with seed in payload
  high   stronger sampling margin, temps broll 0.7 / graphics 0.5, and an
         avoid-repeat penalty against the previous run's segment ids
"""
import hashlib, json, os, random, secrets, sys, time
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[1]
LEVELS = ("off", "low", "medium", "high")
PARAMS = {
    "off":    {"shuffle": False, "window_jitter": False, "slot_jitter": False,
               "sample_margin": 0.0, "hero_margin": 0.0, "graphics_rotation": False,
               "broll_temp": 0.2, "graphics_temp": 0.1, "avoid_repeat": False},
    "low":    {"shuffle": True, "window_jitter": True, "slot_jitter": False,
               "sample_margin": 0.0, "hero_margin": 0.0, "graphics_rotation": False,
               "broll_temp": 0.2, "graphics_temp": 0.1, "avoid_repeat": False},
    "medium": {"shuffle": True, "window_jitter": True, "slot_jitter": True,
               "sample_margin": 0.15, "hero_margin": 12.0, "graphics_rotation": True,
               "broll_temp": 0.5, "graphics_temp": 0.35, "avoid_repeat": False},
    "high":   {"shuffle": True, "window_jitter": True, "slot_jitter": True,
               "sample_margin": 0.30, "hero_margin": 20.0, "graphics_rotation": True,
               "broll_temp": 0.7, "graphics_temp": 0.5, "avoid_repeat": True},
}
PLANNER_STEPS = ("broll-plan", "graphics-plan")


def level(project=None):
    """Variety level from Direct the AI (broll-plan settings), default medium.
    project is the work root; per-video settings key off the source project,
    so a "version N" folder resolves to its parent video."""
    if project and not os.environ.get("AIOPS_PROJECT"):
        p = Path(project)
        source = p.parent if p.name.startswith("version ") and p.name[8:].isdigit() else p
        os.environ.setdefault("AIOPS_PROJECT", str(source))
    try:
        sys.path.insert(0, str(AI_OPS / "scripts"))
        import directions
        v = str(directions.setting("broll-plan", "variety") or "medium").lower()
    except Exception:
        v = "medium"
    return v if v in LEVELS else "medium"


def params(project=None):
    lv = level(project)
    return lv, dict(PARAMS[lv])


def _progress_file(project):
    return Path(project) / "_ai" / "progress.json"


def stored(project):
    """The variety record in progress.json, or {}."""
    try:
        d = json.loads(_progress_file(project).read_text(encoding="utf-8"))
        v = d.get("variety")
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def _version_seed(project):
    """Seed pinned in _ai/version.json at version creation, or None."""
    try:
        data = json.loads((Path(project) / "_ai" / "version.json").read_text(encoding="utf-8"))
        seed = data.get("seed")
        return int(seed) if isinstance(seed, int) else None
    except (OSError, ValueError, AttributeError):
        return None


def _save_seed(project, seed, source):
    sys.path.insert(0, str(AI_OPS / "scripts"))
    import progress
    d = progress.load(project)
    old = d.get("variety") if isinstance(d.get("variety"), dict) else {}
    keep = {k: old[k] for k in ("history", "timeline_seed", "timeline") if k in old}
    d["variety"] = {"seed": int(seed), "level": level(project), "source": source,
                    "set_at": time.strftime("%Y-%m-%d %H:%M:%S"), **keep}
    progress.save(project, d)
    try:   # keep the version snapshot in step when one exists
        if (Path(project) / "_ai" / "version.json").is_file():
            import versions as _versions
            _versions.update_snapshot(project, seed=int(seed))
    except Exception:  # noqa: BLE001 - the variety record above is the source of truth
        pass
    return d["variety"]


def set_seed(project, seed, source="main screen"):
    """McKay set the seed (dice, field, history click, --seed). Persists it."""
    seed = int(seed)
    if not 100000 <= seed <= 999999:
        raise ValueError("seed must be six digits")
    return _save_seed(project, seed, source)


def record_timeline(project, seed, timeline):
    """After a build: remember which seed made which timeline (last 8)."""
    if not seed or not timeline:
        return
    sys.path.insert(0, str(AI_OPS / "scripts"))
    import progress
    d = progress.load(project)
    v = d.get("variety") if isinstance(d.get("variety"), dict) else {}
    hist = [h for h in v.get("history", []) if isinstance(h, dict)]
    entry = {"seed": int(seed), "timeline": str(timeline),
             "at": time.strftime("%Y-%m-%d %H:%M")}
    if not hist or hist[-1].get("seed") != entry["seed"] or hist[-1].get("timeline") != entry["timeline"]:
        hist.append(entry)
    v["history"] = hist[-8:]
    v["timeline_seed"] = int(seed)
    v["timeline"] = str(timeline)
    d["variety"] = v
    progress.save(project, d)


def state(project):
    """Main-screen seed state. Auto-generates once for a new project."""
    cur = stored(project)
    seed = cur.get("seed")
    if not isinstance(seed, int):
        seed = new_seed()
        _save_seed(project, seed, "new project")
        cur = stored(project)
    tl_seed, tl_name = cur.get("timeline_seed"), cur.get("timeline")
    try:   # build manifest is the ground truth for the current timeline
        m = json.loads((Path(project) / "_ai" / "build-manifest.json").read_text(encoding="utf-8"))
        ms = (m.get("variety") or {}).get("seed")
        if isinstance(ms, int):
            tl_seed, tl_name = ms, m.get("timeline") or tl_name
    except (OSError, ValueError):
        pass
    return {"seed": seed, "level": level(project), "source": cur.get("source", ""),
            "timeline_seed": tl_seed, "timeline": tl_name,
            "differs": bool(tl_seed and tl_seed != seed),
            "history": list(reversed(cur.get("history", [])[-8:]))}


def new_seed():
    return secrets.randbelow(900000) + 100000   # six digits, easy to read and retype


def ensure_seed(project, supplied=None, force_new=False):
    """Resolve this run's seed. The stored per-project seed is the source of
    truth and never changes on its own (force_new is accepted for old callers
    and ignored). Only an explicitly supplied seed (--seed / queue item)
    replaces it. A new project gets one generated once. Returns (seed, source)."""
    if supplied is None:
        env = os.environ.get("AIOPS_VARIETY_SEED", "").strip()
        # env is set by aiops from the stored seed for planner steps; only a
        # seed that differs from stored counts as supplied by the caller
        try:
            supplied = int(env) if env and int(env) != stored(project).get("seed") else None
        except ValueError:
            supplied = None
    if supplied is not None:
        _save_seed(project, supplied, "supplied")
        return int(supplied), "supplied"
    cur = stored(project).get("seed")
    if isinstance(cur, int):
        return cur, "stored"
    pinned = _version_seed(project)
    if pinned is not None:
        _save_seed(project, pinned, "version snapshot")
        return pinned, "version snapshot"
    seed = new_seed()
    _save_seed(project, seed, "new project")
    return seed, "new project"


def seed_for(project):
    """Seed for a planner step: stored seed, else ensure one exists."""
    cur = stored(project).get("seed")
    if isinstance(cur, int):
        return cur
    return ensure_seed(project)[0]


def rng(project, step):
    """Seeded RNG for one step. Same seed and step gives the same stream."""
    seed = seed_for(project)
    digest = hashlib.sha1(f"{seed}:{step}".encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


def stamp(project, step):
    """Record stamped into plan and manifest files."""
    lv = level(project)
    return {"seed": seed_for(project), "level": lv, "step": step}


def weighted_choice(r, candidates):
    """candidates: [(item, weight), ...] with positive weights. Seeded pick."""
    total = sum(max(0.0, w) for _i, w in candidates)
    if not candidates or total <= 0:
        return candidates[0][0] if candidates else None
    x = r.random() * total
    for item, w in candidates:
        x -= max(0.0, w)
        if x <= 0:
            return item
    return candidates[-1][0]
