#!/usr/bin/env python3
"""Export project (Cutroom step "export-project"): save the Resolve project that is OPEN as a .drp file
(with stills and LUTs) into the project folder. McKay 2026-12-16.

Named after the Resolve project plus date and time, so it never overwrites an older export.
Usage: aiops.py export-project <project folder>
"""
import re, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from resolve_build import connect, project_name  # noqa: E402


def main():
    project = Path(next(a for a in sys.argv[1:] if not a.startswith("-")))
    resolve = connect(); pm = resolve.GetProjectManager(); pr = pm.GetCurrentProject()
    if not pr:
        print("No project is open in Resolve. Open the project you want to save, then press the play button again.")
        return 1
    want = project_name(project)
    if pr and pr.GetName() != want:
        print(f"Resolve has the project '{pr.GetName()}' open, but this Cutroom project uses '{want}'. "
              f"Open '{want}' in Resolve (or pick the matching project in Cutroom), then press the play button again.")
        return 1
    name = pr.GetName()
    pm.SaveProject()
    project.mkdir(parents=True, exist_ok=True)   # work root: version exports stay in the version folder
    out = project / (re.sub(r'[<>:"/\\|?*]', "", name).strip() + " " + time.strftime("%Y-%m-%d %H%M") + ".drp")
    print(f"Saving Resolve project '{name}' to {out.name} ...", flush=True)
    if not pm.ExportProject(name, str(out), True) or not out.is_file():
        print("Resolve did not export the project. Make sure no dialog is open in Resolve, then try again.")
        return 1
    print(f"Done: {out.name} ({out.stat().st_size / 1e6:.1f} MB) in the project folder. "
          "Import it in Resolve with File > Import Project.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
