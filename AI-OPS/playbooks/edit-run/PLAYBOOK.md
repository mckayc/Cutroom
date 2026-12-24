# Edit run ("run the video editing prep script for <project>")

When McKay asks you to run the editing prep script, the edit, or "do your thing" on a project folder:

1. Start it in the background (so your command timeout cannot kill it), on Windows:
   C:\claude-gpu\venv\Scripts\python.exe "D:\AI\AI-OPS\scripts\aiops.py" edit "<project folder>" --agent <your name> --background
   Your name is Claude, Muse, Unsloth, or whatever agent you are. Use only the `edit` command, not single steps.
2. Check progress every few minutes with `aiops.py status "<project folder>"` (it says STILL RUNNING or that the
   process died) or read "<project>\Edit Log.md". It takes 30+ minutes. Only one edit run at a time on this PC;
   a second one refuses to start until the first ends.
3. If it stops: the log's Next step line gives the reason and _ai\logs\<step>.log has the full output.
   Fix only the cause, then run the same command again; finished steps are skipped (--force redoes them).
   Do not change scripts during a test run; if a script is broken, stop and tell McKay.
   Unclear calls (file roles, A-roll order) never stop the run: they appear under "Questions for McKay"
   in Edit Log.md. Add your own the same way: aiops.py log "<project folder>" question "<assumption made>".
   If resolve-build says Resolve is not reachable (e.g. you run under another Windows account), leave it:
   report it, and Claude or McKay runs `edit` again from McKay's account to finish that step.
   If it stopped at resolve-build because McKay is working in Resolve, tell him; add --go only when he says Resolve is free.
4. Review: read _ai\cut-list.md and _ai\broll-plan.md (see their playbooks), make only needed changes,
   and write each change and why to _ai\agent-report.md. Then log it:
   ...\aiops.py log "<project folder>" note "review done: <n> changes" --by <your name>
5. Tokens: local AI (Qwen) tokens are logged automatically per step. If you can see your own token use
   (cloud or local), log the running total after the edit run and again after the review:
   ...\aiops.py log "<project folder>" tokens <total> "after review" --by <your name>
   If you cannot see it, write "agent tokens: not available" in _ai\agent-report.md. Never guess a number.
6. Reply with the Results lines from "Edit Log.md" and anything you could not do.

## Software

- Runner: `scripts/aiops.py edit` (Python in the GPU venv (`C:\claude-gpu\venv`)), shown and controlled in Cutroom (`D:\AI\Cutroom`, local web page at 127.0.0.1:47865).
- Progress log: `scripts/progress.py` writes `Edit Log.md` and `_ai/progress.json`.
- Each step's software is listed in its own playbook under "Software" and on the step's instructions in Cutroom.
- **claude** / **claude-review** (Claude review): Claude (cloud), only when you paste the prompt Cutroom copies or ask in chat. The only step that uses cloud tokens.
- **gfx** (Approve graphics): you, in Cutroom's graphics review. No AI.
- **open** (Open in Resolve): DaVinci Resolve Studio scripting API via `open_in_resolve.py`. No AI.
- Cloud AI (Claude) is not used by the run. Claude only works when McKay pastes a prompt or asks in chat.

## Direct the AI (McKay, 2026-12-17)
Every step's 🎯 button in Cutroom opens "Direct the AI". The prompt files in playbooks/*/prompts are the DEFAULTS and
are not edited there. McKay's choices live in config/directions.json (history in logs/directions-history):
- Default rules: bullet rules under a "Rules:" style heading can be switched off or reworded (↺ restores them).
  Every other line (the task, the JSON answer format) is locked so a change can't break the step.
- Your rules: added at the end of the prompt and they win over the defaults. Each can be for all videos or one video.
- Settings: rules that live in code (cut list repeats and full sentences, longest pause; b-roll amount, Setup/Mic Test
  files and their b-roll, face on "let me show you"; phone screen recording side, name tags; graphics per minute).
- scripts/directions.py composes the prompt (apply) and reads settings (setting); every run writes
  _ai/directions-used.json with what the AI was told. A change in rules or settings re-runs the step instead of
  reusing the old result.
- "Test on this video" runs the step in a sandbox (scripts/directions_test.py, results in learning/direction-tests)
  and lists what changed. Learn now proposes new rules for this list instead of editing the default files.
When you (Claude) change a step's behaviour for McKay, prefer adding a setting or default rule here over hidden code.
