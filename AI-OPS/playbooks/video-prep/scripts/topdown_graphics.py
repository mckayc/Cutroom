#!/usr/bin/env python3
"""Callouts, product labels and dimension lines on steady shots, with the LOCAL vision model (McKay 2026-12-18:
"do as much as possible with local AI"). Also cuts the product out of a clean b-roll shot for the spec panels.

How it works (all local):
  1. Fixed code finds steady top-down A-roll moments that stay on the timeline (one kept piece, no jump cut inside,
     at least `topdown_min` seconds) and checks with three frames that nothing moves.
  2. BiRefNet (local GPU, toolkit/gpu/cutout.py) cuts out what lies on the table: the mask says where products are.
  3. The local vision model (llama-server, the same Qwen the other steps use) looks at the frame with the product
     facts and the words McKay says there, and names what to label and where (prompt: video-prep/prompts/
     graphics-topdown.md, editable in Cutroom > Graphics plan > Direct the AI).
  4. Fixed code checks every point against the mask (a label must point at a product, not at the table), drops
     anything the model was unsure of, and places the labels where they cover no product and no other label.
     A dimension line is snapped to the item's real edges and its text must be copied from the facts.

prepare() runs before llama-server starts (BiRefNet and the LLM share the GPU); plan() runs while it is up.
Writes _ai/topdown-graphics.json. graphics_plan.py puts the result into _ai/graphics-plan.json.
"""
import json, os, re, subprocess, sys, urllib.request
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(AI_OPS / "scripts"))
sys.path.insert(0, str(AI_OPS / "playbooks" / "broll-index" / "scripts"))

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

W, H = 1920, 1080
MARGIN = (72, 64, 72, 72)
TOPDOWN_TYPES = {"top-down"}
STILL_DIFF = 14.0         # gray-level change (0-255) above which a spot counts as moving (hands, the phone in use)
STILL_MIN = 0.35          # at least this share of the frame must stay still for a moment to be considered
MIN_CONF = 0.6
MASK_W, MASK_H = 192, 108  # mask grid for checks and label placement (10 px per cell on the 1920 frame)
FFMPEG = r"D:\AI\ffmpeg\ffmpeg.exe" if os.path.isfile(r"D:\AI\ffmpeg\ffmpeg.exe") else "ffmpeg"
NOWIN = 0x08000000 if os.name == "nt" else 0


def _setting(key, default):
    try:
        import directions
        v = directions.setting("graphics-plan", key)
        return default if v is None else v
    except Exception:
        return default


def hms(s):
    if isinstance(s, (int, float)):
        return float(s)
    p = [float(x) for x in str(s).split(":")]
    return p[0] * 3600 + p[1] * 60 + p[2] if len(p) == 3 else (p[0] * 60 + p[1] if len(p) == 2 else p[0])


def grab(video, t, out, width=1280):
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                    "-vf", f"scale={width}:-2", "-q:v", "3", str(out)], check=True, creationflags=NOWIN)
    return out


def still_map(frames):
    """MASK_H x MASK_W map of 1 where nothing changes across the frames (the band on the table while his hands use the
    phone). McKay 2026-12-18: his top-down setup shots almost always have moving hands; the products around them
    lie still and can still be labeled."""
    from PIL import Image, ImageFilter
    import numpy as np
    g = [np.asarray(Image.open(f).convert("L").resize((MASK_W, MASK_H)).filter(ImageFilter.GaussianBlur(1)), dtype=np.float32)
         for f in frames]
    diff = np.zeros_like(g[0])
    for i in range(len(g)):
        for j in range(i + 1, len(g)):
            d = g[i] - g[j]
            diff = np.maximum(diff, np.abs(d - np.median(d)))   # the camera's auto exposure shifts the whole frame: ignore
    moving = diff > STILL_DIFF
    # grow the moving area a little: a hand's edge blurs
    grown = moving.copy()
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-2, -1, 0, 1, 2):
            grown |= np.roll(np.roll(moving, dy, 0), dx, 1)
    return (~grown).astype("uint8")


