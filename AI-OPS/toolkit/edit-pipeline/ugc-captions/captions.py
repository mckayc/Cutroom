# captions.py <words.json> <out.mov> <duration_s> [fixes.json]
# TikTok-style word-highlight captions for a 1080x1920 portrait video, rendered with cairo.
# words.json: [[start, end, "word"], ...] in timeline seconds (whisper -ml 1 -sow output).
# fixes.json: {"wrong": "right", ...} spelling fixes applied per word (lowercase keys, punctuation stripped).
# Look: Montserrat ExtraBold ("CapMont"), ALL CAPS, white with a thick black outline + soft shadow,
# the word being spoken turns yellow and pops 8%. 1-3 words per chunk; the chunk pops in.
# Placement: centered, middle at y=1180 (inside the 4:5 safe area y 285-1635, above TikTok's caption UI).
import json, sys, os, re, subprocess, shutil
import cairocffi as cairo

W, H, FPS = 1080, 1920, 30
Y = 1180; SIZE = 92; STROKE = 14; MAXW = 940
WHITE = (1, 1, 1); YEL = (1.0, 0.89, 0.0); BLACK = (0, 0, 0)

words = json.load(open(sys.argv[1])); out = sys.argv[2]; dur = float(sys.argv[3])
fixes = json.load(open(sys.argv[4])) if len(sys.argv) > 4 else {}

def clean(w):
    core = re.sub(r"[^\w'’-]", "", w).lower()
    if core in fixes: return fixes[core].upper()
    return re.sub(r"[.,!?;:\"]", "", w).upper()

ws = []
for a, b, t in words:
    c = clean(t)
    if not c: continue
    if t.startswith("'") and ws:          # whisper splits "that's" -> "that" + "'s"
        ws[-1][2] += c; ws[-1][1] = b; ws[-1][3] = ws[-1][3] or bool(re.search(r"[.,!?]$", t)); continue
    ws.append([a, b, c, bool(re.search(r"[.,!?]$", t))])

# chunk: max 3 words / ~16 chars, break after punctuation or a pause > 0.35 s
chunks = []; cur = []
for i, w in enumerate(ws):
    cur.append(i)
    nxt = ws[i + 1] if i + 1 < len(ws) else None
    chars = sum(len(ws[j][2]) + 1 for j in cur)
    brk = w[3] or nxt is None or (nxt and nxt[0] - w[1] > 0.35)
    if not brk and (len(cur) >= 3 or chars >= 16 or chars + len(nxt[2]) > 18):
        # don't strand one word before a sentence end: pull it in if it fits
        if nxt[3] and chars + len(nxt[2]) <= 22 and len(cur) < 4: brk = False
        else: brk = True
    if brk: chunks.append(cur); cur = []
starts = [ws[c[0]][0] for c in chunks]
ends = [min(ws[c[-1]][1] + 0.35, starts[k + 1] if k + 1 < len(chunks) else dur) for k, c in enumerate(chunks)]

surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
def ctx_font(cr, size):
    cr.select_font_face("CapMont", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL); cr.set_font_size(size)

def render(k, active, pop):
    cr = cairo.Context(surf); cr.set_operator(cairo.OPERATOR_CLEAR); cr.paint(); cr.set_operator(cairo.OPERATOR_OVER)
    ids = chunks[k]; size = SIZE
    ctx_font(cr, size)
    sp = cr.text_extents(" ")[4] * 1.6
    widths = [cr.text_extents(ws[j][2])[4] for j in ids]
    total = sum(widths) + sp * (len(ids) - 1) + sp*0.4
    if total > MAXW: size = SIZE * MAXW / total; ctx_font(cr, size); sp = cr.text_extents(" ")[4] * 1.6; widths = [cr.text_extents(ws[j][2])[4] for j in ids]; total = sum(widths) + sp * (len(ids) - 1) + sp*0.4
    s = pop
    cr.translate(W / 2, Y); cr.scale(s, s); cr.translate(-W / 2, -Y)
    x = (W - total) / 2; base = Y + size * 0.36
    for j, wd in zip(ids, widths):
        sc = 1.06 if j == active else 1.0
        if j == active: x += sp * 0.2
        cr.save(); cx = x + wd / 2; cr.translate(cx, Y); cr.scale(sc, sc); cr.translate(-cx, -Y)
        cr.move_to(x, base); cr.text_path(ws[j][2])
        # soft shadow
        cr.save(); cr.translate(0, 6); cr.set_source_rgba(0, 0, 0, 0.35); cr.set_line_width(STROKE + 8); cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.stroke_preserve(); cr.restore()
        cr.set_source_rgb(*BLACK); cr.set_line_width(STROKE); cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.stroke_preserve()
        cr.set_source_rgb(*(YEL if j == active else WHITE)); cr.fill()
        cr.restore(); x += wd + sp * (1.2 if j == active else 1.0)

tmp = out + "_frames"; shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
cache = {}; N = int(round(dur * FPS)); blank = None
for f in range(N):
    t = f / FPS
    k = next((i for i in range(len(chunks)) if starts[i] <= t < ends[i]), None)
    if k is None: key = None
    else:
        ids = chunks[k]
        active = next((j for j in reversed(ids) if ws[j][0] <= t), ids[0])
        age = t - starts[k]; pop = 0.86 if age < 1 / FPS else 0.95 if age < 2 / FPS else 1.0
        key = (k, active, pop)
    if key not in cache:
        p = f"{tmp}/s{len(cache):05d}.png"
        if key is None:
            cr = cairo.Context(surf); cr.set_operator(cairo.OPERATOR_CLEAR); cr.paint()
        else: render(*key)
        surf.write_to_png(p); cache[key] = p
    os.symlink(os.path.basename(cache[key]), f"{tmp}/f{f:05d}.png")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", f"{tmp}/f%05d.png", "-c:v", "png", "-pix_fmt", "rgba", out], check=True)
json.dump({"chunks": [[starts[k], ends[k], " ".join(ws[j][2] for j in c)] for k, c in enumerate(chunks)]}, open(out + ".json", "w"), indent=0)
print("frames", N, "states", len(cache), "chunks", len(chunks))
