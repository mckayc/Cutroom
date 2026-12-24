r"""Run a pipeline step with the 'claude' engine: the local step first (so every output file and format exists),
then Claude Code on this PC reviews and improves those outputs with the step's rules (config/engines.json).
Claude Code uses McKay's Claude plan (claude -p, headless). Outputs are backed up first and restored if Claude
leaves them broken. Called by aiops.py when engines.engine(step) == 'claude'.

Usage: claude_step.py <step> <local_script> <args...>
"""
import json, os, shutil, subprocess, sys, time
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_OPS / "scripts"))
import engines

RULES = """You are running one step of McKay's AI-OPS video pipeline (YouTube channel GoTechGeek) on his Windows PC.
Read D:\\AI\\AI-OPS\\AGENTS.md first and follow it. Project folder (work root): {project}
Version: {version_label} (version {version}). Source project (shared footage): {source_root}
Outputs belong in the work root above. For Version 2 and up that is the "version N" folder inside the
source project; its A-Roll, B-Roll and Product Info are links to the shared source, never edit through them.
The local version of this step has just run and written: {outputs}
YOUR TASK: {task}
Hard rules:
- Only change the output files listed above (and only through the function named in the task, if one is named).
- Never delete, rename or move source footage. Never touch DaVinci Resolve. Never use em dashes. No prices.
- Keep every file's structure/format exactly as it is, so the next steps can read it.
- When unsure, leave it as the local step wrote it.
- Finish with a short plain list headed CHANGES: of what you changed and why (or 'CHANGES: none').
"""


def version_fields(work):
    """Version identity for job files. aiops.py passes the work root as the
    project argument and sets AIOPS_VERSION / AIOPS_SOURCE_ROOT /
    AIOPS_WORK_ROOT; the folder name is the fallback when run by hand."""
    work = Path(work)
    try:
        number = int(os.environ.get("AIOPS_VERSION") or 0) or None
    except ValueError:
        number = None
    if number is None:
        number = int(work.name[8:]) if work.name.startswith("version ") and work.name[8:].isdigit() else 1
    source = os.environ.get("AIOPS_SOURCE_ROOT") or str(work.parent if number >= 2 else work)
    return {"version": number,
            "version_label": "Default" if number == 1 else f"Version {number}",
            "source_root": source, "work_root": str(work)}


def find_claude():
    for c in (shutil.which("claude"), Path.home() / ".local" / "bin" / "claude.exe",
              Path(os.environ.get("APPDATA", "")) / "npm" / "claude.cmd"):
        if c and Path(c).is_file():
            return str(c)
    return None


def main():
    step, script, args = sys.argv[1], sys.argv[2], sys.argv[3:]
    print(f"Engine: Claude for {step} (local step first, then Claude Code review)", flush=True)
    rc = subprocess.call([sys.executable, script, *args])
    if rc != 0:
        print(f"The local part of {step} failed (exit {rc}); Claude was not run.")
        return rc
    project = Path(next(a for a in args if not a.startswith("-"))).resolve()  # work root
    fields = version_fields(project)
    cfg = engines.defaults()[step]
    outs = [project / o for o in cfg["outputs"]]
    bak = project / "_ai" / "engine-backups" / f"{step}-{time.strftime('%Y%m%d-%H%M%S')}"
    bak.mkdir(parents=True, exist_ok=True)
    for o in outs:
        if o.is_file():
            shutil.copy2(o, bak / o.name)
    # Job record beside the backups (work root _ai), same fields as muse jobs.
    (bak / "job.json").write_text(json.dumps(
        {"step": step, "project": str(project),
         "project_name": Path(fields["source_root"]).name, **fields,
         "outputs": cfg["outputs"], "backup": str(bak),
         "created": time.strftime("%Y-%m-%d %H:%M:%S")}, indent=2), encoding="utf-8")
    exe = find_claude()
    if not exe:
        print("Claude Code is not installed on this PC, so only the local result was made. Install it (PowerShell: "
              "irm https://claude.ai/install.ps1 | iex), run 'claude' once to sign in, or switch this step to Local.")
        return 4
    prompt = RULES.format(project=project, outputs=", ".join(cfg["outputs"]),
                          task=cfg["claude_task"].replace("<project>", str(project)),
                          version=fields["version"], version_label=fields["version_label"],
                          source_root=fields["source_root"])
    tools = ["Read", "Edit", "Write", "Glob", "Grep", "Bash(python *)", "Bash(python.exe *)", "Bash(ffmpeg *)", "Bash(ffprobe *)",
             r"Bash(C:\claude-gpu\venv\Scripts\python.exe *)", r"Bash(D:\AI\ffmpeg\ffmpeg.exe *)"]
    t0 = time.time()
    try:
        p = subprocess.Popen([exe, "-p", prompt, "--allowedTools", ",".join(tools), "--permission-mode", "acceptEdits",
                              "--add-dir", str(AI_OPS)], cwd=str(project), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", creationflags=0x08000000)
        for line in p.stdout:
            print(line.rstrip(), flush=True)
        rc = p.wait(timeout=2400)
    except Exception as e:
        print(f"Claude Code could not run ({e}). The local result is kept.")
        return 5
    # a broken JSON output is put back from the backup
    for o in outs:
        if o.suffix == ".json" and o.is_file():
            try:
                json.loads(o.read_text(encoding="utf-8"))
            except ValueError:
                shutil.copy2(bak / o.name, o)
                print(f"Claude left {o.name} unreadable: restored the local version.")
                rc = rc or 6
    print(f"Claude review finished in {time.time() - t0:.0f} s (exit {rc}). Local versions backed up in {bak.relative_to(project)}.")
    return rc


if __name__ == "__main__":
    sys.exit(main())
