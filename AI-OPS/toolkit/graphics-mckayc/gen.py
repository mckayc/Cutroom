"""McKay C brand graphics generator for HyperFrames.
One project per graphic. Overlays (side cards, lower thirds) render as transparent MOV;
full-screen pieces render as MP4 and leave a framed window bottom-right for the talking head."""
import json, os, shutil, html, math

OUT = os.path.expanduser("~/ir/gfx/projects")
ASSETS = os.path.expanduser("~/ir/gfx/assets")
E = html.escape

# ---------- brand ----------
CREAM, PAPER, BORDER = "#FAF5EC", "rgba(255,253,248,.96)", "#E3DACA"
INK, MUTED, BODY = "#211D18", "#6B6257", "#3E3830"
TERRA, TERRA_D, HONEY, SAGE, SAGE_D = "#D96C33", "#B5501F", "#D9A441", "#7D8F6E", "#44543E"
SHADOW = "0 18px 44px rgba(120,86,48,.16), 0 3px 10px rgba(120,86,48,.10)"

# head window for full-screen pieces (bottom-right)
HW = dict(x=1308, y=706, w=548, h=310, pad=14)

CSS = f"""
@font-face{{font-family:Fraunces;font-weight:600;src:url(assets/fraunces-600.woff2) format('woff2')}}
@font-face{{font-family:Fraunces;font-weight:700;src:url(assets/fraunces-700.woff2) format('woff2')}}
@font-face{{font-family:InterB;font-weight:400;src:url(assets/inter-400.woff2) format('woff2')}}
@font-face{{font-family:InterB;font-weight:500;src:url(assets/inter-500.woff2) format('woff2')}}
@font-face{{font-family:InterB;font-weight:600;src:url(assets/inter-600.woff2) format('woff2')}}
@font-face{{font-family:InterB;font-weight:700;src:url(assets/inter-700.woff2) format('woff2')}}
html,body{{margin:0;padding:0;width:1920px;height:1080px;overflow:hidden;background:transparent}}
#root{{position:relative;width:1920px;height:1080px;overflow:hidden;font-family:InterB,sans-serif;color:{INK}}}
.full{{background:{CREAM}}}
.blob{{position:absolute;border-radius:50%;filter:blur(70px)}}
.panel{{position:absolute;background:{PAPER};border:1px solid {BORDER};border-radius:16px;box-shadow:{SHADOW}}}
.bar{{position:absolute;left:0;top:22px;bottom:22px;width:6px;border-radius:3px;background:{TERRA};transform-origin:50% 0}}
.kick{{font-weight:600;font-size:28px;letter-spacing:.09em;text-transform:uppercase;color:{TERRA_D}}}
.head{{font-family:Fraunces;font-weight:600;font-size:46px;line-height:1.12;color:{INK};letter-spacing:-.005em}}
.head .w,.big .w{{display:inline-block;margin-right:.22em}}
.body .w{{display:inline-block;margin-right:.26em}}
.acc{{color:{TERRA_D}}} .hon{{color:{HONEY}}} .sg{{color:{SAGE_D}}}
.body{{font-size:32px;line-height:1.35;color:{BODY}}}
.hero{{font-family:Fraunces;font-weight:700;font-size:104px;line-height:1;color:{SAGE_D};letter-spacing:-.02em}}
.herolab{{font-size:28px;color:{MUTED};margin-top:6px}}
.li{{display:flex;align-items:flex-start;gap:16px;font-size:32px;line-height:1.3;color:{BODY};margin-top:16px}}
.dot{{flex:none;width:30px;height:30px;border-radius:50%;background:{SAGE};margin-top:4px;display:flex;align-items:center;justify-content:center}}
.dot svg{{width:18px;height:18px}}
.chip{{display:inline-block;font-weight:600;font-size:28px;color:{SAGE_D};background:#EEF1E9;border:1px solid #D5DCCB;border-radius:999px;padding:8px 20px;margin:12px 12px 0 0}}
.stamp{{position:absolute;font-family:Fraunces;font-weight:700;font-size:64px;color:{TERRA_D};border:6px solid {TERRA_D};border-radius:14px;padding:4px 26px;transform:rotate(-8deg);background:rgba(255,253,248,.9)}}
.big{{font-family:Fraunces;font-weight:600;font-size:66px;line-height:1.08;color:{INK};letter-spacing:-.01em}}
.src{{position:absolute;left:96px;bottom:48px;font-size:28px;color:{MUTED}}}
.ax{{font-family:InterB;font-size:28px;fill:{MUTED}}}
.axb{{font-family:InterB;font-weight:600;font-size:30px;fill:{INK}}}
.num{{font-family:Fraunces;font-weight:700;fill:{SAGE_D}}}
table.t{{border-collapse:collapse;width:100%}}
table.t th{{text-align:left;font-weight:600;font-size:28px;color:{MUTED};padding:12px 16px;border-bottom:2px solid {BORDER}}}
table.t td{{font-size:30px;color:{BODY};padding:13px 16px;border-bottom:1px solid #EFE7DA;white-space:nowrap}}
table.t td.n{{font-family:Fraunces;font-weight:700;color:{SAGE_D};text-align:right}}
table.t tr.hl td{{background:#FBEBDD}}
.lt{{position:absolute;left:96px;bottom:120px;background:{PAPER};border:1px solid {BORDER};border-radius:14px;padding:18px 22px 18px 34px;box-shadow:{SHADOW}}}
.lt .nm{{font-weight:600;font-size:44px;color:{INK}}} .lt .rl{{font-size:30px;color:{MUTED};margin-top:4px}}
.hw{{position:absolute;left:{HW['x']}px;top:{HW['y']}px;width:{HW['w']}px;height:{HW['h']}px;background:{PAPER};border:1px solid {BORDER};border-radius:18px;box-shadow:{SHADOW}}}
.hw .in{{position:absolute;left:{HW['pad']}px;top:{HW['pad']}px;right:{HW['pad']}px;bottom:{HW['pad']}px;border-radius:10px;background:#E9E1D3}}
"""

