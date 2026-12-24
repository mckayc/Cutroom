# Local Tools and Setup (AI video-editing workflow)

Last updated Dec 9, 2026 by Claude. Start here if you are a new AI assistant, or if this setup has to be rebuilt. Read this file first, then `Video Editing Playbook.md` (how McKay works), then `skills-backup/` (step-by-step procedures).

## 1. What's in this folder

| Item | What it is |
|---|---|
| `Local Tools and Setup.md` | This file: software, where it lives, why we use it, how to reinstall it. |
| `Video Editing Playbook.md` | McKay's rules and preferences, channel styles, folder conventions, and lessons learned. |
| `skills-backup/` | Copies of the six Claude skills behind this workflow, as saved in McKay's Claude account on Dec 9, 2026: talking-head-edit, video-project-prep, gotechgeek-video-graphics, topdown-product-graphics, podcast-episode-edit and resolve-handoff. The live versions are in his Claude account. These copies are a backup for starting over or for another AI. |
| `_claude-toolkit/` | Scripts, fonts and libraries for editing and graphics (section 4). |
| `D:\AI\LLMs\whisper\ggml-base.en.bin` (moved 2026-12-14; all models now live in `D:\AI\LLMs`) | Speech-to-text model (whisper.cpp format) used for every transcript so far. It's a large download, so it's kept here instead of being downloaded again. |

## 2. The PC

- **OS:** Windows 11.
- **CPU:** AMD Ryzen 7 PRO 6850H (8 cores).
- **RAM:** 29 GB.
- **GPU:** AMD Radeon integrated graphics with about 3 GB of shared memory. **No NVIDIA card**, so CUDA-based AI tools won't use the GPU here. Local AI models (Whisper, vision models) run on the CPU: they work, but slowly.
- **Video drive:** `D:\0ngoing Projects Drive\Current Project Videos\`, with one folder per video named `YYYY-MM-DD - Name`.

## 3. Software installed on the PC

| Tool | Version (Dec 2026) | Used for | How the AI reaches it | Reinstall |
|---|---|---|---|---|
| **DaVinci Resolve Studio** | 21.2.1 | All editing, timelines, placing graphics, exports | Claude desktop app's DaVinci Resolve connector (run_script, get_image, get_thumbnails). Python scripts run inside Resolve. | Blackmagic Design website (Studio license) |
| **Claude desktop app** | current | Links Claude to this PC: a Linux shell over connected folders, the Resolve connector, the built-in browser | Connected folder: `Current Project Videos` | claude.ai/download |
| **RapidCut** (McKay's tool) | — | Automatic silence removal before the manual edit. It writes `<video>_rapidcut.fcpxml`, which Claude can read. | Claude reads the .fcpxml | McKay's own install |
| **FFmpeg** (Gyan full build) | 9.1 | Lossless b-roll merges, audio extraction, converting graphics (ProRes to PNG-in-MOV), privacy blurs, frame grabs | Windows: `%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe`, launched from Resolve's Python for big jobs. The Linux shell has its own ffmpeg. | `winget install Gyan.FFmpeg` |
| **Node.js + npm** | 26.14 / 11.4 | Runs HyperFrames, which renders every graphic | `render-all.bat` in each project's `graphics-src\` | `winget install OpenJS.NodeJS` |
| **HyperFrames** (npm package) | 0.10.2 (pinned) | Turns HTML/SVG/CSS + GSAP animation into video with transparency (ProRes 4444). Uses its own headless Chrome. | `npx --yes hyperframes@0.10.2 render ...` (not installed globally; npx caches it). Chrome and fonts are cached in `%USERPROFILE%\.cache\hyperframes`. | Downloads automatically on first `npx` run |
| **Python** | 3.12, 3.13, 3.14 (`py` = 3.14) | Local scripts; faster-whisper / openai-whisper if transcription moves to the PC | — | `winget install Python.Python.3.14` |
| ↳ faster-whisper, openai-whisper, torch, pillow | 1.2.1 / 20250625 / 2.11 / 12.0 | Local transcription (CPU). Not in the main pipeline yet; transcription currently runs in Claude's cloud workspace. | — | `py -m pip install faster-whisper openai-whisper pillow` |
| ↳ Whisper models | tiny to medium, distil-medium.en | Already downloaded to `%USERPROFILE%\.cache\huggingface\hub` and `%USERPROFILE%\.cache\whisper` | — | Download again automatically on first use |
| **Ollama** | installed | Not used yet. Possible future use: describing b-roll shots with a local vision model so the AI reads text instead of images. Slow on this PC because it runs on the CPU. | — | ollama.com |
| **ComfyUI** (AMD portable, CPU mode) | 0.47.0 | Local AI image generation (test stage). Model: SDXL Turbo, ~20 s per 512px image on this CPU. | `D:\AI Tools\ComfyUI_windows_portable\run_cpu.bat`, local API at `http://127.0.0.1:8188`. Its AMD PyTorch was swapped for the CPU build because the Radeon 680M isn't supported. | Official ComfyUI GitHub releases. Test results are in `D:\AI Tools\Image Generation Tests\`. |
| **AMD Amuse** | installed | Point-and-click local image generation (McKay testing) | GUI only | amuse-ai.com |
| **Blender** | 4.3–5.2 (use 5.2) | Scripted 3D renders, run without opening the window: `blender.exe -b -P script.py` | `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` | blender.org |
| **Git** | 2.55 | Not used in the video workflow | — | `winget install Git.Git` |
| **yt-dlp** | installed | Not used in the video workflow | — | `py -m pip install yt-dlp` |

