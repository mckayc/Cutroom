r"""Run a pipeline step with the 'muse' engine: the local step first (so every output file and format exists),
then a job file is dropped in AI-OPS\inbox\muse-jobs for Muse (McKay's agent, reached over SSH) to review and
improve those outputs with the step's rules (config/engines.json). Muse writes <job>.done.json when finished.
Outputs are backed up first and restored if Muse leaves them broken. If Muse does not answer within the
timeout, the local result is kept and the run continues, so an overnight queue never stalls on this step.
Called by aiops.py when engines.engine(step) == 'muse'.

Usage: muse_step.py <step> <local_script> <args...>
Env: AIOPS_MUSE_TIMEOUT_MIN (default 90), AIOPS_MUSE_INBOX (default AI-OPS\inbox\muse-jobs),
     AIOPS_MUSE_POLL_S (default 20).
"""
import json, os, re, shutil, subprocess, sys, time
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
- When unsure, leave it as the local step wrote it and note the question in your changes list.
- Check for a <job>.timeout.json marker before editing. If it exists, do not edit anything.
- When done, write the done file named in the job JSON with a plain list of what you changed and why
  (or an empty list for no changes).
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


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "project"


def main():
    step, script, args = sys.argv[1], sys.argv[2], sys.argv[3:]
    print(f"Engine: Muse for {step} (local step first, then Muse review)", flush=True)
    rc = subprocess.call([sys.executable, script, *args])
    if rc != 0:
        print(f"The local part of {step} failed (exit {rc}); Muse was not asked.")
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
    inbox = Path(os.environ.get("AIOPS_MUSE_INBOX") or (AI_OPS / "inbox" / "muse-jobs"))
    inbox.mkdir(parents=True, exist_ok=True)
    timeout_min = float(os.environ.get("AIOPS_MUSE_TIMEOUT_MIN") or 90)
    poll_s = float(os.environ.get("AIOPS_MUSE_POLL_S") or 20)
    job_id = (f"{time.strftime('%Y%m%d-%H%M%S')}-{slug(Path(fields['source_root']).name)}"
              f"{'-v' + str(fields['version']) if fields['version'] >= 2 else ''}-{step}")
    task = (cfg.get("muse_task") or cfg.get("claude_task", "")).replace("<project>", str(project))
    job = {
        "id": job_id,
        "step": step,
        "project": str(project),
        "project_name": Path(fields["source_root"]).name,
        **fields,
        "outputs": cfg["outputs"],
        "task": task,
        "rules": RULES.format(project=project, outputs=", ".join(cfg["outputs"]), task=task,
                              version=fields["version"], version_label=fields["version_label"],
                              source_root=fields["source_root"]),
        "backup": str(bak),
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "timeout_min": timeout_min,
        "done_file": str(inbox / f"{job_id}.done.json"),
        "timeout_file": str(inbox / f"{job_id}.timeout.json"),
        "status": "waiting",
    }
    job_file = inbox / f"{job_id}.json"
    job_file.write_text(json.dumps(job, indent=2), encoding="utf-8")
    print(f"Muse job written: {job_file.name}. Waiting up to {timeout_min:g} min for the review.", flush=True)
    done_file = Path(job["done_file"])
    t0 = time.time()
    last_note = 0.0
    result = None
    while time.time() - t0 < timeout_min * 60:
        if done_file.is_file():
            try:
                result = json.loads(done_file.read_text(encoding="utf-8"))
            except ValueError:
                result = {"status": "done", "changes": ["(done file was not readable JSON)"]}
            break
        waited = time.time() - t0
        if waited - last_note >= 300:
            print(f"Still waiting for Muse on {step} ({waited / 60:.0f} min).", flush=True)
            last_note = waited
        time.sleep(poll_s)
    if result is None:
        Path(job["timeout_file"]).write_text(json.dumps(
            {"id": job_id, "timed_out": time.strftime("%Y-%m-%d %H:%M:%S"),
             "note": "Muse did not answer in time. Local result kept. Do not edit the outputs now."},
            indent=2), encoding="utf-8")
        print(f"Muse did not answer within {timeout_min:g} min. Local result kept, run continues. "
              f"Local versions backed up in {bak.relative_to(project)}.", flush=True)
        print("CHANGES: none (Muse review skipped, timeout)")
        return 0
    # a broken JSON output is put back from the backup
    restored = []
    for o in outs:
        if o.suffix == ".json" and o.is_file():
            try:
                json.loads(o.read_text(encoding="utf-8"))
            except ValueError:
                shutil.copy2(bak / o.name, o)
                restored.append(o.name)
                print(f"Muse left {o.name} unreadable: restored the local version.")
    changes = result.get("changes") or []
    print(f"Muse review finished in {time.time() - t0:.0f} s. Local versions backed up in {bak.relative_to(project)}.")
    if changes:
        print("CHANGES:")
        for c in changes:
            print(f"- {c}")
    else:
        print("CHANGES: none")
    if restored:
        print(f"Restored from backup: {', '.join(restored)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