CHECK = '<svg viewBox="0 0 20 20"><path d="M4 10.5l4 4 8-9" fill="none" stroke="#FFFDF8" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>'


def words(t, acc=()):
    out = []
    for w in t.split():
        cl = "w"
        for key, c in acc:
            if w.strip(".,:?").lower() in key: cl = f"w {c}"
        out.append(f'<span class="{cl}">{E(w)}</span>')
    return "".join(out)


class Card:
    def __init__(self, cid, dur, full=False):
        self.id, self.dur, self.full = cid, dur, full
        self.html, self.js = [], []

    def add(self, h): self.html.append(h)
    def a(self, s): self.js.append(s)

    def build(self):
        bg = ""
        if self.full:
            bg = (f'<div class="blob" data-layout-allow-overflow id="bga" style="left:-160px;top:-180px;width:760px;height:760px;background:rgba(217,108,51,.13)"></div>'
                  f'<div class="blob" data-layout-allow-overflow id="bgb" style="left:1220px;top:-120px;width:820px;height:820px;background:rgba(125,143,110,.16)"></div>'
                  f'<div class="blob" data-layout-allow-overflow id="bgc" style="left:520px;top:760px;width:700px;height:520px;background:rgba(217,164,65,.12)"></div>'
                  f'<div class="hw" id="hw"><div class="in"></div></div>')
            D = self.dur
            self.js[:0] = [
                f'tl.to("#bga",{{x:120,y:60,duration:{D},ease:"sine.inOut"}},0)',
                f'tl.to("#bgb",{{x:-140,y:90,duration:{D},ease:"sine.inOut"}},0)',
                f'tl.to("#bgc",{{x:160,y:-50,duration:{D},ease:"sine.inOut"}},0)',
                'tl.from("#hw",{opacity:0,scale:.94,duration:.5,ease:"power2.out"},0.15)',
            ]
        cls = "full" if self.full else ""
        script = ";\n    ".join(self.js) + ";"
        return f'''<!doctype html><html lang="en"><head><meta charset="UTF-8"/>
<script src="assets/gsap.min.js"></script><style>{CSS}</style></head><body>
<div id="root" class="{cls}" data-composition-id="card" data-width="1920" data-height="1080" data-start="0" data-duration="{self.dur}">
 <div id="clip" class="clip" data-start="0" data-duration="{self.dur}" data-track-index="1" data-layout-allow-overlap>
 {bg}{"".join(self.html)}
 </div>
 <script>
  window.__timelines = window.__timelines || {{}};
  const tl = gsap.timeline({{paused:true}});
  {script}
  window.__timelines["card"] = tl;
 </script>
</div></body></html>'''


