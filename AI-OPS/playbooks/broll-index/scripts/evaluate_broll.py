#!/usr/bin/env python3
r"""Evaluate B-Roll with a local vision model and build the b-roll index.

Scene detection and keyframes are deterministic (PyAV). Descriptions come from
an OpenAI-compatible local endpoint (Unsloth Studio or llama-server).

Outputs in the project _ai folder:
  broll-index.json          machine readable, for Claude and scripts
  broll-index.md            human readable summary
  broll-contact-sheet.html  keyframes next to descriptions, for verification
  broll-cache/              per-clip cache, unchanged clips are skipped
  broll-frames/             keyframe images kept for verification

Endpoint config (environment):
  AIOPS_LLM_BASE   default http://127.0.0.1:8080/v1 (AI-OPS llama-server, auto-started)
  AIOPS_LLM_KEY    bearer key if the endpoint needs one
  AIOPS_LLM_MODEL  model id, default qwen4

Usage (shared GPU venv):
  C:\claude-gpu\venv\Scripts\python.exe evaluate_broll.py "<project>" [--dry-run] [--force] [--check]
"""
import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
import sys as _sys
from pathlib import Path as _P
_sys.path.insert(0, str(_P(__file__).resolve().parents[3] / "scripts"))
from product_files import product_files  # noqa: E402  (Product Info folder, or _ai/products in older projects)
import broll_source  # noqa: E402  (project b-roll source filter, e.g. Pixel 7 Pro only)

# Version work roots: the project arg is the WORK root. Default version work root is the
# project root; version N>=2 work root is <project>/version N (holds _ai, Assets, Edit Log)
# and source footage stays at the SOURCE root: AIOPS_SOURCE_ROOT if set, else the parent of
# a "version N" work root that has A-Roll/B-Roll, else the work root itself.
def version_number(work):
    try:
        n = int(os.environ.get("AIOPS_VERSION") or 0)
    except ValueError:
        n = 0
    if n >= 1:
        return n
    m = re.fullmatch(r"version (\d+)", Path(work).name, re.I)
    return int(m.group(1)) if m else 1


def source_root(work):
    work = Path(work)
    env = os.environ.get("AIOPS_SOURCE_ROOT")
    if env:
        return Path(env)
    if re.fullmatch(r"version \d+", work.name, re.I) and ((work.parent / "A-Roll").is_dir() or (work.parent / "B-Roll").is_dir()):
        return work.parent
    return work


def resolve_source(work, rel):
    """A relative source path stored in an index/manifest (A-Roll/Review.mkv) against the source root."""
    p = Path(rel)
    if p.is_absolute():
        return p
    src = source_root(work) / p
    return src if src.exists() or not (Path(work) / p).exists() else Path(work) / p


MEDIA = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".mts", ".m2ts"}
def _local_prompt(name, default):
    """The prompt the local model gets, from playbooks/<playbook>/prompts/<name>.md (editable in
    Cutroom: Instructions on the step). Falls back to the built-in text if the file is missing."""
    import hashlib
    from pathlib import Path as _P
    f = _P(__file__).resolve().parents[1] / "prompts" / f"{name}.md"
    try:
        t = f.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n")
    except OSError:
        return default, ""
    try:  # McKay's rules from Cutroom "Direct the AI" (2026-12-17); default rules switched off are left out
        import sys as _sys
        _sys.path.insert(0, str(_P(__file__).resolve().parents[3] / "scripts")); import directions as _dir
        t = _dir.apply(name, t)
    except Exception as _e:  # noqa: BLE001
        print(f"Your rules were not added ({_e}); using the default instructions.")
    return t, ("" if t == default else "+" + hashlib.sha1(t.encode()).hexdigest()[:6])


PROMPT_VERSION = "broll-v6+analyze-v3"   # v6 (2026-12-19): interest and hero_worthy, so McKay interest rule lands  # v5: private (personal info on a screen)  # v4: only fields the pipeline reads  # v2: product id + activity; analyze-v3: empty zones and motion per segment
# v3 (2026-12-16): short answers, 4-moment strip for busy segments, duplicate keyframes reuse answers (frame_select.py)
STRIP_MOTION = 25.0   # segment motion (0-255 mean change) from which the AI also gets the 4-moment strip: top ~third
SAMPLE_FPS = 2.0
SCENE_THRESHOLD = 28.0
MIN_SEGMENT = 2.0
MAX_SEGMENT = 15.0

