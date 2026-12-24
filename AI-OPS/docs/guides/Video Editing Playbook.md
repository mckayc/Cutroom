# Video Editing Playbook (McKay / GoTechGeek, McKay C, Tutorial Geek)

*Backup of the editing instructions Claude follows, written Dec 5, 2026. Any AI or editor can use it. Parts 2-4 are the exact skill text (with current folder paths). Part 1 is the overview and the rules that apply everywhere.*

---

## Part 1: Overview

### Folders
- **Projects:** `D:\0ngoing Projects Drive\Current Project Videos\<YYYY-MM-DD> - <Name>\`
  - A-roll he has renamed (`Review.mkv`, `Unbox.mkv`, `1 Unbox.mkv`, ...), merged b-roll (`Pixel B-Roll.mp4`, `OBS B-Roll.mp4`, `TD B-Roll.mkv`), `Screencast.mp4`, `Footage.mp4`
  - `Delete\`: originals after a verified merge (he clears it when the video is done)
  - the product `.md` (Amazon listing export) and `<Name> - Outline and Titles.md`
  - `_claude\`: AI scratch files (audio, contact sheets, logs)
  - `graphics-src\`: HyperFrames card sources plus `render-all.bat`
  - `graphics\`: rendered `.mov` overlays (Resolve links to these)
  - `<Name> - scrubbed.mp4`: privacy-blurred versions of clips
  - final exports: `<Timeline name>.mp4` and `<Project name>.drp`
- **Shared AI resources:** `D:\AI\AI-OPS\docs\guides\`
  - `_claude-toolkit\`
    - `gtg-style-2026\`: fonts and style mockups
    - `edit-pipeline\`: transcript, graphics and privacy scripts; see its README
    - `scrub_map.py`, `verify_ocr.py`
  - `D:\AI\LLMs\whisper\ggml-base.en.bin` (whisper.cpp)
  - New folders related to editing go in D:\AI\AI-OPS. Per-project working folders stay in the project.

### Channels
- **GoTechGeek:** product reviews in a dark, technical style. Uses the 2026 tape and dimension card style (Part 4). Final videos often go to Amazon.
- **McKay C:** Amazon Influencer and income topics, in a cream style. Talking head with slides on V5, a face-window head copy on V6 and overlays on V7.
  - Large face window: ZoomX/Y 0.4338, Pan 465.5, Tilt about -312 to -332, CropLeft 721.4, CropTop/Bottom about 190-240 (compute per slide).
  - Keep overlays left of x ≈ 960 so they don't cover his face.
- **Tutorial Geek:** fun, non-promotional videos. So far it uses the GoTechGeek 2026 tape style, since it has no style of its own yet.

### The workflow, start to finish
1. **Prep (Part 2).** Merge b-roll, screencast and footage losslessly, verify, move the originals to `Delete\`, and create a Resolve project at 30 fps. If no A-roll has been renamed, stop and ask before merging anything. Create or update the outline-and-titles `.md`.
2. **Privacy check** (when asked, or when screens or maps could show personal data). See below.
3. **Rough cut (Part 3).** Do the transcript-based edit outside Resolve, then build the timeline `<Product> Review - Rendered` with markers. When there are several recordings, ask how they fit together (for example Review → banana → 1, 2, 3, 4 → rest of Review).
4. **He edits.** Then compare his V1 with the rough cut and propose skill updates.
5. **Graphics (Part 4).** Build and render them while he edits. Place them only when he says he's ready, re-timed to his final edit, on V5 "Claude GFX" (locked).
6. **Export.** Render with the "MP4 - Quality" preset to the project folder, then export the project `.drp` to the same folder.

### Rules that always apply
- **Never show or say prices** in graphics, titles or thumbnails (videos go to Amazon).
- **No "sponsored" text** in graphics, even when he says it in the video.
- **No verdict slide** unless it's a comparison video.
- **On-screen text only for sections, or info he didn't say.** Get product facts from the product `.md` in the project folder.
- **Never overwrite his timelines.** Rename the old one " (old)" and build a new one.
- **Keep Resolve time short.** Do transcription, audio stitching, analysis and rendering outside Resolve; touch Resolve only for imports, timeline building, placement and quick checks.
- **Ask before changing things** when the request is ambiguous. Be explicit about anything moved or deleted. Deletes need his permission; otherwise move files to a `Delete\` folder.

### Privacy scrubbing (screens, maps, addresses)
Goal: no readable street names, house numbers, addresses, account emails or names of private places, while it still visibly looks like a map or phone.

- **Phone screencasts with a fixed layout** (map on top, info sheet below): blur the whole map area with ffmpeg.
  - `[0:v]split=3[a][b][c];[b]crop=1080:1770:0:110,gblur=sigma=12[m];[c]crop=W:H:X:Y,gblur=sigma=14[t];[a][m]overlay=0:110[x];[x][t]overlay=X:Y:enable='gte(t,T)'[o]`
  - Add extra boxes for place names in the sheet (for example "Last seen near <place>").
  - Use `-fps_mode passthrough` (screencasts have a variable frame rate) and `libx264 -crf 18`.
- **Moving map screencasts:** `scrub_map.py` (map-tile detection plus OCR of addresses), then `verify_ocr.py`.
- **Camera footage of a phone in hand:**
  1. Make a contact sheet every 2-4 s and note the phone-screen box at each keyframe (240x135 thumbnail coordinates).
  2. Run `edit-pipeline\privacy\mkmask.py` to build a mask video (padding 6-13 thumbnail px).
  3. ffmpeg `maskedmerge` with `gblur` sigma 22, and the mask feathered with sigma 10 (command in the toolkit README).
  4. Check a sheet every 1-2 s and widen the boxes if any screen edge shows. Automatic phone detection failed on his grey mat (lighting gradient, spare phone in the frame), so set keyframes by hand.
- **Use the `- scrubbed.mp4` versions in Resolve.** Swap with `MediaPoolItem.ReplaceClip()` to keep the edit, and keep the originals in the folder.

### Resolve scripting notes (DaVinci Resolve Studio 21)
- **Setting up a project:**
  - Set `project.SetSetting("timelineFrameRate","30")` before creating the first timeline.
  - `CreateProject` fails while Resolve is on the Project Manager screen; ask him to open or create the project.
  - Resolve 21 reads his HEVC MKV files directly; don't remux.
- **Placing clips:**
  - `MediaPool.AppendToTimeline([{mediaPoolItem, startFrame, endFrame, trackIndex, recordFrame, mediaType:1}])` with `endFrame = start + length` (no -1).
  - Only one marker per frame. Offset duplicate markers by +1.
  - Non-ASCII characters (em dashes) get garbled through the API; use plain hyphens in names.
- **Running jobs on his PC:**
  - Launch long jobs (ffmpeg, HyperFrames render bats) natively on Windows with `subprocess.Popen(..., creationflags=0x10)` (new console) or `0x08000000` (hidden).
  - The Linux device shell is killed after about 3 minutes and its ffmpeg concat over the mount was unreliable.
  - Re-rendered media: `ReplaceClip(path)` refreshes it.
- **Final render:**
  - `LoadRenderPreset("MP4 - Quality")`, then `SetRenderSettings({"SelectAllFrames":True,"TargetDir":<project folder>,"CustomName":<timeline name>})`, `AddRenderJob()`, `StartRendering([job])`, and poll `IsRenderingInProgress()`.
  - Then `pm.SaveProject()` and `pm.ExportProject(name, folder\name.drp, True)`.

---

## Part 2: Project prep (skill: video-project-prep)

## Video project prep (replaces LosslessCut)

This is McKay's first step on every video. It takes a project folder in `D:/0ngoing Projects Drive/Current Project Videos/<date> - <name>/` from a pile of raw clips to a tidy set of merged files, ready to edit. After prep, the editing skill (`talking-head-edit`) and the graphics skill (`gotechgeek-video-graphics`) can take over. If he says "prep the files and edit it", run this first and then continue straight into editing.

### Folder convention

- **A-roll he will edit** is always renamed by him first (for example `Review.mkv`, `Unbox.mkv`), because it otherwise looks just like the other clips. Never merge, rename or move these. **If no renamed A-roll is in the folder, stop and confirm with him before changing anything.** Don't guess which OBS recording is A-roll.
- **Everything else is merged into one file per group:**

  | Source | Recognise by | Merged name |
  |---|---|---|
  | Pixel phone clips | `PXL_YYYYMMDD_*.mp4` | `Pixel B-Roll.mp4` |
  | Other camera b-roll | same name pattern, same camera | `<Source> B-Roll.mp4` when the source can be identified (for example `S24 B-Roll.mp4`, `OBS B-Roll.mp4`), otherwise `B-Roll 1.mp4`, `B-Roll 2.mp4` |
  | Security cam or dash cam footage | files inside a `Footage/` folder | `Footage.mp4` |
  | Phone screen recordings | `screen-*.mp4` | `Screencast.mp4` |

- **Files with two video streams** (for example a dual-lens camera) get merged twice: `Footage - Track 1.mp4` and `Footage - Track 2.mp4`, each with the audio. Resolve only shows the first video stream of a file, so one file per stream is needed.
- **Originals go into a `Delete/` folder** in the project root, after the merge is verified. He keeps it until the video is finished. For footage, put the merged file(s) in the project root, then move the **whole** `Footage/` folder into `Delete/`. Moving inside the connected folder needs no delete permission.

### When files can be merged

Merge files only when:
- they share the same file-name pattern (same camera or app)
- they have the same video codec, resolution, pixel format, number of video streams, and audio codec, sample rate and channels
- their frame rates are **within 0.1 fps** of each other. Pixel clips mix 29.97 and 30 fps; merge those.

**Identify the source** from the file-name pattern (`PXL_` = Pixel, `YYYY-MM-DD HH-MM-SS.mkv` = OBS, `YYYYMMDD_HHMMSS.mp4` = Samsung) and the metadata (`ffprobe -show_entries format_tags` often has `com.android.manufacturer`/`model`, `encoder`, or a camera make). **Two groups of the same source that can't be merged** (for example 30 fps and 60 fps Pixel clips) are numbered: `Pixel B-Roll 1.mp4`, `Pixel B-Roll 2.mp4`. Don't ask. Check with `ffprobe -show_entries stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt,sample_rate,channels`.

**Security-camera and screen recordings use a variable frame rate.** Their `r_frame_rate` labels vary wildly (15/1, 197/12, 90000/1, 120/1) and mean nothing. Compare `avg_frame_rate` instead (BOTSLAB camera clips: all about 14-15 fps; screen recordings: about 78-85 fps) and treat them as one group if those averages are close. **Group security-camera footage by resolution** (BOTSLAB recorded 2304x1296 and 1920x1080): `Footage 1.mp4`, `Footage 2.mp4`.

**Leave out broken stubs:** a clip of about 0.001 s, or one with no audio stream when the rest have audio, breaks the merge. Skip it and list it in the report; it goes to `Delete/` with the rest.

**A phone clip inside `Footage/`** (for example a Pixel recording of the camera) stays separate: copy it to the root as `Pixel Footage.mp4` (or `<Source> Footage.mp4`), because he put it with the footage on purpose.

### How to merge (on the device shell, Linux ffmpeg)

1. Work in `<project>/_claude/prep/`. Write one concat list per group, sorted by file name, which is the recording order: `file '../../PXL_....mp4'`.
2. Stream-copy with the concat demuxer. Nothing is re-encoded:
   `ffmpeg -v error -y -f concat -safe 0 -i list.txt -map 0:v:0 -map 0:a:0 -c copy -movflags +faststart "../../Pixel B-Roll.mp4"`
   - Screen recordings have no audio: map `0:v:0` only.
   - Second video stream: `-map 0:v:1 -map 0:a:0` into the `Track 2` file.
   - Map streams explicitly, so phone data or metadata tracks don't break the merge.
   - If it fails with `h264_mp4toannexb filter failed` (SEHMUA/UBox camera files), add `-auto_convert 0` before `-f concat`.
3. Large groups (screen recordings of 1.4 GB) take about 80 s. Keep each device_bash call under 180 s, with one group per call if needed.

### Verify before moving anything

- **Duration:** the merged file's duration must match the sum of the originals (within 0.1 s).
- **Decode check:** run `ffmpeg -v error -i merged -map 0:v -f null -` and count error lines. Compare with the same count over the originals. Equal counts mean the errors come from the camera, not the merge (the UBox files have 257 harmless warnings of their own). Lines that only say `non monotonically increasing dts to muxer` are timestamp-rounding warnings from the null muxer on variable-frame-rate files, not picture damage. They can rise after a merge; ignore them and count only the other errors.
- Only then move the originals (and the `Footage/` folder) into `Delete/`.

### Then set up Resolve (if a project is open or he asks)

- To start a new project: save the open project first (`pm.SaveProject()`), then `pm.CreateProject("<Product name>")`, because creating a project closes the current one.

- The project's frame rate is 30 fps; set it before creating any timeline.
- Import the merged files into a media-pool bin "B-Roll" (the Footage and Screencast files too). Import the A-roll into the root.
- Note in the summary that variable-frame-rate files show odd frame rates in Resolve (the screencast showed 49 fps, the footage 15-16 fps) but have the right duration.
- If he asked to edit too, continue with `talking-head-edit`.

### Outline and titles file (product reviews)

Check this on every prep of a product review, even if no files need merging.

**When to create it:** the folder has a product `.md` (Amazon listing export, usually `<ASIN> - <product name> - <date>.md`) but no review recording yet (no `Review.mkv` or other renamed A-roll) and no `<Product> - Outline and Titles.md`. Create `<Short Product Name> - Outline and Titles.md` in the project root.

**What goes in it:**
1. A status line saying it's pre-review and which sources it was built from.
2. **Product at a glance:** key specs and features from the product `.md`, plus a quick web search for facts the listing leaves out (certifications, versions, the model number on other retailers). Amazon blocks fetching, so use the saved `.md` and other retailers.
3. **Things worth checking on camera:** contradictions inside the listing (for example bullets vs. FAQ), the top complaints in the reviews and AI review summary, and setup gotchas. These make great "watch before you buy" moments.
4. **About 20 title ideas** and **about 20 thumbnail texts** (5 words max). **Never prices**, in either.
5. **Outline:** short bullet points he can talk from. Start with the **hook** (problem, product, tease), then the **most interesting features first** (what buyers care about most, judging by the reviews), then the remaining features, then a wrap-up saying who it's for and who should skip it.
6. An empty **Review notes** section at the end.

**When to update it:** once editing begins (a review file appears, or I transcribe the review in Resolve), update the file with what he actually said:
- Add **What I said in the review**, a short bullet summary of his talking points in order, before the outline.
- Add **Talking points I didn't cover**, before the outline (and after "What I said"): features, specs and gotchas from the product info that he didn't mention, so he can record a pickup or add them as text graphics.
- Mark it with a status line: "post-review".
- Refresh the titles and thumbnail texts to match his angle and anything he tested or said.

**If the review already exists when the file is first created:** build the same file, with "Talking points I didn't cover" placed before the outline.

This file replaces the separate "Titles and Thumbnails" `.md` for product reviews. Graphics use its product facts, and they follow the graphics rule: text only for sections or info he didn't say.

**No A-roll yet:** when there's no renamed A-roll, still create this file, but don't merge or move any clips. Tell him which groups are ready to merge once he confirms.

### Report

List each merged file with the number of originals, the duration check and the size. Say what went to `Delete/`, and flag any group that wasn't merged and why. Keep it short.

---

## Part 3: Rough cut and export (skill: talking-head-edit)

## Talking-head edit (learned from McKay's own cuts)

Source of truth: McKay re-edited the Upper Carousel video (Dec 2026) himself after rejecting my cut. His timeline "Upper Carousel - What is going on — RapidCut": 16:30 raw → 10:08, 97 clips, all on V1, no reordering, no zoom, no transitions. My cut was 10:33 in 43 clips. We kept 97% of the same source material, so **content selection is not the problem. Tightness and micro-stutters are.**

Second data point (Webcams - What to know, Dec 2026): starting from RapidCut (6:32), my cut was 5:46. He kept every high-confidence cut and every green-marked cut, then fine-tuned it to 5:15. My retake and stutter choices were right. What he changed is listed under "Lessons from the Webcams video" below.

### Keep Resolve time short (McKay's rule)

McKay spends most of the day in Resolve, so I do the prep somewhere else and touch Resolve only briefly at the end.

**Outside Resolve (all the prep):**
- Get the audio straight from the source recordings with ffmpeg on the device shell (`ffmpeg -i Review.mkv -vn -ac 1 -ar 16000 Review.wav`). Don't render from Resolve, and don't use Resolve's Transcribe Audio: it ties up Resolve for minutes.
- Transcribe with Whisper on the device shell. Model downloads are blocked, so use his saved model: `D:\0ngoing Projects Drive\Current Project Videos\D:\AI\LLMs\whisper\ggml-base.en.bin` (whisper.cpp format). At the start, request access to that folder together with the video's project folder. `pip install --break-system-packages pywhispercpp`, then `Model(path_to_bin, n_threads=2)`. Segment t0/t1 are in centiseconds. For word timings use `token_timestamps=True, max_len=1`. New models go in the same `D:\AI\LLMs\whisper` folder.
- Run silencedetect, build the keep-lists, stitch the kept audio with ffmpeg, re-transcribe it and diff. All of this happens on the files, not in Resolve.
- Render graphics, overlays and text (HyperFrames etc.) to files.

**Inside Resolve (short and sweet):**
- One `run_script` call per job: set the frame rate, create the timelines, AppendToTimeline from the finished keep-list, mute the banana audio and add the markers.
- Import and place graphics or text that are already rendered.
- A quick read-back (clip count and length versus the plan) and one or two `get_image` checks. No exploration and no transcription.

### How he edits

- He runs **RapidCut** (auto silence removal) and then fixes things by hand. Expect a timeline name ending in "— RapidCut".
- **Every pause goes.** 53 of his 96 cuts remove under 1 second of silence. He leaves about 0.14 s before a word and cuts right at the end of the last word (0 s tail). Total silence left inside clips: 34 s, versus 47 s in mine.
- **Repeated phrase: keep the last, complete take.** If he says a phrase, stops and says it again, he keeps the later one even when the first was nearly fine.
- **Stutters and doubled words come out**, even inside a sentence: "it's still it's still", "other that other", "but I but", "I would meant I would". I left these in. This is the main thing to fix.
- **Redundant restatements and asides come out**: "this just further solidifies", "this isn't any different from before and", "throughout the rest of the year" (after he had already said "the holiday season").
- **Start the video on the first clean sentence**, even if it isn't the first sentence he recorded. The title card covers the opening.
- **No punch-in zooms, no reordering, no jump-cut softening.** Hard cuts on V1 only. Don't add zooms unless he asks.
- He leaves cuts mid-thought if the next clip carries the sentence. He doesn't need natural-sounding breaths between clips.
- **"Banana, banana, banana" is a b-roll placeholder.** It means "insert video here". Never cut it. Keep the whole banana section (from the first "banana" to the next real sentence) at full length, even if RapidCut removed it as quiet. Disable its audio clip (`SetClipEnabled(False)` on the A1 item) so it is muted but visible, and add a blue duration marker over it named "Insert video".
- **Mark, don't cut, anything I'm unsure of.** Use timeline markers: yellow for low-confidence suggestions (left in, note says what and why), blue for banana b-roll spots, and green at medium-confidence cuts I made so he can listen to them. He steps through them with the Index panel's marker list.

### Lessons from the karaoke and SEHMUA videos (Dec 2026)

- **Cut hands-on unboxing and setup clips exactly like the A-roll: speech only.** Don't keep quiet "demo" stretches because something is happening on screen. He said my first SEHMUA unboxing cut "left too much space with no speech". He covers visuals with b-roll himself.
- **Banana can also mean "insert this other clip here".** On SEHMUA he recorded Review.mkv and Unbox.mkv, said "banana" in the review, and wanted the edited unboxing to replace the banana on a single timeline. When a project has more than one recording, ask how they fit together before building. Mark the join with a cyan "Unboxing starts" marker.
- **Don't keep silent gaps for footage.** On BOTSLAB he cut both gaps I left after "Here's some footage..." (7.6 s and 11.9 s). He lays footage over his speech on V2-V4, so cut the silence like any other pause. Only a spoken "banana" marks a placeholder.
- **A silent product-showcase intro** (camera close-ups before he speaks) gets cut, with a green marker saying it's easy to re-add.
- **Per-chunk Whisper hides stutters inside a chunk** ("just press it, just press it", "And with these... and with the solar panel", "This is, this is"). After stitching the cut, transcribe the whole joined file. For any doubled phrase it shows, split that spot at its micro-silences (-40 dB, 0.1 s) and transcribe each piece separately to find exact cut points.
- **Device voice prompts:** cut greeting and boilerplate prompts ("Thank you for using BOTSLAB, please follow the app instructions", "...commissioned successfully") and all repeats. Keep short progress prompts that show setup working ("Wi-Fi information received", "Wi-Fi connected", "device online"), once each.

### Lessons from the BOTSLAB video (Dec 2026)

My cut 7:32, his 6:53. He kept every green cut and every retake choice, and added nothing back. What he removed on top:
- **Leftover pauses inside my clips (most of the 39 s).** He trimmed 0.25-0.9 s of silence or breath at clip heads and mid-sentence in 20+ places. My chunks are split at -38 dB/0.5 s, so shorter pauses and breaths stay inside them. After building the keep-list, scan every kept piece with silencedetect at -40 dB, d=0.25, and cut any internal or leading pause of 0.3 s or more down to about 0.1 s (split the piece). Breaths count as pauses.
- **Stutters I still missed** (per-chunk Whisper merged them): "just kind of just turn it on" and "secure storage, where you have secure storage" (he kept only one "where you have"). Stitch-and-retranscribe catches some; also scan the whole-file `-ml 1` transcript for repeated short phrases ("just kind of just", "where you have... where you have") inside kept pieces.
- **Yellow markers:** he cut 2 of 3 (the garbled device prompt and "It's already done"), and kept the app-walkthrough fragments but cut one of them ("I don't have a battery"). Short unclear asides in setup sections can be cut as medium confidence, with a green marker.
- **Overlap at joins:** where my piece ended with words that the next piece repeats ("so you can put two and a half" / "so you can put two and a half inch hard drive"), he trimmed the doubled words. After stitching, check every join for a repeated word or two.
- **Never overwrite a timeline.** Rename the earlier Claude cut to "(old)" and build the new one under the original name.
- **Interruptions:** cut off-topic conversations (his wife asking about casting, a phone ring, a dog) and note them on a green marker.
- **Mixed frame rates:** for a 29.97 clip on a 30 fps timeline, source frame = seconds x 29.97. When rebuilding audio from clips, apply `atempo=30/29.97`.

### Lessons from the Webcams video

- **My mid-clip trims clipped words.** Where I trimmed a clip's tail before a retake, he added 7-9 frames (0.25-0.3 s). Where I trimmed a head, he moved it 3-4 frames later. When cutting inside a RapidCut clip, end about 0.25 s after the last word's onset-based end, and start about 0.1 s before the word. DTW word onsets run early.
- **Trim hesitations at clip heads.** RapidCut leaves short dead air and false breaths at the start of some clips (0.4-3.3 s). He trimmed these. Check each clip's lead-in with silencedetect (-40 dB, 0.12 s) and trim any leading silence of 0.3 s or more down to about 0.14 s.
- **Yellow markers worked.** Of three, he cut one (the "another thing, another thing" stutter) and kept two (an unclear aside and a repeated "it depends" line). Keep using yellow for asides and restatements.
- **He also cut one redundant clause** ("but it's going to last a lot longer", next to a line saying the same thing). That stays low confidence: flag it, don't cut it.
- **Banana spots:** he dropped the insert clip (here, the webcam-mic recording) straight onto V1 in place of the muted banana section, and set its length himself (30 s became 13.4 s). The muted placeholder plus a blue marker is what he wants.
- **He edits directly on my "Claude cut" timeline.** That's fine. To compare, read its V1 clips (source in/out per clip) and compare the sets of source frames, not clip by clip, because he splits clips.
- **Transcript traps:** a per-clip Whisper transcript can merge a stutter that a whole-file transcript catches ("another thing, another thing"). Treat a disagreement between the two as a stutter candidate. DTW word times also drift by up to about 0.5 s, so don't decide which words differ from DTW alone. Render the final timeline audio and transcribe it.
- **Media:** Resolve 21 now reads his HEVC MKV recordings directly. Don't remux. Every project is 30 fps: set `timelineFrameRate` to 30 before creating the first timeline.

### Lessons from the Income Report video (McKay C, Dec 2026)

Raw 18:05 → my cut 10:18 → his final 10:00. He called the edit great and changed only 570 frames (19 s) across 77 clips. What he changed:

- **Clip heads still have junk.** On about 18 clips he trimmed 5–25 frames of breath, sigh, tongue click or near-silence before the first word. A -38 dB chunk start is not the word onset. Start each piece about 0.05 s before the first word. Check the first 0.6 s of every piece: if Whisper hears a sigh, breath or blank there, or nothing crosses about -30 dB, trim to the word.
- **Doubles at piece boundaries slipped through twice** ("a lot of people, a lot of people" and "I know there's, I know there's people"). The stitched-cut transcript showed them, but split across two piece labels, so I misread them as one phrase. When reading the stitched transcript, compare the last 3–5 words of each piece with the first 3–5 words of the next piece. Treat any overlap as a doubled phrase.
- **A short fragment at the start of a chunk is a false start.** For example, "What?" followed by about 3 s, then "What is happening is…". Cut from the start of the chunk to the start of the full phrase.
- **Tails cut at Whisper word times clip the last word by 4–7 frames** ("newsletters", "videos", "success"). When an end point comes from a word time rather than a silence, add 0.2 s. Better still, find the silence after the word at -50 dB / 0.04 s and cut there.
- **Yellow markers:** he cut a short restatement ("Amazon is just showing these."). He kept a repeated emphasis line ("you absolutely can make a full-time living") and an off-outline aside. Without being prompted, he also cut a setup clause that the next sentence repeats ("If you're trying to gain the skills to make a great YouTube video, if you're always…"). Flag clauses like that in yellow.
- **Noise-gated audio:** this recording had digital silence (-inf) between phrases, so whole-file Whisper times drifted by up to 20 s. Trust per-chunk and per-clip transcripts for timing, never the whole-file word times.

### Edit types and my confidence

Focus on the high-confidence ones. Offer the low ones as suggestions or leave them to him.

| Edit type | Confidence | Notes |
|---|---|---|
| Remove dead air before the first line and after the last | High | Easy from silencedetect plus the transcript |
| Remove pauses between sentences (silence ≥ 0.5 s) | High | Match his padding: 0.12-0.15 s head, 0-0.05 s tail. Or let RapidCut do it |
| Remove short pauses and breaths inside a clip (0.3 s or more) | High | He does this everywhere. Scan the kept pieces at -40 dB, d=0.25 |
| Remove whole-sentence false starts (he restarts the sentence from the top) | High | Keep the last complete take |
| Find mic or recording problems (no audio, offline media) | High | Check audio levels before anything else |
| Remove repeated words and short stutters inside a sentence | Medium | Needs word timestamps (`--dtw base.en`, `-ojf`). Cut from the micro-gap before the first copy to the micro-gap before the second. Verify by stitching the audio and re-transcribing |
| Choose between two partial takes of the same sentence | Medium | Default to the later take. Whisper text can hide that the takes differ |
| Cut point accuracy (no clipped or doubled syllables) | Medium | Snap to micro-gaps (-40 dB, 0.12 s), then pad: about 0.25 s tail and 0.1 s head on mid-clip trims. Always re-transcribe the joined audio and diff against the script |
| Trim dead air and hesitations at clip heads that RapidCut left | High | Leading silence of 0.3 s or more: trim to about 0.14 s before the first word |
| Remove redundant restatements and asides | Low | A judgment call about his voice and argument. Flag candidates in a list rather than cutting |
| Decide which sections or points to drop for length | Low | He keeps nearly everything he recorded. Don't drop content unless asked |
| Pacing, emphasis, comic timing, reaction pauses | Low | Leave to him |
| Punch-in zooms, reframing, b-roll choice | Low | He didn't use any. Only on request |

### Workflow when he asks me to edit

1. Ask whether he has already run RapidCut. RapidCut writes `<video>_rapidcut.fcpxml` next to the recording, and its diagnostic comment lists every keep segment in source seconds, so it can be parsed directly. If he has, start from those segments and only do the retake, stutter and cut-point fixes. If not, do the silence pass too. RapidCut's gaps are reliably silent, but it can't catch retakes, and it removes quiet banana sections, which must be restored.
2. Extract the audio from the source files with ffmpeg, outside Resolve. Transcribe the whole file and each speech chunk with Whisper (word timestamps), with an initial prompt listing names and jargon from the product details McKay gives (for example "Cleer Bridge, Dolby Audio, IPX5, ENC"). Whole-file transcripts miss speech that has music under it. A transcript of the stitched cut catches doubled phrases that sit across a RapidCut segment boundary ("but you can still hear, but you can still hear", "or my wife or my wife"), so always do step 4.
3. Build the keep-list in source seconds. Keep source order.
4. Check: stitch the kept audio with ffmpeg, re-transcribe it (outside Resolve) and diff it against the chunk transcripts. Look for lost words, doubled words, clipped first syllables, and pauses of 0.5 s or more that are left inside a clip. Fix the keep-list before anything goes into Resolve. If McKay gave product details, flag any spoken spec that doesn't match them as a yellow marker.
5. Build a **new** timeline (never edit his) with AppendToTimeline (video plus audio, `endFrame = sourceStart + length`, at 30 fps), all in one `run_script` call. Name the main timeline **"<Product Name> Review - Rendered"** (for example "SEHMUA Dual-Lens Solar Camera Review - Rendered"), with a plain hyphen, so it's obvious which timeline is the final one. If that name already exists, rename the earlier one with " (old)" first. Non-ASCII characters such as an em dash come out garbled through the scripting bridge. Import the original recording; never remux it.
6. Leave the low-confidence suggestions in and add a yellow marker at each one (`timeline.AddMarker(frame, "Yellow", "Possible cut", "'this just further solidifies' - restates previous line", duration)`). Add blue markers over banana spots and green markers at medium-confidence cuts. Also list them in chat with timecodes.
7. Report the length before and after, the number of cuts, and anything I wasn't sure about.
8. **Titles and thumbnail text:** once the product information and his audio have been reviewed, write `<Product> - Titles and Thumbnails.md` into the project folder. Include about 20 YouTube title ideas and about 20 thumbnail texts (5 words max), built around what he emphasizes on camera (his favorite feature, his real-world tests) plus listing facts. Add a few suggested title + thumbnail pairings, and notes on claims to avoid (no prices, nothing the listing contradicts).
9. **Text and graphics:** I can plan and build them now (product information from the `.md` file in the project folder, or ask him for it if there isn't one), but **don't add them to the timeline yet.**
10. **Wait for his pass.** He edits my cut himself, then asks me to compare. Read his V1 against my keep-list, list what he changed, and propose updates to this skill.
11. **Only when he says he's ready**, re-time the graphics to his final timeline and add them on **V5**, so V2-V4 stay free for his b-roll.

### Placing graphics on his edit

- Render every graphic to a file first, outside Resolve. Resolve is only for importing and placing finished files.

- Read his V1 clips (start, end, source start, source end) via the API. No XML export is needed.
- Map each graphic from source time to his timeline using the V1 clips. Snap it to the start of the phrase it illustrates.
- Put all graphics on **V5 and above** (add empty tracks up to V4 if needed), so V2-V4 stay free for his b-roll. For McKay C videos, use V5 for full-screen graphics, V6 for the head copy in the corner frame and V7 for overlays. Lock the graphics tracks afterwards.
- Corner-head copies: for each full-screen interval, append the matching V1 pieces to V3 (video only). Use Zoom 0.2708, Pan 622, Tilt -321 for the McKay C head window (x 1308, y 706, 548×310).
- AppendToTimeline: pass `endFrame = sourceStart + length` (no -1). Subtracting 1 leaves 1-frame gaps between clips. Check V3 for gaps after placing.
- Verify with get_image at several full-screen and overlay times. Remind him to save.

### Exporting the final video (always export the project too)

When he asks me to render or export the video, do both steps, in one or two `run_script` calls:

1. **Render the video.** `SaveProject()` first. Use his preset `LoadRenderPreset("MP4 - Quality")`, then `SetRenderSettings({"SelectAllFrames": True, "TargetDir": <project folder>, "CustomName": <timeline name>})`, `AddRenderJob()`, `StartRendering([job])`. Poll `IsRenderingInProgress()` with short sleeps and check `GetRenderJobStatus` reads Complete. Confirm the file's duration with ffprobe on the device (it should equal the timeline length).
2. **Export the Resolve project** to the same project folder: `pm.SaveProject()`, then `pm.ExportProject("<Project Name>", r"<project folder>\<Project Name>.drp", True)` (True includes stills and LUTs). The project must not need to be closed for this.

If he asks for this on a project that isn't open, `SaveProject()` the current one, `LoadProject()` the right one, do the export, and say which project is open afterwards (or switch back if he is mid-edit on the other one).

Report the video file name, its length and size, and the `.drp` path.

---

## Part 4: Graphics (skill: gotechgeek-video-graphics)

## GoTechGeek video graphics

Channel: GoTechGeek. Product reviews: tested, compared, verdict given. Style: dark, technical, studio at night. Final videos are often uploaded to Amazon, so **never mention or show prices**.

### Brand kit (always follow exactly)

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
- HyperFrames bundles only Inter. The Barlow Condensed and JetBrains Mono woff2 files are in `AI-OPS\toolkit\gtg-style-2026\`. Copy them into each card's `assets\` and load them with `@font-face`.

**Thumbnail (1280x720)**: product cutout large on the right 55% of the frame, headline on the left, max 5 words, 92-120px, white with one blue or amber word. Keep text 64px from all edges and out of the bottom-right 280x160px duration-badge area.

### Graphic system (McKay approved, Dec 2026)

McKay noticed many channels share the same look (a rectangle with a coloured stripe on the side or top), so GoTechGeek moved to its own system. **Never use the striped rectangle card again.** Reference mockups and HTML templates are in `AI-OPS\toolkit\gtg-style-2026\` (`mockups_round1.py` and `mockups_round2.py`: A1, B1, B2, V1-V4, E1, E3, E4).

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

### What text to add (McKay's rule, applies to every channel)

- **Don't repeat what he already said.** If he explains a feature on camera, it doesn't need a text card too.
- **Titles are for categories and main topics**: section titles such as "Unboxing & setup", "Night vision", "Storage", "Install", and the product name.
- **Beyond titles, add text only to:**
  1. **Clarify** something he said that could be misheard or misunderstood (a model name, a spec spoken quickly, a confusing term).
  2. **Correct** something he got wrong or that contradicts the listing ("Listing: 2 mics included").
  3. **Add pertinent information he didn't say**, from the listing or product page (a spec, a requirement such as "2.4 GHz Wi-Fi only", "USB-C cable not included").
- **No "Sponsored", "Disclosure" or "sent to me for free" text.** He handles disclosure himself.
- Fewer, better cards. When planning, give each card a reason (title, clarify, correct or add) and drop any card whose only reason is "he said it".

### Vary the styles and place text where it fits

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

### Folders and naming

- Projects live in `D:\0ngoing Projects Drive\Current Project Videos\`, one folder per video named `YYYY-MM-DD - Product Name`.
- Put rendered overlays in that project's `graphics\` subfolder and the transcript audio in `audio-for-transcript\`.
- Reusable scripts, if saved, live in `D:\AI\AI-OPS\toolkit\`. Check there first and reuse them rather than rewriting.
- A whisper.cpp model already converted is at `...\Current Project Videos\D:\AI\LLMs\whisper\ggml-base.en.bin` (source .pt models are in `C:\Users\mckay\.cache\whisper`). Copy it instead of converting again.

### Workflow

1. **Timeline info**: use the DaVinci Resolve connector to read the current timeline (fps, resolution, length, track counts, markers). If the user dropped markers, use them for placement.
2. **Audio**: render the timeline audio with the built-in **"Audio Only"** render preset (`LoadRenderPreset("Audio Only")`, set TargetDir and CustomName, AddRenderJob, StartRendering). Custom audio-only render settings set from scripting fail to start. Create the target folder first. Delete the render job afterwards and remind the user that the Deliver page now has the Audio Only preset loaded.
3. **Transcript**: whisper.cpp `whisper-cli` with `ggml-base.en.bin`, a `--prompt` listing the product and brand names, output `-osrt -ojf` (word-level JSON). Map phrases to times from token offsets. Watch for mishearings (for example "room shots" → rimshots, "tongs" → toms, "simple" → cymbal) and correct them in on-screen text.
4. **Product facts**: look for a `.md` file in the product's project folder. McKay saves the full product information there (listing text, specs). Use it for clarify, correct and add cards. If there's no `.md` file and he hasn't pasted the product information, **ask him for it before creating any text or graphics.** Amazon blocks AI agents (both fetch and browser); don't try to get around it. Flag any conflict between the product information and what he says in the video.
5. **Plan**: list cards with timeline time, duration (enough reading time), text, style, placement and the reason for each (title, clarify, correct or add; see "What text to add"). Choose style and position per card from the frame at that moment (see "Vary the styles"). Don't default every card to one corner. Title uses the lower-third position. **No verdict slide or verdict badge unless it's a comparison video** (several products compared). For a single-product review, end with the last feature card or nothing. Use real specs from the listing he pastes (screen size, storage, inputs) on name cards and feature chips, and flag anything in the listing that contradicts what he says on camera.
6. **Build**: one HyperFrames project per card (root composition with `data-composition-id`, `window.__timelines`). Bundle GSAP locally in `assets/gsap.min.js`, because the jsdelivr CDN is blocked. Join generated GSAP lines with semicolons (a line starting with `(function(){` after a `tl.from(...)` without a semicolon breaks the script). Run `npx hyperframes check` on one card before batch rendering.
7. **Render on his PC with the bat file, and start it yourself** (he asked for this, Dec 2026). The DaVinci Resolve connector's `run_script_unsafe` runs Python on Windows. Launch the bat in its own visible console in full-speed mode, so he can watch it, with no prompt: `subprocess.Popen(["cmd","/c","start","GoTechGeek graphics - started by Claude","cmd","/c",bat,"--child","full"], cwd=graphics_src, creationflags=0x10)`. Use `--child light` instead if he says he's editing in Resolve at the same time. Then poll `..\graphics` and `render-log.txt` with device_bash (`sleep` up to about 170 s per call) until every card exists, and place them. Before launching, move any stale renders out of `graphics\` (into `_to_delete\`), because the bat skips files that already exist. Don't render in the workspace. His GPU renders about 3x realtime, against 15-25x on the 2-core workspace. Put one HyperFrames project per card in the video's `graphics-src\` folder, plus `render-all.bat`, `placement.json` (id, timeline seconds, format) and a README. The bat:
   - asks for [L]ight mode (default after 10 s: relaunches itself with `start /low` and `--workers 2`, so Resolve stays smooth) or [F]ull speed
   - runs `winget upgrade` for OpenJS.NodeJS.LTS and Gyan.FFmpeg, installs them if missing, prepends `%ProgramFiles%\nodejs` and the WinGet Links folder to PATH, and checks for Node 22.19 or newer (it lists every `where node` result if more than one exists)
   - renders each card to `..\graphics\<id>.partial.<ext>` and renames it on success, so reruns skip finished cards
   - uses `--format mov` (ProRes 4444 alpha) for overlays and mp4 for full-screen slides
   - **then shrinks each overlay to PNG-in-MOV** (being tried from Dec 2026): `ffmpeg -i <id>.partial.mov -c:v png -pix_fmt rgba -an <id>.png.mov`, check it decoded, then rename it to `<id>.mov` and delete the ProRes file. It's lossless, and transparent areas compress to almost nothing (ProRes captions were about 500-590 MB). Resolve reads it with Straight alpha. If playback stutters in Resolve, fall back to ProRes.
   - when updating the bat for a project, tell him to close any open render window first, because a running bat locks the file. Check with `grep "call :render"` that the new bat actually landed.
   Snapshot every card in the workspace first (`hyperframes snapshot --at <dur-0.6> --no-end`) and composite the snapshots over a real frame from his footage, to check text against his face and the product.
8. **Ship the sources, not renders**: tar the card folders (exclude `.hyperframes`), commit the archive with device_commit_files under a new filename each time (same-name commits can be served stale), and extract it on the device with device_bash.
9. **Place only when he says he's ready** (after his own pass on the A-roll; see `talking-head-edit`). Building and rendering beforehand is fine. Import into a media pool bin "Claude Graphics" and put the graphics on **V5** (add empty tracks up to V4 if needed, so he has V2-V4 free for b-roll), named "Claude GFX", and `AppendToTimeline` each card at round(seconds*fps) with trackIndex set to that track (mediaType 1). Cards that overlap in time go on a second track ("Claude GFX 2"), or Resolve shifts them. If he changed the edit since the graphics were timed, re-time them to his final timeline: render its audio with the Audio Only preset and transcribe it. Never change the user's existing tracks. Lock the new tracks, verify with `get_image` at several card times, then remind the user to save the project and to reset the Deliver preset.

### Portrait Shorts (1080x1920)

- Set the composition to 1080x1920. Keep text out of the platform UI: top ~220 px, the right ~120 px (buttons) and the bottom ~360 px (title and description).
- On his portrait A-roll his face fills the middle (about 25-80% of the height) and he holds the product low-left. Feature panels go in a top strip (x 60-1020, from y 228), sliding down, with steps and checklists timed to his words.
- **Word-highlight captions** are one long overlay, a separate track "Claude Captions" under "Claude Panels". He wants them **near the bottom (top edge about y 1400)**. Use pages of up to 3 words and about 15 characters, Inter 900 uppercase 80 px, with the active word coloured.
- **Speaker styles:** him in white with a blue active word; his son in Sand #D8C3A5 with a clay #E0A07A active word; an AI or robot voice in JetBrains Mono with a blue active word. Ask who is speaking when it's unclear.
- Before rendering captions, list every word you're unsure of (names, kid speech, Whisper hallucinations over pauses, squeezed timings) and get his answers. Re-transcribe a doubtful stretch on its own (`-bs 5 -bo 5`) to fix bad word timings. Also give him an .srt file for platform closed captions.
- If he edits after the captions were rendered, rebuild them under a new id (`00-captions-v2`) so the bat renders only that file.
- If Resolve's render calls return None, rebuild the timeline audio on the device with ffmpeg from the A1 clip list (source file, left offset, duration) instead.

### Communication

The user wants progress updates during long tasks: what worked, what didn't, and any assumptions made. Ask style or content questions once, alongside the plan.

---


## Working on several videos at once (Dec 2026)
- **Outside Resolve, any time:** merges, transcripts, cut lists, outline and description files, and graphics rendered on McKay's PC with render-all.bat.
- **Inside Resolve: check first.** Use one script to sample the project, timeline, page, playhead, a fingerprint of the timeline items, the markers and whether a render is running, every 30 s for 2 minutes.
  - **Any change, or a render running:** McKay is editing. Don't touch Resolve; tell him the video is ready to build, and check again later.
  - **No change for 2 minutes:** go ahead. Save his project first, do the step, then reload his project and timeline, return to his page and put the playhead back.
  - **"Go ahead"** skips the check. **"Hands off Resolve"** means wait.
- **Working data:** goes in `<project>\Delete\_claude\` (audio, transcripts, cut lists, graphic scripts and notes), so it is deleted along with the originals once he has exported. `graphics\` and `graphics-src\` stay in the project root, because the Resolve project links to `graphics\`.
- **AppendToTimeline:** in a freshly loaded project, always pass `trackIndex` and `recordFrame`, then read back the item counts.