def countup(sel_id, to, at, dur=1.1, dec=0, prefix="", suffix="", comma=True):
    fmt = f'(Math.round(o.v*{10**dec})/{10**dec}).toFixed({dec})'
    if comma and dec == 0:
        fmt = f'Math.round(o.v).toString().replace(/\\B(?=(\\d{{3}})+(?!\\d))/g,",")'
    return (f'(function(){{const o={{v:0}};tl.to(o,{{v:{to},duration:{dur},ease:"power2.out",'
            f'onUpdate:function(){{document.getElementById("{sel_id}").textContent="{prefix}"+{fmt}+"{suffix}"}}}},{at})}})()')


# ---------- overlay: side card ----------
def side(cid, dur, kicker=None, head="", acc=(), body=None, hero=None, herolab=None, items=None, chips=None,
         stamp=None, stamp_at=None, top=150, width=760):
    c = Card(cid, dur)
    inner = []
    if kicker: inner.append(f'<div class="kick" id="k">{E(kicker)}</div>')
    if head: inner.append(f'<div class="head" id="h" style="margin-top:10px">{words(head, acc)}</div>')
    if hero is not None:
        val, dec, pre, suf = hero
        inner.append(f'<div class="hero" id="hero" style="margin-top:18px">{pre}{val}{suf}</div>')
        if herolab: inner.append(f'<div class="herolab" id="hl">{E(herolab)}</div>')
    if body: inner.append(f'<div class="body" id="bd" style="margin-top:14px">{words(body)}</div>')
    if items:
        XI = '<svg viewBox="0 0 20 20"><path d="M6 6l8 8M14 6l-8 8" fill="none" stroke="#FFFDF8" stroke-width="3" stroke-linecap="round"/></svg>'
        inner.append("".join((f'<div class="li" id="i{n}"><div class="dot" style="background:{TERRA}">{XI}</div><div>{E(t[1:])}</div></div>' if t.startswith("-") else f'<div class="li" id="i{n}"><div class="dot">{CHECK}</div><div>{E(t)}</div></div>') for n, (t, _) in enumerate(items)))
    if chips:
        inner.append('<div style="margin-top:6px">' + "".join(f'<span class="chip" id="c{n}">{E(t)}</span>' for n, (t, _) in enumerate(chips)) + "</div>")
    c.add(f'<div class="panel" id="p" style="left:96px;top:{top}px;width:{width}px;padding:30px 36px 34px 46px"><div class="bar" id="br"></div>{"".join(inner)}</div>')
    if stamp:
        c.add(f'<div class="stamp" id="st" style="left:{96+width-380}px;top:{top+215}px">{E(stamp)}</div>')
    c.a('tl.from("#p",{opacity:0,y:40,duration:.5,ease:"power2.out"},0)')
    c.a('tl.from("#br",{scaleY:0,duration:.5,ease:"power3.out"},.15)')
    t = .25
    if kicker: c.a(f'tl.from("#k",{{opacity:0,x:-20,duration:.4,ease:"power2.out"}},{t})'); t += .1
    if head: c.a(f'tl.from("#h .w",{{opacity:0,y:18,duration:.45,ease:"power3.out",stagger:.06}},{t})'); t += .35
    if hero is not None:
        c.a(f'tl.from("#hero",{{opacity:0,scale:.85,duration:.5,ease:"back.out(1.6)"}},{t})')
        c.a(countup("hero", hero[0], t, 1.2, hero[1], hero[2], hero[3]))
        if herolab: c.a(f'tl.from("#hl",{{opacity:0,y:10,duration:.4}},{t+.4})')
        t += .5
    if body: c.a(f'tl.from("#bd .w",{{opacity:0,y:8,duration:.3,stagger:.025}},{t})')
    for n, (_, at) in enumerate(items or []):
        c.a(f'tl.from("#i{n}",{{opacity:0,x:-24,duration:.4,ease:"power2.out"}},{at})')
        c.a(f'tl.from("#i{n} .dot",{{scale:0,duration:.35,ease:"back.out(2.2)"}},{at+.1})')
    for n, (_, at) in enumerate(chips or []):
        c.a(f'tl.from("#c{n}",{{opacity:0,scale:.7,duration:.35,ease:"back.out(2)"}},{at})')
    if stamp:
        c.a(f'tl.from("#st",{{opacity:0,scale:2.2,rotation:-24,duration:.35,ease:"power4.in"}},{stamp_at})')
        c.a(f'tl.to("#st",{{x:3,yoyo:true,repeat:3,duration:.05}},{stamp_at+.35})')
    # gentle life during the hold
    c.a(f'tl.to("#p",{{y:-6,duration:{max(1, dur-1.6)},ease:"sine.inOut"}},.6)')
    c.a(f'tl.to("#p{",#st" if stamp else ""}",{{opacity:0,y:24,duration:.4,ease:"power2.in"}},{dur-.45})')
    return c


