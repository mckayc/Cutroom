# Playbook: execute a prepped edit in DaVinci Resolve

Owner: Claude. Any AI driving Resolve (Claude through the Claude desktop Resolve connector,
local AI through `C:\local-ai\davinci-resolve-mcp\start-resolve-mcp.bat`) follows this.
Input: a project whose `_ai` folder has `cut-list.json`, `broll-index.json`, `product.md`,
`handoff-to-claude.md`, and optionally `graphics-plan.json` plus rendered graphics.
Output: a finished rough cut in Resolve and `_ai/claude-report.md`. Never export unless McKay asks.

## Software

One line per Cutroom step, in the form `- **step-key** (name): software`. Cutroom shows the line for each step.

- **resolve-build** (Build in Resolve): `resolve_build.py`. DaVinci Resolve Studio through its Python scripting API (`DaVinciResolveScript`, external scripting set to Local). ffmpeg grabs single frames for checks. Resolve must be open. No AI.
- **aicut** / **aiopen** (AI A-roll cut / open the AI build): the same `resolve_build.py` (`--aroll-only` for the A-roll cut) and `open_in_resolve.py`. DaVinci Resolve scripting API. No AI.
- **compare-edit** (Compare with your edit): `compare_edit.py`. Reads your timeline through the DaVinci Resolve scripting API, then Python compares word by word (exact aligned word times when `_ai/aligned` exists), timing/padding, b-roll rhythm, jump cuts left visible (and ones under graphics) and graphics. Report: `_ai/compare/<timeline>.md`. No AI.
- **edit** (Edit in Resolve): you, in DaVinci Resolve Studio.
- **carry** (Carry b-roll to my edit, Cutroom's Resolve panel): `carry_to_edit.py`. DaVinci Resolve scripting API. Every clip on V2+ follows the words under it from one timeline onto McKay's re-edited A-roll, snaps to his cuts, and lands on a NEW timeline "<his timeline> - Rendered"; clips whose words were cut get a yellow "Not carried" marker. No AI.
- **lessons** (Save lessons): Cutroom (`D:\AI\Cutroom\cutroom.py`) turns the comparison into number changes for `config/style-profile.json`. Plain Python, no AI. You approve each one.
- Claude (cloud) uses the same scripting API through the Claude desktop DaVinci Resolve connector, only when McKay asks.

## 0. Before touching Resolve

1. Activity check (2 minutes): snapshot project, timeline, page, playhead, a fingerprint of all
   track items, marker count, and render status at 0, 30, 60, 90, 120 s.
   Any change or a render running means McKay is working: do everything outside Resolve, tell him,
   and check again later. "Go ahead" from McKay skips the check.
2. Record his project, timeline, page, and playhead. Restore all four when done.
3. Stop the local LLM (`aiops.py llm stop`) before Resolve renders. It holds VRAM.

## 1. Project and timeline

- Project name: the folder name without the date. Check it does not already exist. McKay has older
  projects with similar names (for example "Dash Cams - What to know"): never reuse one.
- Settings before the first timeline: 1920x1080, `timelineFrameRate` 30.
- Timeline name: `<Product or Category> - Rendered` (plain hyphens; non-ASCII gets garbled by the API).
  If it exists, rename the old one to `... (old)`. Never edit or overwrite an existing timeline.

### Track standard (every timeline)

| Track | Name | Contents |
|---|---|---|
| V1 | A-Roll | talking head, video LINKED to A1 |
| V2 | B-Roll 1 | b-roll, clip color Orange |
| V3 | B-Roll 2 | second layer, usually empty |
| V4 | Text | name tags, Text+ |
| V5 | Graphics | rendered graphic cards |
| A1 | A-Roll | his voice |
| A2 | B-Roll | b-roll audio, linked to V2, whole track MUTED |

`AddTrack("video")` x4, `AddTrack("audio","stereo")`, `SetTrackName`. `SetTrackEnable("audio",2,False)`.
Never lock tracks (locked tracks do not ripple with his edits).

## 2. A-roll from the cut list

- Append every keep range in order with `AppendToTimeline`, video (mediaType 1) and audio (mediaType 2)
  as separate dicts, ALWAYS with explicit `trackIndex` and `recordFrame`. `endFrame = start + length`,
  never minus 1 (that leaves 1-frame gaps). Frames = seconds x clip FPS (30).
- Link each pair: `timeline.SetClipsLinked([video, audio], True)`.
- Banana holds: keep full length. Disable the A1 item (`SetClipEnabled(False)`) and add a blue
  duration marker named "Insert video". McKay drops the insert clip there himself.
- The cut list is already snapped to the audio. Do not re-decide cuts. Pacing trims under 0.5 s only,
  logged in the report.
- Verify: clip count equals keep-range count, runtime within 5 s of the expected total.

## 3. Audio check (required, cheap)

Render timeline audio with the built-in "Audio Only" preset (TargetDir `_ai\_temp`, CustomName
`tl-audio-check`). Delete the render job afterwards. Then:
- Count silences of 0.4 s or more at -45 dB (target 0, banana holds excepted).
- Transcribe it (`scripts\claude\run.bat transcribe.py`) and compare with the intended text
  (`scripts\claude\cut\fix_leaks.py` logic): doubled words or leftover fragments at joins mean a
  cut needs fixing. Fix in the keep list and rebuild, do not patch by hand in Resolve.

## 4. B-roll

- Choose from `_ai/broll-index.json` by searching, never by reading the whole index.
  Product facts come from `product.md`, never from b-roll descriptions (Qwen invents model names).
- Target 80 to 90 percent b-roll. Keep his face for: the disclosure, real opinions, jokes and
  reactions, and the last line.
- Open on two short hero shots (about 3 s each). End on 3 to 5 s of a hero product shot after the
  last line.
- Each section shows the product he is talking about. 2.5 to 7 s per clip. No reused source ranges.
- Snap b-roll starts/ends to V1 cuts within 1.5 s to hide jump cuts. Merge face gaps under 1.5 s.
- Steadiest window: slide the needed length inside the allowed range, minimize mean + 0.3 x max motion.
- Append video to V2 and audio to A2, link them, `SetClipColor("Orange")`.
- Phone screencasts (VFR) can report a wrong FPS: verify one source frame with get_image.
- Dash cam footage: crop the burned-in GPS stamp with Zoom/Tilt (ROVE 1.12 / -60, 70mai 1.15 / -80).
  Plates and street signs: `scripts\claude\privacy_blur.py` (YOLO-World), then swap clips.
- Yellow marker where a line has no matching footage, naming a folder that could fill it.

Tools: `scripts\claude\broll\finalize_plan.py` (snap, gaps, tag corner), `place_broll_resolve.py`,
`retag_resolve.py`, `build_v2_resolve.py` (full rebuild from keep list + plan).

## 5. Name tags and graphics

- Every b-roll clip gets a brand + model name tag on V4, corner chosen per shot (calmest corner),
  made with `scripts\claude\graphics\name_tags.py` then `tags_to_mov.py`.
- Graphics and tags must be VIDEO files. Resolve's API fixes still images at 150 frames and ignores
  the requested length. Use PNG-in-MOV (or WebM if McKay approves it after the 2026-12-14 test).
- Graphics on V5 at their anchors. Files prefixed `unplaced_` were not discussed on camera:
  do not place them, list them in the report for McKay.
- Never cover his face or the product. No exact prices on screen (relative tiers only).
- To replace an imported render, copy it to a new name and `ReplaceClip` (Resolve caches frames).

## 6. Markers

Blue: insert video / informational. Cyan: joins between recordings. Green: cuts to check.
Yellow: possible cuts, fact checks, missing footage.

## 7. Finish

- get_image at 3 to 5 key points (first b-roll, a graphic, a tag), not every clip.
- Save the project. Restore McKay's project, timeline, page, and playhead (call
  `SetCurrentTimecode` twice).
