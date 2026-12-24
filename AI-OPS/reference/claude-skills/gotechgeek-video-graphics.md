---
name: "gotechgeek-video-graphics"
description: "Create GoTechGeek-branded on-screen graphics, overlays or thumbnails for a review video, including HyperFrames renders placed on a DaVinci Resolve timeline."
---

# GoTechGeek video graphics

Channel: GoTechGeek. Product reviews: tested, compared, verdict given. Style: dark, technical, studio at night. Final videos are often uploaded to Amazon, so **never mention or show prices**.

## Brand kit (always follow exactly)

**Colors (grey-blue / grey-purple, chosen Dec 2026)**
- Slate Blue #5D6B82: main tape and accent colour, with Off-White text
- Light Steel #A9B6C9: second tape colour (Ink text), corner brackets, dimension lines, kicker text
- Grey Purple #6C6888: accent tape, highlight pill
- Lavender Grey #B8B3CF: second headline line, light tape (Ink text)
- Ink #1B2230: dark text on light tape, dark pills
- Off-White #EEF1F6: headlines and arrows. Muted #AEB7C6: small labels
- Scrims: rgba(12-14,16-18,24-26, .55-.72), optionally with backdrop blur
- Signal Amber #F2B33D only for a verdict badge in comparison videos
- **Retired:** Studio Blue as the main accent, Clay Earth and Sand labels, and filled Slate panels with a coloured stripe.