PROMPT, _PV = _local_prompt("broll", PROMPT_DEFAULT := """You are indexing b-roll footage for a product review video edit.
Look at the keyframe from one continuous segment and reply with JSON only:
{"description": "one or two sentences, what is shown and what happens",
 "shot_type": "close-up, medium, wide, top-down, screen, or other",
 "subject": "main product or object shown",
 "product": "exact name from PRODUCTS, or several, or none",
 "product_confidence": 0.0 to 1.0,
 "product_clues": "the color, shape or feature you went by",
 "action": "what movement or action happens, or static",
 "activity": "static, slow, or busy",
 "empty_area": "the part of the frame that is plain background with nothing happening (top-left, top, top-right, left, right, bottom-left, bottom, bottom-right), or none",
 "usable": true or false,
 "quality_notes": "blur, shake, exposure, obstruction, or empty string",
 "thumbnail_candidate": true or false,
 "tags": ["short", "searchable", "words"]}
Product rules:
- PRODUCTS (below) lists every product in this video with its color and the feature
  that tells it apart. Name the product by that color and feature, never by guessing
  from the packaging or from what other objects look like.
- product is several when two or more products are clearly in view (for example the
  three boxes), none when no product is visible.
- product_confidence below 0.7 when the product is small, blurred, half hidden or the
  color is unclear in this light.
usable is false only if the segment is unusable in an edit: badly blurred,
pointing at nothing, covered lens, or pure setup movement with no subject.""")
PROMPT_VERSION += _PV


def product_names(project):
    out = []
    for f in product_files(source_root(project)):
        title = re.sub(r"^[A-Z0-9]{10} - ", "", f.stem)
        out.append(" ".join(re.split(r"[,.(]| - 20\d\d", title)[0].split()[:6]).strip())
    return out


def product_key(project):
    """One line per product for the vision model: short name, color variant, telling feature.
    Read from the Amazon product files (Product Info folder, or _ai/products in older projects)."""
    lines = []
    for f in product_files(source_root(project)):
        title = re.sub(r"^[A-Z0-9]{10} - ", "", f.stem)
        name = " ".join(re.split(r"[,.(]| - 20\d\d", title)[0].split()[:6]).strip()
        text = f.read_text(encoding="utf-8", errors="replace")
        color = re.search(r"\*\*Color:\*\*\s*(.+)", text)
        about = text.split("## About this item", 1)[-1] if "## About this item" in text else ""
        bullets = [b.strip()[2:] for b in about.splitlines() if b.strip().startswith("- ")][:2]
        feat = " ".join(b.split(":", 1)[-1].strip() for b in bullets[1:2])[:260]
        full_title = text.splitlines()[0].lstrip("# ").strip() if text else title
        lines.append(f"- {name}: color {color.group(1).strip() if color else 'unknown'}. "
                     f"Title: {full_title[:150]}. Feature: {feat}")
    return "\n".join(lines)


ZONES = {"top-left": (0, 0), "top": (0, 1), "top-right": (0, 2), "left": (1, 0), "center": (1, 1),
         "right": (1, 2), "bottom-left": (2, 0), "bottom": (2, 1), "bottom-right": (2, 2)}
EMPTY_TEXTURE = 14.0  # gray-level std inside a zone (0-255) under which the zone counts as plain
EMPTY_MOTION = 12.0   # mean frame-to-frame change inside a zone under which nothing is happening there
# Tuned 2026-12-16 on muvori fidget toys: plain table areas measured 6-10 / 4-9, zones with a hand or toy 30+ / 15+.


def empty_from_detail(detail):
    """Empty zones from the stored per-zone [texture, motion] numbers (also used by broll_plan.py)."""
    return [n for n, (tex, mot) in (detail or {}).items() if n != "center" and tex < EMPTY_TEXTURE and mot < EMPTY_MOTION]


def normalize_product(raw, names):
    """The vision model's product answer as one exact name, 'several' or 'none'.
    It sometimes repeats the key ('PEKO ...: color Peko - Sage Green') or lists two or three names."""
    r = (raw or "").strip()
    if not r or r.lower() in ("none", "no", "n/a", "unknown"):
        return "none"
    found = [n for n in names if n.lower() in r.lower() or n.split()[0].lower() in r.lower().split(":")[0].replace(",", " ").split()]
    if len(found) >= 2 or r.lower().startswith("several"):
        return "several"
    return found[0] if found else r


