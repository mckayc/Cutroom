---
name: "broll-placement"
description: "Place McKay's b-roll on his A-roll timeline in Resolve: index merged b-roll, match shots to his words, open on a hero shot, cover A-roll cuts, mute the b-roll audio track."
---

# B-roll placement

Part of "do your thing" on every review: **prep → rough cut (talking-head-edit) → b-roll (this skill) → graphics → he does the final edit.** Run it right after the rough cut, on the "<Product> Review - Rendered" timeline. It can also run on a timeline he edited himself; read his V1 first.

First run: Kelvin 36 Multi Screwdriver (Dec 2026). 20 clips on a 2:45 cut; he changed only a few. What he changed is below under "Lessons from Kelvin".

## Track standard (all of McKay's timelines)

| Track | Name | What goes there |
|---|---|---|
| V1 | A-Roll | his talking head, video **linked** to A1 |
| V2 | B-Roll 1 | my b-roll |
| V3 | B-Roll 2 | a second b-roll layer (picture-in-picture, overlaps), usually empty |
| V4 | Text | Text+ titles and captions |
| V5 | Graphics | rendered graphic cards |
| V6+ | Graphics 2 / Head Copy | only when needed (overlapping cards; McKay C corner head copies) |
| A1 | A-Roll | his voice, linked to V1 |
| A2 | B-Roll | b-roll audio, linked to V2/V3, **track muted** |

- Create the empty tracks and set the names when building the timeline: `AddTrack("video")` ×4, `AddTrack("audio","stereo")`, `SetTrackName`.
- **Link A-roll video and audio.** AppendToTimeline returns the video and audio items unlinked. After appending, call `timeline.SetClipsLinked([video_item, audio_item], True)` for each pair (the returned list is in the order of the input dicts), and check that `GetLinkedItems()` returns 1 for each.
- **B-roll keeps its audio, on A2, with the whole track muted:** `timeline.SetTrackEnable("audio", 2, False)`. Link each b-roll video item to its audio item too. He unmutes A2 and sets one track level when b-roll sound matters (vacuums, speakers) so it sits under his voice.
- Track height is a Resolve view setting, not scriptable. He sets it once in Timeline View Options.
- Never lock tracks.

## 1. Index the b-roll (outside Resolve)

