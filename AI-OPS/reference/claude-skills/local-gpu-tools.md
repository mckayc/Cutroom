---
name: "local-gpu-tools"
description: "McKay's RTX 3060 toolkit on his PC: fast GPU transcription (faster-whisper large-v3-turbo) and product cutouts (BiRefNet). Use whenever a video task needs a transcript, word timings or a cutout."
---

# Local GPU tools (McKay's PC)

Since Dec 2026 McKay's PC has an **NVIDIA RTX 3060 (12 GB)** next to the AMD iGPU (Ryzen 7 PRO 6850H, about 29 GB RAM). Heavy AI steps run there instead of the 2-core cloud workspace.

## Where things are
- Python 3.12 venv with PyTorch (CUDA 12.8), faster-whisper, transformers and the NVIDIA cuBLAS/cuDNN wheels: `C:\claude-gpu\venv`. It's on C: on purpose (multi-GB) so it stays out of the synced D: drive.
- Model cache: `D:\AI\LLMs` (faster-whisper base.en and large-v3-turbo; BiRefNet).
- Scripts: `D:\AI\AI-OPS\toolkit\gpu\`
  - `run.bat <script.py> [args]`: sets the CUDA DLL PATH and HF_HOME, then runs the script in the venv. Always go through it, or faster-whisper can't find cuDNN.
  - `transcribe.py <files...> --out <dir> [--prompt "brand words"] [--model large-v3-turbo|base.en]`: accepts wav or video (decodes with ffmpeg). Writes `<name>.json` (segments with word start/end/probability, in seconds) and `<name>.txt` (`[start-end] text`).
  - `cutout.py <image|dir ...> --out <dir> [--bg 0F141A]`: writes `<name>_cutout.png` (RGBA) and `<name>_compare.jpg` (original next to the cutout on Graphite Night). BiRefNet is pinned to revision e2bf8e44, because the model runs code from its Hugging Face repo.
- Test results and samples: `AI-OPS\docs\guides\GPU Tests\`.

## How to run
The Resolve connector's `run_script_unsafe` runs Python on Windows (Resolve must be open).
- **Short jobs** (one file, under about 4 min): `subprocess.run([G+r"\run.bat","transcribe.py",audio,"--out",outdir,"--prompt",words], capture_output=True, text=True, timeout=280, creationflags=0x08000000)`. Pass the .bat path as the first list item. `["cmd","/c",bat,...]` breaks on the spaces in the path.
- **Long jobs:** write a small .bat that calls run.bat and appends to a log. Start it with `subprocess.Popen([...], stdin=DEVNULL, creationflags=0x08000000)`, then poll the log with device_bash (`sleep` up to about 170 s per call).
- Put a video's outputs in `<project>\Delete\_claude\`.
- The first model load after a reboot takes longer (turbo about 60 s the first time, then seconds).

## Transcription (replaces whisper.cpp / pywhispercpp)
- **Speed:** about 30x realtime on the RTX 3060. 5 min of audio: base.en 9.6 s, large-v3-turbo 10.9 s.
- **Default to large-v3-turbo:** proper punctuation and sentences, model names written cleanly ("MF200").
- Always pass `--prompt` with the brand and model names, and still check names against the listing (both models heard "MS50" for "MF50").
- **Word timings** come from the `words` arrays (seconds). The same padding rules apply as before: they can run early or late by 0.1-0.5 s, so snap cuts to silences.
- The edit-pipeline scripts (chunk.py, pieces.py, dedupe.py, build2.py, stitch.py) expect whisper-cli text output. When using these JSONs, convert them, or transcribe each chunk with transcribe.py.
- **Fallback** if the GPU or Resolve isn't available: whisper.cpp in the workspace (`/root/whisper.cpp`, ggml-base.en).

## Product cutouts
- About 0.3 s per 1080p frame after the model loads (the first load is about 2 min including download).
- **Works great:** sharp frames of the product alone on any surface. The Wolfbox lineup on the metal mesh table over grass came out clean.
- **Hands:** the model removes them, along with the part of the product they cover, leaving dents. Pick frames with no hands or crop around them.
- **Fails:** motion blur and LED glare. Busy frames can pick the wrong subject (on an unboxing frame it chose the cable in his hand).
- **Picking frames:** use the motion and detail data from `index_broll.py` (low motion, high detail), then check `_compare.jpg` before using a cutout.
- **Ask him to film it:** 3-5 s of each product still on a plain surface, from two angles, for thumbnails, spec cards and comparison graphics.
- **Uses:** thumbnails (real product only, never a generated product), product + spec cards, side-by-side comparison graphics.

## Speed notes from the Dec 2026 tests
- **ffmpeg:** h264_nvenc and hevc_nvenc encode about twice as fast as libx264 veryfast (60 s of 1080p120: 10 s vs 22 s), and HEVC is about half the size.
- **Resolve exports:** the "MP4 - Quality" preset already lands on the NVIDIA H.265 encoder. A 2-min b-roll timeline exports in about 10 s.
- **HyperFrames:** **keep Chrome in software mode.** `--browser-gpu` took 4 min 34 s for one 6.5 s card, against 27-30 s in software. The default (auto) picks software, but pass `--no-browser-gpu` in render-all.bat to be sure.
- Remind him once to set Resolve's Preferences > Memory and GPU > GPU processing mode to CUDA with the RTX 3060 selected. It can't be scripted.

## Not set up yet
- Image generation (ComfyUI with SDXL or Flux) for thumbnail backgrounds: being set up. Rule: generated backgrounds only. The product is always a real cutout, and the text is our own overlay.
- Upscaling soft frames: not tested yet.