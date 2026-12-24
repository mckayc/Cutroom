# Design decisions

Decided with McKay on 2026-12-14. Change a decision here when it changes, with the date and reason.

## Division of labor

Muse builds scripts and structure and runs prep when McKay says a project is ready.
The computer does transcription, b-roll evaluation, and detection work.
Claude does editing judgment inside Resolve from the prep files.
Goal: low cloud token use and project folders that stay useful if tools change.

## Separate b-roll clips, one index, one Resolve timeline

- Original b-roll clips stay separate. They are the source of truth.
- One `broll-index.md` and one `broll-index.json` per project, grouped by source clip.
  Never one file per clip for a human to navigate.
- Per-clip cache files may exist inside `_ai/_temp` for incremental processing and resume.
  They are regenerable and deletable.
- For scrubbing, dump all b-roll into a single Resolve timeline with markers from the index.
  No merged file, so no doubled storage and no merge failure points.
  Resolve proxies are the fix if scrubbing many clips feels slow.
- A merged file can still be generated on demand for portability. It is an export, not the workflow.

## Incremental prep

Process footage as it is filmed and offloaded, not after the last shot.
Unboxing footage gets indexed while the talking head is filmed.
Quick mode for same-day edits, deep mode overnight. Timing per mode gets measured on the test project.

## Segment-level roles

Unboxing and top-down footage is classified per segment, not per file.
Segments with speech are transcribed and marked narrated. Silent segments are pure b-roll.
One file can be both.

## Prep files live in the project

Every project gets an `_ai` folder with `project.md`, `product.md`, transcript, b-roll index,
cut list, and `summary.json`. Human-readable Markdown always has a JSON twin where precision matters.
Temp files go in `_ai/_temp` and must be regenerable.

## Folder naming and product.md

New project folders: `YYYY-MM-DD - Brand Model - ASIN`. Short, sortable, unambiguous.
Never the full Amazon title. The ASIN joins the folder to the Product Reviews sheet and Amazon links.
Renaming after editing starts breaks Resolve links, so rename at creation or record an alias in `project.md`.
Amazon facts in `product.md` always carry a date and source because prices and listings change.

## Phases

Phase 1: current-project prep. Template, transcription with cut list, b-roll index quick mode,
Resolve b-roll timeline with markers. Then product.md and folder naming.
Phase 2: backlog old projects into a searchable archive with a central catalog.
Add `_ai` sidecars in place. Do not reorganize old folders.

## Project folder convention

Decided 2026-12-14.

```text
Project Folder\
  A-Roll\       audio drives placement on the main timeline
  B-Roll\       picture drives placement, evaluated by local AI
    Pixel\
    OBS\
  Assets\       screenshots, product photos, logos, graphics
  Exports\
  _ai\          prep files and handoff package
```

- Folder means primary intent. Dual-use segments get tagged in the index, files do not move.
- One level of subfolders. Device for b-roll (Pixel, OBS), purpose for a-roll (Setup, Talking Head).
- Amazon product .md files go in `_ai/products/`, with `_ai/product.md` as the index.
  Usually one product, sometimes several. Root stays clean either way.
- Organize rules by filename: `PXL_*` to B-Roll/Pixel, OBS timestamp names
  (`YYYY-MM-DD HH-MM-SS.mkv`) to B-Roll/OBS, ASIN product .md to `_ai/products`,
  other manually named video to A-Roll, images to Assets, audio to A-Roll/Audio.
  Unknowns stay in root and get flagged. Script: `playbooks/video-prep/scripts/organize_project.py`.
  Dry-run by default, `--apply` to move, manifest written to `_ai/organize-manifest.md`.
- Filenames are frozen after ingest. Optional one-time ingest prefix to prevent collisions,
  preserving the original name. Descriptive names live in the index and in Resolve clip
  names, markers, and subclips, never by renaming files after evaluation.

## Transcription and VAD

Decided 2026-12-14.

- Shared GPU Python: `C:\claude-gpu\venv\Scripts\python.exe`, model cache `D:\AI\LLMs` (moved from C: on 2026-12-14).
  Every AI uses these paths from `config/ai-ops.json`. Do not create per-AI environments.
- Whisper engine is faster-whisper on the RTX 3060. Model: large-v3-turbo, chosen
  2026-12-14 as the most accurate. Speed cost is negligible on the 3060.
- Model files live as plain files at `D:\AI\LLMs\whisper\faster-whisper-large-v3-turbo`.
  The HF hub cache (now `D:\AI\LLMs\hub`) has broken symlinks from another account;
  scripts prefer the plain-files path.
- First test 2026-12-14: 9 a-roll files, 23.5 minutes of audio, about 70 seconds of
  processing plus 21 seconds model load. Review.mkv: 346 words, 5 banana markers.
- Silero VAD 6.3 in ONNX mode runs before Whisper. Installed 2026-12-14 and verified.
- One JSON per a-roll file combines speech segments, derived silences, and word timestamps.
  Per-file transcripts live in `_ai/transcripts/` mirroring subfolders, with one combined
  `_ai/aroll-transcript.md` and manifest JSON generated from them.
- Initial prompt for Whisper includes product and brand names from `product.md`.
- ffmpeg still needs a shared path reachable by every AI. It is not on the SSH account PATH.

## Incremental prep and index regeneration

Decided 2026-12-14.

- Cache key per clip: file hash plus model, prompt version, and mode.
- Unchanged clips are skipped. New clips are processed. Changed clips are reprocessed.
  Moved or renamed clips are recognized by hash and their path updated.
- Combined indexes are regenerated from all cache entries on every run, never blindly appended.
  Deleted clips drop out and get noted in the summary.
- Applies to b-roll index and a-roll transcripts alike.

## Claude integration and editing rules

Decided with McKay 2026-12-14, written by Claude.