- Write `_ai/claude-report.md`: runtime vs expected, clip counts per track, b-roll per section,
  markers with reasons, pacing trims, anything not done. No em dashes.

## Raw timelines and comparing (Cutroom)
- `raw_build.py <project> [--open-latest]`: uncut "<project> - Raw" timeline (versioned) for McKay to edit.
- `resolve_build.py <project> --fresh --open`: new versioned AI build, Resolve left on it.
- `list_timelines.py <project>`: timeline names as JSON.
- `compare_edit.py <project> --timeline NAME` (aiops compare-edit): read-only comparison into _ai/compare/.

## Styled graphics (2026-12-16)
- If `_ai/graphics-rendered.json` exists, resolve_build.py places styled graphics: quote graphics at their
  anchor, b-roll graphics from `_ai/broll-graphics.json`, the end card 8 s before the end. Each graphic's
  corner is top-left by default. `scripts/graphics_placement.py` checks the indexed
  frame information for the shot under the graphic (empty/free zones, face and
  product position when indexed, texture and motion) plus measured corner scores:
  top-right only when top-left is busy or covered, bottom-left only when both top
  corners are busy and bottom-left is indexed clear, bottom-right never auto-chosen. Clips are made from masters with `gfx.make_clip` into `Assets/graphics/placed/` (QuickTime
  Animation, alpha) and go on V5.
- Name tags are styled too (name tag master per product, clip per b-roll shot), and keep out of the corner of
  any graphic on screen at the same time.
- Re-rendered graphics get new file names (content hash), so Resolve never shows a cached old card.

## Changes and Deliver (Cutroom, 2026-12-16)
- **Changes panel** (`scripts/change_run.py`): McKay types a request ("in the first few minutes add a graphic saying
  I got the webcam for free"), picks Local AI or Claude (Claude Code on this PC, headless, plans only). It reads the
  timeline OPEN in Resolve (his edits included; transcript mapped through the A-roll clips on V1), plans JSON ops
  (add_graphic with any rendered glossary item, add_marker), renders in the project's style, picks a free
  spot and corner (top-left by default, bottom-right never auto-chosen), places on a free track (V5 up), pink clip + pink marker "Change N", saves. Job files and logs:
  `_ai/changes/<n>.json|.log`; Cutroom shows plan, steps, result and Undo (removes only what it added).
  Graphics speak as McKay ("I", "me"), never "we".
- **Export video** (`export_video.py`, step export-video): MP4 H.264 at timeline size/fps of the OPEN timeline into
  the project folder, named "<timeline> YYYY-MM-DD HHMM.mp4"; uses Resolve's render queue (Deliver page).
- **Export project** (`export_project.py`, step export-project): .drp with stills and LUTs into the project folder.
- Both refuse when Resolve has another video's project open. They run only when asked for by name (never in a
  full run). The old Archive step is gone (McKay archives by hand).


## Name tags in one-product videos (2026-12-16)
At most 3 name tags, spread out (TAG_MAX_SINGLE, gap max(60 s, video/3)); the build manifest records `name_tag` per b-roll clip.
