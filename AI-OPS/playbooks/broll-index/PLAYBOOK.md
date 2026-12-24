# B-roll index playbook

Purpose: describe every usable b-roll segment with timestamps, so McKay and Claude can search
footage instead of scrubbing it.

## Software

One line per Cutroom step, in the form `- **step-key** (name): software`. Cutroom shows the line for each step.

- **broll** (Index b-roll): `evaluate_broll.py`. ffprobe and ffmpeg (`D:\AI\ffmpeg`) sample frames and measure motion, Pillow builds the images. Local AI: Qwen4-35B-A3B IQ4_XS (local, `D:\AI\LLMs\gguf`) served by llama.cpp `llama-server` on port 8080, RTX 3060, vision (mmproj) describes each segment. Prompt: `prompts/broll.md`. Results are cached per file hash and prompt version.

## Method

1. Deterministic prep, no AI: scene-cut detection, one keyframe per scene, extra frames on long
   static shots, blur and exposure scoring, duplicate collapse.
2. Local vision model describes each keyframe or contact sheet using `prompts/broll-segment.md`.
   Output is structured JSON per segment. Confirm the Qwen4 variant accepts images first.
3. Adjacent similar keyframes merge into segments with start and end times.
4. Speech detection splits narrated segments from silent b-roll. Narrated segments get transcribed.
5. Write one `broll-index.md` grouped by source clip, plus `broll-index.json` matching
   `schemas/broll-index.schema.json`.
6. Per-clip cache in `_ai/_temp` makes reruns incremental and resumable. Cache by file hash.

## Product check and empty areas (2026-12-16, McKay's feedback on muvori fidget toys)

- The vision model gets a PRODUCTS key built from `_ai/products/*.md`: short name, color variant and the
  feature that tells it apart (for example Peko sage green with a clicker, Rilo warm gray with 8 metal balls).
  Each segment gets `product` (exact name, `several` or `none`), `product_confidence` and `product_clues`.
  Reason: without it the model called the products "earbud case", "makeup sponge", "Bluetooth tracker",
  and the name tags came out wrong.
- Each segment also gets `motion` (how much changes) and `empty_zones`: parts of a 3x3 grid (never the center)
  that stay plain and still for the whole segment, measured from the frames (no AI). The model adds its own
  `empty_area` and `activity` as a second opinion. Graphics placed over b-roll go in an empty zone.
- The products key is part of the cache version, so changing the product files re-indexes.

## Modes

- Quick: scene keyframes, contact sheets, short descriptions. Same-day edits.
- Deep: more frames, detailed descriptions, quality notes, thumbnail candidates. Overnight.

## Rules

- Original clips stay separate. No merged b-roll file.
- For scrubbing, generate a Resolve timeline of all b-roll with markers from the index.
- Flag low-confidence segments. Never invent a shot that is not in the footage.
- Record model name and prompt version in the index so improved models only reprocess weak segments.

## Status

Playbook written 2026-12-14. Speed and accuracy get measured on the test project.

## Which frames the AI sees (v3, 2026-12-16)
Shared code: `scripts/frame_select.py` (also used by A-roll framing).
- One full-size keyframe per segment (scene detection as before), so product colors and labels stay readable.
- Busy segments (motion 25 or more, about the top third) also get a 2x2 strip of 4 moments in time order
  (`broll-frames/<clip>/strips/`), used only for action/activity; products are named from the keyframe.
- Repeated pictures: a keyframe that matches one already described (tiny color signature, whole-frame
  difference under 8 and no 1/16th of the frame over 16, on 0-255) reuses that answer (`reused_from`), no AI call.
  On Fitpolo this matched about 5% of segments, and every reused answer agreed on product and shot type.
  Scene detection already removes most repeats, so the big savings come from short answers and the model.
- Short answers: hard word limits in `prompts/broll.md`, compact JSON, max_tokens 600 (was about 200 tokens per
  answer at 2500 max). Broken JSON is repaired or retried once.
- A 4x4 storyboard instead of keyframes was considered and rejected: each tile is about 250 px wide to the
  model, too small to tell similar products apart or judge empty areas.