def zone_stats(frames):
    """frames: list of small gray arrays (36x64) from one segment. Returns (motion, empty_zones, zone_detail).
    A zone is empty when it is plain (low texture) and still (low change) for the whole segment."""
    import numpy as np
    if not frames:
        return None, [], {}
    h, w = frames[0].shape
    detail = {}
    for name, (r, c) in ZONES.items():
        ys, xs = slice(r * h // 3, (r + 1) * h // 3), slice(c * w // 3, (c + 1) * w // 3)
        tex = max(float(f[ys, xs].std()) for f in frames)
        mot = max([float(np.abs(a[ys, xs] - b[ys, xs]).mean()) for a, b in zip(frames, frames[1:])] or [0.0])
        detail[name] = [round(tex, 1), round(mot, 1)]
    motion = round(float(np.mean([np.abs(a - b).mean() for a, b in zip(frames, frames[1:])])) if len(frames) > 1 else 0.0, 1)
    return motion, empty_from_detail(detail), detail



def _u(d):
    """Record local-LLM token usage for the edit log (AIOPS_USAGE_FILE is set by aiops.py)."""
    try:
        f = os.environ.get("AIOPS_USAGE_FILE")
        if f and isinstance(d, dict) and d.get("usage"):
            u = d["usage"]
            with open(f, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"stage": os.environ.get("AIOPS_STAGE", ""),
                                     "in": u.get("prompt_tokens", 0), "out": u.get("completion_tokens", 0)}) + "\n")
    except Exception:
        pass
    return d

def natural_key(path):
    return [int(t) if t.isdigit() else t.lower()
            for t in re.split(r"(\d+)", str(path))]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt_ts(seconds):
    m, s = divmod(max(0.0, float(seconds)), 60)
    return f"{int(m):02d}:{s:05.2f}"


FFMPEG = os.environ.get("AIOPS_FFMPEG", r"D:\AI\ffmpeg\ffmpeg.exe")
FFPROBE = os.environ.get("AIOPS_FFPROBE", r"D:\AI\ffmpeg\ffprobe.exe")


def _ffbin(path):
    return path if Path(path).is_file() else Path(path).name.replace(".exe", "")


