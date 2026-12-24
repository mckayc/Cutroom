#!/usr/bin/env python3
"""Graphics in the project's style (D:\\AI\\styles), rendered fast and small. Used by render_graphics.py,
broll_graphics.py and resolve_build.py.

How (McKay, 2026-12-16):
- Every graphic is rendered ONCE with HyperFrames as a 1-second "master": animate in (0-0.5 s), the settled
  frame at 0.5 s, animate out (0.6-0.95 s), always in the top-left of the frame.
- make_clip() turns a master into the real clip with ffmpeg in well under a second: any hold length (the
  settled frame repeats) and any corner (the graphic is shifted). QuickTime Animation (qtrle) with alpha,
  so the repeated frames cost almost nothing: about 1 MB for a 6 s card instead of 50-100 MB, and Resolve
  reads it with transparency (tested 2026-12-16).
- The corner is chosen at build time (least going on in the shot under it), not at render time.

Glossary names (D:\\AI\\styles\\README.md): name_tag, fact_card, callout, product_labels, dimension_line,
title_card, section_title, spec_list, comparison_table, pros_cons, badge, end_card, captions.
Rendered here: fact_card, spec_list, title_card, section_title, badge, name_tag, end_card, and (2026-12-18)
callout, product_labels, dimension_line: full-frame overlays drawn with the style's own callout/dimension look
(D:\\AI\\styles\\_generator\\elements.py LAYOUT_JS). Their points are in frame pixels, so they are never shifted.
spec_list may carry "image": a product cutout PNG shown above the rows.
"""
import hashlib, html as H, importlib.util, json, os, shutil, subprocess, time
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[1]
STYLES_ROOT = Path(os.environ.get("AIOPS_STYLES", r"D:\AI\styles"))
HYPERFRAMES = r"D:\AI\hyperframes\hyperframes.cmd"
FFMPEG = r"D:\AI\ffmpeg\ffmpeg.exe" if Path(r"D:\AI\ffmpeg\ffmpeg.exe").is_file() else "ffmpeg"
NOWIN = 0x08000000 if os.name == "nt" else 0
FPS = 30
DEFAULT_STYLE = {"GoTechGeek": "glass", "McKay C": "editorial", "McKay C - Podcast": "editorial",
                 "TutorialGeek": "showroom", "Other": "editorial"}
SIZE = {"landscape": (1920, 1080), "portrait": (1080, 1920)}
# safe margins: left, top, right, bottom (portrait keeps clear of the phone app's buttons and captions)
MARGIN = {"landscape": (72, 64, 72, 72), "portrait": (60, 240, 140, 360)}
OVERLAY = {"callout", "product_labels", "dimension_line"}   # full frame, points on the product: never shifted
FIXED = {"end_card"} | OVERLAY  # full-width band or full-frame overlay, never shifted
MASTER_VERSION = "m3-graphics3"  # diagrams on A-roll, verdict, one product name 2026-12-24


