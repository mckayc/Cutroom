# Learning from McKay's reviews (since 2026-12-16)

Cutroom > **Review & learn** (top bar). Three tabs: A-roll cuts, B-roll, Graphics.

1. **Review**: each row is one AI decision with its reason. 👍 / 👎, reason chips, an optional note. Cuts: play the
   sentence as recorded or as edited, and mark each removed piece "should keep" / "should cut". B-roll: the frame
   that is used. Graphics: the timeline frame with the graphic on it. Rows that McKay already changed in his own
   Resolve edit (Compare in Cutroom) arrive pre-filled (yellow tag). "What did it miss?" is saved per area.
   **Submit** saves to `feedback.json` (all projects, one row per decision).
2. **Learn** (Claude Code recommended, Local AI possible): `scripts/learn.py` reads all new feedback for the area
   plus its instruction files (`learning.AREAS`) and proposes **examples** (preferred: small models follow examples
   better than rules) and **instruction edits** (exact find/replace, only in the area's prompt files).
   Nothing changes until McKay ticks the changes and presses **Apply checked** (files are backed up first).
3. **Examples** (`examples/<area>.jsonl`) go into the prompts: the 3-5 most relevant per call (cut list per section,
   b-roll plan, graphics plan, b-roll graphics). Instruction files stay short.
4. **Test**: `scripts/learn_test.py` copies a reviewed project's `_ai` into `sandbox/<id>/<project>`, links the
   footage folders (junctions; nothing is copied or changed in the real project), re-runs the area's step with the
   new instructions (graphics are planned, not rendered) and scores the rows: marked pieces must come out as marked,
   👍 rows must stay the same, 👎 b-roll/graphics rows must change. Shows "X of N right before, Y of N after".
   Keep the change if better; **Undo** restores the files and removes its examples.

Files: `feedback.json`, `examples/`, `proposals/<id>.json` (+ `.backup/`, `.log`, `.test.log`).
Tested end to end on muvori 2026-12-16 ("Pico" cut as a pause marker: 0/1 before, 1/1 after with one example; test removed).

v2 (2026-12-17): click a b-roll or graphics image for the big view (same feedback controls, Prev/Next, "n of N · marked",
keys ← → G B Esc). Graphics rows show what McKay says while the graphic is up. "Submit" is now "Save feedback"
(stores marks only, shows the unsaved count); "Learn from saved feedback" saves unsaved marks first. Closing or
switching tabs with unsaved marks asks first.

v3 (2026-12-17): the A-roll cuts tab is the whole A-roll as a script, read like a book (paragraphs break at pauses,
about 25-70 words; same rule as Cut Review.md). Cut words are struck through (hover: the AI's reason). Select words,
or click struck words, for a dialog: Keep these / Cut these / The AI was right / Remove my mark, reason chips, note.
Marks: green outline = should keep, yellow wavy = should cut, green strike = cut you approved. Each paragraph has
▶ orig / ▶ edit (edit skips the struck words) with the current word highlighted; while it plays, clicking a word
jumps there. "Next edit" / "Prev edit" (keys N / P) and "✓ reviewed to here" / "Done reviewing" (cuts you didn't mark
count as right, so the Test knows they were approved). Feedback is still stored per sentence (same library and Test).
Cut Review.md uses the same script format: ~~cut words~~, the reasons under each paragraph, one McKay: line per paragraph.

v4 (2026-12-17): partly right cuts. Clicking a struck cut lists its words as buttons: tap the ones to bring back, Done.
Those become "keep" pieces; the rest of that cut become "ok" pieces (the AI was right, green strikethrough), so Learn and
Test see exactly where the cut should have started or ended. "Keep all of it" / "The AI was right (all of it)" do the
whole cut. Scoring: keep = must be heard, cut and ok = must stay cut. ■ Stop / S / space stops audio; ▶ edit plays
McKay's version (his keep/cut marks applied). His own cuts are amber strikethrough.