## 4. `_claude-toolkit/` (scripts the AI uses)

These scripts ran in Claude's Linux cloud workspace, so paths at the top of the files are Linux paths (`/root/...`). Change them before running anywhere else.

**`edit-pipeline/transcript/`: rough cuts**
- `chunk.py`, `pieces.py`, `dedupe.py`: split the audio into speech pieces, transcribe each, and flag restarts and noise.
- `build2.py`: builds the keep-list (`keep.json`) from drops, restores and overrides.
- `stitch.py`: joins the kept audio so the whole cut can be transcribed again and checked.
- `words.sh`: word-level timestamps for a stretch of audio.
- Needs whisper.cpp (`whisper-cli`) and `D:\AI\LLMs\whisper\ggml-base.en.bin`.

**`edit-pipeline/graphics/`: helpers**
- `steady_topdown.py`: finds steady top-down shots for callouts.
- `gtg_cards.py` and the example plans: the first version of the GoTechGeek card style.

**`edit-pipeline/privacy/`: blur maps and addresses in screencasts.**

**`graphics-gotechgeek/`: current GoTechGeek style (dark, tape labels, line-art illustrations)**
- `g.py`: card types (title, float, pills, spec list, chain, callouts) and the card writer.
- `illus.py`: illustration building blocks (bracketed panel, text, rings, dimension lines).
- `nwillus.py`, `ybillus.py`, `akillus.py`: scene libraries from the nwm ONE, Yaber and Aklot videos (headphones, projectors, drums, module, ports, in-the-box grid...).
- `make_bat.py`: writes the `render-all.bat` McKay runs on the PC.
- `examples/`: real build files. `aklot_build.py` is the most complete.
- `assets/`: fonts (Barlow Condensed, JetBrains Mono) and gsap.min.js.

**`graphics-mckayc/`: McKay C cream style**
- `gen.py`: side cards, lower thirds, titles and full-screen slides with a corner window for the head.
- `podcast_cards.py`: "COMING UP" and topic/question cards for podcast episodes.
- `make_bat.py`, `examples/` (Income Report, Black Friday Experiments), `assets/` (Fraunces, Inter, gsap.min.js).

**`gtg-style-2026/`: the original style mockups and their fonts.**
- `scrub_map.py`, `verify_ocr.py`: privacy scrub for screencasts.

## 5. How the pieces fit together

1. **Prep:** FFmpeg merges b-roll (on the PC or the Linux shell). The originals go to `Delete\`.
2. **Rough cut:**
   - Audio is extracted with FFmpeg.
   - The transcript is made with Whisper in Claude's workspace, and the keep-list is built.
   - One Resolve script builds the "- Rendered" timeline with markers.
3. **Graphics:**
   - The AI writes HyperFrames projects into `<project>\graphics-src\`.
   - McKay's PC runs `render-all.bat`, which renders `<project>\graphics\`.
   - A Resolve script places the cards on V5 and V6, left unlocked.
4. **Working data:** goes in `<project>\Delete\_claude\` so nothing is lost. McKay deletes `Delete\` once the video is out.
5. **Resolve handoff:** before touching Resolve, check for 2 minutes that McKay isn't editing. Afterwards, restore his view.

## 6. What's in the cloud and not on the PC

Claude's workspace (Anthropic's servers) has whisper.cpp, Python with numpy/opencv, and a HyperFrames copy used for preview snapshots. Each session's workspace is temporary, so anything worth keeping is copied into this folder or the project's `Delete\_claude\`. A new AI can rebuild the cloud side from section 3's packages plus this toolkit.

## 7. If you start over

1. Install Resolve Studio, the Claude desktop app, FFmpeg, Node.js and Python (commands above).
2. Connect `Current Project Videos` as a folder in the Claude desktop app, and enable the DaVinci Resolve connector.
3. Point the AI at this folder: "Read `AI-OPS\docs\guides\Local Tools and Setup.md`, the Playbook and `skills-backup`."
4. Re-add the skills from `skills-backup\` to the AI's skills (for Claude, as skills in the account).

## 8. Image generation tests (Dec 9, 2026): decision

We tested HyperFrames, Blender (headless), ComfyUI with SDXL Turbo (CPU), AMD Amuse, and a Blender + ComfyUI hybrid. Results are in `D:\AI Tools\Image Generation Tests\`.

- **Decision:** keep the current HyperFrames graphics workflow. Revisit AI image generation once there's an NVIDIA card (via OCuLink).
- **Why:**
  - Text-to-image doesn't follow layout instructions.
  - On this CPU it's slow and short on RAM (SDXL needs about 15 GB).
  - Amuse can't be automated.
- **Most promising for later:**
  - Blender for scenes that are reused.
  - The hybrid: Blender sets the layout, ComfyUI repaints the surface, and Blender's cutout and highlight go back on top.
- **ComfyUI is installed but not running.** Start it with `run_cpu.bat`. With an NVIDIA card, switch to the NVIDIA portable build and move `models\` across.
