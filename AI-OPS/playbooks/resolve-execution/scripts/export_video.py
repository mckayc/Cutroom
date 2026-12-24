#!/usr/bin/env python3
"""Export video (Cutroom step "export-video"): render the timeline that is OPEN in Resolve to an MP4 (H.264,
the timeline's resolution and frame rate) into the project root. McKay 2026-12-16, naming rule 2026-12-22.

Rule: renders go in the project root as "Video Title - Rendered.mp4". Video Title is the chosen or first
title suggestion in Publishing Info.md, otherwise the project folder name without its date prefix and
trailing ASIN. If that file already exists, keep it and add a timestamp to the new render.
Progress is printed every few seconds (Cutroom shows the last line). Resolve's own render queue is used, so
the job also shows on Resolve's Deliver page while it runs; the job is removed from the queue when done.

Usage: aiops.py export-video <project folder>
"""
import os, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from resolve_build import connect, project_name  # noqa: E402  (sets up Resolve's scripting paths)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import render_name  # noqa: E402


def main():
    project = Path(next(a for a in sys.argv[1:] if not a.startswith("-")))
    resolve = connect(); pm = resolve.GetProjectManager(); pr = pm.GetCurrentProject()
    tl = pr.GetCurrentTimeline() if pr else None
    want = project_name(project)
    if pr and pr.GetName() != want:
        print(f"Resolve has the project '{pr.GetName()}' open, but this Cutroom project uses '{want}'. "
              f"Open '{want}' in Resolve (or pick the matching project in Cutroom), then press the play button again.")
        return 1
    if not tl:
        print("No timeline is open in Resolve. Open the timeline you want to export, then press the play button again.")
        return 1
    if pr.IsRenderingInProgress():
        print("Resolve is already rendering something. Wait until it is done (Deliver page), then try again.")
        return 1
    pm.SaveProject()
    w, h = tl.GetSetting("timelineResolutionWidth"), tl.GetSetting("timelineResolutionHeight")
    fps = tl.GetSetting("timelineFrameRate")
    source = Path(os.environ.get("AIOPS_SOURCE_ROOT") or project)
    target, exact, collided = render_name.render_target(project, source)
    name = target.stem
    print(render_name.RENDER_RULE, flush=True)
    if collided:
        print(f"Render name collision: {exact.name} already exists in the project root. "
              f"Keeping it and saving this render as {target.name}.", flush=True)
    print(f"Exporting '{tl.GetName()}' from project '{pr.GetName()}': MP4 H.264, {w}x{h}, {fps} fps "
          f"to project root file {target.name}", flush=True)
    resolve.OpenPage("deliver")
    pr.SetCurrentRenderMode(1)   # single clip
    if not pr.SetCurrentRenderFormatAndCodec("mp4", "H264"):
        print("Resolve did not accept MP4 / H.264. Check that Resolve Studio is activated, then try again.")
        return 1
    project.mkdir(parents=True, exist_ok=True)   # work root: version exports stay in the version folder
    ok = pr.SetRenderSettings({"SelectAllFrames": True, "TargetDir": str(project), "CustomName": name,
                               "ExportVideo": True, "ExportAudio": True,
                               "FormatWidth": int(w), "FormatHeight": int(h), "FrameRate": float(fps)})
    if not ok:
        print("Resolve did not accept the render settings (folder or size). Check the project folder exists, then try again.")
        return 1
    job = pr.AddRenderJob()
    if not job:
        print("Resolve could not add the render job. Open the Deliver page to see why, then try again.")
        return 1
    pr.StartRendering([job], False)
    t0, last = time.time(), -1
    while pr.IsRenderingInProgress():
        st = pr.GetRenderJobStatus(job) or {}
        pct = int(st.get("CompletionPercentage") or 0)
        if pct != last and (pct - last >= 5 or time.time() - t0 > 30):
            print(f"Rendering {pct}% ({time.time() - t0:.0f} s)", flush=True); last = pct
        time.sleep(3)
    st = pr.GetRenderJobStatus(job) or {}
    pr.DeleteRenderJob(job)
    out = target if target.is_file() else next(iter(sorted(project.glob(name + ".*"))), None)
    if st.get("JobStatus") not in ("Complete", "Completed") or not out:
        print(f"Render did not finish: {st.get('JobStatus', 'unknown')} {st.get('Error', '')}. "
              "Look at Resolve's Deliver page for the reason, then try again.")
        return 1
    print(f"Done in {time.time() - t0:.0f} s: {out.name} ({out.stat().st_size / 1e6:.0f} MB) in the project root.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