# ---------- overlay: lower third ----------
def lower(cid, dur, name, role):
    c = Card(cid, dur)
    c.add(f'<div class="lt" id="p"><div class="bar" id="br" style="top:16px;bottom:16px"></div><div class="nm" id="n">{E(name)}</div><div class="rl" id="r">{E(role)}</div></div>')
    c.a('tl.from("#p",{opacity:0,y:30,duration:.5,ease:"power2.out"},0)')
    c.a('tl.from("#br",{scaleY:0,duration:.5,ease:"power3.out"},.1)')
    c.a('tl.from("#n",{opacity:0,y:10,duration:.4},.2)')
    c.a('tl.from("#r",{opacity:0,y:10,duration:.4},.35)')
    c.a(f'tl.to("#p",{{opacity:0,y:20,duration:.4,ease:"power2.in"}},{dur-.45})')
    return c


# ---------- overlay: opening title ----------
def title(cid, dur, line1, line2, sub):
    c = Card(cid, dur)
    c.add(f'''<div class="panel" id="p" style="left:96px;top:300px;width:900px;padding:40px 48px 44px 56px">
      <div class="bar" id="br"></div><div class="kick" id="k">{E(sub)}</div>
      <div class="big" id="t1" style="margin-top:14px">{words(line1)}</div>
      <div class="big" id="t2"><span class="acc">{words(line2)}</span></div></div>''')
    c.a('tl.from("#p",{opacity:0,y:50,duration:.6,ease:"power3.out"},0)')
    c.a('tl.from("#br",{scaleY:0,duration:.5},.2)')
    c.a('tl.from("#k",{opacity:0,x:-20,duration:.4},.3)')
    c.a('tl.from("#t1 .w",{opacity:0,y:30,duration:.5,ease:"power3.out",stagger:.08},.4)')
    c.a('tl.from("#t2 .w",{opacity:0,y:30,duration:.5,ease:"power3.out",stagger:.08},.8)')
    c.a(f'tl.to("#p",{{y:-8,duration:{dur-2},ease:"sine.inOut"}},1)')
    c.a(f'tl.to("#p",{{opacity:0,y:30,duration:.45,ease:"power2.in"}},{dur-.5})')
    return c


# ---------- full-screen frame ----------
def full(cid, dur, kicker, head, acc=(), src=None):
    c = Card(cid, dur, full=True)
    c.add(f'<div class="kick" id="k" style="position:absolute;left:96px;top:78px">{E(kicker)}</div>')
    c.add(f'<div class="big" id="h" style="position:absolute;left:96px;top:120px;width:1700px">{words(head, acc)}</div>')
    if src: c.add(f'<div class="src" id="src">{E(src)}</div>')
    c.a('tl.from("#k",{opacity:0,x:-24,duration:.45,ease:"power2.out"},.1)')
    c.a('tl.from("#h .w",{opacity:0,y:30,duration:.5,ease:"power3.out",stagger:.06},.2)')
    if src: c.a('tl.from("#src",{opacity:0,duration:.6},1.2)')
    return c


