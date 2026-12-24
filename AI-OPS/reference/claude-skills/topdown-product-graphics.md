---
name: "topdown-product-graphics"
description: "Find steady top-down/close-up product shots in the edit and add precise callouts, dimension lines and diagrams there. Use when placing graphics on a product video (right after my rough cut and b-roll), or when asked to improve top-down views."
---

# Top-down product graphics

McKay's top-down and close-up shots (Unbox.mkv, TD B-Roll, OBS or Pixel b-roll close-ups) are the best place for graphics that point at the real product: which button does what, where the port is, how big it is. Run this every time graphics are placed on a product video, together with gotechgeek-video-graphics, which covers the style, rendering and placement rules. Graphics go on right after my rough cut and b-roll, as part of "edit this video" (read my timeline's V1/V2); he does his edit after that. If he has already edited the timeline, read his V1/V2 instead.

## 1. Find the steady windows (outside Resolve)
1. Read his final timeline (`GetItemListInTrack` on V1 and V2): start, end, `GetSourceStartFrame()` and file for each clip. List the clips from top-down or close-up sources. V2 b-roll covers V1, so judge by what's actually visible.
2. Run `AI-OPS\toolkit\edit-pipeline\graphics\steady_topdown.py '<json [[ts,te,source_start_frame,file],...]>'` on the device shell in the project folder. It decodes each clip at 10 fps, 160x90 grey, and writes the mean absolute frame difference per frame to `Delete\_claude\motion.json` (all my working data goes in `Delete\_claude\`; create it if needed).
3. Smooth over 7 frames. A **steady window** is a run below about 3.3 (roughly the 25th percentile of that video's motion; handheld footage is never truly still) lasting 1.8 s or more. Print the windows with timeline seconds.
4. Watch out for variable-frame-rate clips: Resolve may see a phone screencast as 8 fps, so convert source frames with the clip's own FPS (`GetClipProperty("FPS")`).

## 2. Look and match to speech
- For each window, `get_image` at its middle (`frame_offset`, `max_dimension` 960). Read feature positions off the image and multiply by 2 for 1920x1080. Use the timeline render, not the source, because he crops and zooms.
- Match the window to the transcript of his edit (map source pieces through his V1 clips): what is he showing or saying at that moment?

## 3. Pick the graphic (pointing beats describing)
| He is showing | Graphic |
|---|---|
| A button, port, hole, light, coil or tip | `t_callouts`: tape label plus an arrow that draws itself onto the exact feature, with a pulse ring |
| The whole product, flat to the camera | Dimension lines along its edges (`dimline` in `illus.py`), with the listing's mm/in values |
| A result on paper or a surface (writing test, cut, stain) | Arrows to the actual marks, for example "light touch = light line" or "press harder = thicker line" |
| A mechanism (bolt, latch, reset sequence) | A small animated diagram panel |
| Pressing something a number of times | A tape with the sequence ("press ×4, then hold") pointing at the button |

Rules:
- Text is only for what he didn't say, or to label what he's pointing at. Facts come from the product `.md`. No prices.
- Callouts start about 0.2 s after the window starts and end before the motion resumes, typically 2.5 to 6 s long. Stagger 2 or 3 labels about 0.8 s apart.
- **Arrow colour:** dark (`acol=INK`) on paper, white tables or light products; the default light (`OFF`) on his dark mat or dark products.
- Keep the tapes off hands and the product. The arrowheads land on the feature.
- When a planned text card would cover the same moment, replace it with the callouts (for example, the ink card became tip callouts).
- On busy close-ups, make panels smaller in a free corner: `g.XF[card_id] = "transform:translate(Xpx,Ypx) scale(.55);transform-origin:0 0"`.

## 4. QA before rendering
- Snapshot each card (`npx hyperframes@0.10.2 snapshot --at <t> --no-end`) and composite it over the real frame with ffmpeg overlay. Check that the arrows hit the features and nothing covers the product.
- Render with the bat. Cards that overlap V5 cards go on V6 "Claude GFX 2". Leave both tracks unlocked, so they ripple with his edits.
- After placing, `get_image` in Resolve at each callout.
- **To replace an already-imported render:** Resolve caches the old frames, so `ReplaceClip` to the same path can still show the old card. Copy the new render to a new name (`<id>-v2.mov`) and `ReplaceClip` to that.

## 5. Feedback to McKay
In the report, list the windows found, and any shots that could carry more graphics if he held the product still for 3 s or more, flat to the camera, while naming the feature.

## Past examples
- **Philips shavers:** heads top-down. Callouts to the hair-guiding channels and the Nano SkinGlide rings.
- **Wallet tracker:** card front (power button, lanyard hole); card back (Qi coil, plus 85.6 × 54 mm dimension lines).
- **Bolt action pen:** writing test on paper. "1 mm ballpoint tip" pointing at the tip, "smooth black ink" pointing at the writing, and light vs. thick lines pointing at the real strokes, all with dark arrows.