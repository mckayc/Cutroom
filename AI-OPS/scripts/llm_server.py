#!/usr/bin/env python3
r"""Manage the local llama-server for AI-OPS jobs.

  aiops.py llm start|stop|status

Starts llama-server with Qwen4 vision model on http://127.0.0.1:8080/v1,
waits until healthy. Stop kills the recorded process. Nothing runs when
no job needs it, so VRAM stays free for Resolve.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[1]
CONFIG = json.loads((AI_OPS / "config" / "ai-ops.json").read_text(encoding="utf-8"))
LLM = CONFIG.get("local_llm", {})
SERVER_EXE = LLM.get("llama_server", r"D:\AI\llama.cpp\llama-server.exe")
MODEL = os.environ.get("AIOPS_LLM_GGUF") or LLM.get("model_gguf", r"D:\AI\LLMs\gguf\Qwen4-35B-A3B\UD-IQ1_S\Qwen4-35B-A3B-UD-IQ1_S-00001-of-00002.gguf")
MMPROJ = os.environ.get("AIOPS_LLM_MMPROJ") or LLM.get("mmproj", r"D:\AI\LLMs\gguf\Qwen4-35B-A3B\mmproj-F16.gguf")
PORT = int(LLM.get("port", 8080))
BASE = f"http://127.0.0.1:{PORT}/v1"
LOG = AI_OPS / "logs" / "llama-server.log"
PID_FILE = AI_OPS / "logs" / "llama-server.pid"
STOP_FILE = AI_OPS / "logs" / "llama-server.stop"
MODEL_FILE = AI_OPS / "logs" / "llama-server.model"   # which gguf the running server loaded


def healthy(timeout=3):
    try:
        req = urllib.request.Request(BASE + "/models")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except Exception:
        return None


def start(wait_seconds=900):
    models = healthy()
    if models:
        running = MODEL_FILE.read_text(encoding="utf-8").strip() if MODEL_FILE.is_file() else ""
        if running and Path(running).name != Path(MODEL).name:
            print(f"llama-server is running {Path(running).name}; switching to {Path(MODEL).name}.")
            stop()
        else:
            print(f"llama-server already running at {BASE} ({Path(running or MODEL).name})")
            return 0
    for label, path in [("llama-server", SERVER_EXE), ("model", MODEL), ("mmproj", MMPROJ)]:
        if not Path(path).is_file():
            print(f"Missing {label}: {path}")
            return 1
    LOG.parent.mkdir(parents=True, exist_ok=True)
    cmd = [SERVER_EXE, "-m", MODEL, "--mmproj", MMPROJ,
           "--alias", "qwen4", "--host", "127.0.0.1", "--port", str(PORT),
           "-ngl", "99", "--n-cpu-moe", "30", "-c", "16384",
           "--jinja", "--temp", "0.1"] + os.environ.get("AIOPS_LLM_ARGS", "").split()
    print("Starting wrapper for:", " ".join(cmd))
    STOP_FILE.unlink(missing_ok=True)
    cmd = [sys.executable, str(Path(__file__).resolve()), "serve"]
    log_file = open(LOG, "ab")
    # DETACHED + BREAKAWAY so the server survives the SSH session that started it
    flags = (getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
             | 0x08000000   # CREATE_NO_WINDOW (hidden console, no blank window; was DETACHED)
             | 0x01000000)  # CREATE_BREAKAWAY_FROM_JOB
    try:
        proc = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT,
                                creationflags=flags, close_fds=True)
    except OSError:
        proc = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    # wrapper writes the server pid file
    print(f"Started pid {proc.pid}, waiting for health at {BASE} ...")
    started = time.time()
    while time.time() - started < wait_seconds:
        if proc.poll() is not None:
            print(f"llama-server exited with code {proc.returncode}. Log tail:")
            print(LOG.read_bytes()[-3000:].decode(errors="ignore"))
            return 1
        models = healthy()
        if models:
            print(f"Healthy after {time.time() - started:.0f}s: {json.dumps(models)[:300]}")
            return 0
        time.sleep(5)
    print(f"Not healthy after {wait_seconds}s. Log tail:")
    print(LOG.read_bytes()[-3000:].decode(errors="ignore"))
    return 1


def serve():
    """Wrapper: owns the server child, kills it when STOP_FILE appears.
    Needed because a detached breakaway process cannot be killed by the
    SSH account that started it, but its own parent can kill it."""
    cmd = [SERVER_EXE, "-m", MODEL, "--mmproj", MMPROJ,
           "--alias", "qwen4", "--host", "127.0.0.1", "--port", str(PORT),
           "-ngl", "99", "--n-cpu-moe", "30", "-c", "16384",
           "--jinja", "--temp", "0.1"] + os.environ.get("AIOPS_LLM_ARGS", "").split()
    log_file = open(LOG, "ab")
    proc = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT,
                            creationflags=0x08000000 if os.name == "nt" else 0)
    PID_FILE.write_text(str(proc.pid), encoding="utf-8")
    MODEL_FILE.write_text(MODEL, encoding="utf-8")
    while proc.poll() is None:
        if STOP_FILE.is_file():
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
            break
        time.sleep(2)
    STOP_FILE.unlink(missing_ok=True)
    PID_FILE.unlink(missing_ok=True)
    return 0


def stop():
    LOG.parent.mkdir(parents=True, exist_ok=True)
    STOP_FILE.write_text("stop", encoding="utf-8")
    for _ in range(15):
        if not healthy():
            print("llama-server stopped.")
            STOP_FILE.unlink(missing_ok=True)
            PID_FILE.unlink(missing_ok=True)
            return 0
        time.sleep(2)
    STOP_FILE.unlink(missing_ok=True)
    if PID_FILE.is_file():
        pid = PID_FILE.read_text(encoding="utf-8").strip()
        result = subprocess.run(["taskkill", "/PID", pid, "/T", "/F"],
                                capture_output=True, text=True)
        print(result.stdout.strip() or result.stderr.strip())
        if not healthy():
            PID_FILE.unlink(missing_ok=True)
        else:
            print(f"Server still up. Pid file kept (pid {pid}). "
                  "If taskkill says Access denied, stop it from an admin terminal "
                  "or Task Manager.")
    else:
        print("No pid file. Nothing recorded as running.")
    print("Healthy now:", bool(healthy()))
    return 0


def status():
    models = healthy()
    print(f"Endpoint {BASE}: {'UP ' + json.dumps(models)[:300] if models else 'down'}")
    if PID_FILE.is_file():
        print("Recorded pid:", PID_FILE.read_text(encoding="utf-8").strip())
    return 0


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    sys.exit({"start": start, "stop": stop, "status": status,
              "serve": serve}.get(action, status)())
