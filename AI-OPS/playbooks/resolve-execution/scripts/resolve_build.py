#!/usr/bin/env python3
"""Build the whole Resolve timeline in one run from the prep files.

Reads _ai/cut-list.json (A-roll), _ai/broll-plan.json (b-roll), Assets/graphics/*.mov (graphics),
_ai/graphics-plan.json (anchors). Makes brand-and-model name tags for every b-roll clip.
Follows playbooks/resolve-execution/PLAYBOOK.md: track standard, linked A-roll, banana holds muted
with blue markers, b-roll on V2 with audio on muted A2, tags on V4, graphics on V5, flags as yellow
markers. Writes _ai/build-manifest.json (used by compare_edit.py) and appends to progress.

Runs from any Python that can load Resolve's scripting library (Resolve must be open, external
scripting Local). Activity check first unless --go: if McKay is working in Resolve it stops.
Restores his project, timeline, page and playhead at the end.

Usage: aiops.py resolve-build <project> [--go] [--name "Timeline Name"]
"""
import argparse, hashlib, json, os, re, subprocess, sys, time
from pathlib import Path
import sys as _sys
from pathlib import Path as _P
_sys.path.insert(0, str(_P(__file__).resolve().parents[3] / "scripts"))
from product_files import product_files  # noqa: E402  (Product Info folder, or _ai/products in older projects)
import broll_source  # noqa: E402  (project b-roll source filter, e.g. Pixel 7 Pro only)
import graphics_placement  # noqa: E402  (top-left default corner choice from indexed frame info)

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
API = r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting"
os.environ.setdefault("RESOLVE_SCRIPT_API", API)
os.environ.setdefault("RESOLVE_SCRIPT_LIB", r"C:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll")
sys.path.append(API + r"\Modules")
FF = r"D:\AI\ffmpeg\ffmpeg.exe"
PY = r"C:\Python314\python.exe"
FPS = 30


RESOLVE_EXE = r"C:\Program Files\Blackmagic Design\DaVinci Resolve\Resolve.exe"


def connect(launch=True, wait=150):
    """Connect to Resolve; if it is closed, start it and wait for scripting to answer."""
    import DaVinciResolveScript as dvr
    r = dvr.scriptapp("Resolve")
    if r or not launch:
        if not r:
            sys.exit("Resolve is not reachable. Open Resolve (external scripting: Local) and retry.")
        return r
    if os.path.isfile(RESOLVE_EXE):
        print("Resolve is closed; starting it...", flush=True)
        subprocess.Popen([RESOLVE_EXE], creationflags=0x00000200 if os.name == "nt" else 0)
        t0 = time.time()
        while time.time() - t0 < wait:
            time.sleep(5)
            r = dvr.scriptapp("Resolve")
            if r and r.GetProjectManager():
                time.sleep(5)
                print(f"Resolve ready after {time.time() - t0:.0f} s", flush=True)
                return r
    sys.exit("Resolve is not reachable and could not be started. Open Resolve (Preferences > General > "
             "External scripting: Local) and retry. If this runs from another Windows account (Muse), "
             "run the build from Cutroom instead.")


def project_orientation(project):
    """Orientation is a project property (Cutroom graphics-style.json), not a destination."""
    for root in (Path(project), source_root(project)):
        try:
            o = json.loads((root / "_ai" / "graphics-style.json").read_text(encoding="utf-8-sig")).get("orientation")
            if o in ("landscape", "portrait"):
                return o
        except (OSError, ValueError, AttributeError):
            pass
    try:
        sys.path.insert(0, str(AI_OPS / "scripts"))
        import destinations as _dest
        o = _dest.config(_dest.destination_for(project))["defaults"].get("orientation")
        if o in ("landscape", "portrait"):
            return o
    except Exception:
        pass
    return "landscape"


def _set_settings(obj, values):
    """SetSettings where available, else SetSetting per key. Returns readback dict."""
    try:
        obj.SetSettings(values)
    except Exception:
        for k, v in values.items():
            try:
                obj.SetSetting(k, v)
            except Exception:
                pass
    try:
        return obj.GetSettings() or {}
    except Exception:
        return {}


def apply_resolution(pr, proj_name, orientation, existed):
    """Set 1080x1920 for portrait (1920x1080 landscape) without flipping a mixed project.

    A separate Short/Portrait/Vertical Resolve project gets vertical project settings, which is
    what makes Resolve show Use vertical resolution. If a portrait build ever lands in an existing
    landscape project, project settings stay put and only the new timeline gets custom settings,
    so landscape timelines are not impacted.
    """
    width, height = ("1080", "1920") if orientation == "portrait" else ("1920", "1080")
    values = {"timelineResolutionWidth": width, "timelineResolutionHeight": height,
              "timelineOutputResolutionWidth": width, "timelineOutputResolutionHeight": height,
              "timelineFrameRate": str(FPS)}
    try:
        cur = pr.GetSettings() or {}
    except Exception:
        cur = {}
    cur_orient = "portrait" if int(cur.get("timelineResolutionHeight") or 0) > int(cur.get("timelineResolutionWidth") or 0) else "landscape"
    vertical_name = bool(re.search(r"\b(short|portrait|vertical)\b", proj_name, re.I))
    apply_project = (not existed or cur_orient == orientation or vertical_name
                     or pr.GetTimelineCount() == 0)
    if apply_project:
        read = _set_settings(pr, values)
        print(f"Resolve project resolution: {orientation} {width}x{height} "
              f"(readback {read.get('timelineResolutionWidth')}x{read.get('timelineResolutionHeight')}).")
    else:
        print(f"Resolve project resolution kept at {cur.get('timelineResolutionWidth')}x"
              f"{cur.get('timelineResolutionHeight')} to avoid impacting existing timelines; "
              f"new timeline will use custom {orientation} {width}x{height} settings.")
        _set_settings(pr, {"timelineFrameRate": str(FPS)})
    return width, height, apply_project


def center_item(item):
    """Pin a clip to the timeline center (Pan/Tilt 0). Full-frame A-roll, b-roll and graphics
    must never inherit a stale or side-pan transform: a portrait clip panned with landscape
    math lands completely offscreen in a 1080 wide timeline (SEESII Short v4, Pan -1884.4)."""
    try:
        item.SetProperty("Pan", 0.0)
        item.SetProperty("Tilt", 0.0)
    except Exception:
        pass


def snapshot(resolve):
    pm = resolve.GetProjectManager(); pr = pm.GetCurrentProject(); tl = pr.GetCurrentTimeline() if pr else None
    h = 0
    if tl:
        for t in ("video", "audio"):
            for i in range(1, tl.GetTrackCount(t) + 1):
                for it in tl.GetItemListInTrack(t, i) or []:
                    h = (h * 31 + it.GetStart() * 7 + it.GetDuration()) % 1000000007
    return (pr.GetName() if pr else None, tl.GetName() if tl else None, resolve.GetCurrentPage(),
            tl.GetCurrentTimecode() if tl else None, h, pr.IsRenderingInProgress() if pr else False)


