# A-roll transcript and cut list playbook

Purpose: word-level transcript plus a proposed cut list Claude can edit from.

## Software

One line per Cutroom step, in the form `- **step-key** (name): software`. Cutroom shows the line for each step.

- **transcribe** (Transcribe A-roll): `transcribe_aroll.py`. Silero VAD 6.3 (ONNX) finds speech, then faster-whisper 1.2.1 with the large-v3-turbo model (`D:\AI\LLMs\whisper`) on the RTX 3060 (CUDA, float16) gives words with timestamps. Python in the GPU venv (`C:\claude-gpu\venv`). No LLM.
- **aroll-eval** (A-roll framing check): `aroll_eval.py`. ffmpeg samples frames, Pillow shrinks them. Local AI: Qwen4-35B-A3B IQ4_XS (local, `D:\AI\LLMs\gguf`) served by llama.cpp `llama-server` on port 8080, RTX 3060, vision (mmproj). Prompt: `prompts/aroll-eval.md`. Since 2026-12-16 (v3): 3-8 s segments (was 8 frames per file) and `showing_product` / `product_shown` per segment, so the b-roll plan keeps his face while he demonstrates a product on camera.
- **cutlist** (Cut list + self-check): `cutlist.py`, then `verify_cutlist.py`. Audio first, then text, and one place sets cut times:
  - Pass 1, audio only: Silero VAD (ONNX) says where speech is; the ffmpeg audio level finds exactly where sound starts and stops. Every kept stretch gets the same buffer from `config/style-profile.json` (head_pad before, tail_pad after). Pauses up to max_pause (0.42 s) stay whole; longer pauses are cut, leaving tail_pad + head_pad.
  - Pass 2, text only decides WHAT to remove (cut.mode "intent", default since 2026-12-15): Local AI Qwen4-35B-A3B IQ4_XS (llama.cpp `llama-server`, port 8080, RTX 3060) reads each ~200-word section (split at the longest pause), works out what McKay is trying to say, and returns the word ranges of the clean version (last take, no mic checks, abandoned starts or stutters). It can only choose his words, never reword. Two passes (fixed seeds) must agree on every removed word; disagreements become yellow flags. Guardrails: a full sentence he never says again is flagged, not cut (except a mic check before the real start); one decision never removes more than 20 s. Exact repeats are still cut by deterministic Python rules. Answers cached in `_ai/cache/`. Prompt: `prompts/cutlist-intent.md` (old word-list prompt `prompts/cutlist.md` = cut.mode "rules").
  - Word timing for pass 2: faster-whisper large-v3-turbo on the CPU (int8) re-listens to stretched words; wav2vec2-base-960h forced alignment (transformers + PyTorch, CPU, `D:\AI\LLMs`) gives exact word times, saved in `_ai/aligned/`.
  - Pass 3, cut times: a removed take that borders a pause is cut inside the pause, so the kept sound keeps its full buffer. With no pause (restart mid-flow) it cuts on the exact word boundary and adds a green "Tight join" marker.
  - Self-check (report only, never moves a cut): ffmpeg stitches the kept audio, faster-whisper large-v3-turbo (GPU) re-transcribes it, Python difflib compares; doubts become yellow "Self-check" markers.
## Method

1. Probe audio streams. Record which track is transcribed. Flag multi-track files.
2. Silero VAD finds speech segments. Whisper (faster-whisper, GPU) transcribes with word
   timestamps and an initial prompt of product and brand names from `product.md`.
3. One JSON per file combines speech segments, derived silences, and words.
   Per-file MD and JSON live in `_ai/transcripts/` mirroring subfolders.
   Combined `_ai/aroll-transcript.md` and manifest JSON are regenerated each run.
4. Empty space: VAD segments plus word timestamps. Deterministic, no AI model.
5. False starts and restarts: local text model reads transcript chunks with
   `prompts/cutlist.md` and McKay's rules from `config/style-profile.json`.
6. Write `cut-list.md`: each proposed cut with timestamps, reason, and confidence.
   Ambiguous cases are flagged, not decided.

## Rules

- Keep the last take on restarts. Keep natural self-corrections.
- "Banana" repeats are b-roll markers, not filler.
- The cut list comes before any timeline. McKay or Claude spot-checks reasoning first.
- Audio profile matters for pause handling. Desk XLR and lav differ. Check the Video Editing Playbook.

## Status

Script built and tested 2026-12-14 on the eGPU test project: 9 files transcribed with
large-v3-turbo plus Silero VAD, skip logic verified on re-run.
Command: `aiops.py transcribe <project>` with the shared GPU venv Python.
Tool paths: `config/ai-ops.json`.

## aroll-eval robustness (2026-12-16)
- Segments are 4-12 s, at most 40 per file (3-8 s / 60 made a 9.5 min webcam video take 28 min).
- A broken JSON answer is retried once (a little warmer), trailing commas are repaired.
- Running the step again redoes only the failed segments from the cache, not the whole file.
- Up to 5 percent of segments (at least 2) may fail: they count as unknown and the step is done.

## A-roll framing v4 (2026-12-16)
Same frame selection as the b-roll index (`broll-index/scripts/frame_select.py`): repeated pictures reuse an
earlier answer (also makes face position and free zones consistent: the AI gave different answers for
near-identical frames), segments moving 12 or more (top quarter) also get a 4-moment strip, and showing_product
then needs the product held up big and clear in at least 3 of the 4 moments. Short answers (max_tokens 500).

## Cut list v4 (2026-12-16): one pass, reasons, Cut Review.md
- One AI pass (INTENT_PASSES = 1; style key cut.intent_passes). The two-pass agreement and the stitched-audio
  self-check are off (self-check only with --verify). McKay: "Let AI try to do it on its first try."
- Every removed piece needs a reason (prompt `cutlist-intent.md`: "note", max 15 words). Words the AI leaves out
  of its clean version WITHOUT a removed entry are kept and noted ("left out ... without a reason, so kept"):
  on Fitpolo those silent drops were bad cuts ("Unlike", "24" in "24 seven").
- `Cut Review.md` in the project folder, rewritten each run (old ones in `_ai/cut-review-history/`):
  per sentence `Original:`, `Edited:` (or `(same)` / `[removed]`), one `Removed: "words" [removed] reason` line per
  removed piece, `AI note (kept):` lines, and `McKay:` for his correction. His McKay lines carry over to the next
  run by matching the original sentence. Pauses are cut by rule and not listed.
- Use it: read McKay's lines, turn each into a rule in `prompts/cutlist-intent.md` (or a style key), rerun the
  cut list, compare.

## Cut list v5 (2026-12-17, from McKay's Fitpolo review)
- The "phrase said again" rule cuts only true stutters: 1-2 words said twice back to back, no comma between, not a
  third time ("I I", "on on", "the the"). Everything else it finds (lists, "pew, pew, pew", "can we do it again? yeah
  let's do it again", new sentences that start the same way) is a note; the AI decides. It had been wrong 10 times
  and right 5 on Fitpolo.
- The AI may not cut a single word unless it is a filler (um, uh, erm, hmm...) or an exact doubled word. Single-word
  "abandoned starts" were real words ("Come to settings", "to Oh, nice"), often next to a word Whisper missed.