Work on the device shell in `<project>\Delete\_claude\<short>\`.
1. **Contact sheets:** thumbnails 320×180 (`fps=1` for OBS top-down, `fps=2` for Pixel clips), then sheets of 30 (6×5) with every 2nd thumb and a timestamp label (PIL). That is a frame every 2 s for OBS and every 1 s for Pixel. 8 min of OBS + 1:40 of Pixel = 13 sheets.
2. **Motion:** `fps=10,scale=160:90,format=gray` rawvideo, then numpy: the mean absolute frame difference, smoothed over 7 frames → `motion.json`. Top-down OBS has a median of about 7; handheld Pixel is about 11.
3. **Clip boundaries:** a merged Pixel file joins separate clips. Take the boundaries from the concat list (the cumulative durations) or `select='gt(scene,0.3)'`.
4. If the project's outline .md already has a shot map, reuse it and only look at the sheets for the new footage.
5. Write a shot list (source, start-end, what's on screen, steady or not). Short Pixel clips that are hard to read in a sheet (hammering a nail) get a closer look: a 4×3 tile at 480×270.

## 2. Transcript of the cut

Use the stitched cut audio from the rough cut (`cut.wav`) and whisper-cli `-ojf`: segment times = timeline seconds. Also keep the V1 cut points (record frames) from the keep-list or from Resolve.

## 3. Match shots to phrases

- **Hero shot first:** the first 2-3 s of the video are b-roll: the coolest shot or the one that shows the tool's best use (Kelvin: the bit cassette opening). Then his face.
- **Real-use footage** (Pixel clips of fixing things around the house) goes with lines about using it: "around the house", "tightening something", "kids' bunk bed", "the butt of my screwdriver" → hammering. **Top-down** shots go with feature lines: "measuring tape", "light", "all of the bits", "the blade".
- **Cover A-roll cuts.** Snap each b-roll clip's start back to the previous V1 cut and/or its end forward to the next V1 cut when the cut is within about 1.5 s, so the jump cut is hidden. Where a stretch has several cuts close together, b-roll is the first choice there.
- **Keep his face** for: the disclosure ("this was sent to me"), his honest verdict and opinions, jokes and reactions ("well I guess I'm still doing that"), and the last line.
- Length 2.5-7 s per clip. Don't reuse a source range. Gaps between b-roll clips of at least about 1.5 s of his face.
- **Steadiest window:** inside the allowed source range for the shot, slide a window of the needed length in 0.2 s steps and minimise `mean + 0.3 × max` of the motion. Keep inside one Pixel clip (no crossing a clip boundary).
- **Check the end frame,** not only the middle. The Kelvin cabinet-hinge shot ended after the tool had left the frame; move the window earlier when the product is gone.
- Yellow marker on any clip that is still shaky or that I'm unsure about. Use a yellow marker too where a line has no matching footage ("no hammer b-roll: your silent demo at 5:06 in Review could go here").

## 4. Place in Resolve (one run_script)

- Source frame = seconds × the clip's `GetClipProperty("FPS")` (Pixel VFR merges show 30). The record frame is `timeline.GetStartFrame()` + the cut frame.
- **Phone screencasts (VFR) can report a wrong FPS.** The HiSense ConnectLife recording showed 32 fps, but sheet seconds × 30 was the right source frame; × 32 landed every app shot 2-7 s late and he had to re-slip all five. Before placing a screencast, `get_image` (media_pool_clip) at the computed frame for one shot, compare with the sheet, and use whichever multiplier matches.
- Append video (mediaType 1) to V2 and audio (mediaType 2) to A2, link them, mute A2, `SetClipColor("Orange")` on the b-roll video.
- Verify with `get_image` at a few clips (middle and end). Save the project. Save the plan JSON to `Delete\_claude\`.

## 5. Report

Give the number of clips, which phrase got which shot (grouped: real-use vs top-down), where I kept his face and why, and the yellow-marker spots. Then continue with the graphics (gotechgeek-video-graphics / topdown-product-graphics), which go straight onto V5 now; he does the final edit, graphics included.

## Cost

Kelvin: 14 contact-sheet images plus about 6 single-frame checks, about 20 min including the rough cut; Resolve was busy for 2 short calls. Most of the token cost is the sheets, so long b-roll files cost more: trim the sampling to every 3 s on long static footage.

## Lessons from HiSense VoyageBoom (Dec 2026, his changes to my placement)

He kept most of my shot choices (kid lifting it, lights, karaoke, mic receiver, bathtub float and splash, phone charging, rice bouncing) and mainly added **more** b-roll:
- **Two-shot open:** he cut my 7.8 s hero to 3.3 s and stacked a second wow shot on V3 (rice bouncing on the radiator) before his face. → Open with 2 short punchy shots (about 3 s each), not one long one.
- **More coverage, less face:** he filled several face-on stretches I left with short 2-5 s shots (a button press, lifting it, the speaker on the dresser), including during his weight/size lines and parts of the battery joke. Keep his face for the disclosure, real opinions and the last line, but on a product-demo video aim for b-roll over most of the run time.
- **Outro b-roll:** after his last line he added about 4.6 s of a product shot on V1 (with its audio) to end the video. → End on 3-5 s of a hero product shot after the last line.
- **Section transitions:** in the app section he cut in a 1.6 s port-flap shot and a 3 s lights shot between app screens. Mix in product shots between long screen recordings.

## Lessons from Kelvin (his changes to my placement)

- He added a 1.3 s **hero shot** at 0:00 (the bit cassette folding open, top-down) before my first b-roll, with its audio on. → Rule: open on a hero shot.
- He moved 10 of 20 clips by a few frames so they **start or end exactly on a V1 cut** (bowl, tape, LED, cabinet, flat lay, pocket, cassette, handful of bits, hammer, tin). → Rule: snap to cuts.
- He swapped one shot ("in my pocket"): my close "small in one hand" shot became the tool held at 7:20 with the bit arm out, and he extended it to the next cut.
- Everything else stayed: the matching of phrases to shots, the face-on moments, the real-use Pixel clips.