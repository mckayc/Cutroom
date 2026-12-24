r"""Carry b-roll, name tags and graphics from one timeline onto McKay's re-edited A-roll.

  carry_to_edit.py <project> --from "<timeline with b-roll/graphics>" --to "<his edited A-roll timeline>" [--go]

Every clip on V2 and up follows the words under it: its A-roll source time on the --from timeline is found on the
--to timeline's V1, the clip keeps its length and source frames, and snaps to his cuts within 0.6 s. A clip whose
words he cut, or that would overlap another on the same track, is left out and gets a yellow marker. B-roll audio
goes on A2 (muted). The result is a NEW timeline "<to> - Rendered" (v2, v3... if taken); nothing is changed or deleted.
Pure script, no AI. Resolve must be open.
"""
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from resolve_build import (connect, move_timeline_to_bin, next_version, project_name,  # noqa: E402
                           source_root, track_standard, version_bin, version_number)

SNAP, MIN_LEN = 0.6, 1.0


def items(tl, kind, i):
    st = tl.GetStartFrame()
    out = []
    for it in tl.GetItemListInTrack(kind, i) or []:
        mp = it.GetMediaPoolItem()
        out.append({"it": it, "mp": mp, "path": mp.GetClipProperty("File Path") if mp else "", "s": it.GetStart() - st,
                    "e": it.GetEnd() - st, "src_in": it.GetSourceStartFrame(), "src_out": it.GetSourceEndFrame(),
                    "cfps": float((mp.GetClipProperty("FPS") if mp else 0) or 30), "name": it.GetName()})
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("project"); ap.add_argument("--from", dest="src", required=True)
    ap.add_argument("--to", dest="dst", required=True); ap.add_argument("--go", action="store_true")
    a = ap.parse_args(); project = Path(a.project)
    resolve = connect(launch=False); pm = resolve.GetProjectManager()
    name = project_name(project)
    pr = pm.GetCurrentProject()
    if not pr or pr.GetName() != name:
        pm.SaveProject(); pr = pm.LoadProject(name)
    if not pr:
        sys.exit(f"Resolve project '{name}' not found.")
    tls = {pr.GetTimelineByIndex(i).GetName(): pr.GetTimelineByIndex(i) for i in range(1, pr.GetTimelineCount() + 1)}
    if a.src not in tls or a.dst not in tls:
        sys.exit(f"Timeline not found. Have: {', '.join(tls)}")
    src, dst = tls[a.src], tls[a.dst]
    fps = float(dst.GetSetting("timelineFrameRate") or 30)
    sv1, dv1 = items(src, "video", 1), items(dst, "video", 1)
    # A-roll source time (file, seconds) at a frame of the --from timeline, and back on the --to timeline
    def src_at(f):
        for x in sv1:
            if x["s"] <= f < x["e"]:
                return x["path"].lower(), (x["src_in"] + (f - x["s"]) * x["cfps"] / fps) / x["cfps"]
    def dst_at(path, t):
        for x in dv1:
            if x["path"].lower() == path and x["src_in"] / x["cfps"] - 0.02 <= t < x["src_out"] / x["cfps"]:
                return x["s"] + (t * x["cfps"] - x["src_in"]) * fps / x["cfps"]
    cuts = sorted({x["s"] for x in dv1} | {x["e"] for x in dv1})
    snap = lambda f: min(cuts, key=lambda c: abs(c - f)) if cuts and min(abs(c - f) for c in cuts) <= SNAP * fps else f
    end = max(x["e"] for x in dv1) if dv1 else 0
    plan, lost = [], []
    for k in range(2, src.GetTrackCount("video") + 1):
        for x in items(src, "video", k):
            L = x["e"] - x["s"]; start = None
            for off in range(0, int(L), 3):              # first frame of the clip whose words survived
                sa = src_at(x["s"] + off)
                if sa:
                    d = dst_at(*sa)
                    if d is not None:
                        start = d - off; break
            if start is None:
                lost.append((k, x)); continue
            s0 = max(0, int(round(snap(start)))); e0 = min(end, int(round(snap(start + L))))
            cut_in = max(0, s0 - int(round(start)))      # snapping the start later skips that many frames of source
            plan.append({"track": k, "x": x, "s": s0, "e": e0, "skip": cut_in})
    # no overlaps on a track: a later clip starts where the earlier one ends
    plan.sort(key=lambda p: (p["track"], p["s"])); placed = []
    for p in plan:
        prev = next((q for q in reversed(placed) if q["track"] == p["track"]), None)
        if prev and p["s"] < prev["e"]:
            p["skip"] += prev["e"] - p["s"]; p["s"] = prev["e"]
        if (p["e"] - p["s"]) / fps < MIN_LEN:
            lost.append((p["track"], p["x"])); continue
        placed.append(p)
    pr.SetCurrentTimeline(dst)
    ver = version_number(project)
    base_name = f"{a.dst} - Rendered"
    if ver >= 2 and f"version {ver}" not in base_name.lower():
        base_name = f"{base_name} version {ver}"
    new_name = next_version(pr, base_name)
    tl = dst.DuplicateTimeline(new_name)
    if not tl:
        sys.exit("Resolve would not duplicate the timeline.")
    pr.SetCurrentTimeline(tl)
    while tl.GetTrackCount("video") < max([p["track"] for p in placed] + [5]): tl.AddTrack("video")
    track_standard(tl)
    st = tl.GetStartFrame(); mpool = pr.GetMediaPool(); n = 0
    vbin = version_bin(mpool, mpool.GetRootFolder(), project)
    if vbin is not None:
        move_timeline_to_bin(mpool, mpool.GetRootFolder(), new_name, vbin)   # the duplicate only; source timelines untouched
    for p in placed:
        x = p["x"]; L = p["e"] - p["s"]
        s_in = x["src_in"] + int(round(p["skip"] * x["cfps"] / fps)); s_out = s_in + int(round(L * x["cfps"] / fps))
        reqs = [{"mediaPoolItem": x["mp"], "startFrame": s_in, "endFrame": s_out, "trackIndex": p["track"], "recordFrame": st + p["s"], "mediaType": 1}]
        has_audio = p["track"] in (2, 3) and (x["mp"].GetClipProperty("Audio Ch") or "0") not in ("0", "")
        if has_audio:
            reqs.append({"mediaPoolItem": x["mp"], "startFrame": s_in, "endFrame": s_out, "trackIndex": 2, "recordFrame": st + p["s"], "mediaType": 2})
        got = mpool.AppendToTimeline(reqs) or []
        if got:
            n += 1
            if p["track"] in (2, 3):
                got[0].SetClipColor("Orange")
            if len(got) == 2:
                tl.SetClipsLinked(got, True)
            if p["track"] == 5:
                tl.AddMarker(p["s"], "Blue", x["name"], "Graphic on V5 (carried)", 1)
    tl.SetTrackEnable("audio", 2, False)
    for k, x in lost:
        # put the marker where those words would have been, if any of them survived
        f = next((int(dst_at(*src_at(f2))) for f2 in range(x["s"], x["e"], 3) if src_at(f2) and dst_at(*src_at(f2)) is not None), None)
        tl.AddMarker(f if f is not None else 0, "Yellow", "Not carried",
                     f"V{k} {x['name']}: its words were cut or it would overlap. Was at {x['s']/fps:.1f}s on {a.src}.", 1)
    pm.SaveProject()
    manifest = {"from": a.src, "to": a.dst, "timeline": new_name, "carried": n, "not_carried": len(lost),
                "version": ver, "bin": f"version {ver}" if ver >= 2 else None,
                "work_root": str(project), "source_root": str(source_root(project)),
                "built": time.strftime("%Y-%m-%d %H:%M")}
    (project / "_ai").mkdir(exist_ok=True)
    (project / "_ai" / "carry-manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"Made '{new_name}': carried {n} clip(s) from '{a.src}', {len(lost)} not carried (yellow markers).")


if __name__ == "__main__":
    main()