# ---------------- 1. steady moments ----------------
def candidates(project, ai, pieces, min_s):
    f = ai / "aroll-index.json"
    if not f.is_file():
        return []
    out = []
    for c in json.loads(f.read_text(encoding="utf-8")).get("clips", []):
        for s in c.get("segments", []):
            if s.get("shot_type") not in TOPDOWN_TYPES:
                continue
            a, b = hms(s["start"]), hms(s["end"])
            for pc in pieces:
                if pc["kind"] == "hold" or pc["file"].replace("\\", "/") != c["source_file"]:
                    continue
                x, y = max(a, pc["start"]), min(b, pc["end"])
                if y - x >= min_s:
                    out.append({"source_file": c["source_file"], "src_start": round(x, 2), "src_end": round(y, 2),
                                "tl_start": round(pc["tl_start"] + x - pc["start"], 2), "desc": s.get("description", "")})
    return out


def steady_part(project, tmp, cand, min_s):
    """The first part of a candidate (whole, first half or second half) where enough of the frame stays still, or None.
    Returns it with "still": the map of what does not move (saved as .npy next to the frames)."""
    video = resolve_source(project, cand["source_file"])
    a, b = cand["src_start"], cand["src_end"]
    tries = [(a, b)] + ([(a, (a + b) / 2), ((a + b) / 2, b)] if (b - a) / 2 >= min_s else [])
    for k, (x, y) in enumerate(tries):
        stem = f"{Path(cand['source_file']).stem}_{x:.1f}"
        try:
            fs = [grab(video, x + 0.3 + (y - x - 0.6) * k / 3, tmp / f"{stem}_{k}.jpg", 480) for k in range(4)]
            st = still_map(fs)
        except Exception as e:  # noqa: BLE001
            print(f"  frames failed for {stem}: {e}")
            return None
        if st.mean() >= STILL_MIN:
            import numpy as np
            np.save(tmp / f"{stem}_still.npy", st)
            return {**cand, "src_start": round(x, 2), "src_end": round(y, 2),
                    "tl_start": round(cand["tl_start"] + (x - cand["src_start"]), 2), "still_share": round(float(st.mean()), 2),
                    "still": str(tmp / f"{stem}_still.npy")}
    return None


