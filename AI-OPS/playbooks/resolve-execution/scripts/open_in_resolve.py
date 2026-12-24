#!/usr/bin/env python3
"""Open a project's built timeline in Resolve (Cutroom's "Open in Resolve" button).
Saves whatever project is open first, starts Resolve if needed, loads the project from
_ai/build-manifest.json, selects the timeline and goes to the Edit page.
Usage: python open_in_resolve.py <project folder>"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from resolve_build import connect, project_name  # noqa: E402


def main():
    project = Path(sys.argv[1])
    m = project / "_ai" / ("aroll-cut-manifest.json" if "--aroll-cut" in sys.argv else "build-manifest.json")
    if not m.is_file():
        print("No timeline built yet (no _ai/build-manifest.json).")
        return 1
    man = json.loads(m.read_text(encoding="utf-8"))
    print(f"Opening {man['project']} / {man['timeline']}...", flush=True)
    resolve = connect()
    pm = resolve.GetProjectManager()
    cur = pm.GetCurrentProject()
    if cur and cur.GetName() != man["project"]:
        pm.SaveProject()
    pr = pm.LoadProject(man["project"]) if not cur or cur.GetName() != man["project"] else cur
    if not pr:
        print(f"Could not open the Resolve project {man['project']}")
        return 1
    now = pm.GetCurrentProject()
    if not now or now.GetName() != man["project"]:
        print(f"Resolve still has {now.GetName() if now else 'no project'} open, not {man['project']}. "
              "Close any open dialog in Resolve and try again.")
        return 1
    names = []
    for i in range(1, pr.GetTimelineCount() + 1):
        t = pr.GetTimelineByIndex(i)
        names.append(t.GetName())
        if t.GetName() == man["timeline"]:
            if not pr.SetCurrentTimeline(t):
                print(f"Resolve would not switch to the timeline {man['timeline']}.")
                return 1
            break
    else:
        print(f"Timeline {man['timeline']} not found in {man['project']} (it has: {', '.join(names) or 'no timelines'}).")
        return 1
    resolve.OpenPage("edit")
    print(f"Opened {man['project']} / {man['timeline']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
