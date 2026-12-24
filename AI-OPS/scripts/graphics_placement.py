"""Graphics corner placement: top-left by default (McKay, 2026-12-24).

The builder asks this module for every auto-placed graphic. It looks at the
indexed frame information for the shot under the graphic (empty_zones and
zone_texture_motion from the A-roll and B-roll indexes, free_zones and
face/product position when an index carries them, showing_product and
shot_type, plus the B-roll plan item and any staging index segment with
zone data) and at the measured corner scores of the actual frame.

Rules:
- Default corner is top-left.
- Top-right is used when the indexed or measured information says top-left
  is busy or would cover the face or the product.
- Bottom-left is used only when both top corners are busy and the index
  says bottom-left is clear. It must never cover the person or product.
- Bottom-right is never auto-chosen (screencast face picture-in-picture
  sits there, and McKay does not want graphics there).
- A planned zone is only a hint. A bottom-left or bottom-right hint from
  an older plan is overridden, not obeyed.
"""
import json
from pathlib import Path

CORNERS = ("tl", "tr", "bl")  # auto-placement candidates, in preference order
LONG = {"tl": "top-left", "tr": "top-right", "bl": "bottom-left", "br": "bottom-right"}
SHORT = {v: k for k, v in LONG.items()}
# How much calmer another corner must be before it beats the default.
PREFERENCE = {"tl": 0.0, "tr": 18.0, "bl": 45.0}

_CACHE = {}


def normalize_zone(zone):
    """A planned zone as a safe hint: top corners stay, anything else
    (bottom-left, bottom-right, missing, unknown) becomes top-left."""
    z = SHORT.get(str(zone or "").strip().lower(), str(zone or "").strip().lower())
    return LONG[z] if z in ("tl", "tr") else "top-left"


def _position(obj):
    if isinstance(obj, dict) and obj.get("present"):
        return str(obj.get("position") or "").strip().lower()
    return ""


def choose_corner(scores=None, segment=None, hint=None, occupied=()):
    """Pick a corner. scores: measured {tl,tr,bl,br} busy-ness, lower is
    calmer (resolve_build.corner_scores), or None. segment: the indexed
    segment under the graphic, or None. hint: planned zone, or None.
    occupied: corners already taken at this moment.
    Returns (corner, reason, adjusted_scores)."""
    seg = segment or {}
    empty = set(seg.get("empty_zones") or []) | set(seg.get("free_zones") or [])
    zone_tm = seg.get("zone_texture_motion") or {}
    face_pos = _position(seg.get("face"))
    product_pos = _position(seg.get("product"))
    hint_short = SHORT.get(str(hint or "").strip().lower(),
                           str(hint or "").strip().lower())
    adjusted, notes = {}, {}
    for c in CORNERS:
        long_name = LONG[c]
        vert, side = long_name.split("-")
        base = 25.0
        if scores and c in scores:
            try:
                base = float(scores[c])
            except (TypeError, ValueError):
                base = 25.0
        value = base + PREFERENCE[c]
        why = []
        if long_name in empty:
            value -= 30.0
            why.append(f"index says {long_name} is empty")
        elif side in empty or vert in empty:
            value -= 8.0
            why.append(f"index says the {side if side in empty else vert} is empty")
        tm = zone_tm.get(long_name)
        if tm:
            try:
                value += float(tm[0]) * 0.30 + float(tm[1]) * 0.70
            except (TypeError, ValueError, IndexError):
                pass
        for label, pos, weight in (("face", face_pos, 70.0), ("product", product_pos, 55.0)):
            if not pos or pos == "none":
                continue
            if pos == side:
                value += weight if vert == "top" or label == "product" else weight * 0.7
                why.append(f"{label} is on the {side}")
            elif pos == "center":
                value += 22.0 if vert == "top" else 12.0
            elif pos == "full-frame":
                value += 15.0
        if seg.get("showing_product"):
            # The product is held up big, usually center and low: keep the
            # graphic out of the bottom-left where his hand and body are.
            value += 35.0 if c == "bl" else 8.0
            if c == "bl":
                why.append("product held up in the shot")
        if seg.get("shot_type") == "talking-head" and c == "bl":
            value += 20.0
            why.append("talking head, body fills the bottom")
        if hint_short == c and c in ("tl", "tr"):
            value -= 6.0
        adjusted[c] = round(value, 1)
        notes[c] = why
    occ = {o for o in (occupied or []) if o in CORNERS}
    candidates = [c for c in CORNERS if c not in occ] or list(CORNERS)
    corner = min(candidates, key=lambda c: (adjusted[c], CORNERS.index(c)))
    bits = []
    if corner == "tl":
        bits.append("default top-left")
    if notes.get(corner):
        bits.append("; ".join(notes[corner]))
    if corner != "tl" and notes.get("tl"):
        bits.append("top-left avoided: " + "; ".join(notes["tl"]))
    if hint_short in ("bl", "br"):
        bits.append(f"planned {LONG[hint_short]} hint overridden")
    if occ and corner in occ:
        bits.append("all clear corners occupied, kept the clearest")
    bits.append("bottom-right never auto-chosen")
    return corner, ", ".join(bits), adjusted


