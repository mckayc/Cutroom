#!/usr/bin/env python3
"""Local location scrubber for map screencasts.
- Blurs map tiles (detected by colour/texture) so labels can't be read but it still looks like a map.
- OCRs the UI every N frames and blurs lines that look like addresses / street names / sensitive terms.
usage: scrub_map.py in.mkv out.mp4 [--ss S --t T] [--terms a,b,c] [--map-sigma 7] [--text-sigma 14]
"""
import sys, re, json, argparse, subprocess, numpy as np, cv2

ap = argparse.ArgumentParser()
ap.add_argument("inp"); ap.add_argument("out")
ap.add_argument("--ss", type=float, default=0); ap.add_argument("--t", type=float, default=0)
ap.add_argument("--terms", default="")
ap.add_argument("--map-sigma", type=float, default=4.0)
ap.add_argument("--text-sigma", type=float, default=14.0)
ap.add_argument("--ocr-every", type=int, default=6)
ap.add_argument("--log", default="")
ap.add_argument("--light", action="store_true", help="light-theme phone maps")
ap.add_argument("--fps", default="")
a = ap.parse_args()

pr = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
      "stream=width,height,avg_frame_rate", "-of", "json", a.inp]))["streams"][0]
W, H = pr["width"], pr["height"]; n, d = map(int, pr["avg_frame_rate"].split("/")); fps = float(a.fps) if a.fps else n / d
seek = (["-ss", str(a.ss)] if a.ss else []) + (["-t", str(a.t)] if a.t else [])
dec = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error"] + seek + ["-i", a.inp] + (["-vf", f"fps={a.fps}"] if a.fps else []) + ["-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", (a.fps or f"{n}/{d}"), "-i", "-"]
      + seek + ["-i", a.inp, "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", a.out], stdin=subprocess.PIPE)

TERMS = [t.strip().lower() for t in a.terms.split(",") if t.strip()]
ADDR = re.compile(r"(\b\d{2,6}\s*[NSEW]\b|\b[NSEW]\s+\w+\s+(Dr|Rd|Ln|Ct|St|Ave|Blvd|Way|Cir|Pl|Pkwy|Trl|Hwy)\b|\b(Dr|Rd|Ln|Ct|St|Ave|Blvd|Cir|Pkwy|Trl|Hwy)\b[.,]?|\bUT\b|\b\d{5}\b)", re.I)

