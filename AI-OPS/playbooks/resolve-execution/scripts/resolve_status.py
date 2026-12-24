#!/usr/bin/env python3
"""What Resolve has open right now, as JSON (for Cutroom). Read only; never starts Resolve."""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import resolve_build  # noqa: E402  (sets up the scripting paths)


def main():
    out = {"running": False}
    try:
        import DaVinciResolveScript as dvr
        r = dvr.scriptapp("Resolve")
    except Exception as e:
        r = None
        out["error"] = str(e)[:200]
    if r:
        pm = r.GetProjectManager()
        pr = pm.GetCurrentProject() if pm else None
        tl = pr.GetCurrentTimeline() if pr else None
        def settings(obj):
            try:
                d = obj.GetSettings() or {}
            except Exception:
                return {}
            return {k: d.get(k) for k in sorted(d) if any(x in k.lower() for x in
                    ("resolution", "vertical", "customsettings", "framerate"))}
        out.update(running=True, project=pr.GetName() if pr else None, timeline=tl.GetName() if tl else None,
                   project_settings=settings(pr) if pr else {}, timeline_settings=settings(tl) if tl else {},
                   page=r.GetCurrentPage(), projects=sorted(pm.GetProjectListInCurrentFolder() or []) if pm else [],
                   timelines=[pr.GetTimelineByIndex(i).GetName() for i in range(1, pr.GetTimelineCount() + 1)] if pr else [],
                   ready=bool(r.GetCurrentPage()))
    if len(sys.argv) > 1:
        out["mapped"] = resolve_build.project_name(sys.argv[1])
        _p = Path(sys.argv[1])
        out["mapped_by_mckay"] = ((_p / "_ai" / "resolve-project.json").is_file()
                                  or (resolve_build.source_root(_p) / "_ai" / "resolve-project.json").is_file())
    print(json.dumps(out))


if __name__ == "__main__":
    main()
