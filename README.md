# Cutroom: how it is built

Cutroom is McKay's local control panel for the AI-OPS video pipeline (YouTube channel GoTechGeek).
It is a small Python web server plus one HTML page, served at http://127.0.0.1:47865 on his PC
(Windows, RTX 3060 12 GB). It starts, stops and shows pipeline steps; the real work is done by
AI-OPS scripts in `D:\AI\AI-OPS`. Read this first, then `D:\AI\AI-OPS\AGENTS.md`.

## Rules (from McKay, always)
- Never use em dashes in anything written for McKay (UI text, docs, generated files).
- Never overwrite, rename or delete source footage. Filenames freeze after ingest.
- Scripts first, local AI (Qwen) second, cloud AI (Claude) last. Cloud only when McKay picks it.
- Flag low-confidence calls instead of guessing. Unclear things go under "Questions for McKay"; a run never stops for them.
- Never change or delete his Resolve timelines: AI work always goes on a NEW timeline (v2, v3...).
- No prices on screen or in generated graphics. Plain, simple UI words.
- Log every design change in `D:\AI\AI-OPS\docs\decisions.md` (date, why, what, evidence).

## Files
| File | What it is |
|---|---|
| `cutroom.py` | The server (standard library HTTP). Reads `cutroom.json`. Spawns AI-OPS runs, serves the API, keeps the queue. |
| `index.html` | The whole UI (one file: CSS + JS). Served fresh on every page load, so UI edits need only a browser reload. |
| `cutroom.json` | Config: port, projects root, AI-OPS path, GPU Python, hidden folders, run templates, local models (Qwen 4-bit default). |
| `queue.json` | The overnight queue. |
| `restart_cutroom.py` | Helper behind the "Restart Cutroom" button: stops the old server process, starts a new one. |
| `cutroom.log` | Server log. Per-project run output is in `<project>\_ai\logs\cutroom-run.log` and `<project>\_ai\logs\<step>.log`. |
| `Cutroom.lnk` | Start-menu shortcut (pythonw, no window). |

Server code changes need a restart: More panel > Restart Cutroom, or the runner tool `restart_cutroom`.

## How a run works
1. The UI calls `POST /api/action` (`start`, `run-step`, `queue-add`...).
2. `cutroom.py` spawns `python D:\AI\AI-OPS\scripts\aiops.py edit <project> --steps ...` (GPU venv `C:\claude-gpu\venv`).
3. `aiops.py` runs each step's script from its `PIPELINE` table, in `EDIT_STEPS` order, writing progress through `scripts/progress.py` to `<project>\_ai\progress.json` and `<project>\Edit Log.md`.
4. The UI polls `GET /api/state` and redraws.

Cutroom reads the step list from `aiops.py` `EDIT_STEPS` itself, so a new pipeline step appears and runs with the play button without editing Cutroom. To add a step: script in a playbook, then add it to `PIPELINE` and `EDIT_STEPS` (aiops.py) and `STAGES` (progress.py). Optionally add `NICE`/`STEP_WHO` labels, a goal list entry in `index.html`, `EST_BASIS` and `STEP_INSTRUCTIONS` in `cutroom.py`.

Current steps, in order: organize, publish-info, transcribe, project-plan, broll, aroll-eval, cutlist (+ self-check), graphics-plan, (graphics approval), render-graphics, broll-plan, resolve-build. Then manual: Claude review, McKay's edit, compare, lessons.

