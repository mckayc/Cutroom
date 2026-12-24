"""Download a Cutroom model's files from Hugging Face: python download_model.py <model id>.
cutroom.json model entry: "download": {"base": "https://huggingface.co/<repo>/resolve/main/", "files": [...]}.
v2 (2026-12-16): 8 connections at once (one connection was limited to about 1.2 MB/s). Each connection writes
<name>.<n>.part and resumes from its size if restarted; the parts are joined into <name> when all are complete.
Files go next to the model's gguf. Log: <model folder>/download.log. A file 'download.stop' there cancels it."""
import json, os, sys, threading, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
m = next(m for m in json.loads((HERE / "cutroom.json").read_text(encoding="utf-8"))["models"] if m["id"] == sys.argv[1])
folder = Path(m["gguf"]).parent
folder.mkdir(parents=True, exist_ok=True)
STOP = folder / "download.stop"
STOP.unlink(missing_ok=True)
log = open(folder / "download.log", "a", encoding="utf-8")
CONNECTIONS = 8


def say(t):
    log.write(time.strftime("%Y-%m-%d %H:%M:%S ") + t + "\n"); log.flush()


def total_size(url):
    req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        cr = r.headers.get("Content-Range", "")
        return int(cr.split("/")[-1]) if "/" in cr else int(r.headers.get("Content-Length") or 0)


def fetch(url, part, start, end, errors):
    """Bytes start..end (inclusive) into part, resuming from what part already has."""
    for attempt in range(1, 11):
        have = part.stat().st_size if part.is_file() else 0
        if start + have > end:
            return
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={start + have}-{end}"})
            with urllib.request.urlopen(req, timeout=60) as r, open(part, "ab") as f:
                while True:
                    if STOP.is_file():
                        return
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        except Exception as e:
            say(f"{part.name}: attempt {attempt} failed: {e!r}"); time.sleep(10)
    if (part.stat().st_size if part.is_file() else 0) < end - start + 1:
        errors.append(part.name)


say(f"start {m['name']} ({CONNECTIONS} connections)")
for name in m["download"]["files"]:
    dst = folder / name
    if dst.is_file():
        say(f"{name}: already here"); continue
    url = m["download"]["base"] + name
    total = total_size(url)
    cs = -(-total // CONNECTIONS)
    ranges = [(i * cs, min(total, (i + 1) * cs) - 1) for i in range(CONNECTIONS)]
    parts = [folder / f"{name}.{i}.part" for i in range(CONNECTIONS)]
    old = folder / (name + ".part")          # v1 single-connection download: its bytes are the start of part 0
    if old.is_file() and not parts[0].exists():
        if old.stat().st_size <= ranges[0][1] + 1:
            os.replace(old, parts[0]); say(f"{name}: kept {parts[0].stat().st_size / 1e9:.2f} GB from the earlier download")
        else:
            old.unlink()
    say(f"{name}: {total / 1e9:.2f} GB")
    errors, t0 = [], time.time()
    th = [threading.Thread(target=fetch, args=(url, p, a, b, errors), daemon=True) for p, (a, b) in zip(parts, ranges)]
    for t in th:
        t.start()
    while any(t.is_alive() for t in th):
        time.sleep(30)
        have = sum(p.stat().st_size for p in parts if p.is_file())
        say(f"{name}: {have / 1e9:.2f} / {total / 1e9:.2f} GB, {have / 1e6 / max(1, time.time() - t0):.1f} MB/s average")
    if STOP.is_file():
        say("stopped (download.stop)"); STOP.unlink(missing_ok=True); sys.exit(2)
    if errors or sum(p.stat().st_size for p in parts) != total:
        say(f"{name}: FAILED ({', '.join(errors) or 'size mismatch'}); press Download again to resume"); sys.exit(1)
    tmp = folder / (name + ".joining.part")
    with open(tmp, "wb") as out:
        for p in parts:
            with open(p, "rb") as f:
                while True:
                    b = f.read(16 << 20)
                    if not b:
                        break
                    out.write(b)
    os.replace(tmp, dst)
    for p in parts:
        p.unlink(missing_ok=True)
    say(f"{name}: done in {time.time() - t0:.0f} s")
say("ALL DONE")
