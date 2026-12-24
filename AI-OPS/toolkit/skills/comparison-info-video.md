---
name: "comparison-info-video"
description: "Plan, outline and edit McKay's 'what to know' category videos that showcase three products of one type (Amazon + YouTube), from outline to rough cut with b-roll and name tags."
---

# Comparison / info videos (three products, one category)

Goal: show three products fairly equally. On Amazon, the goal is that viewers buy one of the three (the same video goes on all three product pages). Picks that look better on paper go in the YouTube description, not in the video.

## 1. Research
- Use the Taipo top-20 export for the category (CSV plus a .md per listing). Count how many listings mention each feature, find what reviews praise and complain about most, and note the sensor, battery or other spec that actually decides quality.
- Record price, ASIN and link (amazon.com/dp/ASIN) for his three and for 2-4 'best on paper' picks, with the date. These go only into the outline and the description notes, never on screen.

## 2. Outline: short, keywords only
He reads a few words and talks from there. Every point names the product(s) it applies to, so he knows which b-roll to show. If all three apply, name all three.

Structure:
1. **Hook** (one line)
2. **Intro:** "I researched the top 20 ___ sold on Amazon; these are three of my favorites and I'll show you why."
3. **The three products:** one line each, saying why he likes it and its unique feature.
4. **Main points (1-3):** each opens with "[Brand model] does X very well, and this is important because..."
5. **What's the same on all of them** (short)
6. **Unique features**, each tagged with the product that has it
7. **Close:** recap and a last line

No YouTube-only section. 'Best on paper' picks, prices and links go into the description md under 'Notes for McKay'.

## 3. Edit (do everything in one go)
- **A-roll.** Transcribe on the GPU (large-v3-turbo) and run `edit-pipeline/cut/autocut.py <dir> [ov.json]`. It drops silence and hallucinated words, keeps the last take of a repeated phrase, and pads cuts. Then read `cut.txt` and fix with overrides (drop, keep and nodedupe ranges). Typical traps: restart dedupe deleting a real repeated phrase ("it actually is 4K"), and the first word of a sentence clipped.
- **Check:** stitch with `cut/stitch_keep.py`, re-transcribe `cut.wav`, and read it for doubles. Whisper times can be off by 5 s next to a hallucinated block, so check speech energy runs.
- **Timeline:** use the track standard. Name it "<Category> - What to Know - Rendered". Check the project name isn't already taken (he has an older "Dash Cams - What to know").
- **B-roll index:** `broll/index_broll2.py` (one sheet = 48 thumbs). Use 4-6 s intervals for b-roll and 20 s for long dash cam footage (`nomotion`, keyframes only).
- **Plan:** write `plan/plan.json` (`[tl_a, tl_b, srcKey, srcStart]`), aiming for 80-90% b-roll. Keep his face for the intro, opinions and the last line. Each section should show the product he names. Then run `broll/finalize_plan.py`, which snaps to V1 cuts, merges short face gaps and picks the calmest corner for the tag.
- **Name tags:** every b-roll clip gets a brand+model tag in a corner. Use `graphics/name_tags.py`, then `graphics/tags_to_mov.py`. Stills can't be given a length through the API (always 150 frames), so tags and graphics are 20 s PNG-in-MOV files. Place them with `broll/place_broll_resolve.py`, then `broll/retag_resolve.py` (supports a tag map, corner avoids and markers).
- **Dash cam footage:** crop the burned-in GPS stamp with Zoom/Tilt on the timeline item (ROVE 1.12 / -60, 70mai 1.15 / -80). For plates and street signs, use `gpu/privacy_blur.py` (YOLO-World). It needs his OK first, because it installs ultralytics and downloads weights.
- **Markers:** yellow for fact checks and for lines with no matching footage (with a suggestion of which folder could fill it), blue for graphics.
- **Descriptions:** write '<Category> - YouTube Description.md' (chapters from the stitched transcript, quick answers, products shown, disclosure that the products were sent free and the video isn't sponsored, hashtags, and Notes for McKay with picks, prices and links) and 'Titles and Thumbnails.md'.
- **Export only when asked.**

## Lessons (Dec 2026, four videos)
- He didn't follow the long outlines, and the videos named the products only at the end. Name tags cover that, but the outline must be short and name products per point.
- Some product folders mix in other models (Wolfbox MF60 b-roll contains silver MF100/MF200 shots; ROVE B-Roll 0:04 is another brand; A4000 'Charging and Using' 0:28-0:42 is AVAPOW). Check the sheet before tagging.
- Footage he never filmed for a point (air fryer windows, vacuum attachment, power bank, car vents) gets a yellow marker naming another review folder that could fill it.