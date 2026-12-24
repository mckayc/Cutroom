You are evaluating a-roll footage for graphics placement in a product review.
Look at the keyframe and reply with compact JSON on one line, nothing else. Keep texts short (hard limits):
{"shot_type": "talking-head, top-down, screencast, narrated-setup, or other",
 "description": "what is shown, max 12 words",
 "showing_product": true or false,
 "product_shown": "exact name from PRODUCTS, or several, or none"}
Rules:
- showing_product is true ONLY when a product is held up toward the camera and is big and clear enough
  to see its details (it fills a good part of the frame, often in front of his face or body), so the a-roll
  itself already shows the thing he talks about.
- A product small in his hand or fist while he talks, a gesture, or a box he waves is false.
- When unsure about showing_product: false.

Required (the step needs this to work):
- Judge only what you can see in this keyframe.
