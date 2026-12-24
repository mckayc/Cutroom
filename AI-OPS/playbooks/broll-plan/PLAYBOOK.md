# B-roll plan

Run after `cutlist` (and Claude's cut-list review) and after `broll` (the index). Command:
`aiops.py broll-plan <project>` (add `--no-llm` for the deterministic part only).

## Software

One line per Cutroom step, in the form `- **step-key** (name): software`. Cutroom shows the line for each step.

- **broll-plan** (B-roll plan): `broll_plan.py` with `scripts/assembly.py` for the timeline order. Local AI: Qwen4-35B-A3B IQ4_XS (local, `D:\AI\LLMs\gguf`) served by llama.cpp `llama-server` on port 8080, RTX 3060, text only, matches shots to lines. Python enforces the rules from `config/style-profile.json` (coverage, shot length, no reuse) and runs the rhythm pass (cover every cut, 5-8 s b-roll / 1-2 s A-roll). Prompt: `prompts/broll-plan.md`.

## McKay's b-roll rules (2026-12-15)
- **Hide every cut.** The viewer should not see the A-roll cuts. A cut is hidden when b-roll covers it, or when a b-roll clip starts or ends exactly on it (the shot change hides the jump). Never A-roll on both sides of a cut.
- **About 80% b-roll, 20% A-roll.**
- **Rhythm:** about 5-8 s of b-roll, then 1-2 s of A-roll (his face). Don't show the same thing for long: no long stretches of A-roll, and no long runs of b-roll without a short look at him.
- **A-roll may stay longer only:**
  - under a graphic (face + graphic counts as something new to look at),
  - for his opinions and verdicts,
  - for setup A-roll: him demonstrating something on camera, product setup or unboxing footage that is already A-roll, and screencasts.
- The disclosure, jokes and the last line are no longer automatic face moments; they follow the rhythm.
- Evidence: Jump Starters final edit. He moved b-roll to hide the two jump cuts left in Claude's placement (one under the title); the only cuts left showing were under graphics.

## Name tags (2026-12-16)
- A name tag says which product is ON SCREEN, taken from the b-roll index (`product`, confidence 0.7 or more).
  Never from the line he is saying: before this, rhythm fills copied the line's product and most tags were wrong
  (muvori fidget toys: Sova footage tagged PEKO and RILO). `several`, `none` or unsure: no tag.
- The catalog the local AI sees has an ON SCREEN column, so lines about one product get that product's footage.
- Rhythm fills prefer footage of the product he is talking about (the line's product), then the neighbour clip.
- Plan items carry `on_screen`, `empty_zones` and `motion` for graphics over b-roll.

## What it does
1. Maps every kept word onto the final timeline and groups words into lines of 2.5 to 8 s.
2. Qwen reads only text: the b-roll index descriptions and the lines. It picks one segment per line,
   or "face" for his real opinions and verdicts, plus two hero shots.
3. Fixed rules: two 3 s hero shots open the video, clips up to 8 s, no reused source range,
   starts and ends snapped to A-roll cuts within 1.5 s, banana holds left empty.
4. Rhythm pass (deterministic, `rhythm()` in broll_plan.py), skipping graphics, verdict lines and setup/unboxing/screencast A-roll:
   - any A-roll stretch over `aroll_max` (2 s) gets b-roll after 1-2 s of face (ending on a cut where possible);
   - every cut still showing A-roll on both sides gets the nearest b-roll edge moved onto it, or a new 2.5 s+ shot;
   - back-to-back b-roll over ~12 s gets a 1.5 s look at his face at a clip boundary, never across a cut.
   It prints the b-roll percent and any jump cuts it could not hide.
   Tested on the Jump Starters timeline: 0 visible jump cuts outside graphics; from an empty plan: 85% b-roll, shots 7-8 s, face 1.5 s.

## Graphics over quiet b-roll
At the end, `video-prep/scripts/broll_graphics.py` adds fact cards over quiet b-roll with an empty corner (see video-prep PLAYBOOK). Skip with `--no-broll-graphics`.

## Outputs
- `_ai/broll-plan.json`: what resolve_build.py places.
- `_ai/broll-plan.md`: the review table. Rows marked "(check)" have confidence under 0.6.

## Claude's review (small)
Read broll-plan.md only. Fix wrong matches by editing broll-plan.json (segment, src_start,
times). Look at a frame only when a row is marked check or the description is vague.
Log changes in `_ai/claude-report.md`. Then `aiops.py resolve-build <project>`.

## A-roll demonstrations (McKay, 2026-12-16)
When the A-roll itself shows the product (he holds it up or demonstrates it; `showing_product` in
`_ai/aroll-index.json`, 3-8 s segments since aroll-eval v3), keep his face: lines there get no b-roll from the
local AI and the rhythm pass does not fill them. Cuts inside are still hidden (short shots on the cut).
Also from his words: "hold it to the microphone", "you can hear/see", "watch this", "let me show you", "look at this".
Example: 0:07-0:15 of the fidget video, he holds the PEKO to the mic so you hear the click while b-roll showed the Sova
(the frame check can't see a small product in his hand; the words can).

## Setup and mic test A-roll (2026-12-17)
A-roll files whose name contains setup / set up / mic test / mic check (style key broll.focus_files, a regex) get no
b-roll at all: not from the plan, not over cuts, no hero open when the video starts on one. More spoken hands-on cues
count as demos ("if you come here", "let's go/change/click", "we'll go to", "click on", "see if"). Shots the b-roll
index marks "private" (personal info on a screen) are never used.
