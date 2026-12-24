#!/usr/bin/env python3
"""Build an uncut "Raw" timeline for McKay to edit himself (Cutroom: Open raw / Fresh raw timeline).

Every A-roll file at full length on V1 (linked to A1), in McKay's order from _ai/project-plan.json
(name order otherwise). Where a banana placeholder is filled by other files (project plan), the host
file is split there and those files play in between (cyan markers); unfilled bananas get a blue
"Insert video" marker. B-roll is imported into the "B-Roll" bin but not placed. Track standard.
Each fresh build is a new timeline ("<project> - Raw", "Raw v2"...); nothing is renamed or deleted.
Writes _ai/raw-manifest.json. Leaves Resolve on the new timeline (McKay pressed the button).

Usage: python raw_build.py <project> [--open-latest]
"""
import json, re, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from resolve_build import (AI_OPS, FPS, connect, move_timeline_to_bin, next_version, project_name,  # noqa: E402
                           resolve_source, source_root, track_standard, version_bin, version_number)

sys.path.insert(0, str(AI_OPS / "scripts"))
import assembly  # noqa: E402

VIDEO = {".mkv", ".mp4", ".mov", ".avi", ".mts", ".m2ts", ".webm"}


def bananas(words):
    idx = [i for i, w in enumerate(words) if re.sub(r"[^a-z]", "", w["word"].lower()) == "banana"]
    groups = []
    for i in idx:
        if groups and i - groups[-1][-1] <= 3:
            groups[-1].append(i)
        else:
            groups.append([i])
    out = []
    for g in groups:
        a = max(0.0, words[g[0]]["start"] - 0.12)
        nxt = g[-1] + 1
        b = words[nxt]["start"] - 0.12 if nxt < len(words) else words[g[-1]]["end"] + 0.14
        out.append((a, b))
    return out


def plan_pieces(project):
    """[(file, start, end, kind)] for the raw timeline; kind aroll | banana | insert."""
    tdir = project / "_ai" / "transcripts"
    files, dur, words = [], {}, {}
    for t in tdir.rglob("*.json"):
        d = json.loads(t.read_text(encoding="utf-8"))
        sf = d["source_file"].replace("\\", "/")
        files.append(sf); dur[sf] = d.get("duration_seconds", 0); words[sf] = d.get("words", [])
    if not files:  # not transcribed: every A-roll video, full length
        a = source_root(project) / "A-Roll"
        files = [f"A-Roll/{p.name}" for p in a.iterdir() if p.suffix.lower() in VIDEO] if a.is_dir() else []
    plan = assembly.load_plan(project)
    fills, inserted = {}, set()
    for bf in plan.get("banana_fill", []) or []:
        host = assembly._match(bf.get("in_file", ""), files)
        ins = [m for m in (assembly._match(x, files) for x in bf.get("insert_files", [])) if m and m != host]
        if host and ins:
            fills[(host, int(bf.get("banana_index", 0)))] = ins; inserted.update(ins)
    order = [m for m in (assembly._match(x, files) for x in plan.get("aroll_order", []) or []) if m]
    order = [f for i, f in enumerate(order) if f not in order[:i] and f not in inserted]
    order += sorted([f for f in files if f not in order and f not in inserted], key=assembly.natural)
    pieces = []
    for f in order:
        end = dur.get(f) or 0
        pos = 0.0
        for i, (a, b) in enumerate(bananas(words.get(f, []))):
            if (f, i) in fills:
                pieces.append((f, pos, a, "aroll"))
                for ins in fills[(f, i)]:
                    pieces.append((ins, 0.0, dur.get(ins) or 0, "insert"))
                pos = b
            else:
                pieces.append((f, pos, a, "aroll")); pieces.append((f, a, b, "banana")); pos = b
        pieces.append((f, pos, end if end else None, "aroll"))
    return pieces


