# Handoff to Claude for editing

Prep is done when the project's `_ai` folder contains:

- [ ] `project.md` with status, constraints, embargo or exclusivity dates, and notes
- [ ] `product.md` with ASIN, specs, and claims to verify
- [ ] `aroll-transcript.md` and `aroll-transcript.json` with word-level timestamps
- [ ] `cut-list.md` with proposed cuts, reasons, and confidence flags
- [ ] `broll-index.md` and `broll-index.json` with segment descriptions and timestamps
- [ ] Resolve b-roll timeline file or marker list, if generated
- [ ] `summary.json` saying what ran, what failed, and what needs a human

Claude: read `project.md` first. Search the b-roll index for segments instead of reading it whole.
Treat low-confidence cuts and segments as questions, not instructions.
McKay's editing rules are in `AGENTS.md` in AI-OPS and in his Video Editing Playbook in docs/guides.


## Updated 2026-12-14

Banana sections are held (muted, blue marker), not removed. Execution steps, track standard, audio check, and report format: `playbooks/resolve-execution/PLAYBOOK.md`.
