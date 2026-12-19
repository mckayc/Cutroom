"""Restart Cutroom: wait for the old server to answer the request, stop it, start a fresh one.
Started by Cutroom's own "Restart Cutroom" button (action restart-cutroom)."""
import os, subprocess, sys, time
from pathlib import Path
old = int(sys.argv[1]) if len(sys.argv) > 1 else 0
time.sleep(1.5)
if old:
    subprocess.run(["taskkill", "/PID", str(old), "/F"], capture_output=True, creationflags=0x08000000)
time.sleep(1.0)
here = Path(__file__).resolve().parent
pyw = Path(sys.executable).with_name("pythonw.exe")
subprocess.Popen([str(pyw if pyw.is_file() else sys.executable), str(here / "cutroom.py"), "--no-browser"], cwd=str(here),
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 creationflags=0x08000000 | 0x00000008)
