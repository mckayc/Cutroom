r"""AI-OPS runner: a small MCP server (stdio, JSON-RPC 2.0, standard library only) that lets any MCP-capable
AI (Claude desktop/cloud via the desktop app, Claude Code, Codex, Cursor, Cline, Continue, Gemini CLI...)
run McKay's AI-OPS pipeline on this PC without DaVinci Resolve being open.

It is NOT a shell. Every tool is a fixed AI-OPS / Cutroom action; projects must be folders under the projects
root from Cutroom's config. A shared mailbox (AI-OPS/inbox) lets different AIs leave messages for each other.

Register (Claude desktop config, Codex, Cursor, Gemini CLI... all use the same command):
  command: C:\Python314\python.exe   args: ["D:\\AI\\AI-OPS\\tools\\aiops-runner\\server.py"]
"""
import json, os, subprocess, sys, time, urllib.request
from datetime import datetime
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[2]
CUTROOM = AI_OPS.parent / "Cutroom"
CFG = json.loads((CUTROOM / "cutroom.json").read_text(encoding="utf-8"))
PROJECTS = Path(CFG["projects_root"])
GPU_PY = Path(CFG.get("python", r"C:\claude-gpu\venv\Scripts\python.exe"))
URL = f"http://127.0.0.1:{CFG.get('port', 47865)}"   # Cutroom moved off 8765 on 2026-12-16 (DeskOS took it)
INBOX = AI_OPS / "inbox"
NO_WINDOW, DETACHED = 0x08000000, 0x00000008
LOG = AI_OPS / "logs" / "aiops-runner.log"
VERSION = "1.0"


def log(msg):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


def project_path(name):
    p = (PROJECTS / name).resolve()
    if PROJECTS.resolve() not in p.parents or not p.is_dir():
        raise ValueError(f"'{name}' is not a project folder under {PROJECTS}")
    return p


def cutroom(path, body=None, timeout=20):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "Origin": URL})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def cutroom_up():
    try:
        cutroom("/api/queue", timeout=3); return True
    except Exception:
        return False


def pids_matching(fragment):
    ps = subprocess.run(["powershell", "-NoProfile", "-Command",
                         f"Get-CimInstance Win32_Process | Where-Object {{$_.CommandLine -like '*{fragment}*' -and $_.Name -like 'python*'}} | ForEach-Object {{$_.ProcessId}}"],
                        capture_output=True, text=True, creationflags=NO_WINDOW, timeout=60)
    return [int(x) for x in ps.stdout.split() if x.isdigit()]


def start_cutroom():
    pyw = GPU_PY.with_name("pythonw.exe")
    subprocess.Popen([str(pyw if pyw.is_file() else GPU_PY), str(CUTROOM / "cutroom.py"), "--no-browser"], cwd=str(CUTROOM),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW | DETACHED)
    for _ in range(40):
        time.sleep(0.5)
        if cutroom_up():
            return True
    return False


# ---------------- tools ----------------
def t_status(a):
    out = {"cutroom": cutroom_up(), "projects_root": str(PROJECTS)}
    try:
        out["llm"] = urllib.request.urlopen("http://127.0.0.1:8080/v1/models", timeout=3).status == 200
    except Exception:
        out["llm"] = False
    try:
        g = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, creationflags=NO_WINDOW, timeout=10).stdout.strip()
        u, t, util = [x.strip() for x in g.split(",")]; out["gpu"] = f"{u}/{t} MB used, {util}% busy"
    except Exception:
        out["gpu"] = "unknown"
    out["resolve_running"] = bool(subprocess.run(["tasklist", "/FI", "IMAGENAME eq Resolve.exe"], capture_output=True, text=True,
                                                 creationflags=NO_WINDOW).stdout.count("Resolve.exe"))
    if out["cutroom"]:
        try:
            q = cutroom("/api/queue"); out["queue"] = [f"{i['project']}: {i['status']}" for i in q.get("items", [])]
        except Exception:
            pass
    return out