# ---------------- 2. cutouts (BiRefNet, local GPU) ----------------
def run_cutouts(frames, out_dir):
    """{frame path: cutout png path}. Empty when the GPU tool is not available (the pass then works without masks,
    stricter: only labels with high confidence, no dimension lines)."""
    frames = [str(f) for f in frames]
    if not frames:
        return {}
    tool = AI_OPS / "toolkit" / "gpu" / "cutout.py"
    if not tool.is_file():
        print("  BiRefNet cutout tool missing: no product masks")
        return {}
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        r = subprocess.run([sys.executable, str(tool), *frames, "--out", str(out_dir)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=900, creationflags=NOWIN)
        if r.returncode != 0:
            print("  BiRefNet failed: " + (r.stdout + r.stderr)[-300:])
    except Exception as e:  # noqa: BLE001
        print(f"  BiRefNet could not run: {e}")
    res = {}
    for f in frames:
        p = out_dir / (Path(f).stem + "_cutout.png")
        if p.is_file():
            res[f] = str(p)
    return res


def load_mask(cutout_png):
    """Mask grid MASK_H x MASK_W of 0/1 from the cutout's alpha."""
    from PIL import Image
    import numpy as np
    a = Image.open(cutout_png).getchannel("A").resize((MASK_W, MASK_H))
    return (np.asarray(a) > 127).astype("uint8")


def components(mask):
    """Connected parts of the mask: list of (cells, (x0, y0, x1, y1)) in mask cells, biggest first."""
    import numpy as np
    seen = np.zeros_like(mask)
    out = []
    for y in range(mask.shape[0]):
        for x in range(mask.shape[1]):
            if mask[y, x] and not seen[y, x]:
                stack, cells = [(y, x)], []
                seen[y, x] = 1
                while stack:
                    cy, cx = stack.pop(); cells.append((cy, cx))
                    for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                        if 0 <= ny < mask.shape[0] and 0 <= nx < mask.shape[1] and mask[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = 1; stack.append((ny, nx))
                ys = [c[0] for c in cells]; xs = [c[1] for c in cells]
                out.append((cells, (min(xs), min(ys), max(xs) + 1, max(ys) + 1)))
    return sorted(out, key=lambda c: -len(c[0]))


def snap_to_mask(mask, x, y, reach=80):
    """Point (frame px) on the product: itself, or the nearest mask cell within reach px. None if none."""
    cx, cy = int(x / W * MASK_W), int(y / H * MASK_H)
    r = max(1, int(reach / (W / MASK_W)))
    best = None
    for yy in range(max(0, cy - r), min(MASK_H, cy + r + 1)):
        for xx in range(max(0, cx - r), min(MASK_W, cx + r + 1)):
            if mask[yy, xx]:
                d = (xx - cx) ** 2 + (yy - cy) ** 2
                if best is None or d < best[0]:
                    best = (d, xx, yy)
    if best is None:
        return None
    if best[0] == 0:
        return x, y
    return (best[1] + 0.5) * W / MASK_W, (best[2] + 0.5) * H / MASK_H


# ---------------- product cutout for spec panels ----------------
def product_cutout(project, ai, out_png, tmp):
    """Cut the product out of the cleanest b-roll keyframe (close-up / top-down, no hands, product named), using the
    local GPU. Returns the PNG path or None."""
    f = ai / "broll-index.json"
    if not f.is_file():
        return None
    picks = []
    for c in json.loads(f.read_text(encoding="utf-8")).get("clips", []):
        for s in c.get("segments", []):
            d = " ".join(str(s.get(k) or "") for k in ("description", "action", "subject", "product_clues")).lower()
            if s.get("shot_type") not in ("close-up", "top-down") or not s.get("usable", True) or s.get("private"):
                continue
            if re.search(r"\b(hand|hands|holding|held|finger|wrist|arm|wearing|worn)\b", d) or not s.get("product"):
                continue
            kf = ai / "broll-frames" / Path(c["source_file"]).relative_to("B-Roll").parent / Path(c["source_file"]).stem / s.get("keyframe", "")
            if kf.is_file():
                picks.append((-(s.get("sharpness") or 0) * float(s.get("product_confidence") or 0.5), str(kf)))
    picks = [p for _, p in sorted(picks)[:8]]
    s_sharp = {}
    if not picks:
        print("  product cutout: no clean b-roll shot without hands")
        return None
    cuts = run_cutouts(picks, tmp / "product")
    from PIL import Image
    import numpy as np
    best = None
    for src, png in cuts.items():
        m = load_mask(png); area = m.mean()
        comps = components(m)
        if not comps or not 0.04 <= area <= 0.5:
            continue
        cells, (x0, y0, x1, y1) = comps[0]
        main = len(cells) / max(1, m.sum())
        border = x0 <= 2 or y0 <= 2 or x1 >= MASK_W - 2 or y1 >= MASK_H - 2
        if border or main < 0.85:
            continue   # 2026-12-18: an arm or hand always enters from the frame edge; that's never a clean product
        score = main + float(s_sharp.get(src, 0))
        if best is None or score > best[0]:
            best = (score, png)
    if not best:
        print("  product cutout: no shot with one whole product clear of the frame edges")
        return None
    im = Image.open(best[1]).convert("RGBA")
    bbox = im.getchannel("A").point(lambda v: 255 if v > 30 else 0).getbbox()
    if not bbox:
        return None
    pad = 12
    im = im.crop((max(0, bbox[0] - pad), max(0, bbox[1] - pad), min(im.width, bbox[2] + pad), min(im.height, bbox[3] + pad)))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_png)
    print(f"  product cutout: {out_png.name} from {Path(best[1]).name}")
    return out_png


# ---------------- prepare (before the LLM is up) ----------------
def prepare(project):
    project = Path(project); ai = project / "_ai"
    tmp = ai / "_temp" / "topdown"
    res = {"moments": [], "masks": {}, "cutout": None}
    n_max = int(float(_setting("topdown_max", 4)))
    min_s = float(_setting("topdown_min", 3.0))
    if n_max > 0 and (ai / "cut-list.json").is_file():
        import assembly
        pieces = assembly.build(project, json.loads((ai / "cut-list.json").read_text(encoding="utf-8")))
        cands = candidates(project, ai, pieces, min_s)
        steady = [m for m in (steady_part(project, tmp, c, min_s) for c in cands) if m]
        print(f"Top-down moments with enough still area: {len(steady)} of {len(cands)} stretches of {min_s:.1f}s or more")
        for m in steady:
            mid = (m["src_start"] + m["src_end"]) / 2
            m["frame"] = str(grab(resolve_source(project, m["source_file"]), mid, tmp / f"{Path(m['source_file']).stem}_{mid:.1f}_full.jpg", 1280))
        res["moments"] = steady
        res["masks"] = run_cutouts([m["frame"] for m in steady], tmp / "masks") if steady else {}
        if steady:
            print(f"  product masks (BiRefNet): {len(res['masks'])} of {len(steady)}")
    if str(_setting("cutouts", "on")) != "off":
        p = product_cutout(project, ai, project / "Assets" / "graphics" / "cutouts" / "product.png", tmp)
        res["cutout"] = str(p.relative_to(project)).replace("\\", "/") if p else None
    return res


# ---------------- 3. local vision model ----------------
def _prompt():
    f = AI_OPS / "playbooks" / "video-prep" / "prompts" / "graphics-topdown.md"
    text = f.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n")
    try:
        import directions
        text = directions.apply("graphics-topdown", text)
        # McKay's own graphics rules that are about callouts, labels or sizes also apply here
        d = directions.load()
        extra = [r["text"] for r in directions.mine_for(d, "graphics-plan", _scoped_project_name(directions))
                 if re.search(r"callout|label|top-down|overhead|stationary|dimension|physical feature|identify", r["text"], re.I)]
        if extra:
            text += ("\n\nMcKay's graphics rules about callouts and labels (follow them):\n" + "\n".join("- " + " ".join(t.split()) for t in extra))
    except Exception as e:  # noqa: BLE001
        print(f"  your rules were not added ({e})")
    return text


def ask(frame, text, base, model):
    import frame_select
    last = None
    for temp in (0.1, 0.3):
        payload = {"model": model, "temperature": temp, "max_tokens": 900,
                   "chat_template_kwargs": {"enable_thinking": False},
                   "messages": [{"role": "user", "content": frame_select.images_payload(text, frame)}]}
        req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                d = json.loads(resp.read())
            try:
                f = os.environ.get("AIOPS_USAGE_FILE")
                if f and d.get("usage"):
                    with open(f, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps({"stage": os.environ.get("AIOPS_STAGE", ""), "in": d["usage"].get("prompt_tokens", 0),
                                             "out": d["usage"].get("completion_tokens", 0)}) + "\n")
            except Exception:
                pass
            m = re.search(r"\{.*\}", d["choices"][0]["message"]["content"], re.S)
            if not m:
                raise ValueError("no JSON in the answer")
            raw = m.group(0)
            try:
                return json.loads(raw)
            except ValueError:
                return json.loads(re.sub(r",\s*([}\]])", r"\1", raw))
        except ValueError as e:
            last = e
    raise last


def spoken(project, ai, file, a, b, pad=2.0):
    tp = list((ai / "transcripts").rglob(Path(file).stem + ".json"))
    if not tp:
        return ""
    ws = json.loads(tp[0].read_text(encoding="utf-8"))["words"]
    return " ".join(w["word"].strip() for w in ws if a - pad <= w["start"] <= b + pad)


# ---------------- 4. checks and layout ----------------
def label_size(it):
    w = max(len(it["label"]) * 21 + 44, len(it.get("small") or "") * 10 + 44, 120)
    return w, (80 if it.get("small") else 62)


def place_labels(items, mask, still=None):
    """Give each item a label box (lx, ly) near its point that covers no product, no other label, no other point."""
    import numpy as np
    ml, mt, mr, mb = MARGIN
    boxes = []
    cell = W / MASK_W
    for it in items:
        w, h = label_size(it)
        best = None
        for r in (260, 340, 430, 530):
            for ang in range(0, 360, 20):
                cx = it["x"] + r * np.cos(np.radians(ang)); cy = it["y"] + r * 0.62 * np.sin(np.radians(ang))
                x0, y0 = cx - w / 2, cy - h / 2
                if x0 < ml or y0 < mt or x0 + w > W - mr or y0 + h > H - mb:
                    continue
                cover = 0.0
                if mask is not None:
                    gx0, gy0 = int(x0 / cell), int(y0 / cell); gx1, gy1 = int((x0 + w) / cell) + 1, int((y0 + h) / cell) + 1
                    cover = float(mask[gy0:gy1, gx0:gx1].mean()) if gx1 > gx0 and gy1 > gy0 else 0.0
                hit = sum(1 for (bx, by, bw, bh) in boxes if x0 < bx + bw + 16 and bx < x0 + w + 16 and y0 < by + bh + 16 and by < y0 + h + 16)
                pts = sum(1 for o in items if o is not it and x0 - 30 < o["x"] < x0 + w + 30 and y0 - 30 < o["y"] < y0 + h + 30)
                if still is not None:   # never over his moving hands
                    gx0, gy0 = int(x0 / cell), int(y0 / cell); gx1, gy1 = int((x0 + w) / cell) + 1, int((y0 + h) / cell) + 1
                    cover = max(cover, float(1 - still[gy0:gy1, gx0:gx1].mean()) if gx1 > gx0 and gy1 > gy0 else 0.0)
                score = 60 * cover + 100 * hit + 50 * pts + r / 100 + 8 * abs(np.sin(np.radians(ang)))
                if best is None or score < best[0]:
                    best = (score, x0, y0, w, h)
        if best is None or best[0] >= 100:
            it["drop"] = "no free spot for the label"; continue
        it["lx"], it["ly"] = round(best[1]), round(best[2])
        boxes.append(best[1:])
    return [it for it in items if not it.get("drop")]


def _norm_size(t):
    t = t.lower().replace('"', " in ").replace("″", " in ")
    t = re.sub(r"[-\s]*(inches|inch)\b", " in", t)
    t = re.sub(r"[-\s]*(millimeters|millimetres)\b", " mm", t)
    t = re.sub(r"[-\s]*(centimeters|centimetres)\b", " cm", t)
    return re.sub(r"\s+", " ", t).strip()


def size_fact(txt, facts):
    """True when txt is copied from a fact about an item's OVERALL size (Item dimensions, Size, L x W x H).
    A part's size ("1.83-inch display") never becomes a dimension line: it would measure the wrong thing."""
    n = _norm_size(txt)
    for f in facts:
        fn = _norm_size(f)
        if n in fn and re.search(r"dimension|\bsize\b|\d\s*x\s*\d|\blength\b|\bwidth\b|\bheight\b", fn) \
                and not re.search(r"display|screen", fn):
            return True
    return False


SQ = 1000                       # the model sees the frame letterboxed into a 1000 x 1000 square, so its answer means the
SQ_H = round(SQ * H / W)        # same whether it counts 0-1000 or pixels (Qwen-VL models differ: 2026-12-18 test)
SQ_OFF = (SQ - SQ_H) // 2


def square(frame, out):
    """Letterbox the frame into the SQ x SQ picture the model gets."""
    from PIL import Image
    im = Image.open(frame).convert("RGB").resize((SQ, SQ_H))
    sq = Image.new("RGB", (SQ, SQ), (0, 0, 0)); sq.paste(im, (0, SQ_OFF)); sq.save(out, quality=92)
    return out


def to_frame(x, y):
    """Model point (square picture) -> frame pixels, or None when it lies in the black bars."""
    if not (0 <= x <= SQ and SQ_OFF - 5 <= y <= SQ_OFF + SQ_H + 5):
        return None
    return x / SQ * W, min(H, max(0.0, (y - SQ_OFF) / SQ_H * H))


TEXTURE_MIN = 7.0   # gray-level spread (0-255) in a small patch: above = an object's edges, below = plain table


def on_object(frame_img, X, Y, r=22):
    """True when the frame has an object at (X, Y) (frame pixels): the patch around it is not plain table.
    BiRefNet only cuts out the most prominent object (2026-12-18: the phone, not the bands next to it), so it can't
    decide this alone."""
    import numpy as np
    fw, fh = frame_img.size
    x, y = X / W * fw, Y / H * fh
    patch = np.asarray(frame_img.crop((int(x - r), int(y - r), int(x + r), int(y + r))).convert("L"), dtype=np.float32)
    return patch.size > 0 and float(patch.std()) >= TEXTURE_MIN


def nearest_object(frame_img, X, Y, reach=90):
    """The point itself when it is on an object, else the nearest point within reach (frame px) that is, else None.
    (The model often points at the middle of a loop of band, which is table.)"""
    if on_object(frame_img, X, Y):
        return X, Y
    import math
    for r in range(15, reach + 1, 15):
        for a in range(0, 360, 20):
            x, y = X + r * math.cos(math.radians(a)), Y + r * math.sin(math.radians(a))
            if 0 <= x < W and 0 <= y < H and on_object(frame_img, x, y):
                return x, y
    return None


def check(ans, mask, facts, still=None, frame=None):
    """Validated overlay fields from the model's answer, or (None, reason)."""
    if not isinstance(ans, dict) or not ans.get("use"):
        return None, (ans or {}).get("why") or "model: nothing to label"
    kind = "product_labels" if ans.get("kind") == "product_labels" else "callout"
    items, notes = [], []
    for it in (ans.get("items") or [])[:6]:
        try:
            x, y, conf = float(it["x"]), float(it["y"]), float(it.get("confidence", 0))
        except (KeyError, TypeError, ValueError):
            continue
        label = " ".join(str(it.get("label") or "").split()[:3])[:24]
        if not label or conf < MIN_CONF:
            notes.append(f"{label or '?'}: unsure ({conf:.2f})"); continue
        p0 = to_frame(x, y)
        if p0 is None:
            notes.append(f"{label}: point outside the picture ({x:.0f}, {y:.0f})"); continue
        X, Y = p0
        if mask is not None and snap_to_mask(mask, X, Y, reach=25):
            X, Y = snap_to_mask(mask, X, Y, reach=25)   # right next to the cut-out product: onto it
        elif frame is not None:
            p = nearest_object(frame, X, Y)
            if p is None:
                notes.append(f"{label}: points at plain table, not an object"); continue
            X, Y = p
        if still is not None:
            cx, cy = min(MASK_W - 1, int(X / W * MASK_W)), min(MASK_H - 1, int(Y / H * MASK_H))
            if still[max(0, cy - 1):cy + 2, max(0, cx - 1):cx + 2].mean() < 0.8:
                notes.append(f"{label}: moves during the shot (hands or the phone in use)"); continue
        if any(abs(X - o["x"]) < 60 and abs(Y - o["y"]) < 60 for o in items) or any(o["label"].lower() == label.lower() for o in items):
            continue
        items.append({"label": label, "small": " ".join(str(it.get("small") or "").split()[:3])[:20], "x": round(X), "y": round(Y)})
    items = items[:4]
    dims = []
    d = ans.get("dimension")
    if isinstance(d, dict) and mask is not None:
        txt = " ".join(str(d.get("text") or "").split())[:16]
        try:
            ok = float(d.get("confidence", 0)) >= MIN_CONF and txt and re.search(r"\d", txt) and size_fact(txt, facts)
            mx, my = to_frame((float(d["x1"]) + float(d["x2"])) / 2, (float(d["y1"]) + float(d["y2"])) / 2) or (-999, -999)
        except (KeyError, TypeError, ValueError):
            ok = False
        if ok:
            comps = components(mask)
            cell = W / MASK_W
            pick = None
            for cells, (x0, y0, x1, y1) in comps:
                if len(cells) < 20:
                    continue
                if x0 * cell - 40 <= mx <= x1 * cell + 40 and y0 * cell - 40 <= my <= y1 * cell + 40:
                    pick = (x0 * cell, y0 * cell, x1 * cell, y1 * cell); break
            if pick and still is not None:
                import numpy as np
                gx0, gy0, gx1, gy1 = int(pick[0] / cell), int(pick[1] / cell), int(pick[2] / cell), int(pick[3] / cell)
                if still[gy0:gy1, gx0:gx1].mean() < 0.9:
                    notes.append(f"size {txt}: that item moves during the shot"); pick = None
            if pick:
                X0, Y0, X1, Y1 = pick
                if d.get("edge") == "height":
                    x = X1 + 30 if X1 + 140 < W - MARGIN[2] else X0 - 30
                    dims.append({"x1": round(x), "y1": round(Y0), "x2": round(x), "y2": round(Y1), "text": txt})
                else:
                    y = Y0 - 30 if Y0 - 90 > MARGIN[1] else Y1 + 30
                    dims.append({"x1": round(X0), "y1": round(y), "x2": round(X1), "y2": round(y), "text": txt})
            else:
                notes.append(f"size {txt}: could not find that item's edges")
        elif d.get("text"):
            notes.append(f"size {d.get('text')}: not copied from the facts or unsure")
    if items:
        items = place_labels(items, mask, still)
    if not items and not dims:
        return None, "; ".join(notes) or "nothing passed the checks"
    element = kind if items else "dimension_line"
    return {"element": element, "fields": {"items": items, "dims": dims}, "notes": notes}, ""


def _scoped_project_name(directions):
    """Name for McKay's per-video rules: the source folder name, never "version N"."""
    work = os.environ.get("AIOPS_WORK_ROOT") or next(
        (a for a in sys.argv[1:] if not a.startswith("-") and (Path(a) / "_ai").is_dir()), "")
    return source_root(work).name if work else directions.project_name()


# ---------------- plan (LLM is up) ----------------
def plan(project, prep, base, model, products):
    """products: [(title, facts)]. Returns overlay entries for graphics-plan.json."""
    project = Path(project); ai = project / "_ai"
    moments = prep.get("moments") or []
    n_max = int(float(_setting("topdown_max", 4)))
    if not moments or n_max <= 0:
        return [], []
    prompt = _prompt()
    names = [t for t, _ in products]
    facts = [f for _, fs in products for f in fs]
    fact_lines = "\n".join(f"{i}. {f}" for i, f in enumerate(facts))
    keywords = set(w for f in facts for w in re.findall(r"[a-z]{4,}", f.lower()))
    for m in moments:
        m["said"] = spoken(project, ai, m["source_file"], m["src_start"], m["src_end"])
        m["score"] = (m["src_end"] - m["src_start"]) + 4 * m.get("still_share", 0.5) + 2 * len(set(re.findall(r"[a-z]{4,}", m["said"].lower())) & keywords)
    chosen = []
    for m in sorted(moments, key=lambda m: -m["score"]):
        if all(abs(m["tl_start"] - c["tl_start"]) >= 8 for c in chosen):
            chosen.append(m)
    overlays, log, answers = [], [], []
    for m in sorted(chosen, key=lambda m: m["tl_start"]):
        if len(overlays) >= n_max:
            break
        text = (prompt + f"\n\nPRODUCTS: {names}\n\nFACTS:\n{fact_lines}\n\n"
                f"WHAT McKAY SAYS WHILE THIS SHOT IS ON SCREEN: {m['said'] or '(nothing)'}\n"
                f"A NOTE ON THE SHOT (from the shot check, may be wrong): {m['desc']}\n"
                f"His hands may be busy in this shot (using the phone, holding something). Only label things that lie "
                f"still, and leave out what he is holding.")
        try:
            sqf = square(m["frame"], Path(m["frame"]).with_name(Path(m["frame"]).stem + "_sq.jpg"))
            ans = ask(str(sqf), text, base, model)
        except Exception as e:  # noqa: BLE001
            log.append(f"{m['tl_start']:.0f}s: the model failed ({e})"); continue
        answers.append({"timeline_seconds": m["tl_start"], "source": f"{m['source_file']} {m['src_start']}", "frame": m["frame"], "answer": ans})
        mpng = prep.get("masks", {}).get(m["frame"])
        mask = load_mask(mpng) if mpng else None
        import numpy as np
        still = np.load(m["still"]) if m.get("still") and Path(m["still"]).is_file() else None
        from PIL import Image
        res, why = check(ans, mask, facts, still, Image.open(m["frame"]).convert("RGB"))
        if not res:
            log.append(f"{m['tl_start']:.0f}s ({Path(m['source_file']).stem} {m['src_start']:.0f}s): skipped, {why}"); continue
        hold = round(m["src_end"] - m["src_start"] - 0.2, 2)
        overlays.append({"element": res["element"], "fields": res["fields"], "source_file": m["source_file"],
                         "src_start": round(m["src_start"] + 0.1, 2), "src_end": m["src_end"], "timeline_seconds": m["tl_start"],
                         "hold_seconds": hold, "said": m["said"][:200], "frame": str(Path(m["frame"]).relative_to(project)).replace("\\", "/"),
                         "notes": res["notes"], "masked": mask is not None})
        labs = ", ".join(i["label"] for i in res["fields"]["items"]) + (" + size " + res["fields"]["dims"][0]["text"] if res["fields"]["dims"] else "")
        log.append(f"{m['tl_start']:.0f}s ({Path(m['source_file']).stem} {m['src_start']:.0f}s, {hold:.1f}s): {res['element']}: {labs}"
                   + (f" (left out: {'; '.join(res['notes'])})" if res["notes"] else ""))
    for line in log:
        print("  " + line)
    try:   # every raw answer, to see what the local model said and why the checks kept or dropped it
        (ai / "topdown-answers.json").write_text(json.dumps(answers, indent=1), encoding="utf-8")
    except OSError:
        pass
    return overlays, log


def main():
    """Standalone: aiops.py-style run on one project (starts llama-server if needed)."""
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("project"); args = ap.parse_args()
    project = Path(args.project)
    prep = prepare(project)
    from graphics_plan import extract_facts
    from product_files import product_files
    prods = []
    for p in product_files(source_root(project)):
        t, f = extract_facts(p.read_text(encoding="utf-8", errors="replace"))
        prods.append((t, f))
    base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1"); model = os.environ.get("AIOPS_LLM_MODEL", "qwen4")
    try:
        urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5)
    except Exception:
        subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "start"])
    ov, log = plan(project, prep, base, model, prods)
    (project / "_ai" / "topdown-graphics.json").write_text(json.dumps({"overlays": ov, "cutout": prep.get("cutout"), "log": log}, indent=1), encoding="utf-8")
    print(f"Wrote _ai/topdown-graphics.json: {len(ov)} overlays")
    return 0


if __name__ == "__main__":
    sys.exit(main())
