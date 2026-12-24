# Publishing info

Two stages (McKay 2026-12-16). Both write one file in the project folder, `Publishing Info.md`, and both
rewrite the whole file from the newest info every run ("It should update new each time it gets new info").

1. **Publishing info: plan** (Prep group, step key `publish-info`). Run it before recording: it works in an empty
   folder with just the product `.md` files and notes. Run it again any time; once A-roll exists it also uses his
   words (untimed). Writes:
   - title ideas and thumbnail text, search keywords,
   - no description intro, disclosure or products-in-video link block: McKay adds those himself.
     The generated description part is chapters only (final stage, or provisional where a destination allows it),
   - "Check before publishing" for facts that conflict or need verifying,
   - an outline with hook ideas, only while there is no A-roll yet.
   - **No chapters, ever**: times change while editing.
2. **Publishing info: final** (Deliver group, step key `publish-final`), after Export video. Transcribes the finished
   video (newest `.mp4`/`.mov`/`.m4v` in the project folder itself: Export video's file or McKay's own render) with
   faster-whisper on the GPU, then writes everything again for the finished video: chapters at its real times, and
   the chapters, titles and thumbnail text matched to what he actually said. About 2 minutes for a 2-3 minute video.

## Software

One line per Cutroom step, in the form `- **step-key** (name): software`. Cutroom shows the line for each step.

- **publish-info** (Publishing info: plan): `publish_info.py`. Python gathers the files; Local AI Qwen4-35B-A3B IQ4_XS (llama.cpp `llama-server`, port 8080, RTX 3060), text only, writes the content as JSON; Python writes the Markdown and removes prices and em dashes. Prompt: `prompts/publish-info.md` (STAGE: plan).
- **publish-final** (Publishing info: final): `publish_final.py` (runs `publish_info.py --final`). faster-whisper large-v3-turbo on the GPU transcribes the exported video (cached in `_ai/publishing/final-transcript.json` per file size and time), then the same Local AI and prompt (STAGE: final). Python only allows chapter times it was given, keeps chapters at least 10 s apart, forces the first to 0:00, and drops chapters if fewer than 3 (YouTube's minimum).

## What it reads (every run, whatever exists)
- Product files: Amazon product `.md` files in the project folder or its product subfolders (named `B0… - …md`), `_ai/products/*.md`, `_ai/product.md`.
- McKay's notes: `_ai/mckay-notes.md`, other `.md` notes in the project folder, and his outline file if there is one. Notes he wants used every time go here, not in Publishing Info.md (that file is rewritten).
- Plan: the A-roll words (cut list's kept words if a cut list exists, else the raw transcript), untimed.
- Final: the exported video's own transcript, timed.

## Rules
- Every run rewrites the whole file. The previous file goes to `_ai/publishing/Publishing Info <time>.md`.
- Chapters only in the final stage, only from the finished video's times.
- Only facts from the product files, notes and what he says. No prices. No em dashes. His voice ("I"), never "we".
- Never generate a description intro, disclosure or product link block, for any destination. McKay adds those himself.
- The file's second line says which stage wrote it and when.