def t_list_projects(a):
    if cutroom_up():
        return cutroom("/api/projects")["projects"]
    return [p.name for p in sorted(PROJECTS.iterdir()) if p.is_dir() and not p.name.startswith((".", "_"))]


def t_project_status(a):
    project_path(a["project"])
    if not cutroom_up():
        start_cutroom()
    s = cutroom("/api/state?project=" + urllib.request.quote(a["project"]))
    return {"running_here": s.get("running_here"), "now": s.get("now"),
            "steps": [{"key": x["key"], "status": x["status"], "note": x.get("note", "")} for x in s["stages"]],
            "questions": s.get("questions", [])}


def t_run_step(a):
    project_path(a["project"])
    if not cutroom_up() and not start_cutroom():
        raise RuntimeError("Cutroom would not start")
    body = {"action": "run-step", "project": a["project"], "step": a["step"], "go": bool(a.get("resolve_is_free"))}
    if a.get("model"):
        body["model"] = a["model"]
    r = cutroom("/api/action", body); log(f"run_step {a} -> {r.get('msg')}"); return r


def t_run_steps(a):
    project_path(a["project"])
    if not cutroom_up() and not start_cutroom():
        raise RuntimeError("Cutroom would not start")
    for s in a["steps"]:
        if a.get("redo"):
            cutroom("/api/action", {"action": "reset", "project": a["project"], "step": s})
    r = cutroom("/api/action", {"action": "start", "project": a["project"], "steps": a["steps"], "model": a.get("model")})
    log(f"run_steps {a} -> {r.get('msg')}"); return r


def t_stop(a):
    project_path(a["project"])
    r = cutroom("/api/action", {"action": "stop", "project": a["project"]}); log(f"stop {a} -> {r.get('msg')}"); return r


def t_step_log(a):
    p = project_path(a["project"]); n = int(a.get("lines", 40))
    f = p / "_ai" / "logs" / (f"{a['step']}.log" if a.get("step") else "cutroom-run.log")
    if not f.is_file():
        return f"No log yet: {f.name}"
    return "\n".join(f.read_text(encoding="utf-8", errors="replace").splitlines()[-n:])


def t_restart_cutroom(a):
    if cutroom_up():
        try:
            if cutroom("/api/queue") and any(cutroom("/api/state?project=" + urllib.request.quote(n["name"])).get("running_here")
                                              for n in cutroom("/api/projects")["projects"][:30]):
                if not a.get("force"):
                    return "A step is running. Stop it first, or call again with force=true."
        except Exception:
            pass
    killed = pids_matching(r"Cutroom\cutroom.py")
    for pid in killed:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=NO_WINDOW)
    time.sleep(1.0)
    ok = start_cutroom(); log(f"restart_cutroom killed {killed} ok={ok}")
    return f"Cutroom restarted ({'up' if ok else 'NOT answering'}), stopped {len(killed)} old process(es)."


def t_llm(a):
    act = a["action"]
    if act not in ("start", "stop", "status"):
        raise ValueError("action must be start, stop or status")
    r = subprocess.run([str(GPU_PY), str(AI_OPS / "scripts" / "llm_server.py"), act], capture_output=True, text=True,
                       creationflags=NO_WINDOW, timeout=300)
    return (r.stdout + r.stderr)[-1500:]