def calm_corner(path, t, prev, foot, avoid=None):
    try:
        import numpy as np
        raw = subprocess.run([FF, "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-vf",
                              "scale=192:108,format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=60).stdout
        a = np.frombuffer(raw, np.uint8).reshape(108, 192).astype(float)
        box = {"tl": a[4:16, 6:70], "tr": a[4:16, 122:186], "bl": a[88:102, 6:70], "br": a[88:102, 122:186]}
        sc = {k: v.std() + (4 if k == prev else 0) for k, v in box.items()}
        if foot:
            sc["bl"] = sc["br"] = 1e9
        for a in ([avoid] if isinstance(avoid, str) else (avoid or [])):  # a graphic sits in this corner
            if a in sc:
                sc[a] = 1e9
        return min(sc, key=sc.get)
    except Exception:
        av = [avoid] if isinstance(avoid, str) else list(avoid or [])
        return next((c for c in ("tl", "tr", "bl", "br") if c != prev and c not in av), "tr")


def corner_scores(path, t):
    """How busy each corner quadrant is at source time t (texture + motion over 1 s). Lower = calmer.
    One input to graphics_placement.choose_corner: top-left by default, a clear
    indexed corner when top-left is busy, bottom-right never auto-chosen
    (McKay 2026-12-24, replacing the 2026-12-16 calmest-corner rule)."""
    try:
        import numpy as np
        fr = []
        for tt in (t, t + 1.0):
            raw = subprocess.run([FF, "-v", "error", "-ss", str(max(0, tt)), "-i", str(path), "-frames:v", "1", "-vf",
                                  "scale=192:108,format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=60).stdout
            fr.append(np.frombuffer(raw, np.uint8).reshape(108, 192).astype(float))
        box = {"tl": (slice(2, 44), slice(2, 84)), "tr": (slice(2, 44), slice(108, 190)),
               "bl": (slice(64, 106), slice(2, 84)), "br": (slice(64, 106), slice(108, 190))}
        return {k: fr[0][b].std() + 2 * np.abs(fr[0][b] - fr[1][b]).mean() for k, b in box.items()}
    except Exception:
        return {"tl": 0, "tr": 1, "bl": 2, "br": 3}


def make_tags(project, prods):
    out = project / "Assets" / "graphics" / "tags"; out.mkdir(parents=True, exist_ok=True)
    keys = {p: "tag" + str(i) for i, p in enumerate(prods)}
    names = {keys[p]: [p.upper(), ""] for p in prods}
    g = AI_OPS / "scripts" / "claude" / "graphics"
    subprocess.call([PY, str(g / "name_tags.py"), str(out), json.dumps(names)])
    subprocess.call([PY, str(g / "tags_to_mov.py"), str(out)])
    return keys, out


def src_to_tl(keep, offset, t):
    acc = offset
    for k in keep:
        if k["start"] <= t <= k["end"]:
            return acc + (t - k["start"])
        acc += k["end"] - k["start"]
    return None


def project_name(project):
    """The Resolve project for this folder: the one McKay picked in Cutroom (_ai/resolve-project.json
    in the work root, else the default version's mapping at the source root, since all versions
    share one Resolve project), otherwise the source folder name without the date."""
    project = Path(project)
    for base in (project, source_root(project)):
        m = base / "_ai" / "resolve-project.json"
        try:
            name = json.loads(m.read_text(encoding="utf-8")).get("name")
            if name:
                return name
        except Exception:
            pass
    name = source_root(project).name
    return name.split(" - ", 1)[-1] if " - " in name else name


def next_version(pr, base):
    """'<base>' if free, else '<base> v2', 'v3'...: fresh builds never rename or replace older timelines."""
    names = {pr.GetTimelineByIndex(i).GetName() for i in range(1, pr.GetTimelineCount() + 1)}
    if base not in names:
        return base
    n = 2
    while f"{base} v{n}" in names:
        n += 1
    return f"{base} v{n}"


def ensure_bin(mp, parent, name):
    """Find or create a media pool bin by name under parent. Returns the folder or None."""
    try:
        for fld in parent.GetSubFolderList() or []:
            if fld.GetName() == name:
                return fld
        return mp.AddSubFolder(parent, name)
    except Exception as e:  # noqa: BLE001
        print(f"WARNING: media pool bin {name!r} could not be found or created ({e})", flush=True)
        return None


def version_bin(mp, root, work):
    """Bin holding version N>=2 timelines and new imports, or None for the default version
    (default bins and timeline placement are unchanged)."""
    n = version_number(work)
    return ensure_bin(mp, root, f"version {n}") if n >= 2 else None


def move_timeline_to_bin(mp, root, tl_name, target):
    """Best effort: put this timeline's media pool item in the target bin, verified by re-walking
    the pool. CreateEmptyTimeline has no folder argument: creation follows the current folder in
    some Resolve versions and lands in the root in others, so placement is checked, not assumed.
    MoveClips is the documented way to move pool items (timelines included) between bins.
    Only the named timeline is ever moved. Returns True when verified in the target bin."""
    if target is None:
        return False

    def find(folder, typed):
        for c in folder.GetClipList() or []:
            try:
                if c.GetName() == tl_name and (not typed or str(c.GetClipProperty("Type") or "").lower() == "timeline"):
                    return folder, c
            except Exception:  # noqa: BLE001
                continue
        for s in folder.GetSubFolderList() or []:
            hit = find(s, typed)
            if hit:
                return hit
        return None

    hit = find(root, True) or find(root, False)
    if not hit:
        print(f"WARNING: timeline {tl_name!r} not found in the media pool; its bin cannot be verified.", flush=True)
        return False
    folder, item = hit
    if any(c.GetName() == tl_name for c in target.GetClipList() or []):
        print(f"Timeline {tl_name!r} is in bin {target.GetName()!r}.", flush=True)
        return True
    try:
        moved = mp.MoveClips([item], target)
    except Exception as e:  # noqa: BLE001
        moved = False
        print(f"WARNING: MoveClips for timeline {tl_name!r} failed ({e}).", flush=True)
    ok = bool(moved) and any(c.GetName() == tl_name for c in target.GetClipList() or [])
    print(f"Timeline {tl_name!r} bin: {'moved to' if ok else 'NOT verified in'} {target.GetName()!r} "
          f"(was in {folder.GetName()!r}).", flush=True)
    return ok


def track_standard(tl):
    while tl.GetTrackCount("video") < 5: tl.AddTrack("video")
    while tl.GetTrackCount("audio") < 2: tl.AddTrack("audio", "stereo")
    for i, n in enumerate(["A-Roll", "B-Roll 1", "B-Roll 2", "Text", "Graphics"], 1): tl.SetTrackName("video", i, n)
    tl.SetTrackName("audio", 1, "A-Roll"); tl.SetTrackName("audio", 2, "B-Roll")


_STAMP_KEYS = ("cutlist_sha1", "cut_list_sha1", "cutlist_hash", "cut_list_hash", "cut_hash",
               "cutlist_stamp", "cut_list_stamp", "based_on_cutlist", "stamp", "hash")
_LENGTH_KEYS = ("timeline_seconds", "timeline_length_seconds", "total_kept_seconds",
                "kept_seconds", "cutlist_seconds", "cut_list_seconds")


def _stamp_of(d):
    if isinstance(d, dict):
        for k in _STAMP_KEYS:
            v = d.get(k)
            if isinstance(v, (str, int, float)) and str(v).strip():
                return k, str(v).strip()
    return None, None


def _length_of(d):
    if isinstance(d, dict):
        for k in _LENGTH_KEYS:
            v = d.get(k)
            if isinstance(v, (int, float)) and v > 0:
                return k, float(v)
    return None, None


def check_plans_against_cutlist(project, ai, cut, plan, gplan):
    """Audit fix: a plan made against an older cut list places shots at wrong times silently.
    Compare each plan's hash/length stamp when present, else its timeline length, against the
    current cut list. Warn loudly on mismatch; never abort the build on this alone."""
    warnings = []
    try:
        cut_sha1 = hashlib.sha1((ai / "cut-list.json").read_bytes()).hexdigest()
    except OSError:
        cut_sha1 = ""
    _ck, cut_stamp = _stamp_of(cut)
    expected = None
    try:
        sys.path.insert(0, str(AI_OPS / "scripts"))
        import assembly as _asm
        _pieces = _asm.build(project, cut)
        if _pieces:
            expected = float(_pieces[-1]["tl_end"])
    except Exception:
        expected = None
    if expected is None:
        _lk, expected = _length_of(cut)
    for label, doc in (("broll-plan.json", plan), ("graphics-plan.json", gplan)):
        if not isinstance(doc, dict) or not doc:
            continue
        key, stamp = _stamp_of(doc)
        if stamp:
            reference = cut_stamp or (cut_sha1 if "sha1" in key or "hash" in key else None)
            if reference and stamp.lower() != str(reference).lower() and not str(reference).lower().startswith(stamp.lower()):
                warnings.append(f"{label} stamp {key}={stamp[:16]} does not match the current cut-list.json"
                                f" ({str(reference)[:16]}): the plan was probably made against an older cut")
            if reference:
                continue   # a comparable stamp settles it; an uncomparable one falls through to length
        lkey, length = _length_of(doc)
        if length and expected and abs(length - expected) > 1.5:
            warnings.append(f"{label} {lkey}={length:.1f}s but the current cut list builds a {expected:.1f}s"
                            f" timeline: the plan was probably made against an older cut")
    if expected:
        late = [i for i in (plan.get("items") or []) if isinstance(i, dict)
                and isinstance(i.get("tl_end"), (int, float)) and i["tl_end"] > expected + 0.5]
        if late:
            warnings.append(f"broll-plan.json has {len(late)} item(s) ending after the {expected:.1f}s timeline"
                            f" (last ends {max(i['tl_end'] for i in late):.1f}s)")
    for w in warnings:
        print("=" * 78)
        print(f"WARNING: PLAN / CUT-LIST MISMATCH: {w}")
        print("WARNING: placements from that plan may land at the wrong times. Re-run the plan step.")
        print("=" * 78, flush=True)
    return warnings



def _clip_orientation(c):
    try:
        w, h = [int(x) for x in str(c.GetClipProperty("Resolution") or "0x0").lower().split("x")[:2]]
    except Exception:
        return None
    if not w or not h:
        return None
    return "portrait" if h > w else "landscape"


def build_all_broll_timeline(pr, mp, root, vbin, items, orientation, res_w, res_h,
                             state_path=None, broll_dir=None):
    """Create or append to the 'All B-Roll' scrubbing timeline (2026-12-23).

    Append-only, per McKay: every build ensures the timeline exists and
    appends any b-roll files not yet on it to the END. Existing clips are
    never rebuilt, reordered, renamed or removed, so his scrubbing order
    and any edits there survive. A state file (_ai/all-broll.json) tracks
    which files have been appended, so a clip he deletes from the timeline
    is not re-added. Only orientation-matching files are appended.
    Clips copied from here into the main timeline are independent timeline
    items: later appends here do not affect footage already placed there.
    Returns a dict for the manifest, or None when there is no b-roll.
    """
    def key(path):
        try:
            return str(path.relative_to(broll_dir)) if broll_dir else path.name
        except Exception:
            return path.name
    matching, excluded = [], []
    for path, c in items:
        o = _clip_orientation(c)
        (matching if o in (None, orientation) else excluded).append((path, c))
    for path, c in excluded:
        print(f"All B-Roll: excluded {_clip_orientation(c)} file from {orientation} timeline: {path.name}")
    if not matching:
        print("All B-Roll: no orientation-matching b-roll files; nothing appended.")
        return None
    existing = None
    for i in range(1, pr.GetTimelineCount() + 1):
        t = pr.GetTimelineByIndex(i)
        if t and t.GetName() == "All B-Roll":
            existing = t
            break
    appended_keys = []
    if state_path is not None and Path(state_path).is_file():
        try:
            appended_keys = list(json.loads(Path(state_path).read_text(encoding="utf-8-sig")).get("appended", []))
        except Exception:
            appended_keys = []
    if existing is not None and not appended_keys:
        # First run with tracking: seed from what is already on the timeline
        # (clip names and marker names), so nothing already there duplicates.
        try:
            present = {it.GetName() for it in (existing.GetItemListInTrack("video", 1) or [])}
        except Exception:
            present = set()
        try:
            present |= {m.get("name", "") for m in (existing.GetMarkers() or {}).values()}
        except Exception:
            pass
        appended_keys = [key(path) for path, c in matching
                         if path.name in present or key(path) in present]
        if appended_keys:
            print(f"All B-Roll: tracking seeded from existing timeline ({len(appended_keys)} file(s) already there).")
    todo = [(path, c) for path, c in matching if key(path) not in appended_keys]
    if existing is not None and not todo:
        dur = 0
        try:
            dur = (existing.GetEndFrame() - existing.GetStartFrame()) / FPS
        except Exception:
            pass
        print(f"All B-Roll: up to date, nothing to append ({len(appended_keys)} file(s) tracked, {dur:.1f}s).")
        _save_all_broll_state(state_path, appended_keys)
        return {"timeline": "All B-Roll", "files": appended_keys, "seconds": round(dur, 1),
                "appended": [], "excluded": [path.name for path, c in excluded], "updated": False}
    if existing is None:
        if vbin is not None:
            mp.SetCurrentFolder(vbin)
        atl = mp.CreateEmptyTimeline("All B-Roll")
        if not atl:
            print("WARNING: could not create the All B-Roll timeline.")
            return None
        pr.SetCurrentTimeline(atl)
        _set_settings(atl, {"useCustomSettings": "1", "timelineResolutionWidth": res_w,
                            "timelineResolutionHeight": res_h,
                            "timelineOutputResolutionWidth": res_w,
                            "timelineOutputResolutionHeight": res_h})
        if vbin is not None:
            move_timeline_to_bin(mp, root, "All B-Roll", vbin)
        while atl.GetTrackCount("video") < 1:
            atl.AddTrack("video")
        while atl.GetTrackCount("audio") < 1:
            atl.AddTrack("audio", "stereo")
        atl.SetTrackName("video", 1, "B-Roll")
        atl.SetTrackName("audio", 1, "B-Roll")
        rec = atl.GetStartFrame()
    else:
        atl = existing
        pr.SetCurrentTimeline(atl)
        rec = atl.GetStartFrame()
        try:
            ends = [it.GetEnd() for it in (atl.GetItemListInTrack("video", 1) or [])]
            if ends:
                rec = max(ends)
        except Exception:
            pass
    st = atl.GetStartFrame()
    placed = []
    for path, c in todo:
        frames = int(float(c.GetClipProperty("Frames") or 0))
        cf = float(c.GetClipProperty("FPS") or FPS)
        if frames <= 0:
            print(f"WARNING: All B-Roll skipped {path.name}: no frame count.")
            continue
        n = max(1, round(frames * FPS / cf))
        inf = [{"mediaPoolItem": c, "startFrame": 0, "endFrame": frames,
                "trackIndex": 1, "recordFrame": rec, "mediaType": 1}]
        if c.GetClipProperty("Audio Codec"):
            inf.append({"mediaPoolItem": c, "startFrame": 0, "endFrame": frames,
                        "trackIndex": 1, "recordFrame": rec, "mediaType": 2})
        v = mp.AppendToTimeline(inf) or []
        if v:
            placed.append(key(path))
            v[0].SetClipColor("Orange")
            center_item(v[0])
            if len(v) > 1:
                atl.SetClipsLinked(v, True)
            atl.AddMarker(rec - st, "Blue", key(path),
                          f"{path.name} ({n / FPS:.1f}s, full length)", max(1, n))
            rec += n
        else:
            print(f"WARNING: All B-Roll could not append {path.name}.")
    appended_keys = appended_keys + placed
    _save_all_broll_state(state_path, appended_keys)
    total = (rec - st) / FPS
    print(f"All B-Roll: appended {len(placed)} new file(s) at the end; "
          f"{len(appended_keys)} tracked, timeline now {total:.1f}s, {orientation} {res_w}x{res_h}.")
    return {"timeline": "All B-Roll", "files": appended_keys, "seconds": round(total, 1),
            "appended": placed, "excluded": [path.name for path, c in excluded],
            "updated": bool(placed)}


def _save_all_broll_state(state_path, appended_keys):
    if state_path is None:
        return
    try:
        Path(state_path).parent.mkdir(parents=True, exist_ok=True)
        Path(state_path).write_text(json.dumps(
            {"timeline": "All B-Roll", "appended": appended_keys,
             "updated": time.strftime("%Y-%m-%d %H:%M")}, indent=1), encoding="utf-8")
    except Exception as e:
        print(f"WARNING: could not save All B-Roll tracking state ({e}).")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("project"); ap.add_argument("--go", action="store_true")
    ap.add_argument("--name")
    ap.add_argument("--fresh", action="store_true", help="new versioned timeline, older ones untouched")
    ap.add_argument("--open", action="store_true", help="leave Resolve on the new timeline (button in Cutroom)")
    ap.add_argument("--aroll-only", action="store_true", help="only the AI's A-roll cut (no b-roll, tags or graphics)")
    ap.add_argument("--all-broll-only", action="store_true", help="only create/update the All B-Roll timeline, then restore the current timeline")
    args = ap.parse_args()
    project = Path(args.project); ai = project / "_ai"
    cut = json.loads((ai / "cut-list.json").read_text(encoding="utf-8"))
    plan = json.loads((ai / "broll-plan.json").read_text(encoding="utf-8")) if (ai / "broll-plan.json").is_file() else {"items": [], "products": []}
    gplan = json.loads((ai / "graphics-plan.json").read_text(encoding="utf-8")) if (ai / "graphics-plan.json").is_file() else {}
    plan_warnings = [] if args.aroll_only else check_plans_against_cutlist(project, ai, cut, plan, gplan)
    resolve = connect(); pm = resolve.GetProjectManager()
    s1 = snapshot(resolve)
    if not args.go:
        print("Activity check (60 s). Use --go to skip when McKay says go ahead.")
        time.sleep(30); s2 = snapshot(resolve); time.sleep(30); s3 = snapshot(resolve)
        if not (s1 == s2 == s3) or s1[5]:
            print("McKay is working in Resolve (or a render is running). Stopped without changes."); return 2
    orig = s1
    pm.SaveProject()
    proj_name = project_name(project)
    replace_file = ai / "replace-timeline.json"
    replace_name = ""
    try:
        replace_name = json.loads(replace_file.read_text(encoding="utf-8-sig")).get("timeline", "")
    except (OSError, ValueError):
        replace_name = ""
    tl_name = args.name or replace_name or f"{proj_name} - " + ("A-roll cut" if args.aroll_only else "Rendered")
    ver = version_number(project)
    if ver >= 2 and f"version {ver}" not in tl_name.lower():
        tl_name = f"{tl_name} version {ver}"   # version suffix first; build numbering (v2, v3) comes after it
    if args.aroll_only:
        plan, gplan = {"items": [], "products": []}, {}
    existed = proj_name in (pm.GetProjectListInCurrentFolder() or [])
    pr = pm.LoadProject(proj_name) or pm.CreateProject(proj_name)
    if not pr:
        sys.exit(f"Could not open or create project {proj_name}")
    orientation = project_orientation(project)
    res_w, res_h, project_resolution_applied = apply_resolution(pr, proj_name, orientation, existed)
    try:   # 2026-12-18: by default every build is a new numbered timeline, so builds can be compared side by side
        import directions as _dv
        versioned = args.fresh or (not args.name and not replace_name and _dv.setting("resolve-build", "versions") != "replace")
    except Exception:
        versioned = args.fresh
    if versioned:
        tl_name = next_version(pr, tl_name)
    replaced_timelines = []
    if not versioned:
        for i in range(1, pr.GetTimelineCount() + 1):
            t = pr.GetTimelineByIndex(i)
            if t.GetName() == tl_name:
                replaced_timelines.append(t)
                t.SetName(tl_name + " (replacing " + time.strftime("%m%d-%H%M%S") + ")")
    mp = pr.GetMediaPool(); root = mp.GetRootFolder()
    vbin = version_bin(mp, root, project)   # None for the default version: bins unchanged
    have, refreshed = {}, set()

    def walk(f):
        for c in f.GetClipList() or []:
            have[c.GetClipProperty("File Path")] = c
        for s in f.GetSubFolderList() or []:
            walk(s)
    walk(root)

    def clip(path, binname):
        p = str(path)
        if p in have and binname:
            # Already imported somewhere else: move it into its bin so the
            # B-Roll bin really holds every b-roll file (2026-12-22).
            try:
                b = ensure_bin(mp, vbin or root, binname)
                if b is not None and have[p] not in (b.GetClipList() or []):
                    mp.MoveClips([have[p]], b)
            except Exception:
                pass
        if p in have:
            if binname in ("Graphics", "Name Tags") and p not in refreshed:
                have[p].ReplaceClip(p); refreshed.add(p)  # re-rendered file: reload it, or Resolve shows Media Offline
            return have[p]
        b = vbin or root   # version imports nest under the version bin; already-imported clips are reused as-is
        if binname:
            b = ensure_bin(mp, b, binname) or b
        mp.SetCurrentFolder(b); c = (mp.ImportMedia([p]) or [None])[0]
        if c: have[p] = c
        return c

    broll_items = []
    if not args.aroll_only:
        # Every b-roll file goes in the B-Roll bin, used or not (2026-12-22),
        # so McKay can grab any shot while editing.
        broll_dir = source_root(project) / "B-Roll"
        n_bin = 0
        if broll_dir.is_dir():
            broll_files = [f for f in sorted(broll_dir.rglob("*"))
                           if f.is_file() and f.suffix.lower() in {".mkv", ".mp4", ".mov", ".avi", ".mts", ".m2ts", ".webm", ".m4v"}]
            broll_files = broll_source.filter_files(project, broll_files, "Resolve build b-roll source filter")
            for f in broll_files:
                if True:
                    c = clip(f, "B-Roll")
                    if c:
                        n_bin += 1
                        broll_items.append((f, c))
        print(f"B-Roll bin: {n_bin} b-roll file(s) in the bin (all of them, used or not).")
    if args.all_broll_only:
        prev_tl = pr.GetCurrentTimeline()
        info = build_all_broll_timeline(pr, mp, root, vbin, broll_items, orientation, res_w, res_h,
                                        state_path=ai / "all-broll.json",
                                        broll_dir=source_root(project) / "B-Roll")
        if prev_tl is not None:
            pr.SetCurrentTimeline(prev_tl)
            print(f"Restored current timeline: {prev_tl.GetName()}")
        resolve.OpenPage("edit"); pm.SaveProject()
        print(f"All B-Roll only: {info}")
        return 0 if info else 1
    if vbin is not None:
        mp.SetCurrentFolder(vbin)   # timeline creation follows the current folder in some Resolve versions
    tl = mp.CreateEmptyTimeline(tl_name); pr.SetCurrentTimeline(tl)
    tl_read = _set_settings(tl, {"useCustomSettings": "1", "timelineResolutionWidth": res_w,
                                 "timelineResolutionHeight": res_h,
                                 "timelineOutputResolutionWidth": res_w,
                                 "timelineOutputResolutionHeight": res_h})
    print(f"Resolve timeline resolution: {orientation} {tl_read.get('timelineResolutionWidth')}x"
          f"{tl_read.get('timelineResolutionHeight')} (custom settings {tl_read.get('useCustomSettings', 'project')}).")
    if vbin is not None:
        move_timeline_to_bin(mp, root, tl_name, vbin)
    while tl.GetTrackCount("video") < 5: tl.AddTrack("video")
    while tl.GetTrackCount("audio") < 2: tl.AddTrack("audio", "stereo")
    for i, n in enumerate(["A-Roll", "B-Roll 1", "B-Roll 2", "Text", "Graphics"], 1): tl.SetTrackName("video", i, n)
    tl.SetTrackName("audio", 1, "A-Roll"); tl.SetTrackName("audio", 2, "B-Roll")
    st = tl.GetStartFrame(); rec = st; manifest = {"project": proj_name, "timeline": tl_name, "start_frame": st,
                                                   "version": ver, "bin": f"version {ver}" if ver >= 2 else None,
                                                   "work_root": str(project), "source_root": str(source_root(project)),
                                                   "aroll": [], "broll": [], "graphics": [], "built": time.strftime("%Y-%m-%d %H:%M"),
                                                   "warnings": list(plan_warnings), "orientation": orientation,
                                                   "resolution": f"{res_w}x{res_h}",
                                                   "project_resolution_applied": project_resolution_applied}
    # Audit fix: every AppendToTimeline result is checked; placed vs planned is reported at the end.
    planned_counts, placed_counts = {}, {}

    def append_counted(label, inf):
        planned_counts[label] = planned_counts.get(label, 0) + 1
        res = mp.AppendToTimeline(inf) or []
        if res:
            placed_counts[label] = placed_counts.get(label, 0) + 1
        else:
            msg = f"AppendToTimeline placed nothing for {label} at record frame {inf[0].get('recordFrame') if inf else '?'} (overlap or bad range?)"
            print(f"WARNING: {msg}", flush=True); manifest["warnings"].append(msg)
        return res
    offsets = {}
    # A-roll, in the shared timeline order (scripts/assembly.py: McKay's order and banana fills)
    sys.path.insert(0, str(AI_OPS / "scripts"))
    import assembly
    pieces = assembly.build(project, cut)
    by_file = {f["source_file"]: f for f in cut["files"]}
    first_insert = set()
    hold_records = []   # (record frame, frames) of banana holds, verified muted below
    for pc in pieces:
        c = clip(resolve_source(project, pc["file"]), "")
        # Record frames come from the timeline position, and the source length is made to match exactly,
        # so pieces butt together with no 1-frame gaps or overlaps (overlaps made Resolve drop clips).
        rec = st + round(pc["tl_start"] * FPS)
        n = round(pc["tl_end"] * FPS) - round(pc["tl_start"] * FPS)
        a = round(pc["start"] * FPS); b = a + n
        if n <= 0 or not c:
            continue
        its = append_counted("aroll", [{"mediaPoolItem": c, "startFrame": a, "endFrame": b, "trackIndex": 1, "recordFrame": rec, "mediaType": 1},
                                   {"mediaPoolItem": c, "startFrame": a, "endFrame": b, "trackIndex": 1, "recordFrame": rec, "mediaType": 2}])
        if its:
            center_item(its[0])   # A-roll is full frame, always centered
        if len(its) == 2:
            tl.SetClipsLinked(its, True)
            if pc["kind"] == "hold":
                its[1].SetClipEnabled(False)
        elif pc["kind"] == "hold":
            msg = f"banana hold at {rec - st} frames: AppendToTimeline returned {len(its)} item(s), audio mute not set"
            print(f"WARNING: {msg}", flush=True); manifest["warnings"].append(msg)
        if pc["kind"] == "hold":
            hold_records.append((rec, max(1, b - a)))
        if pc["kind"] == "hold":
            tl.AddMarker(rec - st, "Blue", "Insert video", f"Banana hold ({pc['end'] - pc['start']:.1f} s). A1 muted.", max(1, b - a))
        if pc["kind"] == "insert" and pc["file"] not in first_insert:
            first_insert.add(pc["file"])
            tl.AddMarker(rec - st, "Cyan", "Join", f"{Path(pc['file']).name} starts (fills the banana in {Path(pc['insert_of']).name})", 1)
        manifest["aroll"].append({"file": pc["file"], "src_in": a, "src_out": b, "record": rec - st, "kind": pc["kind"]})
    # Audit fix: verify every banana hold's A1 audio really is disabled; warn loudly if not.
    if hold_records:
        try:
            a1_items = tl.GetItemListInTrack("audio", 1) or []
        except Exception:
            a1_items = []
        for hrec, hlen in hold_records:
            item = next((it for it in a1_items if it.GetStart() in (hrec, hrec - st)), None)
            if item is None:
                msg = f"banana hold at frame {hrec - st}: no A1 audio item found there to verify the mute"
                print(f"WARNING: {msg}", flush=True); manifest["warnings"].append(msg)
                tl.AddMarker(hrec - st + 1, "Yellow", "Check banana audio", msg[:250], 1)
                continue
            try:
                enabled = bool(item.GetClipEnabled())
            except Exception:
                enabled = None
            if enabled:
                item.SetClipEnabled(False)   # one repair attempt, then verify again
                try:
                    enabled = bool(item.GetClipEnabled())
                except Exception:
                    enabled = None
            if enabled is not False:
                msg = f"banana hold at frame {hrec - st}: A1 audio is NOT verified disabled (enabled={enabled}); the banana words may be audible"
                print("=" * 78); print(f"WARNING: {msg}"); print("=" * 78, flush=True)
                manifest["warnings"].append(msg)
                tl.AddMarker(hrec - st + 1, "Yellow", "Check banana audio", msg[:250], 1)
    rec = st + round((pieces[-1]["tl_end"] if pieces else 0) * FPS)
    for f in cut["files"]:
        for fl in f.get("flags", []):
            t = assembly.src_to_tl(pieces, f["source_file"], fl.get("start", 0))
            cutcheck = fl.get("note", "").startswith("Cut, check")
            if t is None and cutcheck:   # the words are cut: mark the cut point (where the video goes on after them)
                nxt = [k["start"] for k in f.get("keep_ranges", []) if k["start"] >= fl.get("start", 0)]
                if nxt:
                    t = assembly.src_to_tl(pieces, f["source_file"], nxt[0] + 0.01)
            if t is not None:
                tight = fl.get("kind") == "tight-join"
                for nudge in (0, 2, 4, -2):   # one marker per frame: a join marker may already sit on the cut
                    if tl.AddMarker(round(t * FPS) + nudge, "Green" if tight else ("Red" if cutcheck else "Yellow"),
                                    "Tight join" if tight else "Cut: check" if cutcheck else
                                    ("Self-check" if fl.get("note", "").startswith("Self-check") else "Possible cut"),
                                    (fl.get("words", "")[:60] + " | " + fl.get("note", ""))[:250], 1):
                        break
    # Styled graphics (D:\AI\styles via scripts/gfx.py): decide time and corner of every graphic first,
    # so name tags can keep out of their corners. Falls back to the old fixed-corner files.
    grf = ai / "graphics-rendered.json"
    styled = (not args.aroll_only) and grf.is_file()
    gplace = []   # dicts: t, hold, corner, master, name, kind
    if styled:
        sys.path.insert(0, str(AI_OPS / "scripts")); import gfx
        import re as _r
        nrm = lambda t: _r.sub(r"[^a-z0-9 ]", "", (t or "").lower()).split()
        tws = {}
        for f in cut["files"]:
            tp = list((ai / "transcripts").rglob(Path(f["source_file"]).stem + ".json"))
            if tp:
                tws[f["source_file"]] = json.loads(tp[0].read_text(encoding="utf-8"))["words"]

        def at_tl(quote, anchor_s):
            q = nrm(quote)[:5]
            for f in cut["files"] if q else []:
                ws = tws.get(f["source_file"], []); toks = [(nrm(w["word"]) or [""])[0] for w in ws]
                k = next((i for i in range(len(toks) - len(q) + 1) if toks[i:i + len(q)] == q), None)
                if k is not None:
                    t = assembly.src_to_tl(pieces, f["source_file"], ws[k]["start"])
                    return (t if t is not None else assembly.next_kept(pieces, f["source_file"], ws[k]["start"])), True
            f = next((f for f in cut["files"] if f.get("duration_seconds", 0) > (anchor_s or 0)), cut["files"][0])
            t = assembly.src_to_tl(pieces, f["source_file"], anchor_s or 0)
            return (t if t is not None else assembly.next_kept(pieces, f["source_file"], anchor_s or 0)), False

        def on_screen(tm):
            """(file, source time, relative path, plan item) of what is visible at
            timeline time tm: the b-roll shot, else the A-roll. The relative path
            and plan item feed the indexed corner choice."""
            it = next((i for i in plan.get("items", []) if i["tl_start"] <= tm < i["tl_end"]), None)
            if it:
                return resolve_source(project, it["clip"]), it["src_start"] + (tm - it["tl_start"]), it["clip"], it
            pc = next((x for x in pieces if x["kind"] != "hold" and x["tl_start"] <= tm < x["tl_end"]), None)
            if pc:
                return resolve_source(project, pc["file"]), pc["start"] + (tm - pc["tl_start"]), pc["file"], None
            return (None, 0, "", None)

        grd = json.loads(grf.read_text(encoding="utf-8"))
        try:   # graphics McKay removed in Cutroom's graphics browser
            removed = set(json.loads((ai / "graphics-removed.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            removed = set()
        total_s = plan.get("timeline_seconds") or 0
        for g in grd.get("graphics", []):
            m = project / g["master"]
            if not m.is_file() or g["kind"] == "unplaced" or g["master"] in removed:
                continue
            if g["kind"] == "end":
                gplace.append({"t": max(0, total_s - 8.0), "hold": 8.0, "corner": "fixed", "master": m, "name": g["name"], "kind": "end", "element": g.get("element", "end_card")})
                continue
            if g["kind"] == "overlay":   # callouts / labels: exactly over their steady A-roll moment, never shifted
                t = assembly.src_to_tl(pieces, g["source_file"], float(g["src_start"]))
                if t is not None:
                    gplace.append({"t": t, "hold": float(g.get("hold_seconds") or 3), "corner": "fixed", "master": m,
                                   "name": g["name"], "kind": "overlay", "exact": True, "element": g.get("element", "overlay")})
                continue
            t, exact = at_tl(g.get("anchor_quote"), g.get("anchor_time_seconds"))
            if t is None:
                continue
            hold = float(g.get("hold_seconds") or 6)
            # Graphics default over A-roll (2026-12-24): if the anchor lands under
            # b-roll, move to the nearest face gap, preferring just after it.
            if g.get("placement") == "aroll" or g.get("element") in (
                    "product_name", "diagram_card", "verdict_card", "section_title", "correction_card"):
                _bwin = sorted((float(i["tl_start"]), float(i["tl_end"])) for i in plan.get("items", []))
                def _under_broll(x):
                    return any(a <= x < b for a, b in _bwin)
                # The whole hold counts, not just the first frame: a graphic that
                # starts a hair before a b-roll shot still sits over that shot
                # (Hagibis Dock ports, 2026-12-24: started 0.03 s before a
                # product close-up and covered it for most of its hold).
                _overlap = sum(max(0.0, min(t + hold, b) - max(t, a)) for a, b in _bwin)
                if _under_broll(t) or _overlap > max(1.5, hold * 0.35):
                    _gaps, _pos = [], 0.0
                    for _a, _b in _bwin:
                        if _a > _pos:
                            _gaps.append((_pos, _a))
                        _pos = max(_pos, _b)
                    if total_s and total_s > _pos:
                        _gaps.append((_pos, total_s))
                    _cands = []
                    for _a, _b in _gaps:
                        _start = max(_a + 0.2, min(t, max(_a + 0.2, _b - hold)))
                        if _b - _a >= min(hold, max(2.0, hold * 0.8)):
                            _cands.append((abs(_start - t) + (0 if _start >= t else 3.0), _start))
                    if _cands:
                        _new = min(_cands)[1]
                        if abs(_new - t) <= 16:
                            print(f"graphic {g['name']} moved {t:.1f}s to {_new:.1f}s: over A-roll, not b-roll", flush=True)
                            t = _new
            f, srct, rel, plan_item = on_screen(t + hold / 2)
            sc = corner_scores(f, srct) if f else {"tl": 0}
            # Top-left by default (McKay 2026-12-24): look at the indexed frame
            # information for the shot under the graphic (empty/free zones, face
            # and product position when indexed, texture and motion) plus the
            # measured corner scores, and pick a clear corner. A planned
            # bottom-left or bottom-right zone is a stale hint and is overridden;
            # bottom-right is never auto-chosen. See scripts/graphics_placement.py.
            seg = graphics_placement.load_segment(ai, rel, srct, plan_item)
            hint = g.get("zone") or g.get("corner") or ""
            corner, reason, adj = graphics_placement.choose_corner(sc, seg, hint=hint)
            print(f"graphic {g['name']} at {t:.1f}s corner {corner}: {reason}", flush=True)
            gplace.append({"t": t, "hold": hold, "corner": corner, "master": m, "name": g["name"],
                           "kind": "quote", "exact": exact, "element": g.get("element", "fact_card"),
                           "corner_reason": reason, "planned_zone": hint,
                           "indexed": graphics_placement.indexed_summary(seg),
                           "scores": {k: round(v, 1) for k, v in sc.items()},
                           "adjusted_scores": adj})
        bgf0 = ai / "broll-graphics.json"
        for c in (json.loads(bgf0.read_text(encoding="utf-8")).get("cards", []) if bgf0.is_file() else []):
            if c.get("master") and (project / c["master"]).is_file() and c["master"] not in removed:
                # Same top-left default rule as quote graphics: the indexed
                # empty corner is a hint, bottom corners never win by default,
                # and bottom-right is never auto-chosen (2026-12-24).
                f, srct, rel, plan_item = on_screen(c["tl_start"] + c["hold"] / 2)
                sc = corner_scores(f, srct) if f else {"tl": 0}
                seg = graphics_placement.load_segment(ai, rel, srct, plan_item)
                hint = None if c.get("corner") == "auto" else c.get("corner")
                corner, reason, adj = graphics_placement.choose_corner(sc, seg, hint=hint)
                print(f"b-roll graphic at {c['tl_start']:.1f}s corner {corner}: {reason}", flush=True)
                gplace.append({"t": c["tl_start"], "hold": c["hold"], "corner": corner, "master": project / c["master"],
                               "name": Path(c["master"]).stem.replace(".master", ""), "kind": "broll", "element": "fact_card",
                               "corner_reason": reason, "planned_zone": c.get("corner", ""),
                               "indexed": graphics_placement.indexed_summary(seg),
                               "scores": {k: round(v, 1) for k, v in sc.items()},
                               "adjusted_scores": adj})
        # Audit fix: a section title and a fact card must not stack in the same corner at the same time.
        # Move the fact card to its next calmest free corner; drop it (logged) if no corner is free.
        def _is_section(g):
            return g.get("element") == "section_title" or "_section_" in g.get("name", "")
        _drop = set()
        for g in gplace:
            if _is_section(g) or g["kind"] not in ("quote", "broll") or g["corner"] == "fixed":
                continue
            clash = [o for o in gplace if o is not g and _is_section(o) and o["corner"] == g["corner"]
                     and o["t"] < g["t"] + g["hold"] and g["t"] < o["t"] + o["hold"]]
            if not clash:
                continue
            busy = {o["corner"] for o in gplace if o is not g and o["corner"] != "fixed"
                    and o["t"] < g["t"] + g["hold"] and g["t"] < o["t"] + o["hold"]}
            scores = g.get("adjusted_scores") or g.get("scores") or {}
            free = [c for c in ("tl", "tr", "bl") if c not in busy]  # bottom-right never auto-chosen
            if free:
                new_corner = min(free, key=lambda c: (scores.get(c, 999), ("tl", "tr", "bl").index(c)))
                msg = (f"graphic collision: fact card {g['name']} at {g['t']:.1f}s shared corner {g['corner']}"
                       f" with section title {clash[0]['name']}; moved to {new_corner}")
                g["corner"] = new_corner
            else:
                msg = (f"graphic collision: fact card {g['name']} at {g['t']:.1f}s shared corner {g['corner']}"
                       f" with section title {clash[0]['name']} and no corner was free; fact card dropped")
                _drop.add(id(g))
            print(f"WARNING: {msg}", flush=True); manifest["warnings"].append(msg)
        if _drop:
            gplace = [g for g in gplace if id(g) not in _drop]
        # No stacking in one corner: shift later graphics to the next A-roll
        # moment in the same corner, else a free corner (2026-12-24).
        _prio = {"product_name": 0, "diagram_card": 1, "correction_card": 2,
                 "section_title": 3, "verdict_card": 4}
        _bwin2 = sorted((float(i["tl_start"]), float(i["tl_end"])) for i in plan.get("items", []))
        _gaps2, _pos2 = [], 0.0
        for _a, _b in _bwin2:
            if _a > _pos2:
                _gaps2.append((_pos2, _a))
            _pos2 = max(_pos2, _b)
        if total_s and total_s > _pos2:
            _gaps2.append((_pos2, total_s))
        _occupied = []
        for g in sorted([x for x in gplace if x["corner"] != "fixed"],
                        key=lambda x: (_prio.get(x.get("element"), 5), x["t"])):
            def _clash(t, corner):
                return any(c == corner and t < b and a < t + g["hold"] for a, b, c in _occupied)
            if _clash(g["t"], g["corner"]):
                _moved = False
                for _a, _b in _gaps2:
                    _start = max(g["t"], _a + 0.2)
                    # earliest start in this gap with no same-corner clash
                    for _oa, _ob, _oc in sorted(_occupied):
                        if _oc == g["corner"] and _start < _ob and _oa < _start + g["hold"]:
                            _start = _ob + 0.2
                    if _start <= g["t"] + 16 and _start < _b and not _clash(_start, g["corner"]):
                        print(f"graphic {g['name']} shifted {g['t']:.1f}s to {_start:.1f}s: corner occupied", flush=True)
                        g["t"] = _start; _moved = True; break
                if not _moved:
                    for _c in ("tl", "tr", "bl"):
                        if not _clash(g["t"], _c):
                            g["corner"] = _c; break
            _occupied.append((g["t"], g["t"] + g["hold"], g["corner"]))
        # Recheck the corner at the final moment: a graphic shifted for stacking
        # may now sit over a different shot than the one first measured, so the
        # indexed choice and the manifest must describe the final placement.
        for g in sorted([x for x in gplace if x["corner"] != "fixed"], key=lambda x: x["t"]):
            _f, _srct, _rel, _item = on_screen(g["t"] + g["hold"] / 2)
            _sc = corner_scores(_f, _srct) if _f else {"tl": 0}
            _seg = graphics_placement.load_segment(ai, _rel, _srct, _item)
            _occ = [o["corner"] for o in gplace if o is not g and o["corner"] != "fixed"
                    and o["t"] < g["t"] + g["hold"] and g["t"] < o["t"] + o["hold"]]
            _corner, _reason, _adj = graphics_placement.choose_corner(
                _sc, _seg, hint=g.get("planned_zone"), occupied=_occ)
            if _corner != g["corner"]:
                print(f"graphic {g['name']} corner {g['corner']} to {_corner} after shift recheck: {_reason}", flush=True)
            g["corner"] = _corner
            g["corner_reason"] = _reason
            g["indexed"] = graphics_placement.indexed_summary(_seg)
            g["scores"] = {k: round(v, 1) for k, v in _sc.items()}
            g["adjusted_scores"] = _adj
        print(f"styled graphics ({grd.get('style')}): " + ", ".join(f"{g['name']}@{g['t']:.1f}s {g['corner']}" for g in gplace), flush=True)

    # B-roll + tags
    keys, tagdir = (make_tags(project, plan.get("products") or []) if plan.get("items") and not styled else ({}, None))
    bgf = ai / "broll-graphics.json"
    bcards = [] if args.aroll_only or not bgf.is_file() else json.loads(bgf.read_text(encoding="utf-8")).get("cards", [])
    short = {"top-left": "tl", "top-right": "tr", "bottom-left": "bl", "bottom-right": "br"}
    gwins = [(c["tl_start"], c["tl_start"] + c["hold"], short.get(c["corner"])) for c in bcards]
    if not args.aroll_only:  # quote-anchored graphics too (located the way they are placed below)
        try:
            sys.path.insert(0, str(AI_OPS / "playbooks" / "video-prep" / "scripts"))
            import broll_graphics
            gwins += [(a, b, short.get(z, "bl")) for a, b, z in broll_graphics.existing_windows(ai, with_zone=True)]
        except Exception as e:
            print(f"Note: name tags may overlap quote graphics ({e.__class__.__name__})")
    if plan.get("timeline_seconds") and not args.aroll_only:  # end card band along the bottom
        T = plan["timeline_seconds"]; gwins += [(T - 8.5, T, "bl"), (T - 8.5, T, "br")]
    if styled:
        gwins = [(g["t"], g["t"] + g["hold"], short.get(g["corner"], g["corner"])) for g in gplace if g["kind"] != "end"]
        if plan.get("timeline_seconds"):
            T = plan["timeline_seconds"]; gwins += [(T - 8.5, T, "bl"), (T - 8.5, T, "br")]
        bcards = []   # placed with the other styled graphics below
        tagm = {}

        def tag_clip(prod, corner, frames):
            if prod not in tagm:
                brand = ""
                for pf in product_files(source_root(ai.parent)):
                    if prod.split()[0].lower() in pf.name.lower():
                        mm = _r.search(r"\*\*Brand:\*\*\s*(.+)", pf.read_text(encoding="utf-8", errors="replace"))
                        brand = mm.group(1).strip() if mm else ""
                nm = " ".join(w.capitalize() if w.isupper() else w for w in prod.replace(" for Adults", "").split())
                tagm[prod] = gfx.render_master(project, "name_tag", {"t1": nm, "t2": brand},
                                               project / "Assets" / "graphics" / "tags" / f"{gfx.hashlib.sha1(prod.encode()).hexdigest()[:8]}.master.mov")[0]
            mfile = project / "Assets" / "graphics" / "tags" / f"{gfx.hashlib.sha1(prod.encode()).hexdigest()[:8]}.master.mov"
            out = project / "Assets" / "graphics" / "placed" / f"tag_{mfile.stem.split('.')[0]}_{tagm[prod]['key']}_{corner}_{frames}.mov"
            if not out.is_file():
                gfx.make_clip(mfile, frames / FPS, out, corner)
            return out
    corners_at = lambda t0, t1: [z for a, b, z in gwins if z and a < t1 and b > t0]
    prev = None
    # One-product video (McKay 2026-12-16): the name tag shows at most 3 times, spread out (first b-roll with the
    # product, then only after a long gap). Videos with several products keep a tag on every b-roll clip.
    _items = plan.get("items", [])
    _single = len({(i.get("product") or "") for i in _items} - {""} | set(plan.get("products") or [])) <= 1
    _span = max([i["tl_end"] for i in _items] or [0])
    SCREENCAST = "left"
    try:  # Cutroom "Direct the AI" settings (2026-12-17)
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts")); import directions as _dir
        TAG_MAX_SINGLE = int(_dir.setting("resolve-build", "tags_single")); SCREENCAST = str(_dir.setting("resolve-build", "screencast"))
    except Exception as _e:  # noqa: BLE001
        print(f"Build settings not read ({_e}); using defaults"); TAG_MAX_SINGLE = 3
    _has_pname = any(g.get("element") == "product_name" for g in gplace)
    if _single:
        TAG_MAX_SINGLE = 0 if _has_pname else min(1, TAG_MAX_SINGLE)
    _tag_gap = max(60.0, _span / max(1, TAG_MAX_SINGLE)) if TAG_MAX_SINGLE else 1e9
    _tags_done, _last_tag = 0, -1e9
    _tagged_products = set()
    _v_occupied = {2: [], 3: []}   # record-frame ranges already placed on V2 / V3 (audit: overlap routing)
    for it in plan.get("items", []):
        planned_counts["broll"] = planned_counts.get("broll", 0) + 1
        path = resolve_source(project, it["clip"]); c = clip(path, "B-Roll")
        if not c:
            msg = f"b-roll planned but clip not importable, not placed: {it['clip']} at {it['tl_start']:.1f}s"
            print(f"WARNING: {msg}", flush=True); manifest["warnings"].append(msg); continue
        cf = float(c.GetClipProperty("FPS") or FPS); L = round((it["tl_end"] - it["tl_start"]) * FPS)
        s0 = round(it["src_start"] * cf); s1 = s0 + round(L * cf / FPS); r0 = st + round(it["tl_start"] * FPS)
        def _track_free(tr):
            return all(r0 + L <= a or r0 >= b for a, b in _v_occupied[tr])
        vtrack = 2 if _track_free(2) else 3
        if vtrack == 3:
            print(f"b-roll at {it['tl_start']:.1f}s overlaps V2; routed to V3 (B-Roll 2): {Path(it['clip']).name}", flush=True)
            if not _track_free(3):
                msg = f"b-roll at {it['tl_start']:.1f}s overlaps both V2 and V3; Resolve may drop it: {it['clip']}"
                print(f"WARNING: {msg}", flush=True); manifest["warnings"].append(msg)
        inf = [{"mediaPoolItem": c, "startFrame": s0, "endFrame": s1, "trackIndex": vtrack, "recordFrame": r0, "mediaType": 1}]
        if c.GetClipProperty("Audio Codec"):
            inf.append({"mediaPoolItem": c, "startFrame": s0, "endFrame": s1, "trackIndex": 2, "recordFrame": r0, "mediaType": 2})
        v = mp.AppendToTimeline(inf) or []
        if not v and vtrack == 2:   # Resolve refused it on V2 (overlap): retry once on V3
            vtrack = 3; inf[0]["trackIndex"] = 3
            v = mp.AppendToTimeline(inf) or []
            if v:
                print(f"b-roll at {it['tl_start']:.1f}s was refused on V2; placed on V3 instead", flush=True)
        if v:
            placed_counts["broll"] = placed_counts.get("broll", 0) + 1
            _v_occupied[vtrack].append((r0, r0 + L))
        else:
            msg = f"b-roll planned but NOT placed (AppendToTimeline returned nothing): {it['clip']} at {it['tl_start']:.1f}s"
            print(f"WARNING: {msg}", flush=True); manifest["warnings"].append(msg)
        tall = False
        pan_applied = 0.0
        if v:
            v[0].SetClipColor("Orange")
            if len(v) > 1: tl.SetClipsLinked(v, True)
            center_item(v[0])   # b-roll is centered and visible by default, both orientations
            try:
                # A tall clip is only a side-by-side phone screencast in a LANDSCAPE timeline.
                # In a portrait timeline tall is normal full-frame b-roll: panning it with the
                # landscape formula pushed every SEESII Short b-roll clip offscreen (Pan -1884.4
                # in a 1080 wide timeline, 2026-12-23). Portrait clips stay centered, Pan 0.
                wv, hv = [int(x) for x in str(c.GetClipProperty("Resolution") or "0x0").lower().split("x")[:2]]
                tall = hv > wv > 0
                tl_w, tl_h = int(res_w), int(res_h)
                if tall and orientation == "landscape" and SCREENCAST in ("left", "right"):
                    shown_w = wv * tl_h / hv                       # fit to the timeline height
                    if shown_w < tl_w - 120:   # only pan when there is real side room
                        # Resolve's Pan for a fitted clip is in the clip's own scale:
                        # 1 unit = shown_w/tl_w timeline px (measured 2026-12-17: Pan -2513 put
                        # a 1080x2340 recording 58 px from the left edge of a 1920 wide timeline)
                        pan = (tl_w / 2 - 60 - shown_w / 2) * (tl_w / shown_w) * (-1 if SCREENCAST == "left" else 1)
                        v[0].SetProperty("Pan", round(pan, 1))
                        pan_applied = round(pan, 1)
            except Exception as _e:  # noqa: BLE001
                print(f"screen recording position not set: {_e}")
        prod = it.get("product") or (plan["products"][0] if len(plan.get("products", [])) == 1 else "")
        if tall and orientation == "landscape":
            prod = ""   # no name tag over a phone screen recording (portrait b-roll gets tags as usual)
        if prod and _single:
            if _tags_done >= TAG_MAX_SINGLE or it["tl_start"] - _last_tag < _tag_gap or (it["tl_end"] - it["tl_start"]) < 2.0:
                prod_tag = ""
            else:
                prod_tag = prod; _tags_done += 1; _last_tag = it["tl_start"]
        else:
            # Multi-product: one name tag per product, never repeated.
            prod_tag = prod if prod and prod not in _tagged_products else ""
            if prod_tag:
                _tagged_products.add(prod)
        _prod_for_manifest, prod = prod, prod_tag
        if styled and prod:
            cn = calm_corner(path, it["src_start"] + (it["tl_end"] - it["tl_start"]) / 2, prev, False,
                             corners_at(it["tl_start"], it["tl_end"])); prev = cn
            try:
                tg = clip(tag_clip(prod, cn, L), "Name Tags")
            except Exception as e:
                print(f"name tag failed for {prod}: {e}"); tg = None
            if tg:
                _placed_tag = append_counted("name_tags", [{"mediaPoolItem": tg, "startFrame": 0, "endFrame": L - 1, "trackIndex": 4, "recordFrame": r0, "mediaType": 1}])
                if _placed_tag: center_item(_placed_tag[0])
        elif prod in keys and tagdir:
            cn = calm_corner(path, it["src_start"] + (it["tl_end"] - it["tl_start"]) / 2, prev, False,
                             corners_at(it["tl_start"], it["tl_end"])); prev = cn
            tg = clip(tagdir / f"{keys[prod]}_{cn}.mov", "Name Tags")
            if tg:
                _placed_tag = append_counted("name_tags", [{"mediaPoolItem": tg, "startFrame": 0, "endFrame": L, "trackIndex": 4, "recordFrame": r0, "mediaType": 1}])
                if _placed_tag: center_item(_placed_tag[0])
        if (it.get("confidence") or 1) < 0.6 and not str(it.get("why", "")).startswith("rhythm"):   # rhythm fills aren't AI guesses
            tl.AddMarker(r0 - st, "Yellow", "Check b-roll", (it.get("why", "") + " | " + it.get("desc", ""))[:250], 1)
        manifest["broll"].append({"clip": it["clip"], "src_in": s0, "src_out": s1, "record": r0 - st, "product": _prod_for_manifest,
                                  "name_tag": bool(prod), "track": vtrack, "placed": bool(v), "pan": pan_applied})
    tl.SetTrackEnable("audio", 2, False)
    # Graphics: find each graphic's anchor quote in the transcripts (any A-roll file), then map to the timeline
    import re as _re
    gdir = project / "Assets" / "graphics"
    if args.aroll_only or styled:   # styled graphics are placed from gplace below
        gdir = project / "_no_graphics_"
    norm = lambda t: _re.sub(r"[^a-z0-9 ]", "", t.lower()).split()
    tw = {}
    for f in cut["files"]:
        tp = [q for q in (ai / "transcripts").rglob(Path(f["source_file"]).stem + ".json")]
        if tp:
            tw[f["source_file"]] = json.loads(tp[0].read_text(encoding="utf-8"))["words"]

    def locate(quote, anchor_s):
        q = norm(quote)[:5]
        if q:
            for f in cut["files"]:
                ws = tw.get(f["source_file"], [])
                toks = [(norm(w["word"]) or [""])[0] for w in ws]
                for i in range(len(toks) - len(q) + 1):
                    if toks[i:i + len(q)] == q:
                        return f, ws[i]["start"], True
        f = next((f for f in cut["files"] if f.get("duration_seconds", 0) > (anchor_s or 0)), cut["files"][0])
        return f, anchor_s or 0, False
    by_slug = {}
    for p_ in gplan.get("products", []):
        for fact in p_.get("facts", []):
            g = fact.get("graphic")
            if g and g.get("headline"):
                import re as __re
                by_slug[__re.sub(r"[^a-z0-9]+", "-", g["headline"].lower()).strip("-")[:40]] = g
    for gf in sorted(gdir.glob("*.mov")) if gdir.is_dir() else []:
        if gf.name.startswith("unplaced_") or gf.stem.endswith("_prores"):
            continue
        exact = True
        if gf.name.startswith("end_"):
            t = (rec - st) / FPS - 8.0
        else:
            parts = gf.stem.split("_", 2)
            g = by_slug.get(parts[2] if len(parts) > 2 else "", {})
            try:
                sec = float(parts[0].rstrip("s"))
            except ValueError:
                sec = None
            if g.get("approved") is False:
                continue  # unticked by McKay in Cutroom
            f, src_t, exact = locate(g.get("anchor_quote", ""), g.get("anchor_time_seconds", sec))
            t = assembly.src_to_tl(pieces, f["source_file"], src_t)
            if t is None:  # anchor inside a removed range: next kept moment
                t = assembly.next_kept(pieces, f["source_file"], src_t)
        if t is None:
            continue
        c = clip(gf, "Graphics")
        if c:
            L = int(float(c.GetClipProperty("Frames") or 180))
            r0 = st + round(t * FPS)
            placed_g = append_counted("graphics", [{"mediaPoolItem": c, "startFrame": 0, "endFrame": L, "trackIndex": 5, "recordFrame": r0, "mediaType": 1}])
            if placed_g: center_item(placed_g[0])   # full-frame graphic, always centered
            if not placed_g:
                tl.AddMarker(round(t * FPS), "Yellow", "Check graphic", f"{gf.name}: could not place on V5 (overlap?)", 1)
                continue
            if not exact:
                tl.AddMarker(round(t * FPS), "Yellow", "Check graphic", f"{gf.name}: quote not found, placed by time", 1)
            manifest["graphics"].append({"file": gf.name, "record": round(t * FPS), "quote_found": exact})
    # Styled graphics: master -> clip of the right length in the chosen corner (qtrle, alpha), on V5
    for g in gplace:
        frames = round(g["hold"] * FPS)
        out = project / "Assets" / "graphics" / "placed" / f"{g['name']}_{g['corner']}_{frames}.mov"
        try:
            meta = json.loads(g["master"].with_suffix(".json").read_text(encoding="utf-8"))
            out = out.with_name(f"{g['name']}_{meta['key']}_{g['corner']}_{frames}.mov")
            if not out.is_file():
                gfx.make_clip(g["master"], g["hold"], out, "tl" if g["corner"] == "fixed" else g["corner"])
        except Exception as e:
            print(f"graphic {g['name']} failed: {e}"); continue
        c = clip(out, "Graphics")
        r0 = st + round(g["t"] * FPS)
        _placed_gfx = append_counted("graphics", [{"mediaPoolItem": c, "startFrame": 0, "endFrame": frames - 1, "trackIndex": 5, "recordFrame": r0, "mediaType": 1}]) if c else []
        if _placed_gfx: center_item(_placed_gfx[0])   # full-frame graphic, always centered
        if c and _placed_gfx:
            manifest["graphics"].append({"file": out.name, "record": r0 - st, "kind": g["kind"], "corner": g["corner"], "element": g.get("element", ""), "t": round(g["t"], 2), "hold": g["hold"], "corner_reason": g.get("corner_reason", ""), "planned_zone": g.get("planned_zone", ""), "indexed": g.get("indexed", {}), "adjusted_scores": g.get("adjusted_scores", {})})
            if g.get("exact") is False:
                tl.AddMarker(r0 - st, "Yellow", "Check graphic", f"{g['name']}: quote not found, placed by time", 1)
            if g["kind"] == "overlay":
                tl.AddMarker(r0 - st + 1, "Purple", "Check callouts",
                             f"{g['name']}: local AI labels. Check each line points at the right thing; delete the clip if not.", 1)
        else:
            tl.AddMarker(r0 - st, "Yellow", "Check graphic", f"{out.name}: could not place on V5 (overlap?)", 1)
    # Fact cards over quiet b-roll (_ai/broll-graphics.json from broll_graphics.py), placed by timeline time
    for bc in bcards:
        f = project / bc.get("file", "")
        if not bc.get("file") or not f.is_file():
            continue
        c = clip(f, "Graphics")
        if c:
            L = int(float(c.GetClipProperty("Frames") or round(bc["hold"] * FPS)))
            r0 = st + round(bc["tl_start"] * FPS)
            _placed_card = append_counted("graphics", [{"mediaPoolItem": c, "startFrame": 0, "endFrame": L, "trackIndex": 5, "recordFrame": r0, "mediaType": 1}])
            if _placed_card: center_item(_placed_card[0])   # full-frame graphic, always centered
            if _placed_card:
                manifest["graphics"].append({"file": f.name, "record": r0 - st, "broll_card": True, "product": bc["product"]})
            else:
                tl.AddMarker(r0 - st, "Yellow", "Check graphic", f"{f.name}: could not place on V5 (overlap?)", 1)
    if vbin is not None:
        move_timeline_to_bin(mp, root, tl_name, vbin)   # final placement check, logged either way
    pm.SaveProject()
    manifest["planned_counts"] = planned_counts; manifest["placed_counts"] = placed_counts
    for label in sorted(planned_counts):
        got, want = placed_counts.get(label, 0), planned_counts[label]
        print(f"placed {label}: {got} of {want} planned" + ("" if got == want else "  WARNING: some were NOT placed"), flush=True)
    if manifest["warnings"]:
        print(f"WARNING: {len(manifest['warnings'])} build warning(s) recorded in the manifest:", flush=True)
        for w in manifest["warnings"]:
            print(f"  WARNING: {w}", flush=True)
    try:   # variety stamp (2026-12-19): which seed made the plans in this build
        sys.path.insert(0, str(AI_OPS / "scripts")); import variety as _variety
        manifest["variety"] = {"seed": _variety.stored(project).get("seed"),
                               "level": _variety.level(project)}
        if not args.aroll_only:
            _variety.record_timeline(project, manifest["variety"]["seed"], tl_name)
    except Exception:
        manifest["variety"] = {}
    manifest["length_frames"] = rec - st
    (ai / ("aroll-cut-manifest.json" if args.aroll_only else "build-manifest.json")).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"Built {tl_name}: {len(manifest['aroll'])} A-roll clips, {len(manifest['broll'])} b-roll, "
          f"{len(manifest['graphics'])} graphics, length {(rec - st) / FPS / 60:.0f}:{(rec - st) / FPS % 60:04.1f}")
    if not args.aroll_only:
        try:
            manifest["all_broll"] = build_all_broll_timeline(
                pr, mp, root, vbin, broll_items, orientation, res_w, res_h,
                state_path=ai / "all-broll.json",
                broll_dir=source_root(project) / "B-Roll")
            (ai / "build-manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
        except Exception as e:
            print(f"WARNING: All B-Roll timeline failed ({e}); main timeline is unaffected.")
            manifest["warnings"].append(f"All B-Roll timeline failed: {e}")
    # Rule (2026-12-21): Resolve stays on the built project, new timeline
    # current and open on the Edit page, so McKay knows it is ready to look
    # at. Never restore the previously open project after a build.
    if replaced_timelines:
        try:
            mp.DeleteTimelines(replaced_timelines)
            print(f"Replaced timeline {tl_name}: old version deleted after successful build.")
        except Exception as e:
            print(f"WARNING: could not delete replaced timeline(s): {e}")
        try:
            replace_file.unlink(missing_ok=True)
        except Exception:
            pass
    pr.SetCurrentTimeline(tl); resolve.OpenPage("edit"); pm.SaveProject()
    print(f"Opened {tl_name}; Resolve stays on {proj_name} so it is ready to review")
    return 0


if __name__ == "__main__":
    sys.exit(main())
