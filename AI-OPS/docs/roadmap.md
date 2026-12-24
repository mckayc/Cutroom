# Roadmap

## Phase 1: current-project prep

1. AI-OPS structure and starter files. Done 2026-12-14.
2. Test project: McKay preps one project folder. Build and test scripts against it.
   - Measure b-roll evaluation speed in quick and deep mode.
   - Check index accuracy on about 20 segments against the footage.
   - Verify Unsloth API address, Qwen4 vision support, ffmpeg and Whisper paths.
3. A-roll transcription with silence and false-start cut list.
4. B-roll index plus Resolve b-roll timeline with markers.
5. Product.md generation and folder naming for new projects.
6. Handoff package to Claude, tested on a real edit. Resolve execution playbook written 2026-12-14.
7. Cutlist v2 verification step: transcribe the stitched keep ranges and diff against the intended text before handoff (port of scripts/claude/cut/fix_leaks.py).
8. B-roll index quality gate: spot-check 20 segments per project against the footage.

## Phase 2: archive

- Backlog old projects with `_ai` sidecars, newest and highest-value categories first.
- Central catalog (SQLite) pointing at project files, so b-roll is searchable across projects.
- Reuse for comparison videos, Shorts, and thumbnails.
- Record published URL and which segments got used, to learn what usable means.

## Open questions

- Qwen4 runs with vision (mmproj). Open: test a 3 to 4 bit quant against the 1-bit UD-IQ1_S for b-roll accuracy.
- B-roll evaluation minutes of footage per minute of computer time, per mode.
- Accuracy target for the b-roll index. Wrong occasionally is fine. Invented shots are not.
- GPU contention rule when Resolve and local AI both want the RTX 3060.
- Retention: what gets deleted after publish, and when.