def _gen(name):
    spec = importlib.util.spec_from_file_location("st_" + name, STYLES_ROOT / "_generator" / f"{name}.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def look(project):
    """Style and orientation for a project: _ai/graphics-style.json (set in Cutroom), else the destination default."""
    ai = Path(project) / "_ai"
    try:
        d = json.loads((ai / "graphics-style.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    try:
        dest = json.loads((ai / "video-style.json").read_text(encoding="utf-8")).get("style", "GoTechGeek")
    except (OSError, ValueError):
        dest = "GoTechGeek"
    style = d.get("style") or DEFAULT_STYLE.get(dest, "graphite")
    if not (STYLES_ROOT / style / "style.css").is_file():
        style = "graphite"
    orient = d.get("orientation") if d.get("orientation") in SIZE else "landscape"
    return style, orient


def markup(element, f):
    """HTML for one glossary item (class names styled by every style.css). f: fields dict."""
    e = H.escape
    if element == "fact_card":
        return (f'<div class="panel"><div class="kicker">{e(f.get("kicker", ""))}</div><div class="headline">{e(f["headline"])}</div>'
                f'<div class="rule"></div>' + (f'<div class="detail">{e(f["detail"])}</div>' if f.get("detail") else "") + '</div>')
    if element == "spec_list":
        rows = "".join(f'<div class="row"><div class="k">{e(k)}</div><div class="v">{e(v)}</div></div>' for k, v in f["rows"])
        img = '<img class="cutimg" src="assets/cutout.png">' if f.get("image") else ""
        return f'<div class="panel solid specs" style="width:{f.get("width", 640)}px">{img}<div class="kicker">{e(f.get("kicker", ""))}</div>{rows}</div>'
    if element in OVERLAY:
        # items: [{label, small, x, y, lx, ly}] in frame pixels (x, y = the point on the product; lx, ly = label's
        # top-left). dims: [{x1, y1, x2, y2, text}]. The style's LAYOUT_JS draws the lines, dots and size labels.
        out = []
        for i, it in enumerate(f.get("items", [])):
            small = f'<small>{e(it["small"])}</small>' if it.get("small") else ""
            out.append(f'<div class="abs label" id="c{i}" style="left:{int(it["lx"])}px;top:{int(it["ly"])}px">{small}{e(it["label"])}</div>'
                       f'<i class="ln" data-from="c{i}" data-x="{int(it["x"])}" data-y="{int(it["y"])}"></i>')
        for d in f.get("dims", []):
            out.append(f'<i class="dimln" data-x1="{int(d["x1"])}" data-y1="{int(d["y1"])}" data-x2="{int(d["x2"])}" '
                       f'data-y2="{int(d["y2"])}" data-t="{e(d["text"])}"></i>')
        return "".join(out)
    if element == "title_card":
        lines = "<br>".join(f"<span>{e(l)}</span>" for l in f["title"])
        sub = e(f.get("sub", ""))
        if f.get("sub_bold"):
            sub += f' <b>{e(f["sub_bold"])}</b>'
        return f'<div class="title-wrap" style="max-width:{f.get("width", 760)}px"><div class="title">{lines}</div><div class="sub">{sub}</div></div>'
    if element == "section_title":
        _num = f'<div class="secnum">{e(f["num"])}</div>' if f.get("num") else ""   # no number unless set (2026-12-18)
        # Rich title (2026-12-23): subtitle + highlighted feature chips + seeded visual variant.
        # Repeated titles get a different variant: font, accent treatment and subtitle differ.
        var = int(f.get("variant") or 0) % 4
        fonts = ["Anton", "Archivo Black", "Space Grotesk", "DM Serif Display"]
        sub = f'<div class="secsub">{e(f["sub"])}</div>' if f.get("sub") else ""
        chips = "".join(f'<span class="chip">{e(c)}</span>' for c in (f.get("features") or [])[:3])
        chips = f'<div class="chips">{chips}</div>' if chips else ""
        return (f'<div class="sec-wrap secv{var}">{_num}'
                f'<div class="secname" style="font-family:\'{fonts[var]}\';font-weight:700">{e(f["name"])}</div>'
                f'{sub}{chips}</div>')
    if element == "correction_card":
        return (f'<div class="panel solid correction"><div class="kicker">Correction</div>'
                f'<div class="headline" style="font-size:54px">{e(f["headline"])}</div>'
                f'<div class="rule"></div><div class="detail">{e(f.get("detail", ""))}</div></div>')
    if element == "demo_card":
        img = '<img class="cutimg" src="assets/cutout.png">' if f.get("image") else ""
        chips = "".join(f'<span class="chip">{e(c)}</span>' for c in (f.get("features") or [])[:3])
        chips = f'<div class="chips">{chips}</div>' if chips else ""
        return (f'<div class="panel solid demo" style="width:{f.get("width", 620)}px">{img}'
                f'<div class="kicker">{e(f.get("kicker", "How it works"))}</div>'
                f'<div class="headline" style="font-size:52px">{e(f["headline"])}</div>'
                f'<div class="detail">{e(f.get("detail", ""))}</div>{chips}</div>')
    if element == "product_name":
        return (f'<div class="panel solid pname"><div class="kicker">Product</div>'
                f'<div class="headline">{e(f["headline"])}</div>'
                + (f'<div class="detail">{e(f["detail"])}</div>' if f.get("detail") else "") + '</div>')
    if element == "verdict_card":
        rows = "".join(f'<div class="vrow"><span>{e(k)}</span><b>{e(v)}</b></div>' for k, v in f.get("rows", [])[:3])
        return f'<div class="panel solid verdict"><div class="kicker">Verdict</div>{rows}</div>'
    if element == "diagram_card":
        kind = f.get("kind", "generic")
        chips = "".join(f'<span class="chip">{e(c)}</span>' for c in (f.get("features") or [])[:3])
        chips = f'<div class="chips">{chips}</div>' if chips else ""
        if kind == "monitors":
            art = ('<div class="dia monitors">'
                   + "".join(f'<div class="mon dia-pop"><span>{i}</span></div>' for i in (1, 2, 3))
                   + '<div class="mon small dia-pop"><span>4</span></div></div>')
        elif kind == "cables":
            art = ('<div class="dia cables">'
                   '<div class="crow dia-pop"><b>1 cable</b><i class="wire one"></i><span>USB-C</span></div>'
                   '<div class="crow dia-pop"><b>2 cables</b><i class="wire"></i><span>USB-C + HDMI</span></div></div>')
        elif kind == "ports":
            labels = f.get("items") or ["SD", "microSD", "USB-C", "2 x USB-A", "AUX"]
            art = ('<div class="dia ports"><div class="dock">'
                   + "".join(f'<div class="port dia-pop"><i></i><span>{e(x)}</span></div>' for x in labels[:5])
                   + '</div></div>')
        elif kind == "size":
            art = ('<div class="dia size"><div class="phone dia-pop"><span>Phone</span></div>'
                   '<div class="mini dia-pop"><span>3.5 in</span></div></div>')
        else:
            labels = f.get("items") or []
            art = ('<div class="dia generic">'
                   + '<i class="arrow"></i>'.join(f'<div class="box dia-pop">{e(x)}</div>' for x in labels[:4])
                   + '</div>')
        return (f'<div class="panel solid diagram"><div class="kicker">{e(f.get("kicker", "How it works"))}</div>'
                f'<div class="headline">{e(f["headline"])}</div>{art}{chips}</div>')
    if element == "badge":
        return f'<div class="badge"><div class="b1">{e(f["b1"])}</div><div class="b2">{e(f.get("b2", ""))}</div></div>'
    if element == "name_tag":
        return f'<div class="tag"><div><div class="t1">{e(f["t1"])}</div><div class="t2">{e(f.get("t2", ""))}</div></div></div>'
    if element == "end_card":
        cells = "".join(f'<div class="cell"><div class="p">{e(p)}</div><div class="s">{e(s)}</div></div>' for p, s in f["cells"])
        return f'<div class="band">{cells}</div>'
    raise KeyError(element)


def _page(style, orient, element, fields):
    st, el = _gen("styles_css"), _gen("elements")
    css = (STYLES_ROOT / style / "style.css").read_text(encoding="utf-8")
    faces = "\n".join(f"@font-face{{font-family:'{fam}';src:url('assets/{fn}') format('woff2');font-weight:{w}}}"
                      for fam, files in st.FONTS.items() for fn, w in files)
    W, Hh = SIZE[orient]; ml, mt, mr, mb = MARGIN[orient]
    if element in OVERLAY:
        pos = f"left:0;top:0;width:{W}px;height:{Hh}px"
    elif element in FIXED:
        pos = f"left:0;right:0;bottom:{0 if orient == 'landscape' else mb - 30}px"
    else:
        pos = f"left:{ml}px;top:{mt}px" + (f";max-width:{W - ml - mr}px" if orient == "portrait" else "")
    return f"""<!doctype html><html><head><meta charset="utf-8">
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<style>{faces}{el.BASE_CSS}{css}
html,body{{width:{W}px;height:{Hh}px}} #root{{width:100%;height:100%;position:relative}}
.cutimg{{display:block;max-width:100%;max-height:260px;margin:0 auto 16px;filter:drop-shadow(0 12px 26px rgba(0,0,0,.45))}}
.secsub{{font:600 30px/1.3 var(--body);color:var(--muted);margin-top:14px;max-width:820px}}
.chips{{margin-top:18px;display:flex;gap:12px;flex-wrap:wrap;max-width:900px}}
.chip{{font:700 24px var(--label);color:var(--text);border:2px solid var(--accent);border-radius:999px;padding:8px 18px;background:rgba(10,14,22,.45)}}
.secv1 .chip{{border-radius:10px}} .secv2 .chip{{border-style:dashed}} .secv3 .secname{{letter-spacing:0}}
.correction{{border:3px solid #FFB020!important}} .correction .kicker{{color:#FFB020!important}}
.demo .headline{{line-height:1.05}}
.pname{{max-width:900px}} .pname .headline{{font-size:58px;line-height:1.04}} .pname .detail{{font-size:30px}}
.verdict{{width:760px}} .vrow{{display:flex;gap:22px;align-items:baseline;padding:13px 0;border-top:2px solid rgba(255,255,255,.18);font:600 32px/1.2 var(--body);color:var(--text)}}
.vrow span{{flex:0 0 150px;font:700 24px var(--label);letter-spacing:.08em;text-transform:uppercase;color:var(--accent)}}
.diagram{{width:860px}} .diagram .headline{{font-size:54px;line-height:1.02}}
.dia{{margin-top:28px;min-height:210px;display:flex;align-items:center;gap:22px}}
.monitors{{align-items:flex-end}} .mon{{width:190px;height:128px;border:7px solid var(--text);border-radius:14px;background:rgba(59,130,246,.55);display:flex;align-items:center;justify-content:center;font:700 58px var(--body);color:#fff;box-shadow:0 16px 34px rgba(0,0,0,.35)}}
.mon.small{{width:118px;height:82px;background:rgba(255,176,32,.9);font-size:40px;border-color:#fff}}
.cables{{flex-direction:column;align-items:stretch;justify-content:center}} .crow{{display:flex;align-items:center;gap:20px;font:700 32px var(--body);color:var(--text)}}
.crow b{{flex:0 0 150px}} .wire{{height:10px;flex:1;border-radius:99px;background:var(--muted)}} .wire.one{{background:var(--accent)}}
.ports{{justify-content:center}} .dock{{display:flex;gap:16px;padding:28px;border:5px solid var(--text);border-radius:24px;background:rgba(255,255,255,.08)}}
.port{{text-align:center;font:700 23px var(--label);color:var(--text)}} .port i{{display:block;width:92px;height:34px;margin:0 auto 12px;border:5px solid var(--accent);border-radius:10px;background:rgba(0,0,0,.45)}}
.size{{align-items:flex-end}} .phone{{width:150px;height:300px;border:7px solid var(--text);border-radius:26px;background:rgba(255,255,255,.10);display:flex;align-items:center;justify-content:center;font:700 28px var(--body);color:var(--text)}}
.mini{{width:210px;height:140px;border:7px solid #FFB020;border-radius:16px;background:rgba(255,176,32,.25);display:flex;align-items:center;justify-content:center;font:700 34px var(--body);color:var(--text)}}
.generic .box{{padding:24px;border:4px solid var(--accent);border-radius:18px;font:700 30px var(--body);color:var(--text)}} .arrow{{width:54px;height:8px;background:var(--accent);border-radius:99px}}</style></head>
<body class="{orient[:4]} s-{style}">
<div id="root" data-composition-id="main" data-start="0" data-duration="1" data-width="{W}" data-height="{Hh}">
<div class="g abs clip" data-start="0" data-duration="1" data-track-index="0" style="{pos}">{markup(element, fields)}</div></div>
<script>
const tl=gsap.timeline({{paused:true}});
tl.fromTo('.g',{{opacity:0,y:{0 if element in OVERLAY else (30 if element in FIXED else 20)}}},{{opacity:1,y:0,duration:.4,ease:'power3.out'}},0);
tl.to('.g',{{opacity:0,y:{0 if element in OVERLAY else -10},duration:.35,ease:'power2.in'}},.6);
tl.from('.dia-pop',{{opacity:0,y:26,scale:.92,stagger:.09,duration:.32,ease:'power3.out'}},.08);
window.__timelines['main']=tl;tl.seek(0);
{_overlay_js(el) if element in OVERLAY else ""}
</script></body></html>"""


def _overlay_js(el):
    """Run the style's callout/dimension layout (lines from each label to its point, dots, size labels), then move
    what it drew into the animated .g layer. Again once the fonts are in, so lines start at the real label edges."""
    return ("const __lay=" + el.LAYOUT_JS.strip() + ";\n"
            "function __overlay(){document.querySelectorAll('svg.ov,.dimtxt').forEach(n=>n.remove());__lay();"
            "const g=document.querySelector('.g');document.querySelectorAll('svg.ov,.dimtxt').forEach(n=>g.appendChild(n));}\n"
            "__overlay();if(document.fonts&&document.fonts.ready)document.fonts.ready.then(__overlay);")


def render_master(project, element, fields, out_master, style=None, orient=None):
    """HyperFrames -> 1 s qtrle master (top-left) + <master>.json with the settled frame's bounding box.
    Skips the render when the same style, text and element were already rendered."""
    style, orient = (style, orient) if style else look(project)
    out_master = Path(out_master); out_master.parent.mkdir(parents=True, exist_ok=True)
    img = Path(fields["image"]) if fields.get("image") else None
    img_sig = hashlib.sha1(img.read_bytes()).hexdigest()[:10] if img and img.is_file() else ""
    key = hashlib.sha1(json.dumps([MASTER_VERSION, style, orient, element, fields, img_sig], sort_keys=True).encode()).hexdigest()[:12]
    meta_f = out_master.with_suffix(".json")
    try:
        meta = json.loads(meta_f.read_text(encoding="utf-8"))
        if meta.get("key") == key and out_master.is_file():
            return meta, 0.0
    except (OSError, ValueError):
        pass
    t0 = time.time()
    work = Path(project) / "_ai" / "_temp" / "gfx" / out_master.stem
    shutil.rmtree(work, ignore_errors=True); (work / "assets").mkdir(parents=True)
    for f in (STYLES_ROOT / "_fonts").glob("*.woff2"):
        shutil.copy(f, work / "assets" / f.name)
    if img and img.is_file():
        shutil.copy(img, work / "assets" / "cutout.png")
    elif fields.get("image"):
        fields = {k: v for k, v in fields.items() if k != "image"}   # cutout missing: render without it
    (work / "index.html").write_text(_page(style, orient, element, fields), encoding="utf-8")
    env = dict(os.environ); env["PATH"] = r"D:\AI\ffmpeg;" + env.get("PATH", "")
    prores = work / "master_prores.mov"
    r = subprocess.run([HYPERFRAMES, "render", str(work), "--format", "mov", "-o", str(prores), "--fps", str(FPS)],
                       capture_output=True, text=True, env=env, timeout=600, creationflags=NOWIN)
    if r.returncode != 0 or not prores.is_file():
        raise RuntimeError("HyperFrames failed: " + (r.stdout + r.stderr)[-600:])
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(prores), "-c:v", "qtrle", "-pix_fmt", "argb", "-g", "9999", str(out_master)],
                   check=True, creationflags=NOWIN)
    hold = work / "hold.png"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(out_master), "-vf", "select=eq(n\\,15)", "-frames:v", "1", str(hold)],
                   check=True, creationflags=NOWIN)
    W, Hh = SIZE[orient]
    bbox = _alpha_bbox(hold) or (0, 0, W, Hh)
    meta = {"key": key, "style": style, "orientation": orient, "element": element, "fields": fields,
            "bbox": list(bbox), "size": [W, Hh], "render_seconds": round(time.time() - t0, 1)}
    meta_f.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    return meta, meta["render_seconds"]


