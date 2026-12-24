#!/usr/bin/env python3
"""Print the timelines of a project's Resolve project as JSON (for Cutroom's compare picker).
If another project is open, it is opened briefly and McKay's project is reopened after."""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from resolve_build import connect, project_name  # noqa: E402


def main():
    project = Path(sys.argv[1])
    resolve = connect(launch=False)
    pm = resolve.GetProjectManager()
    cur = pm.GetCurrentProject()
    cur_name = cur.GetName() if cur else None
    ct = cur.GetCurrentTimeline() if cur else None
    name = project_name(project)
    if cur_name != name:
        pm.SaveProject()
        pr = pm.LoadProject(name)
    else:
        pr = cur
    out = {"project": name, "timelines": []}
    if pr:
        out["timelines"] = [pr.GetTimelineByIndex(i).GetName() for i in range(1, pr.GetTimelineCount() + 1)]
        c = pr.GetCurrentTimeline()
        out["current"] = c.GetName() if c else None
    if cur_name and cur_name != name:
        p0 = pm.LoadProject(cur_name)
        if p0 and ct:
            for i in range(1, p0.GetTimelineCount() + 1):
                if p0.GetTimelineByIndex(i).GetName() == ct.GetName():
                    p0.SetCurrentTimeline(p0.GetTimelineByIndex(i))
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