def main():
    project = Path(sys.argv[1])
    if "--open-latest" not in sys.argv and not plan_pieces(project):
        print("No A-roll found yet (nothing in A-Roll). Run step 1 (organize and transcribe) first, then try again.")
        return 1
    resolve = connect()
    pm = resolve.GetProjectManager()
    pm.SaveProject()
    name = project_name(project)
    pr = pm.LoadProject(name) or pm.CreateProject(name)
    if not pr:
        print(f"Could not open or create the Resolve project {name}"); return 1
    if "--open-latest" in sys.argv:
        ver = version_number(project)
        raws = sorted([pr.GetTimelineByIndex(i) for i in range(1, pr.GetTimelineCount() + 1)
                       if pr.GetTimelineByIndex(i).GetName().startswith(f"{name} - Raw")
                       and (ver < 2 or f"version {ver}" in pr.GetTimelineByIndex(i).GetName())], key=lambda t: t.GetName())
        if raws:
            pr.SetCurrentTimeline(raws[-1]); resolve.OpenPage("edit")
            print(f"Opened {raws[-1].GetName()}"); return 0
    pr.SetSetting("timelineResolutionWidth", "1920"); pr.SetSetting("timelineResolutionHeight", "1080")
    pr.SetSetting("timelineFrameRate", str(FPS))
    mp = pr.GetMediaPool(); root = mp.GetRootFolder()
    vbin = version_bin(mp, root, project)   # None for the default version: bins unchanged
    have = {}

    def walk(f):
        for c in f.GetClipList() or []:
            have[c.GetClipProperty("File Path")] = c
        for s in f.GetSubFolderList() or []:
            walk(s)
    walk(root)

    def clip(path, binname=""):
        p = str(path)
        if p in have:
            return have[p]
        b = vbin or root
        if binname:
            from resolve_build import ensure_bin
            b = ensure_bin(mp, b, binname) or b
        mp.SetCurrentFolder(b)
        c = (mp.ImportMedia([p]) or [None])[0]
        if c:
            have[p] = c
        return c
    broll = source_root(project) / "B-Roll"
    for p in sorted(broll.rglob("*")) if broll.is_dir() else []:
        if p.suffix.lower() in VIDEO:
            clip(p, "B-Roll")
    ver = version_number(project)
    tl_name = next_version(pr, f"{name} - Raw" + (f" version {ver}" if ver >= 2 else ""))
    if vbin is not None:
        mp.SetCurrentFolder(vbin)
    tl = mp.CreateEmptyTimeline(tl_name)
    if vbin is not None:
        move_timeline_to_bin(mp, root, tl_name, vbin)
    pr.SetCurrentTimeline(tl)
    track_standard(tl)
    st = tl.GetStartFrame(); rec = st
    manifest = {"project": name, "timeline": tl_name, "version": ver, "bin": f"version {ver}" if ver >= 2 else None,
                "work_root": str(project), "source_root": str(source_root(project)), "fps": FPS, "pieces": [], "built": time.strftime("%Y-%m-%d %H:%M")}
    seen_insert = set()
    for f, a, b, kind in plan_pieces(project):
        c = clip(resolve_source(project, f))
        if not c:
            print(f"Could not import {f}"); continue
        cf = float(c.GetClipProperty("FPS") or FPS)
        if b is None:
            b = float(c.GetClipProperty("Frames") or 0) / cf
        s0, s1 = round(a * cf), round(b * cf)
        if s1 <= s0:
            continue
        its = mp.AppendToTimeline([{"mediaPoolItem": c, "startFrame": s0, "endFrame": s1, "trackIndex": 1, "recordFrame": rec, "mediaType": 1},
                                   {"mediaPoolItem": c, "startFrame": s0, "endFrame": s1, "trackIndex": 1, "recordFrame": rec, "mediaType": 2}]) or []
        if len(its) == 2:
            tl.SetClipsLinked(its, True)
        n = round((b - a) * FPS)
        if kind == "banana":
            tl.AddMarker(rec - st, "Blue", "Insert video", "Banana placeholder (kept as recorded)", max(1, n))
        if kind == "insert" and f not in seen_insert:
            seen_insert.add(f)
            tl.AddMarker(rec - st, "Cyan", "Join", f"{Path(f).name} (fills the banana)", 1)
        manifest["pieces"].append({"file": f, "start": round(a, 3), "end": round(b, 3), "kind": kind, "record": rec - st})
        rec += n
    tl.SetTrackEnable("audio", 2, False)
    pm.SaveProject()
    resolve.OpenPage("edit")
    (project / "_ai").mkdir(exist_ok=True)
    (project / "_ai" / "raw-manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"Opened {tl_name}: {len(manifest['pieces'])} pieces, {(rec - st) / FPS / 60:.1f} min")
    return 0


if __name__ == "__main__":
    sys.exit(main())
