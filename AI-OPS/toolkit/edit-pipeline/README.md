# Edit pipeline scripts (Claude, Dec 2026)

These ran in Claude's Linux workspace, so paths inside are Linux paths (`/root/...`). Change the paths at the top of each script before using them elsewhere. They need Python 3, numpy, opencv-python, ffmpeg and whisper.cpp (`whisper-cli`) with `ggml-base.en.bin` (in `D:\AI\LLMs\whisper`).

## transcript/ - rough-cut helpers
1. `chunk.py <name>`: silencedetect splits `<name>.wav` (16 kHz mono) into speech chunks (`<name>_chunks.json`, `<name>_seg/NNN.wav`). Transcribe each chunk with whisper-cli into `<name>_segtxt.txt` (`index|text` per line).
2. `pieces.py`: splits chunks at micro-silences (-42 dB, 0.08 s) and transcribes every piece (`pieces.json`: start, end, chunk, text).
3. `dedupe.py`: flags noise pieces and restarts (the first 2 words repeat within the next 4 pieces) and writes `drop.json`. **Review its list by hand.** It misfires on short "it" or "and" pieces.
4. `build2.py <dir> '<json cfg>'`: applies drops, undrops, overrides and protected spans, trims pauses of 0.3 s or more inside pieces, and writes `keep.json` (source seconds). Then stitch the kept audio with ffmpeg and re-transcribe it to check.

## graphics/ - GoTechGeek 2026 card style (HyperFrames 0.10.2)
- `gtg_cards.py`: card types t_title, t_test, t_float, t_brackets, t_pills, t_speclist, t_compare (custom columns), and t_callouts (tape labels with self-drawing arrows and a pulse ring). It needs the fonts in `..\..\gtg-style-2026` and gsap.min.js.
- `make_bat.py`: writes `render-all.bat` and `placement.json`. The bat renders each card to ProRes 4444 with HyperFrames, then converts it to a PNG-in-MOV with alpha in `graphics\`, and skips cards already rendered.
- `example_plan_*.py`: real plans (Philips callouts, Microwave Hamburger / Tutorial Geek).

## privacy/ - phone-screen blur that follows the phone
- `mkmask.py keyframes.json duration out_mask.mp4 windows.json`: keyframes are `[t, x1, x2, y1, y2]` in 240x135 thumbnail coordinates (read them off a contact sheet), interpolated per frame. It makes a 480x270 mask video.
- Blur on Windows with ffmpeg:
  `ffmpeg -i in.mkv -i mask.mp4 -filter_complex "[0:v]split[a][b];[b]gblur=sigma=22[bl];[1:v]scale=1920:1080,gblur=sigma=10,format=gray[m];[a][bl][m]maskedmerge,format=yuv420p[o]" -map [o] -map 0:a -c:v libx264 -crf 18 -c:a copy "in - scrubbed.mp4"`
- Fixed-layout phone screencasts: blur the map area with crop + gblur + overlay (see the playbook). For moving map screencasts, `..\..\scrub_map.py` does map-tile detection plus OCR of addresses.
- Always check a contact sheet every 1-2 s afterwards.
