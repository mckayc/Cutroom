# Shared rules for every AI working in AI-OPS

> Run AI-OPS scripts only from this folder on D:. No agent keeps a local copy (one source, same results for every agent).
> If something is unclear, do not stop: take the most reasonable assumption, record it as a question for McKay
> (`aiops.py log <project> question "<text>"`), and keep going. Stop only for things that cannot be undone.
> All models live in `D:\AI\LLMs` (see docs/decisions.md). Put new models there.
> "Run the video editing prep script for <folder>" means follow `playbooks/edit-run/PLAYBOOK.md`.

Read this file, then one playbook. Nothing else unless the playbook says so.

## Token discipline

1. Deterministic scripts first, local AI second, cloud AI last.
2. Never read raw transcripts, full indexes, or frame folders into context when a search or summary will do.
3. Every job ends with a small `summary.json`: what ran, what it produced, what failed, what needs McKay.
4. Flag low-confidence results for a human or cloud AI. Never silently guess.

## Safety

- Never overwrite, rename, or delete source footage. Prep outputs are always new files.
- Never reorganize source footage in a project already being edited. It breaks Resolve media links.
- Dry-run first for anything that writes many files. Report the plan and counts before running.
- Approval from McKay is required before deleting, sending, publishing, or spending. No exceptions.
- Temp files live in the project's `_ai/_temp` folder and must be regenerable by a script.
- One GPU job at a time. Do not run local AI evaluation while Resolve is rendering.

## Writing for McKay

- Never use em dashes in any chat, message, draft, document, or file. Use a period, comma, colon, or parentheses.
- Markdown for human-readable files, JSON for machine-readable twins, CSV for sortable tables.
- Lowercase hyphenated filenames, for example `broll-index.md`.

## Editing rules already established

These come from McKay's existing workflow. The full source is the Video Editing Playbook in
`docs/guides` in this folder, plus his Resolve style notes. Verify against those before
changing any rule here.

- Restarts: if McKay starts a sentence, messes up, and says it again, keep the last take.
- Keep natural self-corrections. Cut sentence-initial discourse markers such as "so".
- The word "banana" repeated is a b-roll marker, not filler. Never cut it as a mistake.
- Pauses: the numbers live in `config/style-profile.json` (`cut.head_pad`, `cut.tail_pad`,
  `cut.max_pause`). That file is the source of truth; do not copy pause numbers into docs or
  prompts, where they go stale. Do not duck breaths.
- Never cut on raw Whisper word times. They drift 0.1 to 0.5 s. Snap every cut boundary to the
  quietest point in the real audio (cutlist v2 does this), then verify by transcribing the result.
- Banana sections are placeholders to fill, not footage to keep: the review (host) file plays
  before and after, and the other A-roll files fill the banana section in plan order, replacing
  the hold. Only a banana hold with no fill assigned stays full length, audio muted, with a blue
  "Insert video" marker.
- Redundancy and restatements are cut, keeping the clearest version, when no distinct information
  is lost. Restarts, false starts, doubled words, and clear stumbles are cut (keep the last
  complete take). Unsure cuts that might remove distinct information are flagged for McKay.
- Self-correction vs redundancy: a self-correction fixes the wording inside one unfolding thought
  (often bridged by "well", "I mean", or "actually") and is kept when it sounds natural; it is
  not a second delivery of the same information. Redundancy is the same information delivered
  again as its own complete statement, and the earlier version is cut. Do not keep a restatement
  by calling it a self-correction, and do not cut a natural in-flow correction as redundancy.
- Resolve execution (track standard, name tags, graphics, verification): `playbooks/resolve-execution/PLAYBOOK.md`.
- Sponsored constraints, embargo dates, exclusivity windows, and usage rights go in the project's
  `_ai/project.md` where any AI will see them before reusing footage.

## Machine notes

- This folder lives on the mini PC D: drive, inside Current Project Videos.
- McKay's desktop account is `mckay`. Muse reaches the machine by SSH as the limited `muse` account,
  which cannot see the `mckay` profile folders and cannot control desktop apps.
- Scripts that need Resolve, ffmpeg, Whisper, or Unsloth should run under McKay's account.
  Shared ffmpeg: `D:\AI\ffmpeg\ffmpeg.exe`. whisper-cli is retired; transcription is faster-whisper in the shared GPU venv.
- Unsloth scheduled tasks are prompt-only: no tools, no web search, no file writes, and Unsloth must stay open.
  Real scheduled work runs through Windows Task Scheduler plus a script that calls the local model API.
- Local model details (Qwen4 GGUF, llama-server on port 8080, vision via mmproj) are in `config/ai-ops.json`.