**Fonts**
- Headlines: **Barlow Condensed** 800, ALL CAPS, tight line height (about .92)
- Kickers, labels, specs, tape text: **JetBrains Mono** 700/800, ALL CAPS, wide tracking (.12-.18em)
- Body (rare): Inter
- HyperFrames bundles only Inter. The Barlow Condensed and JetBrains Mono woff2 files are in `_claude-toolkit\gtg-style-2026\`. Copy them into each card's `assets\` and load them with `@font-face`.

**Thumbnail (1280x720)**: product cutout large on the right 55% of the frame, headline on the left, max 5 words, 92-120px, white with one blue or amber word. Keep text 64px from all edges and out of the bottom-right 280x160px duration-badge area.

## Graphic system (McKay approved, Dec 2026)

McKay noticed many channels share the same look (a rectangle with a coloured stripe on the side or top), so GoTechGeek moved to its own system. **Never use the striped rectangle card again.** Reference mockups and HTML templates are in `_claude-toolkit\gtg-style-2026\` (`mockups_round1.py` and `mockups_round2.py`: A1, B1, B2, V1-V4, E1, E3, E4).

**Everyday info cards.** Rotate between these four and pick one per card based on the footage:
- **V1 Floating type:** no box. A Barlow headline (about 96 px) with a strong soft text-shadow over a soft radial dark scrim, a small dot-and-label kicker, and a fading underline. Best over clean or dark backgrounds.
- **V2 Tape kicker:** a small label-tape strip (the kicker) at a slight angle, with the headline floating below it. Links info cards to the tape callouts.
- **V3 Corner brackets:** a frosted scrim panel framed only by Light Steel corner brackets, with the kicker left and a card number right ("02"). Best over busy screens and web apps.
- **V4 Stacked pills:** rounded capsules at offsets: a dark kicker pill, a big Off-White headline pill with Ink text, a Grey Purple value pill, and a dark detail pill. Best when a punchy number is the point.

**Label tape (B1/B2).** Embossed label-maker strips: JetBrains Mono 800 with wide tracking, slightly rotated (-4 to +3 degrees), ragged clip-path ends, inset highlight and shadow, and a drop shadow.
- **Titles and section headers (B1)**, used occasionally: stacked strips such as "SHADOWGPS" (Slate Blue), "MINI GPS TRACKER" (Light Steel) and a small Grey Purple tag.
- **Product callouts (B2)**, a favourite: a tape label next to the part, with a hand-drawn curved Off-White arrow (5 px, round caps) pointing at it.

**Technical measurements (A1)**, a favourite. Use them whenever there's a size or dimension and he holds the item steady:
- engineering dimension lines (3 px, tick ends, arrowheads) along the product's edges, with values in JetBrains Mono on a dark chip
- a "TEST 01 · SIZE & BUILD" header
- callouts framed by corner brackets
- dimension lines must fit inside one steady V1/b-roll shot

**End card / spec summary.** One per review, never a verdict unless it's a comparison video:
- **E1 Tape stack:** each spec on its own strip, alternating colours and angles, sticking on one by one
- **E3 Ruler band:** a bottom band on a scrim with ruler ticks along its top edge, specs side by side, and a tape kicker. Good when his face is on screen.
- **E4 Dimension list:** spec, then a dimension arrow, then the value, inside corner brackets

**Rejected. Don't use:** the striped rectangle card, the spec receipt, hang tags on strings or anything that looks like a shipping label, and the clay/sand colour scheme.

**Lower third / product name:** use B1 tape strips or V1 floating type, not a panel.

**Do**: short, plain, specific text; real test numbers; one accent colour per graphic; keep his face and the product clear.
**Don't**: rainbow gradients, neon overload, more than 5 words on a thumbnail, generic shocked face, heavy italic display type.

**Motion**: give each style its own entrance rather than the generic slide-and-blur.
- tape slaps on with a slight overshoot and settles at its angle
- arrows and dimension lines draw out
- brackets snap in from the corners
- pills pop in stagger (back.out)
- floating type reveals word by word
- numbers count up, and list items appear in time with the narration

Minimum text size 24 px for mono labels and 28 px for everything else.

## What text to add (McKay's rule, applies to every channel)

- **Don't repeat what he already said.** If he explains a feature on camera, it doesn't need a text card too.
- **Titles are for categories and main topics**: section titles such as "Unboxing & setup", "Night vision", "Storage", "Install", and the product name.
- **Beyond titles, add text only to:**
  1. **Clarify** something he said that could be misheard or misunderstood (a model name, a spec spoken quickly, a confusing term).
  2. **Correct** something he got wrong or that contradicts the listing ("Listing: 2 mics included").
  3. **Add pertinent information he didn't say**, from the listing or product page (a spec, a requirement such as "2.4 GHz Wi-Fi only", "USB-C cable not included").
- **No "Sponsored", "Disclosure" or "sent to me for free" text.** He handles disclosure himself.
- Fewer, better cards. When planning, give each card a reason (title, clarify, correct or add) and drop any card whose only reason is "he said it".

## Vary the styles and place text where it fits

- **Don't use the same card in the same spot every time.** Mix styles across the video:
  - section title (big kinetic headline, lower-left or centered over b-roll)
  - small callout or label pinned next to the thing it describes (a button, a port, a lens), with a short leader line or arrow
  - tape callout with an arrow, or dimension lines, on the product
  - tape-strip or floating-type product name
  - V1-V4 info card for a correction or note
  - occasional full-screen slide for a comparison or a list
- **Place each graphic where it makes sense in the shot.** Use what's on screen: label the reset button next to the reset button, put the Wi-Fi note next to the phone screen, put a title over empty space. Grab frames with `get_image` at each card's time, decide the position per card, and check the composite before rendering.
- Keep clear of his face and the product being shown, unless the graphic is pointing at the product.
- **Pointer callouts (a leader line to a spot in the frame) must stay inside one shot of his final edit.** Hands-on shots move and he cuts between them, so a pointer that matched my frame can end up on the table. When placing, read his V1 clip boundaries, fit each pointer callout inside the V1 clip that shows its target, and re-render it at that length (as a new id such as `05-drive-v2`, so it fades out properly). Then check its first and middle frames with `get_image`. Use plain cards, not pointers, when the target moves a lot.

## Folders and naming

- Projects live in `D:\0ngoing Projects Drive\Current Project Videos\`, one folder per video named `YYYY-MM-DD - Product Name`.
- Put rendered overlays in that project's `graphics\` subfolder and the editable card projects in `graphics-src\`. Both stay in the project root. Everything else I work with (transcript audio, transcripts, graphic plan scripts such as plan.py and cards.json, snapshots and notes) goes in `<project>\Delete\_claude\`, which McKay deletes after export.
- Reusable scripts, if saved, live in `D:\AI\AI-OPS\toolkit\`. Check there first and reuse them rather than rewriting.
- A whisper.cpp model already converted is at `D:\AI\LLMs\whisper\ggml-base.en.bin` (source .pt models are in `C:\Users\mckay\.cache\whisper`). Copy it instead of converting again.

## Workflow

1. **Timeline info**: use the DaVinci Resolve connector to read the current timeline (fps, resolution, length, track counts, markers). If the user dropped markers, use them for placement.
2. **Audio**: render the timeline audio with the built-in **"Audio Only"** render preset (`LoadRenderPreset("Audio Only")`, set TargetDir and CustomName, AddRenderJob, StartRendering). Custom audio-only render settings set from scripting fail to start. Create the target folder first. Delete the render job afterwards and remind the user that the Deliver page now has the Audio Only preset loaded.
3. **Transcript**: on his GPU, use `AI-OPS\toolkit\gpu\run.bat transcribe.py <audio> --out <dir> --prompt "<product and brand names>"` (faster-whisper large-v3-turbo, word-level JSON; see the local-gpu-tools skill). Fallback: whisper.cpp `whisper-cli` with `ggml-base.en.bin`, a `--prompt` listing the product and brand names, output `-osrt -ojf` (word-level JSON). Map phrases to times from token offsets. Watch for mishearings (for example "room shots" → rimshots, "tongs" → toms, "simple" → cymbal) and correct them in on-screen text.
4. **Product facts**: look for a `.md` file in the product's project folder. McKay saves the full product information there (listing text, specs). Use it for clarify, correct and add cards. If there's no `.md` file and he hasn't pasted the product information, **ask him for it before creating any text or graphics.** Amazon blocks AI agents (both fetch and browser); don't try to get around it. Flag any conflict between the product information and what he says in the video.
5. **Plan**: list cards with timeline time, duration (enough reading time), text, style, placement and the reason for each (title, clarify, correct or add; see "What text to add"). Choose style and position per card from the frame at that moment (see "Vary the styles"). Don't default every card to one corner. Title uses the lower-third position. **No verdict slide or verdict badge unless it's a comparison video** (several products compared). For a single-product review, end with the last feature card or nothing. Use real specs from the listing he pastes (screen size, storage, inputs) on name cards and feature chips, and flag anything in the listing that contradicts what he says on camera.
6. **Build**: one HyperFrames project per card (root composition with `data-composition-id`, `window.__timelines`). Bundle GSAP locally in `assets/gsap.min.js`, because the jsdelivr CDN is blocked. Join generated GSAP lines with semicolons (a line starting with `(function(){` after a `tl.from(...)` without a semicolon breaks the script). Run `npx hyperframes check` on one card before batch rendering.
7. **Render on his PC with the bat file, and start it yourself** (he asked for this, Dec 2026). The DaVinci Resolve connector's `run_script_unsafe` runs Python on Windows. Launch the bat in its own visible console in full-speed mode, so he can watch it, with no prompt: `subprocess.Popen(["cmd","/c","start","GoTechGeek graphics - started by Claude","cmd","/c",bat,"--child","full"], cwd=graphics_src, creationflags=0x10)`. Use `--child light` instead if he says he's editing in Resolve at the same time. Then poll `..\graphics` and `render-log.txt` with device_bash (`sleep` up to about 170 s per call) until every card exists, and place them. Before launching, move any stale renders out of `graphics\` (into `_to_delete\`), because the bat skips files that already exist. Don't render in the workspace. His PC renders about 3x realtime, against 15-25x on the 2-core workspace. **Pass `--no-browser-gpu` to every `hyperframes render` in the bat.** With the RTX 3060 (Dec 2026), Chrome on the GPU took 4.5 min for one card, against 27-30 s in software mode. Put one HyperFrames project per card in the video's `graphics-src\` folder, plus `render-all.bat`, `placement.json` (id, timeline seconds, format) and a README. The bat:
   - asks for [L]ight mode (default after 10 s: relaunches itself with `start /low` and `--workers 2`, so Resolve stays smooth) or [F]ull speed
   - runs `winget upgrade` for OpenJS.NodeJS.LTS and Gyan.FFmpeg, installs them if missing, prepends `%ProgramFiles%\nodejs` and the WinGet Links folder to PATH, and checks for Node 22.19 or newer (it lists every `where node` result if more than one exists)
   - renders each card to `..\graphics\<id>.partial.<ext>` and renames it on success, so reruns skip finished cards
   - uses `--format mov` (ProRes 4444 alpha) for overlays and mp4 for full-screen slides
   - **then shrinks each overlay to PNG-in-MOV** (being tried from Dec 2026): `ffmpeg -i <id>.partial.mov -c:v png -pix_fmt rgba -an <id>.png.mov`, check it decoded, then rename it to `<id>.mov` and delete the ProRes file. It's lossless, and transparent areas compress to almost nothing (ProRes captions were about 500-590 MB). Resolve reads it with Straight alpha. If playback stutters in Resolve, fall back to ProRes.
   - when updating the bat for a project, tell him to close any open render window first, because a running bat locks the file. Check with `grep "call :render"` that the new bat actually landed.
   Snapshot every card in the workspace first (`hyperframes snapshot --at <dur-0.6> --no-end`) and composite the snapshots over a real frame from his footage, to check text against his face and the product.
8. **Ship the sources, not renders**: tar the card folders (exclude `.hyperframes`), commit the archive with device_commit_files under a new filename each time (same-name commits can be served stale), and extract it on the device with device_bash.
9. **Place right after the rough cut and b-roll** (Dec 2026: he does the final edit with the graphics already on, and adjusts them himself). Import into a media pool bin "Claude Graphics" and put the graphics on **V5 "Graphics"** (standard tracks: V1 A-Roll, V2 B-Roll 1, V3 B-Roll 2, V4 Text, V5 Graphics; add any missing ones), and `AppendToTimeline` each card at round(seconds*fps) with trackIndex set to that track (mediaType 1). Cards that overlap in time go on V6 "Graphics 2", or Resolve shifts them. Text+ titles go on V4 "Text". If he changed the edit since the graphics were timed, re-time them to his final timeline: render its audio with the Audio Only preset and transcribe it. Never change the user's existing tracks. Leave the new tracks unlocked (locked tracks don't ripple with his edits and drift out of sync), verify with `get_image` at several card times, then remind the user to save the project and to reset the Deliver preset.

## Portrait Shorts (1080x1920)

- Set the composition to 1080x1920. Keep text out of the platform UI: top ~220 px, the right ~120 px (buttons) and the bottom ~360 px (title and description).
- On his portrait A-roll his face fills the middle (about 25-80% of the height) and he holds the product low-left. Feature panels go in a top strip (x 60-1020, from y 228), sliding down, with steps and checklists timed to his words.
- **Word-highlight captions** are one long overlay, on V4 "Text", under the panels on V5 "Graphics". He wants them **near the bottom (top edge about y 1400)**. Use pages of up to 3 words and about 15 characters, Inter 900 uppercase 80 px, with the active word coloured.
- **Speaker styles:** him in white with a blue active word; his son in Sand #D8C3A5 with a clay #E0A07A active word; an AI or robot voice in JetBrains Mono with a blue active word. Ask who is speaking when it's unclear.
- Before rendering captions, list every word you're unsure of (names, kid speech, Whisper hallucinations over pauses, squeezed timings) and get his answers. Re-transcribe a doubtful stretch on its own (`-bs 5 -bo 5`) to fix bad word timings. Also give him an .srt file for platform closed captions.
- If he edits after the captions were rendered, rebuild them under a new id (`00-captions-v2`) so the bat renders only that file.
- If Resolve's render calls return None, rebuild the timeline audio on the device with ffmpeg from the A1 clip list (source file, left offset, duration) instead.

## Communication

The user wants progress updates during long tasks: what worked, what didn't, and any assumptions made. Ask style or content questions once, alongside the plan.