def svg_line(c, sid, x, y, w, h, labels, series, ymin, ymax, at=0.9, yfmt=lambda v: f"{v:g}", ygrid=None,
             marks=(), legend=True, dur_draw=2.2):
    """series: list of (name, values, color, width)"""
    n = len(labels)
    px = lambda i: 104 + i * (w - 170) / (n - 1)
    py = lambda v: h - 60 - (v - ymin) / (ymax - ymin) * (h - 100)
    g = []
    for gv in (ygrid or []):
        g.append(f'<line x1="104" x2="{w-40}" y1="{py(gv):.1f}" y2="{py(gv):.1f}" stroke="#E6DDCF" stroke-width="2"/>'
                 f'<text class="ax" x="90" y="{py(gv)+9:.1f}" text-anchor="end">{yfmt(gv)}</text>')
    step = max(1, math.ceil(n / 9))
    for i, l in enumerate(labels):
        if i % step == 0:
            g.append(f'<text class="ax" x="{px(i):.1f}" y="{h-14}" text-anchor="middle">{E(l)}</text>')
    for k, (mi, txt) in enumerate(marks):
        g.append(f'<g id="{sid}m{k}"><line x1="{px(mi):.1f}" x2="{px(mi):.1f}" y1="20" y2="{h-60}" stroke="{TERRA}" stroke-width="3" stroke-dasharray="8 8"/>'
                 + (f'<text class="axb" x="{px(mi)-12:.1f}" y="44" text-anchor="end" style="fill:{TERRA_D}">{E(txt)}</text></g>' if px(mi) > w * .62 else f'<text class="axb" x="{px(mi)+12:.1f}" y="44" style="fill:{TERRA_D}">{E(txt)}</text></g>'))
    for k, (name, vals, col, wd) in enumerate(series):
        d = "M" + " L".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(vals))
        g.append(f'<path id="{sid}s{k}" d="{d}" fill="none" stroke="{col}" stroke-width="{wd}" stroke-linecap="butt" stroke-linejoin="round" pathLength="1000" stroke-dasharray="1000" stroke-dashoffset="1000"/>')
        lx, ly = px(n - 1), py(vals[-1])
        g.append(f'<circle id="{sid}e{k}" cx="{lx:.1f}" cy="{ly:.1f}" r="10" fill="{col}"/>')
    c.add(f'<svg id="{sid}" style="position:absolute;left:{x}px;top:{y}px" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{"".join(g)}</svg>')
    c.a(f'tl.from("#{sid}",{{opacity:0,y:20,duration:.5}},{at-.3})')
    for k in range(len(series)):
        c.a(f'tl.to("#{sid}s{k}",{{strokeDashoffset:0,duration:{dur_draw},ease:"power1.inOut"}},{at+k*.5})')
        c.a(f'tl.from("#{sid}e{k}",{{scale:0,transformOrigin:"50% 50%",duration:.35,ease:"back.out(2)"}},{at+k*.5+dur_draw-.1})')
    for k in range(len(marks)):
        c.a(f'tl.from("#{sid}m{k}",{{opacity:0,duration:.5}},{at+.6})')
    return px, py


def legend(c, lid, x, y, items, at):
    h = "".join(f'<div id="{lid}{k}" style="display:flex;align-items:center;gap:14px;font-size:30px;color:{BODY};margin-bottom:14px">'
                f'<span style="width:34px;height:8px;border-radius:4px;background:{col}"></span>{E(t)}</div>' for k, (t, col) in enumerate(items))
    c.add(f'<div style="position:absolute;left:{x}px;top:{y}px">{h}</div>')
    for k in range(len(items)): c.a(f'tl.from("#{lid}{k}",{{opacity:0,x:-16,duration:.35}},{at+k*.15})')


def callout(c, cid, x, y, w, kicker, value, dec, pre, suf, label, at, color=SAGE_D):
    c.add(f'<div class="panel" id="{cid}" style="left:{x}px;top:{y}px;width:{w}px;padding:24px 28px 26px 30px">'
          f'<div class="kick">{E(kicker)}</div>'
          f'<div class="hero" id="{cid}v" style="font-size:88px;margin-top:8px;color:{color}">{pre}{value}{suf}</div>'
          f'<div class="herolab">{E(label)}</div></div>')
    c.a(f'tl.from("#{cid}",{{opacity:0,y:30,duration:.5,ease:"back.out(1.4)"}},{at})')
    c.a(countup(f"{cid}v", value, at + .1, 1.1, dec, pre, suf))


# ---------- write projects ----------
def write(card, fmt):
    d = os.path.join(OUT, card.id)
    os.makedirs(os.path.join(d, "assets"), exist_ok=True)
    for f in os.listdir(ASSETS): shutil.copy(os.path.join(ASSETS, f), os.path.join(d, "assets", f))
    json.dump({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
               "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"}},
              open(os.path.join(d, "hyperframes.json"), "w"), indent=2)
    json.dump({"id": card.id, "name": card.id}, open(os.path.join(d, "meta.json"), "w"))
    open(os.path.join(d, "index.html"), "w").write(card.build())
    return dict(id=card.id, dur=card.dur, format=fmt, full=card.full)
