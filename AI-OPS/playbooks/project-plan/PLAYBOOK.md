# Project plan (McKay's instructions)

McKay types instructions for a video in Cutroom ("Instructions for this project"), saved to
`_ai/mckay-notes.md`; his answers to questions are in `_ai/progress.json` (and `_ai/mckay-answers.md`).
Step `project-plan` (right after transcribe) turns them into `_ai/project-plan.json`:
aroll_order, banana_fill, never_cut, always_cut, broll_notes, graphics_notes, review_notes, unclear.

- No instructions and no answers: default plan, no AI call.
- Otherwise local Qwen maps the text to that JSON (free). File names are validated; anything it
  cannot map becomes a question for McKay, never a guess.
- Consumers: `scripts/assembly.py` (timeline order and banana fills, used by broll-plan and
  resolve-build), `cutlist.apply_plan_rules` (keep/cut quotes, applied without re-cutting),
  graphics-plan and broll-plan prompts (wishes), Claude review (review_notes).
- Saving instructions or an answer in Cutroom resets project-plan, broll-plan and resolve-build,
  so Continue redoes just those.

## Software

One line per Cutroom step, in the form `- **step-key** (name): software`. Cutroom shows the line for each step.

- **project-plan** (Read your instructions): `project_plan.py`. Local AI: Qwen4-35B-A3B IQ4_XS (local, `D:\AI\LLMs\gguf`) served by llama.cpp `llama-server` on port 8080, RTX 3060, text only. Reads `_ai/mckay-notes.md` and turns it into `_ai/project-plan.json`. Prompt: `prompts/project-plan.md`. With no notes it writes the default plan without AI.