def map_mask(img):
    s = cv2.resize(img, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(s, cv2.COLOR_BGR2HSV)
    S, V = hsv[..., 1], hsv[..., 2]
    tiles = (S > 130) & (V > 50)                       # dark-theme map tiles (teal/green)
    g = cv2.cvtColor(s, cv2.COLOR_BGR2GRAY)
    tex = cv2.blur((np.abs(cv2.Laplacian(g, cv2.CV_16S, ksize=3)) > 30).astype(np.float32), (7, 7)) > 0.25
    sat = (S > 45) & (V > 60) & tex                    # satellite imagery
    m = cv2.morphologyEx((tiles | sat).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    nlab, lab, st, _ = cv2.connectedComponentsWithStats(m)
    out = np.zeros_like(m)
    for i in range(1, nlab):
        if st[i, 4] > 0.03 * m.size:
            out[lab == i] = 1
    inv = (1 - out).astype(np.uint8)
    nh, hl, hs, _ = cv2.connectedComponentsWithStats(inv)
    for i in range(1, nh):
        x, y, w, h, ar = hs[i]
        touches = x == 0 or y == 0 or x + w >= inv.shape[1] or y + h >= inv.shape[0]
        if not touches and ar < 0.012 * inv.size:
            out[hl == i] = 1
    out = cv2.dilate(out, np.ones((5, 5), np.uint8))
    return cv2.resize(out, (W, H), interpolation=cv2.INTER_NEAREST).astype(bool)


def map_mask_light(img):
    """Light maps: UI = large solid-white panels (cards, sheets, nav bar). Thin white roads are
    removed by a morphological opening, so everything that is not a big white panel is map."""
    s = cv2.resize(img, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(s, cv2.COLOR_BGR2HSV)
    white = ((hsv[..., 2] >= 251) & (hsv[..., 1] <= 4)).astype(np.uint8)
    ui = cv2.morphologyEx(white, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    ui = cv2.morphologyEx(ui, cv2.MORPH_OPEN, np.ones((25, 25), np.uint8))
    ui = cv2.dilate(ui, np.ones((3, 3), np.uint8))
    m = (1 - ui).astype(np.uint8)
    nlab, lab, st, _ = cv2.connectedComponentsWithStats(m)
    out = np.zeros_like(m)
    for k in range(1, nlab):
        x, y, w, h, ar = st[k]
        edge = x == 0 or x + w >= m.shape[1]
        if ar > 0.04 * m.size or (edge and ar > 0.0005 * m.size): out[lab == k] = 1
    return cv2.resize(out, (W, H), interpolation=cv2.INTER_NEAREST).astype(bool)

def text_boxes(img, mmask):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(255 - g, None, fx=1.6, fy=1.6, interpolation=cv2.INTER_CUBIC)
    ok, buf = cv2.imencode(".png", g)
    tsv = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "11", "tsv"], input=buf.tobytes(), capture_output=True).stdout.decode(errors="ignore")
    lines = {}
    for row in tsv.splitlines()[1:]:
        p = row.split("\t")
        if len(p) < 12 or not p[11].strip(): continue
        x, y, w, h = (int(v) / 1.6 for v in p[6:10])
        key = (p[2], p[3], p[4])
        lines.setdefault(key, []).append((x, y, w, h, p[11]))
    boxes = []
    for ws in lines.values():
        txt = " ".join(w[4] for w in ws)
        low = txt.lower()
        if ADDR.search(txt) or any(t in low for t in TERMS):
            x0 = min(w[0] for w in ws); y0 = min(w[1] for w in ws)
            x1 = max(w[0] + w[2] for w in ws); y1 = max(w[1] + w[3] for w in ws)
            boxes.append((int(x0) - 8, int(y0) - 6, int(x1) + 10, int(y1) + 6, txt))
    return boxes

import collections
fb = W * H * 3; f = 0; hold = []; log = []; buf = collections.deque(); B = 30; sticky = []; prev_small = None
last_small = None; last_boxes = []; last_ocr = -999
def apply(img, boxes):
    if not boxes: return
    bt = cv2.GaussianBlur(img, (0, 0), a.text_sigma)
    for (x0, y0, x1, y1, _) in boxes:
        x0, y0 = max(0, x0), max(0, y0); x1, y1 = min(W, x1), min(H, y1)
        img[y0:y1, x0:x1] = bt[y0:y1, x0:x1]
def flush(item):
    img, boxes = item
    apply(img, boxes); enc.stdin.write(img.tobytes())
while True:
    raw = dec.stdout.read(fb)
    if len(raw) < fb: break
    img = np.frombuffer(raw, np.uint8).reshape(H, W, 3).copy()
    orig = img.copy()
    mm = map_mask_light(img) if a.light else map_mask(img)
    if mm.any():
        bl = cv2.GaussianBlur(img, (0, 0), a.map_sigma)
        img[mm] = bl[mm]
    small_now = cv2.resize(cv2.cvtColor(orig, cv2.COLOR_BGR2GRAY), (240, 135)).astype(int)
    moving = prev_small is not None and np.abs(small_now - prev_small).mean() > 0.8
    prev_small = small_now
    if f % a.ocr_every == 0 or (moving and f % 2 == 0):
        small = cv2.resize(cv2.cvtColor(orig, cv2.COLOR_BGR2GRAY), (240, 135))
        changed = last_small is None or np.abs(small.astype(int) - last_small).mean() > 0.6 or f - last_ocr >= 60
        if changed:
            nb = text_boxes(orig, mm); last_small = small; last_ocr = f; last_boxes = nb
            if nb: log.append({"t": round(a.ss + f / fps, 2), "n": len(nb), "boxes": [b[4] for b in nb]})
            for item in buf: item[1].extend(nb)          # cover frames just before detection too
        if changed:
            for b in nb:
                x0, y0, x1, y1, _ = b; x0, y0 = max(0, x0), max(0, y0)
                sticky.append((b, cv2.cvtColor(orig[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY).astype(np.int16)))
        hold = [(b, f + 3 * a.ocr_every) for b in last_boxes] + [h for h in hold if h[1] > f]
    hold = [h for h in hold if h[1] > f]
    keep = []
    g0 = cv2.cvtColor(orig, cv2.COLOR_BGR2GRAY).astype(np.int16)
    for b, ref in sticky:
        x0, y0, x1, y1, _ = b; x0, y0 = max(0, x0), max(0, y0)
        cur = g0[y0:y1, x0:x1]
        if cur.shape == ref.shape and np.abs(cur - ref).mean() < 14: keep.append((b, ref))
    sticky = keep[-200:]
    buf.append((img, [h[0] for h in hold] + [b for b, _ in sticky]))
    if len(buf) > B: flush(buf.popleft())
    f += 1
while buf: flush(buf.popleft())
enc.stdin.close(); enc.wait(); dec.wait()
if a.log: json.dump(log, open(a.log, "w"), indent=1)
print(f"frames {f}, ocr checks with hits {len(log)}")
