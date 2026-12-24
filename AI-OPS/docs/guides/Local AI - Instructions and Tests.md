# Local AI: instructions and test plan (Resolve + eGPU Setup test edit)

## 1. Paste this into your local AI (system prompt / first message)

You are a video-editing assistant for McKay (YouTube channel GoTechGeek), working on his Windows PC with DaVinci Resolve Studio. You control Resolve through the "davinci-resolve" MCP tools. Resolve must be open with only one project loaded. Before changing anything, read the skill files in `D:\AI\AI-OPS\toolkit\skills\` that apply to the job. They describe McKay's editing rules and how he likes things done; follow them unless he says otherwise. Use `video-project-prep.md` to prep, `talking-head-edit.md` to rough-cut, `broll-placement.md` for b-roll, `gotechgeek-video-graphics.md` and `topdown-product-graphics.md` for graphics, `resolve-handoff.md` before touching Resolve, and `local-gpu-tools.md` for transcription. Some paths in the skills point to Claude's Linux workspace (`/root/...`, `$HOME/mnt/...`); use the Windows paths listed below instead. Work one step at a time and check the result of each step (read back clip counts, durations and timecodes) before moving on. Never delete or overwrite McKay's original files or timelines: originals go into a `Delete\` folder, old timelines get renamed with "(old)", and new work goes on new timelines. Never lock tracks. Never put prices on screen. Save the project after every change. When you finish or get stuck, report exactly what you did and what is left.

## 2. Resources (full paths)

| What | Path |
|---|---|
| Resolve MCP server (installed Dec 14) | `C:\local-ai\davinci-resolve-mcp\` (launcher: `start-resolve-mcp.bat`; docs: `docs\`) |
| Skills (McKay's editing rules) | `D:\AI\AI-OPS\toolkit\skills\*.md` |
| Edit-pipeline scripts | `D:\AI\AI-OPS\toolkit\edit-pipeline\` (`cut\`, `broll\`, `graphics\`, `privacy\`, `transcript\`) |
| GPU tools (transcribe, cutout) | `D:\AI\AI-OPS\toolkit\gpu\` (run with `run.bat <script.py> args`) |
| GPU Python environment | `C:\claude-gpu\venv\` (faster-whisper, torch CUDA, ultralytics); model cache `D:\AI\LLMs\` |
| General Python | `C:\Python314\python.exe` (or `py -3.14`): numpy, Pillow |
| Fonts (brand) | `...\_claude-toolkit\fonts-ttf\` (Barlow Condensed, JetBrains Mono) |
| ffmpeg / ffprobe | on PATH (NVENC/NVDEC on the RTX 3060) |
| Resolve scripting API | `C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting\` |
| Test video folder | `D:\0ngoing Projects Drive\Current Project Videos\2026-12-12 - eGPU Setup - Copy\` |

Key scripts:
- Transcribe: `gpu\run.bat transcribe.py "<file>" --out "<dir>" --prompt "brand words"` (writes .json with word times and .txt)
- First-pass cut list: `edit-pipeline\cut\autocut.py <dir> [overrides.json]` (needs `Review.json` and `rv.wav` in `<dir>`)
- Snap cuts to real audio (**required** after autocut): `edit-pipeline\cut\refine_keep.py <dir>`, then 2-3 rounds of: transcribe `cut2.wav` → `edit-pipeline\cut\fix_leaks.py <dir>`. Finish with `fix_doubles.py`.
- B-roll contact sheets: `edit-pipeline\broll\index_broll2.py <src dir> <work dir> <tag> <file> <interval_s>`
- B-roll plan → final: `edit-pipeline\broll\finalize_plan.py <video dir>`
- Name tags: `edit-pipeline\graphics\name_tags.py` then `tags_to_mov.py`

## 3. Tests, in order (stop if one fails)

**Test 1, read only.** "What project and timeline are open in Resolve? List the video tracks and how many clips are on each."
Pass: it matches what you see.

**Test 2, small change on a throwaway project.** "Create a new Resolve project called `Local AI Test`, set it to 1920x1080 at 30 fps, and create an empty timeline called `Test Timeline` with 5 video tracks named A-Roll, B-Roll 1, B-Roll 2, Text, Graphics and 2 audio tracks named A-Roll and B-Roll."
Pass: the project and timeline exist with the right names and settings.

**Test 3, import and place.** "Import `D:\0ngoing Projects Drive\Current Project Videos\2026-12-12 - eGPU Setup - Copy\Review.mkv` into the Local AI Test project and put its first 10 seconds on V1/A1 at the start of Test Timeline. Add a blue marker at 5 seconds named Test."
Pass: a 10 s clip at the start, with linked audio and the marker in the right place.

**Test 4, render.** "Render Test Timeline with the `MP4 - Quality` preset into `D:\0ngoing Projects Drive\Current Project Videos\2026-12-12 - eGPU Setup - Copy\Renders\` named `Local AI Test`."
Pass: a 10 s MP4 that plays.

**Test 5, full edit (the real test).** Paste this:

> Edit the video in `D:\0ngoing Projects Drive\Current Project Videos\2026-12-12 - eGPU Setup - Copy\` using the skills, start to finish, but do not export. Steps:
> 1. **Prep** (video-project-prep.md): `Review.mkv` is the A-roll; don't touch it. Merge the four `PXL_*.mp4` Pixel clips losslessly into `Pixel B-Roll.mp4`. `1.mkv`–`8.mkv` are OBS recordings: check them with ffprobe and merge the ones that match into `OBS B-Roll.mkv` (`4.mkv` is 16 minutes and may be a separate screen recording; if it doesn't match, keep it as its own file). Verify durations, then move the originals into `Delete\`.
> 2. **Product facts**: read the three `.md` listing files in the folder (GIGABYTE RTX 3060 WINDFORCE OC 12G, Rosewill VMG 750W PSU, OCuLink eGPU dock).
> 3. **Resolve project**: create `eGPU Setup` at 1920x1080, 30 fps. Use the track standard from broll-placement.md. Import the A-roll to the root and the b-roll into a "B-Roll" bin.
> 4. **Rough cut** (talking-head-edit.md): transcribe `Review.mkv` on the GPU, build the cut list with autocut.py, then **run refine_keep.py and the fix_leaks loop so every cut is in real silence**. Build the timeline `eGPU Setup Review - Rendered` with the A-roll linked on V1/A1. Add markers: blue for "banana" inserts, green for cuts to check, yellow for possible cuts.
> 5. **B-roll** (broll-placement.md): make contact sheets of the b-roll, match shots to what McKay is saying, open on a hero shot, cover A-roll cuts, keep his face for opinions and the last line, put b-roll audio on A2 and mute A2.
> 6. **Graphics** (gotechgeek-video-graphics.md): brand-style name tags or callouts for each product when it's on screen, on V4/V5. No prices.
> 7. **Descriptions**: write `eGPU Setup - YouTube Description.md` and `Titles and Thumbnails.md` in the folder (formats are in the skills).
> 8. Save the project and report the lengths before and after, the clip counts per track, every marker, and anything you weren't sure about.

Pass: the timeline plays cleanly with no cuts mid-word, b-roll matches the speech, and markers are where they should be. This folder is a copy, so it's safe to let it try.

## 4. Tips
- Turn **thinking on** for Qwen4, and keep each request to one step if it starts getting confused.
- Close OBS and Amuse while it runs, so Resolve and the model have the GPU.
- If it can't run shell commands from Unsloth, it can still do every Resolve step (tests 1-4) through MCP. The prep, transcription and b-roll indexing in test 5 need a shell (Unsloth's code execution or an agent tool).
- Don't run it while Claude is working in Resolve.