def _alpha_bbox(png):
    """Box around the visible pixels of a transparent PNG (PIL if present, else ffmpeg's bbox filter)."""
    try:
        from PIL import Image
        im = Image.open(png)
        return im.getchannel("A").point(lambda v: 255 if v > 10 else 0).getbbox()
    except ImportError:
        import re
        r = subprocess.run([FFMPEG, "-v", "info", "-i", str(png), "-vf", "alphaextract,bbox=min_val=11", "-f", "null", "-"],
                           capture_output=True, text=True, creationflags=NOWIN)
        m = re.findall(r"x1:(\d+) x2:(\d+) y1:(\d+) y2:(\d+)", r.stderr)
        if not m:
            return None
        x1, x2, y1, y2 = map(int, m[-1])
        return (x1, y1, x2 + 1, y2 + 1)


def corner_offset(meta, corner):
    """Shift (dx, dy) that moves the master's graphic into corner ('tl','tr','bl','br' or long names)."""
    c = {"top-left": "tl", "top-right": "tr", "bottom-left": "bl", "bottom-right": "br"}.get(corner, corner or "tl")
    if meta["element"] in FIXED or c == "tl":
        return 0, 0
    x0, y0, x1, y1 = meta["bbox"]; W, Hh = meta["size"]; ml, mt, mr, mb = MARGIN[meta["orientation"]]
    pad_x, pad_y = max(0, x0 - ml), max(0, y0 - mt)   # keep the same breathing room the master has (shadows, scrims)
    tx = x0 if c[1] == "l" else W - mr - pad_x - (x1 - x0)
    ty = y0 if c[0] == "t" else Hh - mb - pad_y - (y1 - y0)
    return tx - x0, ty - y0


