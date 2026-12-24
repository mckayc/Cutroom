---
name: "resolve-handoff"
description: "Before any DaVinci Resolve step for McKay (building timelines, switching projects, placing graphics), check he isn't actively editing, then do the step and restore his view."
---

# Resolve handoff (don't take Resolve away from McKay mid-edit)

McKay often edits one video in Resolve while I prepare others. Resolve has one project open at a time, and my scripting connection only reaches that one. Everything outside Resolve (merges, transcripts, cut lists, outline files, graphics renders on his PC) can run at any time. **Only the Resolve steps need this check.**

## 1. Activity check (2 minutes)
Use one `run_script_unsafe` call (timeout about 150 s). Take a snapshot at t=0, 30, 60, 90 and 120 s of:
- current project name, current timeline name, `resolve.GetCurrentPage()`
- the current timeline's playhead (`timeline.GetCurrentTimecode()`)
- a fingerprint of the current timeline: number of tracks, plus each item's start, duration and source start on every video and audio track (a hash is fine)
- the number of markers
- `project.IsRenderingInProgress()`

Then decide:
- **Any change between snapshots** (playhead moved, an edit, a page, timeline or project switch, a new marker) **or a render running:** he's editing. **Don't touch Resolve.** Finish everything outside Resolve, tell him "<video> is ready to build in Resolve; I'll do it when you're not editing," and check again later (about every 5 minutes while I have other work, or when he next writes).
- **No change for the full 2 minutes:** he's probably doing something else, so go ahead.
- **He says "go ahead":** skip the check. **He says "hands off Resolve":** wait until he says otherwise.

## 2. Do the step, then restore his view
1. Record the current project, timeline, page and playhead timecode.
2. `SaveProject()`, then load the target project if it's a different one.
3. Do the step in as few `run_script` calls as possible: build the timeline, add markers, import and place graphics. Never change his tracks. My work goes on new timelines, or on V5 "Claude GFX" / V6 "Claude GFX 2". Never lock them: locked tracks don't ripple with his edits.
4. Save, reload his original project and timeline, return to his page, and set the playhead back (`timeline.SetCurrentTimecode`).
5. Tell him what I did, and that his project is back where he left it.

## 3. Notes
- In a project that was just loaded, `AppendToTimeline` needs an explicit `trackIndex` and `recordFrame`, or items can silently fail to land. Always pass both and read back the item counts.
- If he starts editing mid-step (the project changes under me), stop, save what I have, and tell him.