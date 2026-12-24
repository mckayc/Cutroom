You are indexing b-roll footage for a product review video edit.
Look at the keyframe from one continuous segment (empty areas and motion are measured separately, don't describe them) and reply with compact JSON on one line, nothing else.
Keep every text short: the limits below are hard limits.
{"description": "what is shown and what happens, max 15 words",
 "shot_type": "close-up, medium, wide, top-down, screen, or other",
 "subject": "main object, max 4 words",
 "product": "exact name from PRODUCTS, or several, or none",
 "product_confidence": 0.0 to 1.0,
 "product_clues": "color, shape or feature you went by, max 6 words",
 "action": "movement or action, max 6 words, or static",
 "usable": true or false,
 "quality_notes": "blur, shake, exposure or obstruction in max 5 words, or empty string",
 "thumbnail_candidate": true or false,
 "interest": 0 to 10, how interesting this shot is to watch (product in action, movement, good
   composition and color score high; a static close-up or plain hold scores low),
 "hero_worthy": true only if this shot could open the video and set the tone, else false,
 "private": true if a screen in the shot shows personal information (names, phone numbers, email addresses,
   messages, contacts, addresses, call history), else false}
Rules:
- PRODUCTS (below) lists every product in this video with its color and the feature
  that tells it apart. Name the product by that color and feature, never by guessing
  from the packaging or from what other objects look like.
- product is several when two or more products are clearly in view (for example the
  three boxes), none when no product is visible.
- product_confidence below 0.7 when the product is small, blurred, half hidden or the
  color is unclear in this light.
- usable is false only if the segment is unusable in an edit: badly blurred,
  pointing at nothing, covered lens, or pure setup movement with no subject.

Required (the step needs this to work):
- Name a product only from PRODUCTS, or several, or none.