def analyze_clip(path, frames_dir, max_segment=MAX_SEGMENT, min_segment=None, max_count=None):
    """Scene-detect and extract one keyframe per segment. Returns segments.
    v2 (2026-12-14): ffmpeg streams tiny 64x36 gray samples and grabs only the keyframes it needs,
    so a 16-minute file uses a few MB of memory instead of holding every sample frame (v1 ran out of RAM)."""
    import subprocess
    import numpy as np
    from io import BytesIO
    from PIL import Image
    noshow = 0x08000000 if os.name == "nt" else 0
    pr = subprocess.run([_ffbin(FFPROBE), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                        capture_output=True, text=True, creationflags=noshow)
    try:
        duration = float(pr.stdout.strip())
    except ValueError:
        duration = 0.0
    w, h = 64, 36
    proc = subprocess.Popen([_ffbin(FFMPEG), "-v", "error", "-i", str(path), "-an", "-vf",
                             f"fps={SAMPLE_FPS},scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                            stdout=subprocess.PIPE, creationflags=noshow)
    samples = []  # (time, small gray array)
    i = 0
    while True:
        buf = proc.stdout.read(w * h)
        if len(buf) < w * h:
            break
        samples.append((i / SAMPLE_FPS, np.frombuffer(buf, np.uint8).reshape(h, w).astype(np.float32)))
        i += 1
    proc.wait()
    if not samples:
        return duration, []
    cuts = [0.0]
    for i in range(1, len(samples)):
        diff = float(np.abs(samples[i][1] - samples[i - 1][1]).mean())
        if diff > SCENE_THRESHOLD and samples[i][0] - cuts[-1] >= (min_segment or MIN_SEGMENT):
            cuts.append(samples[i][0])
    cuts.append(duration or samples[-1][0] + 1.0 / SAMPLE_FPS)
    bounds = []
    for start, end in zip(cuts, cuts[1:]):
        while end - start > max_segment:
            bounds.append((start, start + max_segment))
            start += max_segment
        if end - start >= 0.5:
            bounds.append((start, end))
    if max_count and len(bounds) > max_count:  # keep evenly spread segments, merge the rest into them
        step = len(bounds) / max_count
        keep_idx = [int(i * step) for i in range(max_count)]
        bounds = [(bounds[a][0], bounds[keep_idx[j + 1]][0] if j + 1 < len(keep_idx) else bounds[-1][1])
                  for j, a in enumerate(keep_idx)]
    frames_dir.mkdir(parents=True, exist_ok=True)
    segments = []
    for idx, (start, end) in enumerate(bounds):
        mid = (start + end) / 2
        t = min((s[0] for s in samples), key=lambda x: abs(x - mid))
        png = subprocess.run([_ffbin(FFMPEG), "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1",
                              "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, creationflags=noshow).stdout
        try:
            img = Image.open(BytesIO(png)).convert("RGB")
        except Exception:
            continue
        frame_name = f"seg{idx:03d}_{fmt_ts(mid).replace(':', '-')}.jpg"
        thumb = img.copy()
        thumb.thumbnail((768, 768))
        thumb.save(frames_dir / frame_name, quality=82)
        gray = np.asarray(img.convert("L").resize((256, 144)), dtype=np.float32)
        lap = (-4 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1]
               + gray[1:-1, :-2] + gray[1:-1, 2:])
        segments.append({
            "start": round(start, 2), "end": round(end, 2),
            "keyframe_time": round(t, 2), "keyframe": frame_name,
            "sharpness": round(float(lap.var()), 1),
            "brightness": round(float(gray.mean()), 1),
        })
        motion, empty, detail = zone_stats([f for (ts, f) in samples if start <= ts < end])
        segments[-1].update({"motion": motion, "empty_zones": empty, "zone_texture_motion": detail})
    return round(duration, 2), segments


def vision_describe(frame_path, base, key, model, products="", strip=None):
    """One segment's answer. Broken JSON (the local AI sometimes drops a comma or runs out of room) is retried
    once a little warmer, after a trailing-comma repair."""
    import frame_select
    last = None
    for temp in (0.1, 0.3):
        payload = {
            "model": model, "temperature": temp, "max_tokens": 600,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "user", "content": frame_select.images_payload(
                PROMPT + (f"\n\nPRODUCTS:\n{products}" if products else ""), frame_path, strip)}],
        }
        req = urllib.request.Request(
            base.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {key}"} if key else {})})
        with urllib.request.urlopen(req, timeout=600) as resp:
            data = _u(json.loads(resp.read()))
        text = data["choices"][0]["message"]["content"]
        match = re.search(r"\{.*\}", text, re.S)
        try:
            if not match:
                raise ValueError(f"no JSON in model reply: {text[:200]}")
            try:
                return json.loads(match.group(0))
            except ValueError:
                return json.loads(re.sub(r",\s*([}\]])", r"\1", match.group(0)))
        except ValueError as exc:
            last = exc
    raise last


AI_FIELDS = ("description", "shot_type", "subject", "product", "product_raw", "product_confidence", "product_clues", "action",
             "usable", "quality_notes", "thumbnail_candidate", "interest", "hero_worthy", "private")   # 2026-12-16: activity, empty_area, tags dropped (unused)


def check_endpoint(base, key):
    req = urllib.request.Request(base.rstrip("/") + "/models",
        headers={"Authorization": f"Bearer {key}"} if key else {})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def main(argv):
    base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1")
    key = os.environ.get("AIOPS_LLM_KEY", "")
    model = os.environ.get("AIOPS_LLM_MODEL", "qwen4")
    if "--check" in argv:
        try:
            print(f"Endpoint {base} OK:", json.dumps(check_endpoint(base, key))[:500])
            return 0
        except Exception as exc:
            print(f"Endpoint {base} NOT reachable: {exc}")
            return 1
    args = [a for a in argv if not a.startswith("--")]
    dry_run, force = "--dry-run" in argv, "--force" in argv
    if len(args) != 1:
        print(__doc__)
        return 1
    project = Path(args[0])   # work root; B-Roll source footage is at the source root
    source = source_root(project)
    broll = source / "B-Roll"
    if not broll.is_dir():
        print(f"No B-Roll folder: {broll}")
        return 1
    files = sorted((p for p in broll.rglob("*") if p.is_file() and p.suffix.lower() in MEDIA),
                   key=lambda p: natural_key(p.relative_to(broll)))
    files = broll_source.filter_files(project, files, "B-roll index source filter")
    print(f"Project (work root): {project}; source root: {source}; version {version_number(project)}")
    print(f"B-Roll files: {len(files)}. Endpoint: {base}. Mode: {'DRY-RUN' if dry_run else 'RUN'}")
    if not dry_run:
        try:
            models = check_endpoint(base, key)
            print("Endpoint OK:", json.dumps(models)[:300])
        except Exception:
            print("Endpoint down, starting AI-OPS llama-server...")
            import subprocess
            manager = Path(__file__).resolve().parents[3] / "scripts" / "llm_server.py"
            if subprocess.call([sys.executable, str(manager), "start"]) != 0:
                print("llama-server failed to start. See AI-OPS logs.")
                return 1
    ai_dir = project / "_ai"
    products = product_key(project)
    names = product_names(project)
    global PROMPT_VERSION
    if products:
        PROMPT_VERSION += "+p" + hashlib.sha1(products.encode()).hexdigest()[:6]
        print("Products for the vision model:\n" + products)
    cache_dir, frames_root = ai_dir / "broll-cache", ai_dir / "broll-frames"
    clips, failures = [], []
    import frame_select
    seen = frame_select.Seen()
    reused = stripped = 0

    def remember(clip_segments, frames_dir):
        for sg in clip_segments:
            if sg.get("error") or sg.get("motion", 0) >= STRIP_MOTION or sg.get("reused_from"):
                continue
            try:
                ans = {k: sg[k] for k in AI_FIELDS if k in sg}
                seen.add(frame_select.signature(frames_dir / sg["keyframe"]), ans, sg["keyframe"])
            except Exception:
                pass
    for path in files:
        rel = path.relative_to(source)
        rel_broll = path.relative_to(broll)
        cache_file = cache_dir / rel_broll.with_suffix(".json")
        digest = sha256(path)
        if cache_file.is_file() and not force and not dry_run:
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if cached.get("sha256") == digest and cached.get("prompt_version") == PROMPT_VERSION:
                    bad = [s for s in cached.get("segments", []) if s.get("error")]
                    if not bad:
                        print(f"Skip, already evaluated: {rel}")
                        clips.append(cached)
                        remember(cached.get("segments", []), frames_root / rel_broll.with_suffix(""))
                        continue
                    print(f"Retry {len(bad)} failed segments: {rel}")
                    frames_dir = frames_root / rel_broll.with_suffix("")
                    for seg in bad:
                        seg_started = time.time()
                        try:
                            st = frames_dir / "strips" / seg["keyframe"]
                            desc = vision_describe(frames_dir / seg["keyframe"], base, key, model, products,
                                                   st if st.is_file() else None)
                            seg.pop("error", None)
                            desc["product_raw"] = desc.get("product", "")
                            desc["product"] = normalize_product(desc.get("product"), names)
                            seg.update(desc)
                        except Exception as exc:
                            seg["error"] = str(exc)
                            failures.append({"file": str(rel), "segment": seg["start"], "error": str(exc)})
                        seg["processing_seconds"] = round(time.time() - seg_started, 1)
                        print(f"  {fmt_ts(seg['start'])}-{fmt_ts(seg['end'])} "
                              f"{seg.get('description', 'ERROR')[:90]} ({seg['processing_seconds']}s)")
                    cache_file.write_text(json.dumps(cached, indent=2), encoding="utf-8")
                    clips.append(cached)
                    continue
            except Exception:
                pass
        started = time.time()
        frames_dir = frames_root / rel_broll.with_suffix("")
        try:
            duration, segments = analyze_clip(path, frames_dir)
        except Exception as exc:
            failures.append({"file": str(rel), "error": str(exc)})
            print(f"FAILED analyze {rel}: {exc}")
            continue
        print(f"{rel}: {duration}s, {len(segments)} segments")
        if not dry_run:
            for seg in segments:
                seg_started = time.time()
                try:
                    kf = frames_dir / seg["keyframe"]
                    busy = seg.get("motion", 0) >= STRIP_MOTION
                    sig = None if busy else frame_select.signature(kf)
                    prev, label = (None, None) if busy else seen.find(sig)
                    if prev:
                        seg.update(prev); seg["reused_from"] = label; reused += 1
                    else:
                        strip = frame_select.make_strip(path, seg["start"], seg["end"], frames_dir / "strips" / seg["keyframe"]) if busy else None
                        stripped += bool(strip)
                        desc = vision_describe(kf, base, key, model, products, strip)
                        desc["product_raw"] = desc.get("product", "")
                        desc["product"] = normalize_product(desc.get("product"), names)
                        seg.update(desc)
                        if strip:
                            seg["strip"] = f"strips/{seg['keyframe']}"
                        else:
                            seen.add(sig, {k: seg[k] for k in AI_FIELDS if k in seg}, f"{rel_broll.with_suffix('')}/{seg['keyframe']}")
                except Exception as exc:
                    seg["error"] = str(exc)
                    failures.append({"file": str(rel), "segment": seg["start"], "error": str(exc)})
                seg["processing_seconds"] = round(time.time() - seg_started, 1)
                print(f"  {fmt_ts(seg['start'])}-{fmt_ts(seg['end'])} "
                      f"{seg.get('description', 'ERROR')[:90]} ({seg['processing_seconds']}s"
                      + (", same picture as an earlier one: answer reused" if seg.get("reused_from") else "")
                      + (", with 4-moment strip" if seg.get("strip") else "") + ")")
        clip = {"source_file": str(rel).replace("\\", "/"), "sha256": digest,
                "duration_seconds": duration, "model": model,
                "prompt_version": PROMPT_VERSION,
                "evaluated_at": datetime.now().isoformat(timespec="seconds"),
                "processing_seconds": round(time.time() - started, 1),
                "segments": segments}
        clips.append(clip)
        if not dry_run:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(clip, indent=2), encoding="utf-8")
    if dry_run:
        total = sum(len(c["segments"]) for c in clips)
        print(f"Dry-run: {len(clips)} clips, {total} segments, keyframes in {frames_root}")
        return 0
    ai_dir.mkdir(exist_ok=True)
    index = {"project": str(project), "source_root": str(source), "version": version_number(project), "generated_at": datetime.now().isoformat(timespec="seconds"),
             "model": model, "prompt_version": PROMPT_VERSION, "clips": clips,
             "failures": failures}
    (ai_dir / "broll-index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    md = ["# B-roll index", "",
          f"Generated {index['generated_at']}. Model: {model}. "
          f"{len(clips)} clips, {sum(len(c['segments']) for c in clips)} segments.", ""]
    html = ["<!DOCTYPE html><html><head><meta charset='utf-8'>"
            "<title>B-roll contact sheet</title>"
            "<style>body{font-family:sans-serif}td{padding:6px;vertical-align:top}"
            "img{width:320px}</style></head><body><h1>B-roll contact sheet</h1><table>"]
    for clip in clips:
        md.append(f"## {clip['source_file']} ({clip['duration_seconds']}s)")
        md.append("")
        rel_broll = Path(clip["source_file"]).relative_to("B-Roll").with_suffix("")
        for seg in clip["segments"]:
            usable = seg.get("usable", "?")
            md.append(f"- **{fmt_ts(seg['start'])} to {fmt_ts(seg['end'])}** "
                      f"[{seg.get('shot_type', '?')}] **{seg.get('product', '?')}** ({seg.get('product_confidence', '?')}) "
                      f"{seg.get('description', seg.get('error', ''))} Empty: {', '.join(seg.get('empty_zones') or []) or 'none'}, motion {seg.get('motion', '?')}. "
                      f"Usable: {usable}. Tags: {', '.join(seg.get('tags', []))}")
            img_rel = f"broll-frames/{str(rel_broll).replace(chr(92), '/')}/{seg['keyframe']}"
            html.append(f"<tr><td><img src='{img_rel}'></td><td>"
                        f"<b>{clip['source_file']} {fmt_ts(seg['start'])} to {fmt_ts(seg['end'])}</b><br>"
                        f"{seg.get('description', seg.get('error', ''))}<br>"
                        f"Product: <b>{seg.get('product', '?')}</b> ({seg.get('product_confidence', '?')}, {seg.get('product_clues', '')}). "
                        f"Empty zones: {', '.join(seg.get('empty_zones') or []) or 'none'} (AI: {seg.get('empty_area', '?')}), motion {seg.get('motion', '?')}, {seg.get('activity', '')}. "
                        f"Shot: {seg.get('shot_type', '?')}. Subject: {seg.get('subject', '?')}. "
                        f"Action: {seg.get('action', '?')}. Usable: {usable}. "
                        f"Quality: {seg.get('quality_notes', '')} "
                        f"Sharpness {seg['sharpness']}, brightness {seg['brightness']}.</td></tr>")
        md.append("")
    html.append("</table></body></html>")
    (ai_dir / "broll-index.md").write_text("\n".join(md), encoding="utf-8")
    (ai_dir / "broll-contact-sheet.html").write_text("\n".join(html), encoding="utf-8")
    print(f"Index: {ai_dir / 'broll-index.json'}")
    print(f"Contact sheet: {ai_dir / 'broll-contact-sheet.html'}")
    print(f"Clips {len(clips)}, segments {sum(len(c['segments']) for c in clips)}, failures {len(failures)}. "
          f"This run: {reused} answers reused for repeated pictures, {stripped} busy segments sent with a 4-moment strip.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