## Engines: Local AI, Claude or Muse per step
- Defaults: `D:\AI\AI-OPS\config\engines.json` (options, recommended engine shown with a star, why, Claude task, output files).
- McKay's picks: `config\engine-choices.json` (kept across project resets; "Reset engines to defaults" empties it). Code: `scripts\engines.py`.
- `aiops.run_pipeline` asks `engines.engine(step)`. For "claude" it runs `scripts\claude_step.py`: the local step first, then Claude Code headless on his PC (`claude -p`, his Claude plan, `--permission-mode acceptEdits`, tools limited to Read/Edit/Write/Glob/Grep and python/ffmpeg) reviews only that step's outputs. Outputs are backed up to `_ai\engine-backups\` and a broken JSON is restored.
- Claude Code: `C:\Users\mckay\.local\bin\claude.exe`. Cutroom checks it in preflight and `/api/engines`.
- Muse: steps set to Muse (publish-info, project-plan, cutlist, graphics-plan, broll-plan) run local first, then `scripts\muse_step.py` drops a job in `AI-OPS\inbox\muse-jobs`; Muse (McKay's agent, over SSH) reviews and writes `<job>.done.json`. Starting a run with Muse steps does not fire from Cutroom: it writes a request to `AI-OPS\inbox\muse-runs`, copies paste text, and McKay pastes it to Muse in chat; Muse starts the run through the API with `via: "muse-paste"`. 90 minute timeout per Muse step, then the local result is kept and the queue continues.

## API (server: `cutroom.py`)
GET: `/api/projects`, `/api/state?project=`, `/api/queue`, `/api/preflight`, `/api/estimate`, `/api/engines`, `/api/instructions?step=`,
`/api/resolve`, `/api/compare`, `/api/lessons`, `/api/cutlist`, `/api/graphics`, `/api/audio`, `/api/version`, `/api/export`.

POST `/api/action` with `{"action": ..., "project": ...}`. Origin must be 127.0.0.1/localhost:47865.
- Runs: `start` (steps or template), `run-step` (one step now), `queue-add`, `pause`, `stop`, `start-over` (redo-ai or fresh).
- Steps: `skip`, `reset`, `done`.
- Instructions/answers: `save-notes` (project notes), `answer`, `clear-questions`, `save-instructions` (step instruction files, backed up to `AI-OPS\logs\instruction-history\`).
- Cut review: `keep-cut`, `cut-range`. Graphics: `approve-graphics`. Lessons: `apply-lessons`.
- Resolve: `timelines`, `compare`, `carry` (b-roll/tags/graphics onto his re-edit), `raw-fresh`/`raw-open`, `aicut-fresh`/`aicut-open`, `ai-fresh`, `open-resolve`, `set-resolve-project`.
- Engines: `set-engine`, `reset-engines`. Other: `llm-load`/`llm-unload`, `open-folder`, `claude-prompt`, `restart-cutroom`.

## UI map (`index.html`)
Top bar: project picker, Resolve/Qwen/GPU pills, model select. Goal tabs: Fix the AI's cut, Full AI edit, Just prep,
Open in Resolve. Hero card (next action). Step list: status icon, label, engine dropdown or who-pill, time,
play/stop, instructions editor (each step's prompt, style settings and playbook, with the playbook's "Software" line),
menu. Side panels: Resolve (timelines, carry), Instructions for this video, Questions, Live output, Queue, More
(checks, open folder, pause, stop, reset engines, restart). Review cards: compare, lessons, cut review, graphics, checks.

## Key AI-OPS pieces Cutroom depends on
- `scripts\aiops.py` (runner), `progress.py` (edit log), `assembly.py` (A-roll order on the final timeline), `style.py` + `config\style-profile.json` (McKay's numbers: buffers 0.15/0.15 s, max pause 0.42 s, b-roll 80%, shots 5-8 s, face 1-2 s, cut.mode intent).
- `scripts\llm_server.py`: llama.cpp `llama-server` with Qwen4-35B-A3B IQ4_XS + vision, port 8080, started per step and stopped after so Resolve keeps the GPU.
- Playbooks (each has a "## Software" section Cutroom shows): video-prep, publishing, aroll-transcript (cutlist, align_words, verify_cutlist), broll-index, broll-plan (rhythm pass), project-plan, resolve-execution (resolve_build, compare_edit, carry_to_edit).
- Resolve is driven through its Python scripting API (`DaVinciResolveScript`, external scripting Local). Resolve must be open for build/compare/carry.

## Other AIs and the cloud Claude
- `D:\AI\AI-OPS\tools\aiops-runner\server.py`: MCP server (stdio, standard library) so any MCP client (Claude desktop app, Claude Code, Codex, Gemini CLI, Cursor) can check status, run/stop steps, read logs, restart Cutroom and start/stop Qwen, without a shell and without Resolve. Setup: its README. Shared inbox for AI-to-AI notes: `AI-OPS\inbox\messages.jsonl` (tools `post_message`, `read_messages`).
- The cloud Claude reaches this PC through the Claude desktop app (connected folders + local MCP servers).

## Testing
- Syntax: `python -c "import ast; ast.parse(open('cutroom.py').read())"`.
- After server changes: Restart Cutroom, open http://127.0.0.1:47865, pick a project, check the browser console for errors.
- Run one step: the play button, or runner `run_step`. Logs: `<project>\_ai\logs\<step>.log`.
- Pipeline changes: test on a real project, compare with McKay's own edit (`compare_edit.py`, `scripts\compare_aroll_words.py`), and record the numbers in decisions.md.

## Steps panel (2026-12-16)
- ↺ on a step: reset it (not started; files kept). **Reset all**: every step not started, files kept.
- **Auto** switch per step (global, `auto-steps.json`; defaults in `AUTO_DEFAULT`): Start/Continue skips steps that are
  off and goes on to the next automatic one. Exports and Publishing info: final are off by default.
- **Start over** (also in More > Start over): deletes `_ai` and `Assets` (Recycle Bin when it fits; only
  `Assets/graphics` when Assets holds his own files). Rescues first: product files from older projects' `_ai/products`
  to `Product Info`, images Organize filed in Assets back to the project folder. Keeps his notes and Destination/Style.
  Never touches A-Roll, B-Roll, Product Info, Thumbs, exports or Resolve. Preview: action start-over mode scratch-preview.
- Port 47865 (8765 is used by DeskOS).

## Review & learn (2026-12-16)
Top bar button. See `AI-OPS/learning/README.md`. Endpoints: GET /api/review?project&area, /api/review-audio,
/api/review-frame (cached in _ai/review-cache), /api/learn; actions review-save, learn-start, learn-apply, learn-test, learn-undo.
