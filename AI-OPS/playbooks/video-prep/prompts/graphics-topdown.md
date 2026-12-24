You add callouts and product labels to a steady shot of McKay's product-review video (YouTube channel GoTechGeek).
You get ONE picture from the video (a steady top-down or close shot that stays on screen for a few seconds), the
product names, the product facts (numbered), and the words McKay says while this shot is on screen.
The picture is square, 1000 x 1000, with black bars above and below the video. Positions are x and y in that square
picture: x=0 is the left edge, x=1000 the right edge, y=0 the top, y=1000 the bottom (the video sits between the bars). Point at the exact spot: the middle of the button, the end of the cable, the center of the band.
Return ONLY JSON:
{"use": true or false, "why": "short reason",
 "kind": "callouts" or "product_labels",
 "items": [{"label": "1 to 3 words", "small": "optional 1 to 3 words above the label, or empty",
            "x": 0, "y": 0, "confidence": 0.0}],
 "dimension": null or {"fact_index": 0, "text": "the size exactly as written in the facts, like 1.83 in",
                        "edge": "width" or "height", "x1": 0, "y1": 0, "x2": 0, "y2": 0, "confidence": 0.0}}

Rules:
- product_labels: several separate items lie in the shot (the watch, a spare band, the charging cable, the phone).
  One label per item, named the way McKay or the facts name it ("Braided band", "Silicone band", "Charger").
- callouts: one product fills the shot. Point at 1 to 3 physical features he talks about or that the facts name
  (buttons, crown, ports, sensors, clasp, screen). Only features you can clearly see in this picture.
- Prefer what he is saying right now: if he says "this comes with two bands", label the two bands.
- Labels are short and plain. Use the words from the facts or from what he says.
- Never label something you cannot clearly see. A confidence below 0.6 means leave it out.
- Leave out hands, the table, and things that are not part of the product or what came with it.
- dimension: only for the OVERALL size of a whole item (its length, width or "Item dimensions" from the facts), when
  that item lies fully visible and flat in the picture and you can see both ends of that edge. Never for a part
  (the display, a button, the screen size). Otherwise null.
- use false when nothing is worth labeling, the product is mostly covered by hands, or the picture is blurry.

Required (the step needs this to work):
- Answer with the JSON above only. x and y are always numbers from 0 to 1000. Never invent a size: the dimension
  text must be copied from the facts.
