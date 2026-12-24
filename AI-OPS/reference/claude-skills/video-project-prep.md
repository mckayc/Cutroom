---
name: "video-project-prep"
description: "Prep a new video project folder for McKay: merge b-roll, phone, footage and screencast clips losslessly with FFmpeg (like LosslessCut), move originals to Delete, import into Resolve, and create or update the product review's outline-and-titles .md."
---

# Video project prep (replaces LosslessCut)

This is McKay's first step on every video. It takes a project folder in `D:/0ngoing Projects Drive/Current Project Videos/<date> - <name>/` from a pile of raw clips to a tidy set of merged files, ready to edit. After prep, the editing skill (`talking-head-edit`) and the graphics skill (`gotechgeek-video-graphics`) can take over. If he says "prep the files and edit it", run this first and then continue straight into editing.

## Folder convention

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

## When files can be merged

Merge files only when:
- they share the same file-name pattern (same camera or app)
- they have the same video codec, resolution, pixel format, number of video streams, and audio codec, sample rate and channels
- their frame rates are **within 0.1 fps** of each other. Pixel clips mix 29.97 and 30 fps; merge those.
- **Judge frame rate by `avg_frame_rate` (or nb_frames ÷ duration), never by `r_frame_rate`.** Pixel files are variable frame rate, and some report `r_frame_rate=120/1` even though they are 30 fps (avg about 29.9). In Dec 2026 I wrongly split Pixel clips into "120 fps" and "30 fps" groups because of this; McKay's clips from the same phone and settings are one group.
- **Same file-name pattern = one merged file.** McKay's rule: separate b-roll files only when the source (file-name pattern) differs. If a real mismatch blocks a lossless merge (resolution or codec, or an avg fps that is genuinely different), ask him before splitting.

**Identify the source** from the file-name pattern (`PXL_` = Pixel, `YYYY-MM-DD HH-MM-SS.mkv` = OBS, `YYYYMMDD_HHMMSS.mp4` = Samsung) and the metadata (`ffprobe -show_entries format_tags` often has `com.android.manufacturer`/`model`, `encoder`, or a camera make). **Two groups of the same source that truly can't be merged** (for example a real 60 fps avg next to 30 fps) are rare. Ask McKay first; if he agrees, number them: `Pixel B-Roll 1.mp4`, `Pixel B-Roll 2.mp4`. Check with `ffprobe -show_entries stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt,sample_rate,channels`.

**Security-camera and screen recordings use a variable frame rate.** Their `r_frame_rate` labels vary wildly (15/1, 197/12, 90000/1, 120/1) and mean nothing. Compare `avg_frame_rate` instead (BOTSLAB camera clips: all about 14-15 fps; screen recordings: about 78-85 fps) and treat them as one group if those averages are close. **Group security-camera footage by resolution** (BOTSLAB recorded 2304x1296 and 1920x1080): `Footage 1.mp4`, `Footage 2.mp4`.

**Leave out broken stubs:** a clip of about 0.001 s, or one with no audio stream when the rest have audio, breaks the merge. Skip it and list it in the report; it goes to `Delete/` with the rest.

**A phone clip inside `Footage/`** (for example a Pixel recording of the camera) stays separate: copy it to the root as `Pixel Footage.mp4` (or `<Source> Footage.mp4`), because he put it with the footage on purpose.

## Where my working data goes (Dec 2026)
- **All of my working data for a video goes in `Delete\_claude\`** inside that project folder: extracted audio, transcripts, cut lists (keep lists), graphic plan scripts and notes. Nothing important lives only in my workspace, so any session can pick a video back up. McKay deletes `Delete\` once he has verified and exported the video, so it gets cleaned up with the originals, and he doesn't have to remember a separate step.
- **`graphics\` (rendered overlays) and `graphics-src\` (editable graphic projects) stay in the project root.** The Resolve project links to `graphics\`.
- Older projects have `_claude\` in the root. Leave them unless he asks.

## How to merge (on the device shell, Linux ffmpeg)

1. Work in `<project>/Delete/_claude/prep/` (create it). Write one concat list per group, sorted by file name, which is the recording order: `file '../../../PXL_....mp4'`. From that folder, the merged output goes to `../../../<Name>.mp4` (the project root). The examples below use the old `../../` depth; add one more `../`.
2. Stream-copy with the concat demuxer. Nothing is re-encoded:
   `ffmpeg -v error -y -f concat -safe 0 -i list.txt -map 0:v:0 -map 0:a:0 -c copy "../../Pixel B-Roll.mp4"`
   - **No `-movflags +faststart`.** It rewrites the entire file a second time to move the index to the front, which only helps web streaming, not Resolve. On a 4.6 GB merge it added about 5 minutes (Yaber L3, Dec 2026).
   - Screen recordings have no audio: map `0:v:0` only.
   - Second video stream: `-map 0:v:1 -map 0:a:0` into the `Track 2` file.
   - Map streams explicitly, so phone data or metadata tracks don't break the merge.
   - If it fails with `h264_mp4toannexb filter failed` (SEHMUA/UBox camera files), add `-auto_convert 0` before `-f concat`.
3. Large groups (screen recordings of 1.4 GB) take about 80 s. Keep each device_bash call under 180 s, with one group per call if needed. For groups over about 2 GB, run Windows ffmpeg (`%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe`) in the background through `run_script_unsafe` (`subprocess.Popen`, hidden window), writing to `<name>.partial.mp4`. Poll until ffprobe reads the duration and the process has exited, then rename. Expect roughly 1 minute per GB on his D: drive.

## Verify before moving anything

- **Duration:** the merged file's duration must match the sum of the originals (within 0.1 s).
- **Decode check:** run `ffmpeg -v error -i merged -map 0:v -f null -` and count error lines. Compare with the same count over the originals. Equal counts mean the errors come from the camera, not the merge (the UBox files have 257 harmless warnings of their own). Lines that only say `non monotonically increasing dts to muxer` are timestamp-rounding warnings from the null muxer on variable-frame-rate files, not picture damage. They can rise after a merge; ignore them and count only the other errors.
- Only then move the originals (and the `Footage/` folder) into `Delete/`.

## Then set up Resolve (if a project is open or he asks)

- To start a new project: save the open project first (`pm.SaveProject()`), then `pm.CreateProject("<Product name>")`, because creating a project closes the current one.

- The project's frame rate is 30 fps; set it before creating any timeline.
- Import the merged files into a media-pool bin "B-Roll" (the Footage and Screencast files too). Import the A-roll into the root.
- Note in the summary that variable-frame-rate files show odd frame rates in Resolve (the screencast showed 49 fps, the footage 15-16 fps) but have the right duration.
- If he asked to edit too, continue with `talking-head-edit`.

## Outline and titles file (product reviews)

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

## Report

List each merged file with the number of originals, the duration check and the size. Say what went to `Delete/`, and flag any group that wasn't merged and why. Keep it short.