- AI-OPS is the single source of truth for editing rules, prep steps, and file formats. Claude's
  skills become short pointers to AGENTS.md plus the matching playbook. Older skill text is kept for
  reference in `AI-OPS\toolkit\skills\`.
- Pauses and banana handling follow Claude's talking-head-edit skill (McKay's own re-edits):
  silences of 0.30 s or more removed, 0.12 s head and 0.14 s tail kept, banana sections held full
  length and muted with a blue marker.
- Redundancy is flag-only. On the Webcams video McKay kept 2 of 3 flagged restatements.
- cutlist.py v2 (2026-12-14): pause rule above, banana holds, redundancy flag-only, and every LLM
  cut boundary snapped to the quietest 10 ms frame in the real audio. Reason: on 2026-12-13, cuts
  built from raw large-v3-turbo word times landed inside words at 49 of 108 boundaries in one video.
  v1 kept as `cutlist.py.v1.bak`.
- render_graphics.py (2026-12-14): graphics with no anchor quote are rendered as `unplaced_*` and
  listed for McKay instead of anchoring at 0 s. End card falls back to the first 4 graphic headlines
  when no fact is marked end-card candidate. New `--format mov` writes PNG-in-MOV. v1 kept as `.v1.bak`.
- Graphics and name tags are video files, never stills: Resolve's API fixes stills at 150 frames.
- Graphics format test 2026-12-14 (`AI-OPS\docs\guides\Graphics Format Test`, Resolve project
  "Graphics Format Test"): WebM (VP9, Resolve reads it as premultiplied alpha) vs PNG-in-MOV
  (straight alpha). Both import with transparency. The soft backdrop renders differently. McKay decides.
- Claude's proven scripts copied into `scripts/claude/` (cut refine and leak fix, b-roll planner and
  placer, name tags, privacy blur, transcribe, cutout). The AI-OPS copy is the master from now on.
  (Superseded 2026-12-14: no local copies; every agent runs from D:.)
- Resolve MCP for local AI: samuelgursky/davinci-resolve-mcp in `C:\local-ai\davinci-resolve-mcp\`.

## 2026-12-14: Qwen cuts, Claude reviews; one build script; learning loop
- Qwen makes the full cut list locally. `verify_cutlist.py` then self-checks it (stitch, transcribe,
  diff, fix clipped or leaked words, 2 rounds) and appends a Self-check section to cut-list.md.
  Claude reviews only cut-list.md (removals, flags, self-check) and logs every change.
- Graphics are PNG-in-MOV (straight alpha). WebM was rejected after the format test (dark backdrop
  from premultiplied VP9). `render_graphics.py --format mov` is the default.
- New `broll-plan` playbook: Qwen proposes shots from the text index, fixed rules enforce timing.
- New `resolve_build.py`: one script builds the whole timeline (track standard, linked A-roll,
  muted banana holds, b-roll plus name tags, graphics, markers) and writes build-manifest.json.
- New `compare_edit.py`: diffs McKay's finished timeline against the manifest into edit-diff.md,
  so rule changes come from his real edits.
- New `scripts/progress.py` and `_ai/progress.md`: every aiops step logs start, finish, time and
  outputs, so an edit can be resumed from where it stopped.
- Name-tag fonts copied into `style/fonts-ttf`; `scripts/claude/graphics/name_tags.py` now reads them there.
- (Superseded: no local copies.) Changed scripts: (playbooks/aroll-transcript,
  broll-plan, resolve-execution, video-prep, scripts/aiops.py, scripts/progress.py).

## 2026-12-14: Edit log in the project folder, one edit command, b-roll library plan
- The human log is now "Edit Log.md" in each project folder root (machine copy stays in _ai/progress.json).
  Each row shows who ran it, e.g. "local AI via Muse", from `--agent` or env AIOPS_AGENT.
- `aiops.py edit <project> --agent NAME [--go] [--from STAGE]` runs organize, transcribe, broll,
  aroll-eval, cutlist (+ self-check), graphics-plan, render-graphics, broll-plan, resolve-build in a
  fixed order, stops at the first failure, and logs result numbers for comparing runs.
  In test runs graphics approval is logged as skipped. Only one run at a time (one GPU, port 8080, one Resolve).
- Agent review notes go in _ai/agent-report.md (any agent), so runs can be compared.
- B-roll library (planned, not built): central SQLite catalog in AI-OPS/library keyed by file fingerprint,
  paths stored relative to the project, a projects table holds the current root (D: or NAS, UNC path).
  Archive moves whole project folders unchanged (no trimming). Reused clips are copied whole into the new
  project. No b-roll indexing for the library now; a later overnight script will handle older projects.

## 2026-12-14: All models live in D:\AI\LLMs
McKay's rule: every model any agent uses lives under `D:\AI\LLMs`. Code stays where it is (venv on C:, ComfyUI in D:\AI Tools).
- `hub\` = Hugging Face cache (HF_HOME=D:\AI\LLMs): Qwen GGUF (Unsloth), faster-whisper base.en and turbo, BiRefNet, SDXL base.
- `whisper\faster-whisper-large-v3-turbo` (plain files, works for the SSH account) and `whisper\ggml-base.en.bin` (whisper.cpp fallback).
- `vision\yolov8x-worldv2.pt` and `vision\clip\ViT-B-32.pt` (privacy blur; scripts set ultralytics weights_dir to D:\AI\LLMs\vision).
- `comfyui\checkpoints\` (SDXL Turbo); ComfyUI finds it through extra_model_paths.yaml.
- `gguf\` = llama.cpp models.
New models go there too; never into a venv, a project folder or AI-OPS.

## 2026-12-14: Token tracking in the edit log
- Every local-LLM call records its usage (prompt and completion tokens) to _ai/llm-usage.jsonl; aiops.py sums it per step.
  Edit Log.md shows local AI tokens per step, a running total, and a Tokens line at the top.
- Agents report their own token use with `aiops.py log <project> tokens <total> --by NAME` (agent-reported, never guessed).

## 2026-12-14: Naming rule for organize (McKay)
A file McKay named himself has him talking and goes to A-Roll (numbers like 1.mkv count, high confidence).
Camera or app default names (PXL_, OBS timestamps, Samsung, GoPro, DJI, IMG_/VID_, screen recordings) go to
B-Roll/<source>. A-roll files are cut and joined in natural name order (1, 2, ... 10, then letters).

## 2026-12-14: One copy of AI-OPS, and unclear things become questions
- Every agent (Claude, Muse, Unsloth) runs the scripts from D:\AI\AI-OPS.
  Local build copies are retired, so the same command gives the same result from any agent.
- The edit run never pauses for unclear calls (low-confidence organize moves, A-roll order). It records the
  assumption under "Questions for McKay" in Edit Log.md and continues; McKay answers at the final step.

## 2026-12-14: AI-OPS lives in D:\AI\AI-OPS
Moved out of the synced projects drive. The old AI Resources folder is merged in: _claude-toolkit is now
`toolkit\`, the guides are `docs\guides\`. skills-backup, GPU Tests and Graphics Format Test were deleted
(McKay approved). Projects stay in D:\0ngoing Projects Drive\Current Project Videos. Cutroom (the control
room web app) is in D:\AI\Cutroom.

## 2026-12-14: Cutroom is the control room; instructions become a plan
- Cutroom (D:\AI\Cutroom, Start menu) starts and watches runs as McKay's account; AI agents do not
  kick off runs. Queue, checks before start, time estimates learned from past runs, cut list review
  with audio, graphics approval, answers, per-project instructions, Open in Resolve, model choice.
- New step project-plan (after transcribe): local Qwen turns instructions and answers into
  _ai/project-plan.json. scripts/assembly.py is the one place that decides the timeline order
  (A-roll order, banana fills), used by broll-plan and resolve-build.
- Cloud AI (Claude) is used only when McKay pastes a prompt from Cutroom (review, compare, export,
  log inspection). The run itself uses zero cloud tokens.
- resolve_build starts Resolve if it is closed.

## 2026-12-14: Self-check no longer cuts real words
verify_cutlist.py treated kept words whose Whisper timing sat just outside a keep range as leaked audio
and cut them ("but", "power", "mini PC", "the main"...). Now a heard extra word is only cut if it lies
inside a range the cut list removed on purpose; otherwise it is put back. Found in the Unsloth review.

## 2026-12-14: Training loop: raw timeline, fresh builds, compare
- Template "Transcribe only, I edit" (organize, transcribe, project-plan) + Cutroom "Fresh raw timeline"
  (raw_build.py: every A-roll file full length in McKay's order, banana fills split in, b-roll in a bin).
- "AI proposal only" template makes the AI's cut list, b-roll plan and graphics without building.
- Fresh builds (raw or AI) are versioned (v2, v3); nothing is renamed or deleted.
- compare_edit.py (rewritten) reads McKay's edited timeline and writes _ai/compare/<timeline>.json/.md:
  word-level agreement with the AI cut list, agreement per AI cut reason, padding and pauses, face-on-screen
  percent and b-roll shot stats vs the AI plan, graphics kept/deleted/moved/added. Next: a style profile
  learned from these numbers (part 4).

## 2026-12-14: Cut list rules from McKay's Air Dusters edit (measured, not guessed)
Scored with scripts/eval_cut.py against his edited timeline (_ai/compare/Air Dusters - A-roll cut.json).
- Padding: he leaves 0.15 s before and 0.16 s after words; pauses p90 0.24 s, max 0.42 s. The AI left 0.0 s
  before (clipped starts), 0.34 s after and pauses up to 0.94 s. cutlist.finalize() now applies head_pad,
  tail_pad and max_pause from the style profile to every kept piece (never reaching into a cut word).
  Result: AI 0.15 / 0.16 / max 0.42, matching him.
- Repeats: deterministic first-take detector (find_repeats). Auto-cut only the kinds he cut 33 of 36 times
  (immediate repeats, 3+ word repeats not joined by "or"/"and"); 2-word repeats with words between are
  flagged (he cut only 4 of 13, often parallel phrasing).
- LLM cuts: two passes with fixed seeds; only cuts both passes agree on are applied, the rest are flagged.
  Same result on every rerun and for every agent. A restart cut that covers both takes is trimmed to keep
  the last take.
- Sentence-start And/So/But: he cut 14 of 34, so no rule; they stay as they are.
- Timeline gaps: resolve_build placed pieces with independent rounding (1-frame gaps/overlaps; Resolve drops
  overlapping clips). Record frames and source lengths now come from the same frame math.
Word agreement is unchanged (1915 vs 1916 of 2123 words); the remaining differences are mostly judgment
calls (asides, starters) the 1-bit model cannot make reliably. Next: test the 4-bit model with eval_cut.py.

## 2026-12-14: 4-bit Qwen (IQ4_XS) is the default
Scored against McKay's Air Dusters edit (words of 2123 that match his edit / AI cut but he kept / he cut but AI kept):
- 4-bit, old rules (his run): 1916 / 34 / 173
- 1-bit, new rules: 1915 / 44 / 164
- 4-bit, new rules: 1954 / 32 / 137 (best). Cut list for 17 min of A-roll: about 12 min.
Default model set in config/ai-ops.json (local_llm.model_gguf) and Cutroom. 1-bit stays selectable.

## 2026-12-14 Repeat detector keeps the take it chose (Jump Starters)
- Problem: on Jump Starters the repeat pass cut the first "get a general idea", then the LLM "restart" cut removed the second take too, so the phrase vanished.
- Fix (cutlist.py): repeats of 4+ words are always auto-cut, and the words of the take a repeat keeps are protected. Any LLM cut that touches them becomes a flag instead.
- Result: 268.2 s to 272.1 s kept, 23 to 29 flags. Timeline "Jump Starters - What to Know - A-roll cut v2".

## 2026-12-14 Cut edges on real silence, swallowed repeats (Jump Starters, McKay: "It is bad")
Found by re-transcribing the stitched cut and measuring audio level at every edge:
- 26 of 70 edges sat inside speech. finalize() re-placed edges from Whisper word times (drift 0.1-0.5 s) after snapping, undoing it. Added refine_edges() (edges move to 40 ms+ silence: starts earlier, ends later, max 0.3 s) and final_edges() after the self-check. Result: 6 of 66 edges in speech.
- Whisper swallowed whole repeated phrases into one stretched word ("is" over 2.4 s). Added recover_hidden(): words of 1 s or more that are mostly speech get a CPU re-transcribe of a short window, and the words are spliced back in.
- An LLM retake cut that removed the later copy is moved to the earlier copy (keep the last take).
- Tried bounding edges by Whisper word times: worse (clipped words again). Reverted. Remaining known issue: single leaked words where takes run together with no gap.
- Timeline: "A-roll cut v3" (4:30). v1 and v2 are superseded.

## 2026-12-14 Silero VAD now places cut edges (McKay asked)
- Before: Silero ran only in transcribe (min silence 300 ms) for the rough silence pass. Every cut edge after that came from Whisper word times plus a loudness threshold.
- Now: cutlist.load_vad() gives Silero speech probability per 10 ms. refine_edges() only lands an edge where Silero says no speech AND the level is low.
- Measured on v3: Silero hears speech at 28 of 66 edges; with Silero placement, 19. The rest are joins where McKay restarts with no pause at all (nearest gap 0.3-1.8 s away). No VAD can fix those; they need exact word boundaries (forced alignment, e.g. wav2vec2 CTC), pending McKay's OK for the model download.

## 2026-12-14 Forced alignment added to the cut step (McKay approved the model download)
- align_words.py: wav2vec2-base-960h (D:\AI\LLMs, about 360 MB) + CTC Viterbi gives every word an exact start/end (about 20 ms). CPU, about 90 s for 9 min of A-roll. Saved to _ai/aligned/<stem>.json (not in transcripts/, so nothing globs it as a transcript).
- cutlist: recover_hidden -> align -> cut rules on aligned times. refine_edges uses Silero + level, and never moves an edge into a neighbouring or kept aligned word.
- verify_cutlist (self-check) was the step undoing cuts: it compared against unaligned Whisper times and "restored" about 30 first takes. It now uses the aligned words and never restores into a deliberate removal.
- Jump Starters v4: 0 of 106 edges inside a word (v1-v3: 20-26). 4:10, 53 clips. 3 repeats/restarts left, yellow-marked (LLM decisions, not timing).

## 2026-12-15 Step instructions editable in Cutroom (McKay asked)
- Every step row in Cutroom has a 📄 button: a full-size editor with tabs for that step's files: "Local AI prompt" (what Qwen is told), "Style settings" (config/style-profile.json) and "How the step works" (the playbook).
- The six local-AI prompts moved out of the scripts into playbooks/<pb>/prompts/<step>.md (cutlist, aroll-eval, broll, broll-plan, project-plan, graphics-plan). The text is identical, so results don't change until someone edits it. Each script falls back to its built-in text if the file is missing. An edited prompt adds a short hash to PROMPT_VERSION, so cached results made with the old prompt are redone.
- Saving keeps the previous version in logs/instruction-history/, logs the change in logs/instruction-changes.md, rejects invalid JSON, and refuses if the file changed on disk since it was opened.
- Old prompts/false-starts.md and broll-segment.md were never read by any script; left in place, not shown in Cutroom.

## 2026-12-15 Every playbook lists the software each step uses (McKay asked)
- New "## Software" section in all 10 playbooks, one bullet per Cutroom step: `- **step-key** (name): software`. It names the script, the programs (ffmpeg, HyperFrames, DaVinci Resolve scripting API), the models (Qwen4 IQ4_XS on llama-server, faster-whisper large-v3-turbo, Silero VAD, wav2vec2), and where it runs (GPU, CPU, local, cloud).
- Cutroom reads that bullet and shows it as "Software used" at the top of each step's instructions. The playbook is the only place it is written, so it can't drift.
- Not added to the Local AI prompt files: those are sent to Qwen word for word, and a software list there would only change its answers.
- Fixed a stale reference in aroll-transcript/PLAYBOOK.md (prompts/false-starts.md -> prompts/cutlist.md).
- When a step's software changes, update its Software bullet in the same change.

## 2026-12-15 Cut list rebuilt audio-first (McKay: "cuts too close to speech, not consistent")
- Measured on v4: buffer before sound 0.00-0.37 s, after 0.00-0.43 s, 45 edges under 0.1 s. Cause: five steps each moved cut points (word-time padding, snapping, Silero/level refine, self-check add/remove, final edge pass).
- New structure in cutlist.py, one place sets times:
  1. Audio only: audio_islands() = Silero VAD speech, trimmed/extended to the -45 dB level. Every island gets head_pad 0.15 s before, tail_pad 0.25 s after (McKay chose these). Pauses longer than 0.40 s shrink to 0.40 s.
  2. Text only picks word ranges to remove (repeat rules + two-pass Qwen). Qwen sees "-- pause Xs --" lines. It never sets times. Prompt updated to say so.
  3. cut_span(): removal next to a pause cuts inside the pause (full buffers kept); no pause = exact aligned word boundary + green "Tight join" marker.
  4. Self-check is report-only (--report-only): yellow "Self-check" markers, no edits.
- Removed from the flow: finalize(), refine_edges(), final_edges(), snap() for cuts (functions left in the file, unused). merge_gap/max_pause no longer used.
- Also fixed: the 20 s safety limit now measures removed speech, not the cut (it blocked takes after a long pause); keep-last-take trim now catches a repeat that starts inside the cut ("One feature that's one | feature").
- LLM answers are cached in _ai/cache/cutlist-llm-*.json (same words + prompt + seed), so re-running after a timing change takes ~2 min instead of ~7.
- Jump Starters v5: 4:17, 43 clips. Buffers: median 0.15 / 0.25 s, 90% of edges exactly that; the rest are 13 tight joins (green markers). Stitched-audio transcript reads clean except two repeats Qwen was unsure about (yellow) and "you have to, they don't".
- Python move to D:\AI\python: McKay said not now (D:\AI is not synced, so it is possible later).

## 2026-12-15 Lessons from McKay's edit of Jump Starters AI v5 (applied: 2 of 4)
- Compared his edited v5 (40 clips, 4:10) with AI v5 (43 clips, 4:17) word by word on the aligned transcript; his timeline saved to _ai/check/his_edits.json.
- Timing: he trimmed ~0.1 s off most tails. His median after speech 0.14 s (his Dec 11 Rendered edit: 0.14 s); before speech 0.15 s. Pauses he leaves inside clips: median 0.27, p90 0.40, max 0.56 s.
- Applied (McKay approved):
  1. cut.tail_pad 0.25 -> 0.15.
  2. Repeat rule slides a match left when both takes start with the same word ("up | until not too long ago up | until"), so the kept take keeps "Up".
  Also: pauses up to cut.max_pause (0.42) stay whole, longer ones cut to tail+head. Without this, the 0.30 s total buffer split 26 more pauses than McKay does.
- Not applied (McKay did not pick them): auto-cut of back-to-back two-word doubles ("they often, they often", "the main, the main", which he cut, both flagged yellow); prompt line for short abandoned starts ("you have to, they don't").
- Re-run with cached Qwen answers: 4:14, 43 clips; 57 of 85 AI cut points within 0.05 s of his (median 0.017 s). Remaining word differences: the two unapplied items, "Now" (one-off), and two one-word slips at tight joins (green markers).

## 2026-12-15 B-roll rhythm rules (McKay, after his final Jump Starters edit)
- Rules: hide every A-roll cut with b-roll; ~80% b-roll / 20% A-roll; 5-8 s b-roll then 1-2 s A-roll; never the same thing for long.
- Exceptions (McKay's answers): A-roll may stay longer under a graphic (face + graphic is fine), for opinions and verdicts, and for setup A-roll (him demonstrating on camera, product setup/unboxing A-roll, screencasts). Disclosure, jokes and the last line no longer get automatic face time.
- His edits vs Claude's placement: he fixed the 2 visible jump cuts (0:04 by sliding b-roll under the title, 0:17); the 3 cuts left showing are under graphics. Swapped 3 shots, re-timed 6. b-roll 72-75%, shots median 4.9 s, A-roll runs median 1.5 s outside graphics.
- Code: broll_plan.py rhythm() pass + style-profile broll keys (coverage 80, min_shot 5, max_shot 8, aroll_min 1, aroll_max 2, aroll_target 1.5, min_cover_shot 2.5, cover_cuts). Prompt: face only for opinions/verdicts. PROMPT_VERSION broll-plan-v2-rhythm.

## 2026-12-15 Cut list: intent mode is the default (McKay: "have AI be smart about the intent of what I'm trying to say")
- eGPU comparison (AI build vs McKay's edit) showed the misses were about meaning, not timing (timing now matches: 0.15/0.14 s). Missed: mic check at the start, a 13-word retake, abandoned starts, "really there's really there's"; wrongly cut: two full sentences never repeated.
- New pass 2 (cutlist.py intent_cuts, prompt prompts/cutlist-intent.md): Qwen reads ~200-word sections split at the longest pause, works out what he means and returns the word ranges of the clean version (can only choose his words). Two passes must agree per word; disagreements become yellow flags. Guardrails: a full sentence (6+ words) not said again within 60 words is flagged, not cut, unless it is a mic check before the first real sentence; one decision never removes over 20 s. Deterministic exact-repeat cuts stay, without the "protect the kept take" rule in intent mode. cut.mode = "rules" switches back to the old word-list prompt.
- Smoke test on eGPU (cache warm afterwards): words McKay cut that the AI kept 75 -> 63 (28 of those = all of 2.mkv, his content choice; 5 = banana placeholders); words the AI cut that he kept 23 -> 11 (mostly which copy of a doubled word). Mic check, the long retake, the abandoned starts and both full sentences now match him. Left: small lead-ins in the insert clips ("Alright, so", "Okay, hang on", "and one thing I do want to point out is").
- The eGPU project files were restored after the test (backup and test result in _ai/before-intent-test/), so its cut list still matches the timeline he edited. Its Edit Log shows the test run of the cut step.
- Next refinement idea: few-shot examples from his real edits in the intent prompt.

## 2026-12-15 New step: Publishing info (right after Organize) + play/stop per step in Cutroom
- McKay: a step that gives direction from the start and can be re-run any time. playbooks/publishing (publish_info.py, prompts/publish-info.md, PLAYBOOK.md). Writes "Publishing Info.md" in the project folder: SEO description in his voice (chapters when the A-roll script exists: edited-timeline times from the cut list, else raw transcript), 8 titles, 8 thumbnail texts, keywords, hashtags, Amazon links from ASINs, a disclosure line to fill in, "Check before publishing". Outline + hook ideas only while there is no A-roll; once A-roll exists an existing Outline section is kept verbatim and none is added. "## My notes" is always kept. Old versions in _ai/publishing/.
- Guardrails in Python: chapter times must be block times we gave Qwen (first 0:00); any sentence or list item that mentions a price/discount/deal is dropped; no em dashes. Before filming the description is labelled a draft.
- Wired in: aiops PIPELINE + EDIT_STEPS (after organize), progress STAGES, Cutroom STEP_CMDS/estimate/instructions/templates/goals; reset with the plan (notes/answers) and when the cut list is edited, so Continue refreshes it.
- Cutroom: every pipeline step has ▶ (run just this step now) and, while it runs, ■ (stop).
- Tested: eGPU (3 products, cut list: 9 chapters, sensible titles, caught "NookBox M7" vs "NucBox M7"); Rotary Tool (no A-roll: draft description, outline with 4 hooks; re-run kept history; price fragments removed). ~100-120 s each.

## 2026-12-15 AI-OPS runner MCP server (McKay chose option 1)
- Problem: the cloud Claude could only run Windows commands through the DaVinci Resolve MCP server, so Resolve had to be open even for non-Resolve work (Cutroom restarts, steps).
- tools/aiops-runner/server.py: MCP over stdio, standard library only, any MCP client can use it (Claude desktop/cloud, Claude Code, Codex, Gemini CLI, Cursor, Cline). Fixed tools only, no shell; projects must be under the projects root. Shared inbox (AI-OPS/inbox/messages.jsonl) so AIs can leave each other messages. Setup in tools/aiops-runner/README.md.
- Also: Cutroom reads its step list from aiops EDIT_STEPS (new steps run with play without Cutroom edits) and has a Restart Cutroom button.

## 2026-12-15 Local or Claude per step (McKay) + carry/compare steps
- config/engines.json: for every step that can run either way (publish-info, project-plan, broll, aroll-eval, cutlist, graphics-plan, broll-plan): options, the recommended engine (Cutroom shows a star) and why. Recommended: Claude only for graphics-plan (taste + fact checks, small input); everything else local (free, tested, or too big for Claude). McKay's picks: config/engine-choices.json; they survive project resets; Cutroom "Reset engines to defaults" clears them.
- "Claude" = scripts/claude_step.py: the local step runs first (so formats/files exist), then Claude Code on his PC (claude -p, his Claude plan, permission-mode acceptEdits, tools limited to Read/Edit/Write/Glob/Grep and python/ffmpeg commands, --add-dir AI-OPS) reviews and improves only that step's output files, listing CHANGES. Outputs are backed up to _ai/engine-backups/ first; a JSON Claude leaves unreadable is restored. aiops.run_pipeline routes by engines.engine(step).
- Claude Code was already installed (2.1.332, ~/.local/bin). Test: publish-info on Rotary Tool with Claude: local 97 s + Claude 52 s; Claude fixed a truncated product line, dropped a title that hinted at price, and found a 38 vs 44 accessory-count conflict in the listing.
- Cutroom: engine dropdown per step (star = recommended, tooltip says why), hero text says which steps use the Claude plan, preflight checks Claude Code.
- New: carry_to_edit.py + Cutroom Resolve panel "Carry b-roll to my edit" (the remap Claude did by hand on Air Dusters and Jump Starters). compare_edit.py now uses aligned words and reports visible jump cuts. Not yet live-tested in Resolve (the Resolve connector could not reach Resolve this afternoon).

## 2026-12-15 Video style picker in Cutroom (McKay)
- Why: McKay edits two kinds of videos (GoTechGeek reviews and McKay C) and wants to say per project which style it is.
- What: Cutroom top bar has a "Style" dropdown right after the project picker: GoTechGeek (default) or McKay C. Saved per project in <project>/_ai/video-style.json ({"style": ...}); no file means GoTechGeek. Server: cutroom.py video_style(), state field video_style, action set-video-style (also notes it in the edit log).
- Not yet: no pipeline step reads the style. Steps that should differ per style (cutlist, graphics, b-roll) can read _ai/video-style.json.

## 2026-12-18 Scripts stop choosing b-roll; cut-list test says the local AI is not ready to cut alone (McKay: "remove scripts that are dictating things")
- Why: on Fitpolo the AI chose 5 of 38 b-roll shots (34 s); the rhythm pass chose 33 (172 s) by catalog order. Cause: b-roll index segments are short (median 3 s, 77 of 113 under 5 s), the plan needed one 5-8 s shot per line, so most AI picks could not be placed and the filler took over.
- Split used: scripts measure and do mechanical work (silence, word times, buffers, timeline maths, Resolve, rendering, checking AI answers). The AI makes editing choices. A check leaves a note or moves to the AI's next choice; it never picks for the AI.
- B-roll (broll_plan.py, style broll.mode = "slots", default; "rhythm" = old way, prompt kept as prompts/broll-plan-rhythm.md): the script lays out slots (1-2 s face, then up to 8 s b-roll, edges on cuts, short covers over jump cuts on Setup / Mic Test, his demo and graphics windows left alone, no face flash under 0.8 s). The AI (prompts/broll-plan.md, his rules still appended) lists 2-3 segments per slot in order; they play back to back. Used up: the AI's next choice, then the rest of the AI's own first clip (labeled filler), else A-roll. NO SCREEN on slots where the camera shows the phone; banana slots get the words around the marker and never face. broll-plan.md shows "Who chose the shots".
- Result Fitpolo (same cut list base): AI-chosen b-roll 34 s -> 128 s (85 first choice + 43 second), filler 173 s -> 31 s (and only from the AI's own clip), Review section b-roll 143 s -> 135 s of 199 s, visible jump cuts outside his demos 8 -> 4 (3 slots with no free footage), face flashes under 0.9 s 3 -> 0. Total b-roll 207 s -> 159 s (fewer Setup cut covers needed).
- Cut list (cutlist.py, style cut.ai_owns): built and tested, then switched OFF (false). With the repeat/restart rules and the single-word / full-sentence guards removed, local Qwen kept clear stutters ("sure sure", "with with", "you can use you can use you can use", "I have already downloaded" twice), cut single words mid-sentence ("it" takes about two hours, "Come" to settings, "race" to wake) and cut BOTH copies of "This is a sponsored video" (Claude's review did not restore it). It did correctly keep lists ("you want to track that data, you want to track steps") and more of "pew pew". cut.ai_owns = true turns it back on.
- Backups: *.v-aiowns.bak next to cutlist.py, broll_plan.py, style-profile.json; Fitpolo's morning outputs in _ai/engine-backups/before-ai-owns-20261218/.
- Noted: config/engine-choices.json has cutlist = claude, so every cut run ends with a Claude Code review (2-3 min); run-to-run timeline length moves ~2 s from that.
- Next: cut prompt + rules cleanup with real examples from his edits (learning/examples/cuts.jsonl is empty); b-roll rules list (56, one duplicated, many about timing the AI does not control).

## 2026-12-18 Cut prompt rewritten; the AI decides cuts again (McKay asked for prompt changes)
- Why: the old intent prompt plus 28 added rules (all added within a day, several contradicting: "combine attempts into one clean sentence" vs "never remove complete sentences"; banana called an A-roll marker). No examples (learning/examples/cuts.jsonl empty). The answer format (list of KEEP ranges) let the model drop words silently by getting a range edge wrong.
- New prompts/cutlist-intent.md: 14 rules in two lists (what he cuts / what he keeps) drawn from his measured edits (talking-head-edit skill, Air Dusters, Jump Starters notes), plus 7 short worked examples, most from his edits of other videos (Fitpolo marks were NOT used as examples; they are the test). The AI now lists only what to CUT plus "unsure" (cutlist.py reads both formats; cache key r3). Old prompt: cutlist-intent.md.v-before-rewrite.bak.
- His 28 rules: switched off, not deleted (on: false, off_note); visible in Cutroom and can be switched back on. Backup config/directions.json.v-before-cut-rewrite.bak. Prompt sent: ~3.9k chars, was ~6k.
- cut.ai_owns = true again, with one measured script rule: a phrase said again IMMEDIATELY (nothing between, not a 3x sound effect) loses its first copy (he cut 33 of 36 on Air Dusters). Repeats with words between (lists) stay with the AI.
- Sponsor disclosure guard (legal, the only check that may undo a cut): if every copy of "sponsor..." would be cut, the sentence around the last copy stays, with a note.
- Score on McKay's 24 Fitpolo review marks (learn_test scoring code), after the Claude review step: this morning 16/24; new prompt, AI decides 19/24; + immediate-repeat rule 20/24 (local only, before Claude: 11 -> 16). Disclosure kept once. Still wrong: "this one actually works." (he cut it), "This one, this smartwatch" (short restart; the short-restart script used to catch it), "I I always like it when manufacturers..." (marked keep), "...and then some there are" (partial).
- Caveats: one video, 24 marks, and three versions were scored against the same marks. Correction to the earlier entry today: most stutters listed there came back during the Claude review step, not from the local AI; the local AI alone left 4 doubles.
- Also found: word alignment can put a word before a pause it belongs after ("this | 1.8 s | is a sponsored video"), which leads the AI to cut it.

## 2026-12-18 Muse as a third engine, paste-to-start (McKay)
- Why: McKay wants overnight runs with Muse (his agent) reviewing judgment steps, but the initial firing off must be manual, from chat. After that it must be automated, with no overnight messages and one morning report.
- Engines: config/engines.json gains a "muse" option plus muse_task on publish-info, project-plan, cutlist, graphics-plan, broll-plan. Broll and aroll-eval stay local/Claude (frame heavy, local vision is free). aiops.run_pipeline routes muse to scripts/muse_step.py, same shape as claude_step.py: local step first, outputs backed up to _ai/engine-backups/, broken JSON restored.
- muse_step.py drops a job in inbox/muse-jobs and waits up to 90 minutes for <job>.done.json. Muse picks it up over SSH, reviews only the listed outputs, writes changes back. Timeout keeps the local result, writes a timeout marker, and returns success so the overnight queue never stalls. No Muse binary on the PC and no new plan: Muse the agent runs on McKay's Muse plan and brings memory of his rules and the deal behind the video.
- Cutroom: Start, Add to queue, and step play buttons check for Muse steps. If any are included, nothing fires. Cutroom writes a request to inbox/muse-runs, copies paste text to the clipboard, and shows it in a modal. McKay pastes it to Muse in chat; Muse verifies the run ID against the request file, then starts the run through the API with via="muse-paste" so steps still spawn as mckay in his session. Preflight and hero text explain the paste step; engine dropdown and legend gain Muse (teal).
- Muse side: watcher hook polls every 2 minutes but only checks a local arm file unless a run was started from a paste, so no SSH traffic when idle. Armed, it lists inbox/muse-jobs over SSH (touching heartbeat.txt) and wakes Muse only when a job waits. Morning report about 5:40am, silent when no run happened.
- Tested: muse_step.py locally (done, timeout, broken JSON restore). Patch applied with backups (*.v-muse-engine.bak), syntax ok, Cutroom restarted, /api/engines shows muse on the five steps. Paste gate tested with run-step on Fitpolo: returned paste text and run ID, started nothing, engine restored to Claude after. Watcher dry-run: silent unarmed, woke with the right job id armed with a fake job, heartbeat touched, fake job and arm file cleaned up.
- Installer: D:\AI\Cutroom\patch_muse_engine.py (idempotent, all-or-nothing per file). Runbook on Muse's side: workspace/cutroom/MUSE-ENGINE.md.
- Not yet: a full overnight run with a real Muse review job.


## 2026-12-18 Cut list instructions audit, A+B+C installed (McKay approved)
- Why: Fitpolo run 20261218-1610 left 79 flags in the timeline. Audit found directions.json settings had cutlist.when_unsure = "keep", overriding the documented default "cut" (2026-12-17: cut it and leave a marker), so cutlist.py ran BOLD=False and every unsure item stayed. The intent prompt also defined unsure too broadly (restatements listed as unsure, every complete sentence kept), the Claude/Muse review tasks said "never cut a sentence he does not say again" so a reviewer could not resolve flags, and AGENTS.md stated "Redundancy and restatements are flagged, never auto-cut" as an established rule.
- A: config/directions.json when_unsure "keep" to "cut". Unsure items under 40 words are cut with a "Cut, check" marker, full-sentence cuts allowed with a marker. Nothing silent.
- B: playbooks/aroll-transcript/prompts/cutlist-intent.md keep/unsure rules rewritten. Redundancy is cut even when the sentence is complete, unsure is only for cuts that might remove distinct information or break the sentence. Distinct information, grammar check around the cut, feature/spec and demo step protection restored from his switched-off rules. Lists, reactions, banana, sponsor disclosure, sound effects, and the single-word ban unchanged.
- C: config/engines.json cutlist claude_task and muse_task rewritten. Reviewer resolves every flag with a reason, redundancy cuts allowed, distinct information protected, sponsor guard unchanged. AGENTS.md redundancy line updated to match.
- Guardrails kept: sponsor disclosure guard, silent-drop restore, 20s one-decision cap, implausible section keep, immediate-repeat script rule, single-word ban.
- Backups: directions.json.v-cutlist-audit.bak, engines.json.v-cutlist-audit.bak, cutlist-intent.md.v-cutlist-audit.bak, AGENTS.md.v-cutlist-audit.bak, each next to its file. Installed files hash-verified against the prepared copies, both JSON files parse.
- Test: learn_test proposal 20261218-175000-cuts against McKay's 24 Fitpolo review marks, result pending below.

- Test result: first learn_test run failed under the SSH account (WinError 448, untrusted mount point on sandbox junctions). Junctions were replaced with hardlinked folders and the same transcribe, cutlist, and scoring steps were run manually in the sandbox. Score: 19 of 24 right before, 17 of 24 after (worse). Flips, both wrong: Review.mkv@362.33 (good) and Setup.mkv@874.49 (bad). Sandbox kept 508.6s with 89 flags. Caveat: before is the real project cut list after Muse review, after is sandbox local only with an empty review done file, so the review pass in C was not exercised. Installed files left in place pending McKay's call.


## 2026-12-18 Audit fixes, all tiers (McKay approved)

McKay approved all changes from the Dec 18 audit and the custom rule diet, and asked that nothing be run afterward; he will run locally first. Verification was py_compile and JSON parse only. Every edited file has a .v-audit2.bak backup beside it.

Tier 1: cutlist post-merge invariants (exactly one copy of an immediate repeat survives, single-word guardrail, kept-word midpoint check), assembly banana fill split/once/self-check, project-plan validation and failure quarantine, engines review tasks (standing rules, closing verdict grammar, disclosure, graphics claim verification), stale layers fixed (AGENTS.md, style-profile flag_only empty and per_minute_max 2, dead prompts deleted, cutlist.md retired note).

Tier 2: flag dedupe and labeling in Cut Review, resolve build plan-vs-cutlist check, placed vs planned reporting, b-roll overlap to V3, banana audio verification, graphics collision handling, fail-open fixes (fingerprint errors rerun loudly, verify-cutlist own stage and report-only default, engine requested vs actual logging, corrupt directions loud and save refusal).

Tier 3: custom rule diet (broll-plan 56 to 16, graphics-plan 34 to 12, broll indexer 3 to 2), new rules (hero over opening after hook, no b-roll first 10 seconds or hook, comparison fairness, hook/verdict protection, list and feature counterweight), graphics number grounding, unanchored drop, reviewer removals persist, transcript chunking, density cap all types, b-roll coverage budget and repair, vision gate, private filter, chunk context overlap, AI index validation, prompt-hash cache key, no caching failed sections, sponsor guard paid promotion and complete sentence.

## 2026-12-19 Silence fix and opening pattern (McKay specified)
- Why: his first local run after the audit fixes had silent A-roll (worst about 4.1 s at timeline 2:04). Cause: the kept-word restore trusted aligner word times stretched across pauses and re-imported silence Pass 1 had cut. Hero shots were bland: the text model picked the first clean catalog entries from descriptions while sharpness, motion and thumbnail data sat unused in the index.
- Silence: cutlist.py restore is clamped to backing sound islands plus pads, never the aligner word end. Post-cut silence audit trims any silence over 0.6 s inside a keep range to the sound edges and flags it; banana holds exempt. Wordless keep ranges are flagged in Cut Review. Stale unknown directions prompt label fixed (retired cutlist prompt is a known alias; plan rules print as plan rules).
- Opening, in McKay words: interesting shot 1 to 2 s, his face 1 to 2 s to establish a real person, another great shot 2 to 3 s. Interesting, face, interesting, set the tone, not a voiceover video. Implemented as hero 0.0 to 1.5 s, face gap 1.5 to 3.0 s, hero 3.0 to 5.5 s, then normal slots, in both slots and rhythm modes. If a hero window overlaps a demo, hold, callout or Setup stretch that must be seen, the pattern is skipped, a question is logged for McKay, and the video opens on A-roll.
- Hero scoring is deterministic from the existing index: thumbnail candidate, hero_worthy, interest, motion in a healthy band with static and chaotic penalties, sharpness percentile, brightness near midrange, product on screen, static hold and screen recording penalties, duration, quality issues, and a relevance boost when the segment matches opening narration words. Top two from different clips where possible. LLM hero ids are a small tiebreak only. Hero window is centered on keyframe_time, clamped to the segment.
- Catalog shown to the planner now includes motion, sharpness band, action and thumbnail flag.
- Custom rules: the Dec 18 hero-after-hook and no-b-roll-first-10-seconds rules were removed and replaced with McKay opening pattern rule. Broll-plan stays at 15 rules on.
- Indexer: broll prompt and AI_FIELDS gain interest (0 to 10) and hero_worthy, so his existing interest rule finally has a field. Cost: the prompt change invalidates cached index answers, so the next Index b-roll run re-describes segments. No reindex was run.
- Nothing was run after these changes. Verification was py_compile and JSON parse only; McKay runs locally first. Backups *.v-opening.bak beside every edited file.

## 2026-12-19 Controlled variety with a reproducible seed (McKay)

McKay approved Medium variety: reruns looked identical because fingerprints skip
unchanged steps, model answers are cached, planner temperatures were 0.2/0.1 with
no seed, catalog order never changed, slot geometry was fixed, and graphics
anchored to the same top-importance facts. New scripts/variety.py: one seed per
Start / Start over, stored in _ai/progress.json, stamped into broll-plan.json,
graphics-plan.json and build-manifest.json, shown in the Edit Log and Cutroom
state. Same seed (aiops.py edit --seed N, or the variety_seed setting in Direct
the AI) reproduces planner choices. Seed is a fingerprint component for
graphics-plan, broll-plan and resolve-build only, never transcribe or cutlist.
Setting broll-plan/variety in Direct the AI: Off (exact old behaviour), Low
(catalog shuffle, window jitter), Medium default (weighted sampling among top
candidates within 0.15, slot jitter face 1.0-2.0s and shot 5-8s, hero weighted
among top scored within 12 points, graphics cap-boundary rotation, zone/hold
variation, temps broll 0.5 / graphics 0.35 with seed in the llama payload),
High (margin 0.30, temps 0.7/0.5, avoid-repeat penalty vs previous run).
Deterministic always: cuts, disclosure, structure, banana fill, fact accuracy
and number grounding, privacy filter, section anchors (sections call pinned to
temperature 0.1, seed 0), no-fill windows, opening pattern shape. All randomness
from random.Random(seed + step). Llama seed is best effort: if the server ignores
it, model text may differ while seeded sampling still reproduces. Compile and
JSON verified only; McKay runs locally first.

## 2026-12-19 Variety seed on the main screen (McKay)

Why: seed was auto-generated each Start and buried in Direct the AI, so a liked
run could not be reproduced unless the seed was copied from the log first.
What: one persistent seed per project in _ai/progress.json variety record,
auto-generated once for a new project, shown on the Cutroom main screen under
the Start buttons: six-digit editable field, dice New seed button, explanation
line, current-timeline seed with differs warning, last seeds as clickable
history chips. Seed only changes on dice, typed field, history click, or
--seed / queue item. Start, Start over and queue keep the stored seed.
Changing the seed resets only graphics-plan, broll-plan and resolve-build;
UI says: New seed ready. B-roll and graphics will re-roll on next run.
Direct the AI variety_seed setting removed (one source of truth); variety
level stays there. resolve_build records seed-to-timeline history (last 8)
in progress. Backups *.v-seedui.bak. Compile, JSON and JS syntax verified
only; no runs. Cutroom restart needed.

## 2026-12-19 Project versions in Cutroom (McKay)
Why: McKay wants to try a different seed and model and compare results, then easily delete a version he does not like.
What: Default version stays at the project root exactly as before. Version 2 and later live in a "version N" folder inside the project with their own _ai, Assets, Edit Log, seed, model and engine picks, plus a version.json snapshot. Source footage stays shared at the project root (links only, never copied). Resolve builds for a version go in a "version N" bin with the version in the timeline name. Delete removes only the version folder, never source footage or Resolve timelines. Queue, paste gate and Muse jobs carry the version.
Evidence: compile and syntax checks only, no pipeline run on a real project. First real Version 2 build should confirm the Resolve log line that the timeline is in bin "version 2".

## 2026-12-22 Memory Journal word-highlight captions
- Captions are rendered as one full-length PNG-in-MOV (only state changes drawn, ffmpeg concat holds each image) instead of Text+ clips: hundreds of Text+ items would be slow to build and edit via the API.
- Script wording comes from the PDF; times come from whisper (difflib match) refined with wav2vec2 forced alignment (align_words.py). Unmatched script words are interpolated.
- Line wrapping is balanced and leaves room for the popped word so neighbours never overlap.
- Files: project `_ai/captions/` (entries.json, align_captions.py, render_overlays.py).
