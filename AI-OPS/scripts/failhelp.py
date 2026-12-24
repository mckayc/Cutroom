"""Plain-language help for a failed step (McKay 2026-12-16: a failure must come with instructions).
Shared by Cutroom (top card) and aiops.py (Edit Log). explain(text) -> (what, steps, actions)."""
import re

FAIL_RULES = [
    (r"Failed to authenticate|claude auth login|login reached its time limit",
     "Claude Code on this PC is signed out (its login expired). Only you can sign it back in.",
     ["Open PowerShell and run: claude auth login", "Sign in in the browser window that opens, then press Try again.",
      "Or switch this step to Local AI."], ["retry"]),
    (r"stopped by McKay",
     "You stopped this step before it finished.",
     ["Resume to carry on from where it stopped.", "Or start this step over from scratch."],
     ["resume", "restart"]),
    (r"MemoryError|RecursionError|IndexError|KeyError|TypeError|ValueError: |AttributeError|ZeroDivisionError",
     "The step hit a bug in its code (not a problem with your footage).",
     ["Press Copy log for Claude and paste it into Claude: it finds and fixes the bug.",
      "Then press Try again. Finished steps are kept."], ["retry"]),
    (r"Resolve has the project '.*' open, but this Cutroom project uses",
     "Resolve has a different video's project open, so nothing was exported.",
     ["Open this video's project in Resolve (the name is in the message below), or pick that other video in Cutroom.",
      "Press Try again."], ["retry"]),
    (r"No timeline is open|No project is open",
     "Resolve has nothing open to export.",
     ["In Resolve, open the project and the timeline you want.", "Press Try again."], ["retry"]),
    (r"Render did not finish|did not accept|could not add the render job|already rendering",
     "Resolve could not render the video.",
     ["Open Resolve's Deliver page: the render queue shows the reason (full disk, offline media, another render).",
      "Fix that, then press Try again."], ["retry"]),
    (r"failures \d+|Expecting (property|',')|no JSON|JSONDecode|Unterminated string",
     "The local AI sent back unreadable answers for a few items. That is a glitch, not a problem with your footage.",
     ["Press Try again. It redoes only the failed items, usually in under a minute.",
      "If it fails again, press Continue anyway. The results are saved; the few failed items count as unknown."],
     ["retry", "continue"]),
    (r"llama-server failed|Endpoint .* NOT reachable|Connection refused|Qwen did not start|failed to start",
     "The local AI (Qwen) did not start.",
     ["Look at the GPU bar at the top. If it is nearly full, Resolve or another app is using the graphics memory: "
      "stop any Resolve render or close the other app.",
      "Press Load next to Qwen and wait for 'Qwen loaded'.", "Press Try again."], ["retry"]),
    (r"CUDA out of memory|out of memory|OOM",
     "The graphics card ran out of memory.",
     ["Stop any render in Resolve, or close Resolve for a moment.", "Press Try again."], ["retry"]),
    (r"Resolve is not reachable|could not be started|DaVinciResolveScript",
     "Cutroom could not talk to DaVinci Resolve.",
     ["Open Resolve and wait until the project manager or a project is showing.",
      "In Resolve: Preferences > System > General > External scripting using: Local. Restart Resolve after changing it.",
      "Press Try again."], ["retry"]),
    (r"McKay is working in Resolve|Stopped without changes",
     "Nothing went wrong: it waited because you were working in Resolve, so it did not touch your timeline.",
     ["When you are done in Resolve, press Try again.",
      "Or press Build anyway: it builds right away (your timelines are kept; it adds a new one)."], ["retry", "go"]),
    (r"HyperFrames failed|hyperframes",
     "A graphic could not be rendered.",
     ["Press Try again (a busy computer sometimes times out).",
      "If it fails again, press Copy log for Claude and paste it into Claude."], ["retry"]),
    (r"No B-Roll folder|No A-Roll|not found|FileNotFoundError|No such file",
     "A file or folder this step needs is missing.",
     ["Press Open folder and check that the footage is in A-Roll and B-Roll (and the product .md files are there).",
      "Press Try again."], ["retry", "folder"]),
]


def explain(text):
    for pat, what, steps, actions in FAIL_RULES:
        if re.search(pat, text or "", re.I):
            return what, steps, actions
    return ("The step stopped with an error.",
            ["Press Try again.", "If it fails twice, press Copy log for Claude and paste it into Claude: it explains and fixes it."],
            ["retry"])