def make_clip(master, hold_seconds, out, corner="tl"):
    """Final clip: in (15 frames) + settled frame repeated + out, shifted to the corner. qtrle with alpha."""
    master = Path(master); meta = json.loads(master.with_suffix(".json").read_text(encoding="utf-8"))
    total = max(30, round(hold_seconds * FPS)); k = total - 30
    dx, dy = corner_offset(meta, corner); W, Hh = meta["size"]
    fc = (f"[0]split=3[a][b][c];[a]trim=end_frame=15,setpts=PTS-STARTPTS[in];"
          f"[b]trim=start_frame=15:end_frame=16,setpts=PTS-STARTPTS,loop=loop={k}:size=1:start=0,setpts=N/{FPS}/TB[h];"
          f"[c]trim=start_frame=16,setpts=PTS-STARTPTS[out];[in][h][out]concat=n=3:v=1:a=0,format=argb[v0];"
          f"color=c=black@0:s={W}x{Hh}:r={FPS},format=argb[bg];[bg][v0]overlay=x={dx}:y={dy}:shortest=1:format=auto,format=argb[v]")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(master), "-filter_complex", fc, "-map", "[v]", "-r", str(FPS),
                    "-c:v", "qtrle", "-pix_fmt", "argb", "-g", "9999", str(out)], check=True, creationflags=NOWIN)
    return out