def _norm_rel(rel):
    return str(rel or "").replace("\\", "/").strip().lower()


def _load_json(path):
    try:
        stamp = (str(path), path.stat().st_mtime_ns, path.stat().st_size)
    except OSError:
        return None
    if stamp not in _CACHE:
        try:
            _CACHE[stamp] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _CACHE[stamp] = None
    return _CACHE[stamp]


def _segment_from_segments(segments, t):
    segs = [s for s in (segments or []) if isinstance(s, dict)
            and isinstance(s.get("start"), (int, float))
            and isinstance(s.get("end"), (int, float))]
    for s in segs:
        if s["start"] <= t < s["end"]:
            return s
    if segs:
        nearest = min(segs, key=lambda s: min(abs(t - s["start"]), abs(t - s["end"])))
        if min(abs(t - nearest["start"]), abs(t - nearest["end"])) <= 6.0:
            return nearest
    return None


def _segment_in_index(doc, rel, t):
    if not isinstance(doc, dict):
        return None
    clips = doc.get("clips") or []
    want, base = _norm_rel(rel), Path(_norm_rel(rel)).name
    matched = [c for c in clips if _norm_rel(c.get("source_file")) == want]
    if not matched:
        matched = [c for c in clips
                   if Path(_norm_rel(c.get("source_file"))).name == base]
    for clip in matched:
        seg = _segment_from_segments(clip.get("segments"), t)
        if seg is not None:
            return seg
    return None


def load_segment(ai_dir, rel, t, plan_item=None):
    """The indexed segment for source file rel at source time t, from the
    A-roll index, the B-roll index, or a staging index segment that carries
    zone data. A B-roll plan item's empty_zones are merged in when given.
    Returns None when nothing is indexed for that moment."""
    ai = Path(ai_dir)
    seg = None
    for name in ("aroll-index.json", "broll-index.json"):
        seg = _segment_in_index(_load_json(ai / name), rel, t)
        if seg is not None:
            break
    if seg is None:
        staging = ai / "staging-index"
        if staging.is_dir():
            base = Path(_norm_rel(rel)).name
            for f in sorted(staging.glob("*.json")):
                doc = _load_json(f)
                if not isinstance(doc, dict):
                    continue
                doc_file = doc.get("file") or doc.get("source_file") or ""
                if Path(_norm_rel(doc_file)).name not in (base, Path(base).stem + ".json"):
                    if _norm_rel(doc_file) != _norm_rel(rel):
                        continue
                cand = _segment_from_segments(doc.get("segments"), t)
                if cand and any(k in cand for k in
                                ("empty_zones", "free_zones", "face", "product")):
                    seg = cand
                    break
    if plan_item and plan_item.get("empty_zones"):
        seg = dict(seg or {})
        seg["empty_zones"] = list(plan_item["empty_zones"])
        if plan_item.get("desc") and not seg.get("description"):
            seg["description"] = plan_item["desc"]
    return seg


def indexed_summary(segment):
    """The placement-relevant indexed facts, for the build manifest."""
    if not segment:
        return {}
    out = {}
    for key in ("empty_zones", "free_zones", "shot_type", "showing_product",
                "product_shown", "subject", "product"):
        if segment.get(key) not in (None, "", []):
            out[key] = segment[key]
    for key in ("face", "product"):
        pos = _position(segment.get(key))
        if pos:
            out[key + "_position"] = pos
    if segment.get("description"):
        out["description"] = str(segment["description"])[:160]
    return out
