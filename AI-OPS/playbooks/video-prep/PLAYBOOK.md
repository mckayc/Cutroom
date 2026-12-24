# Video prep playbook

Purpose: take a project folder from raw footage to a Claude-ready handoff package,
using scripts and local AI, with cloud AI only directing.

## Software

One line per Cutroom step, in the form `- **step-key** (name): software`. Cutroom shows the line for each step.

- **organize** (Organize files): `organize_project.py`, Python standard library only (Python in the GPU venv (`C:\claude-gpu\venv`)). No AI. Moves files, never renames or deletes source footage.
- **graphics-plan** (Graphics plan): `graphics_plan.py`. Local AI: Qwen4-35B-A3B IQ4_XS (local, `D:\AI\LLMs\gguf`) served by llama.cpp `llama-server` on port 8080, RTX 3060, text only. A deterministic Python fact check removes any fact not in `product.md`.
- **render-graphics** (Render graphics): `render_graphics.py`. HyperFrames 0.10.2 (`D:\AI\hyperframes`, headless Chrome in software mode `--no-browser-gpu`, GSAP animations) renders ProRes 4444, then ffmpeg (`D:\AI\ffmpeg`) converts to PNG-in-MOV with alpha. Card templates: `toolkit/edit-pipeline/graphics/gtg_cards.py`. No AI.

## Inputs

- Project folder with a-roll, b-roll, unboxing or top-down footage, audio, images.
- Product link or ASIN if known.

## Steps

1. Organize the root files: `python scripts/organize_project.py "<project>"` for a dry-run plan,
   then `--apply` after McKay approves the plan. Rules and folder convention: `docs/decisions.md`.
2. Create `_ai` from `templates/project/_ai` if it does not exist. Never overwrite existing prep files without asking.
3. Fill `project.md`: status, constraints, deadlines, sponsored terms.
4. Fill `product.md` from the product-info playbook.
5. Run the aroll-transcript playbook: transcript, silences, false starts, cut list.
6. Run the broll-index playbook in quick or deep mode. Incremental: only new or changed clips.
7. Generate the Resolve b-roll timeline or marker list from the index.
8. Write `summary.json` and report to McKay: done, failed, needs attention, time taken.

## Rules

- Process incrementally as footage arrives. Do not wait for the last shot.
- One command per task where a script exists. The directing AI picks the command and reads the summary.
- Low-confidence items get flagged in the cut list or index, never silently decided.
- Temp files only in `_ai/_temp`. Source footage is read-only.

## Status

Playbook written 2026-12-14. Scripts get built and tested on the first test project.


## Graphics over quiet b-roll (2026-12-16, McKay's feedback on muvori fidget toys)

McKay: b-roll often shows little or nothing for seconds; that is the place for a product fact he never says.
Script: `scripts/broll_graphics.py`, run automatically at the end of the broll-plan step
(`broll_plan.py --no-broll-graphics` skips it). Prompt: `prompts/broll-graphics.md`.

1. Slots (no AI): b-roll shots of 4 s or more that show one product for sure (name tag set) and have an
   empty corner (`empty_zones` from the b-roll index; top-left by default,
   bottom-right never auto-chosen). Not over the hero open, at least 5 s from any other
   graphic (the quote-anchored ones are located exactly as resolve_build.py places them) and the end card.
   Cap: one card per 20 s of b-roll. First one slot per product, then the longest, calmest shots.
2. Local AI writes one card per slot from the facts of THE PRODUCT ON SCREEN (About this item, What's in the
   box, Product information), preferring facts McKay never says. No prices, ratings, marketing lines or color.
   Python drops cards about the wrong product, headlines over 16 characters and repeats.
3. Rendered with the v1 floating-type template into the empty corner (top corner when the whole side is empty,
   so the name tag keeps the bottom corner): `Assets/graphics/broll-cards/`.
4. `_ai/broll-graphics.json` / `.md`. resolve_build.py places the cards on V5 by timeline time
   (top-left by default, clear indexed corner otherwise) and keeps the
   name tag out of the card's corner. They are separate from the 3-graphic density cap for quote graphics.

## 2026-12-16 update: styles, masters and McKay's placement feedback

- `render_graphics.py` renders every graphic as a 1 s master in the project's style
  (`Assets/graphics/masters/*.master.mov` + `.json`) and writes `_ai/graphics-rendered.json`. `--legacy` keeps
  the old full-length templates. resolve_build.py places masters: right length,
  top-left by default, clear indexed corner otherwise, bottom-right never.
- `broll_graphics.py` (end of the broll-plan step) now makes four kinds of graphics:
  - **title**: a title card over a still opening shot (no product named, little motion), within the first 8 s;
  - **topic**: a fact every product shares (care, age range...) at the line where he talks about it
    (keywords in the transcript), first, before product cards; corner "auto" when the A-roll is on screen;
  - **spec**: a spec list (2-4 rows) on b-roll of 7.5 s or more with a whole empty side;
  - **fact**: a fact card about the product on screen, never a fact all products share.
  Python checks: right product, not shared (except topic), headline ≤ 16 characters, no price/rating/color.

## 2026-12-16 density update
graphics-plan: fact_card or spec_list per fact, importance 3+ for gaps, cap ~1.7/min, plus `sections` (3-6 section
titles at topic changes). render-graphics renders spec lists and section titles in the project style. broll-graphics:
one card per 12 s of b-roll, spec from 6 s. Details: style/graphics-guidelines.md "More feature highlights".

## Product Info folder (2026-12-16)
Organize moves Amazon product files (`B0XXXXXXXX - ....md`) to `<project>/Product Info/` (McKay's input, like the
footage), no longer to `_ai/products`. Every script finds them through `AI-OPS/scripts/product_files.py`, which also
reads `_ai/products` in older projects. `_ai` now holds only what the AI made, so Start over can delete it.
