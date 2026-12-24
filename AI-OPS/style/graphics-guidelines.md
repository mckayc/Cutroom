# Graphics placement guidelines

Decided with McKay Dec 14, 2026. Graphics are planned and pre-rendered
before the Claude handoff, so Claude only places them.

## Coverage first

Every important product fact is classified: said on camera, shown in
b-roll, covered by a graphic, or missing. Graphics exist to close gaps,
not to decorate. Uncovered facts that do not earn a card go to the
end-card spec summary.

## Where graphics earn their place

Placement follows video structure, not a fixed count per video.

- Long talking-head stretch with no b-roll: best candidate for an info
  card. The viewer has nothing new to look at.
- Top-down or steady product shot: callouts (B2 tape plus arrow) and
  dimension lines (A1) naming features, buttons, ports.
- B-roll already showing the thing: no card. Do not compete with footage.
- Section transitions: B1 tape title, occasionally, not every section.
- End of review: one spec summary card (E1, E3, or E4).
- Density guide: roughly one graphic per 45 to 90 seconds of talking
  head, fewer when b-roll is frequent. A guideline, not a quota.

## A-roll evaluation

A-roll gets evaluated like b-roll: scene segments, keyframes, shot type.
For each segment record:

- shot type: talking head, top-down, screencast, narrated setup
- face position and size, if present
- product position, if present
- free zones: screen areas a graphic can occupy without covering
  McKay's face or the product
- steadiness: dimension lines and callouts need a steady shot

Graphics are placed in a free zone, anchored to the sentence being
spoken, with a hold duration from word count. Timeline time is the
starting estimate, the anchor sentence is the truth.

## Prices

No exact prices, videos go to Amazon. Relative tiers are fine when
they help: budget, $, $$, premium, $$$$.

## Pre-render pipeline

1. Coverage planner: facts from product files matched against transcript
   and b-roll index. Output graphics-plan.md and .json for McKay approval.
2. On approval, HyperFrames compositions are generated from templates
   using style tokens, rendered to transparent WebM or MOV with alpha,
   saved in Assets/graphics with timeline timestamp in the filename.
3. Handoff lists each graphic file, anchor sentence, timeline time,
   hold duration, and free zone. Claude places, does not design.

## Styles, destinations and the glossary (McKay, 2026-12-16)

- **Glossary.** Everything HyperFrames makes has one name, used by McKay, Claude and the local AI:
  name tag, fact card, callout, product labels, dimension line, title card, section title, spec list,
  comparison table, pros & cons, badge, end card, captions. Definitions and examples: `D:\AI\styles\README.md`.
- **Styles** live in `D:\AI\styles\<style>\` (style.md, style.css, landscape/ and portrait/ example PNGs):
  Graphite (GoTechGeek look), Showroom, Blueprint, Editorial, Pop, Glass, Bare. All kept by McKay 2026-12-16.
  Bare: small text always sits on a dark see-through backing.
- **Per project in Cutroom:** Destination (GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek), Style
  (follows the destination until McKay picks one: GoTechGeek → Graphite, McKay C and the podcast → Editorial,
  TutorialGeek → Showroom) and Orientation (landscape / portrait). Saved in `_ai/graphics-style.json`.
- **Rendering:** `scripts/gfx.py`. One 1-second master per graphic (in, settled frame, out) in the project's
  style; the clip of any length in any corner is made from it with ffmpeg as QuickTime Animation with alpha
  (about 1 MB for 6 s instead of 50-100 MB; ~15 s render instead of ~30 s).

## Placement feedback (McKay, muvori fidget toys, 2026-12-16)

1. **Top-left by default (2026-12-24, replaces the 2026-12-16 calmest-corner rule).** Graphics sit top-left by default. The build checks the indexed frame information for the shot under each graphic (empty and free zones, face and product position when the index has it, texture and motion) and uses top-right only when top-left is busy or would cover the face or the product. Bottom-left is used only when both top corners are busy and the index says bottom-left is clear, and it must never cover the person or the product. Bottom-right is never auto-chosen. The choice is made in `scripts/graphics_placement.py` from the indexed frame information plus measured corner scores (`corner_scores` in resolve_build.py: texture + motion). Bottom-left cards were covering the person and product.
2. **Empty b-roll is an opportunity.** Long b-roll with nothing going on, or with an empty side, should carry
   a fact card, spec list (infographic) or callout, preferably with information he never said.
3. **A still top-down shot with no movement always gets something:** product labels with arrows to each
   product, or a title card (the video's subject plus one interesting fact). The 0:00-0:03 opening of three
   boxes was left bare.
4. **Graphics must be about the product he is talking about / that is on screen.** A care card ("wipe clean")
   that applies to all products sat over one product while he talked about that one only. Facts every product
   shares go where he talks about that topic ("the thing that's the same with all of these is... washable").
5. **Name tags** name the product on screen (from the b-roll index), never the one in the sentence.

## More feature highlights, fewer repeated name tags (McKay 2026-12-16)
- **One-product videos:** the product name tag appears at most 3 times, spread out (first b-roll that shows it,
  then only after a gap of at least a minute or a third of the video). Videos with several products keep a tag
  on each b-roll clip so the viewer always knows which one is on screen. Code: `resolve_build.py` (TAG_MAX_SINGLE).
- **Look actively for chances to highlight features**, especially while McKay sits at his desk and talks, and on
  steady desk or top-down b-roll:
  - Talking at the desk with no b-roll: about every 20-30 s carries a graphic when a fitting fact exists
    (fact card with a number, or a spec list when 2-4 values belong together: size, weight, battery, in the box).
  - Partial or missing facts from importance 3 get a graphic (was 4); a fact he says with importance 5 can show
    its number while he says it. Density cap about 1.7 per minute of kept A-roll (was 1), max 18.
  - **Section titles** at the 3-6 big topic changes (unboxing, a new product, a test, pros and cons, final
    thoughts), 3.5 s, numbered "02 / 05". Planned by `graphics_plan.py` (sections), rendered like other graphics.
  - B-roll: one card per 12 s of b-roll (was 20), spec list from 6 s of steady shot with an empty side (was 7.5),
    4 s between graphics (was 5). On desk/top-down shots prefer the feature you can see or a 3-4 row spec list.
- **Callouts and dimension lines** on real footage are not automatic yet: they need the product's position in
  the frame (planned next: the vision model locates the product on steady top-down shots).