def t_post_message(a):
    INBOX.mkdir(parents=True, exist_ok=True)
    msg = {"time": datetime.now().isoformat(timespec="seconds"), "from": a["sender"], "to": a.get("to", "any"),
           "project": a.get("project", ""), "text": a["text"]}
    with open(INBOX / "messages.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(msg) + "\n")
    return "Posted."


def t_read_messages(a):
    f = INBOX / "messages.jsonl"
    if not f.is_file():
        return []
    rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    me = a.get("to")
    rows = [r for r in rows if not me or r["to"] in (me, "any")]
    return rows[-int(a.get("last", 20)):]


S = lambda **p: {"type": "object", "properties": p, "required": [k for k, v in p.items() if not v.pop("optional", False)]}
STR = lambda d, optional=False: {"type": "string", "description": d, "optional": optional}
TOOLS = {
    "status": (t_status, "Is Cutroom up, is the local LLM (Qwen) loaded, GPU use, is Resolve running, the queue.", S()),
    "list_projects": (t_list_projects, "Video project folders with their next step.", S()),
    "project_status": (t_project_status, "Steps of one project, what is running now, open questions.", S(project=STR("Project folder name"))),
    "run_step": (t_run_step, "Run ONE pipeline step of a project now (like Cutroom's play button), even if it is done.",
                 S(project=STR("Project folder name"), step=STR("Step key, e.g. publish-info, transcribe, cutlist"),
                   model=STR("Cutroom model id, e.g. qwen4-iq4", True), resolve_is_free={"type": "boolean", "optional": True})),
    "run_steps": (t_run_steps, "Run several steps in order (skips done ones unless redo=true).",
                  S(project=STR("Project folder name"), steps={"type": "array", "items": {"type": "string"}},
                    redo={"type": "boolean", "optional": True}, model=STR("Cutroom model id", True))),
    "stop": (t_stop, "Stop the running step of a project.", S(project=STR("Project folder name"))),
    "step_log": (t_step_log, "Last lines of a step's log (or the run log).",
                 S(project=STR("Project folder name"), step=STR("Step key; empty = whole run log", True), lines={"type": "integer", "optional": True})),
    "restart_cutroom": (t_restart_cutroom, "Restart the Cutroom app (after AI-OPS/Cutroom files changed).", S(force={"type": "boolean", "optional": True})),
    "llm": (t_llm, "Start, stop or check the local Qwen llama-server.", S(action=STR("start, stop or status"))),
    "post_message": (t_post_message, "Leave a message for another AI or for McKay in the shared AI-OPS inbox.",
                     S(sender=STR("Who you are, e.g. claude-cloud, codex, gemini"), text=STR("The message"),
                       to=STR("Recipient or 'any'", True), project=STR("Project folder name", True))),
    "read_messages": (t_read_messages, "Read recent messages from the shared AI-OPS inbox.",
                      S(to=STR("Only messages for this name (plus 'any')", True), last={"type": "integer", "optional": True})),
}


def handle(msg):
    m, mid, p = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if m == "initialize":
        return {"protocolVersion": p.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                "serverInfo": {"name": "aiops-runner", "version": VERSION},
                "instructions": "Runs McKay's AI-OPS video pipeline and Cutroom on his PC. Not a shell. "
                                "Read D:\\AI\\AI-OPS\\AGENTS.md for the rules before changing anything."}
    if m == "ping":
        return {}
    if m == "tools/list":
        return {"tools": [{"name": k, "description": d, "inputSchema": s} for k, (_, d, s) in TOOLS.items()]}
    if m == "tools/call":
        fn = TOOLS.get(p.get("name"), (None,))[0]
        if not fn:
            raise ValueError(f"unknown tool {p.get('name')}")
        try:
            res = fn(p.get("arguments") or {})
            return {"content": [{"type": "text", "text": res if isinstance(res, str) else json.dumps(res, indent=1)}]}
        except Exception as e:
            log(f"error {p.get('name')}: {e!r}")
            return {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}
    raise KeyError(m)


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if "id" not in msg:          # notification (e.g. notifications/initialized)
            continue
        try:
            out = {"jsonrpc": "2.0", "id": msg["id"], "result": handle(msg)}
        except KeyError:
            out = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "Method not found"}}
        except Exception as e:
            out = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32000, "message": str(e)}}
        sys.stdout.write(json.dumps(out) + "\n"); sys.stdout.flush()


if __name__ == "__main__":
    main()
