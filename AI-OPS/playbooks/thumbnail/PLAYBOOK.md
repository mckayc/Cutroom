# Thumbnail playbook

Purpose: thumbnail concepts and variants without burning limited free image credits.

## Software

- Tools are listed under "Current tools" below (ChatGPT, Gemini, Muse, local tools).
- Local cutouts: BiRefNet (`toolkit/gpu/cutout.py`, RTX 3060). Local frame picks: the b-roll index.

## Current tools

- ChatGPT free: main thumbnail generation. Limited images per day, so refine sparingly.
- Gemini free: backup, including its Nano Banana image editing model.
- Muse: test for variants, text changes, background changes, and product-photo cleanup.
- Local: batch background removal, crops, and upscaling of product photos. Not hero generation.

## Method

1. Write three distinct concepts as text first. Pick the winner before generating.
2. Generate the hero image once, in the best tool for that concept.
3. Variants and small edits go to cheaper tools. Save hero credits for new concepts.
4. Best b-roll frames from the b-roll index are thumbnail candidates. Check `thumbnail_potential`.
5. Save the final and the prompt used in the project's `_ai` folder.

## Status

Playbook written 2026-12-14.
