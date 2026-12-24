import json, sys, shutil, os
sys.path.insert(0, "/root/ir/gfx")
from gen import *

cards = []  # (card, T)


def add(card, T):
    cards.append((card, round(T, 2)))


GREY = "#B9AE9C"

# ---------------- icons (generic, not brand logos) ----------------
def ico(path, vb="0 0 24 24"):
    return f'<svg viewBox="{vb}" width="64" height="64" fill="none" stroke="{TERRA_D}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">{path}</svg>'

I = {
    "pin": ico('<path d="M12 21v-6"/><path d="M8 3h8l-1 6 3 3H6l3-3z"/>'),
    "people": ico('<circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/><circle cx="17" cy="9" r="2.5"/><path d="M15.5 14.2c3 .3 5.5 2.7 5.5 5.8"/>'),
    "camera": ico('<rect x="3" y="6" width="18" height="14" rx="4"/><circle cx="12" cy="13" r="3.6"/><path d="M8 6l1.5-2.5h5L16 6"/>'),
    "pencil": ico('<path d="M4 20l1-4L16 5l3 3L8 19z"/><path d="M14 7l3 3"/>'),
    "mail": ico('<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M4 7l8 6 8-6"/>'),
    "cart": ico('<path d="M3 4h2.5l2.2 10.5h10.6L20.5 7H7"/><circle cx="9.5" cy="19" r="1.5"/><circle cx="17" cy="19" r="1.5"/>'),
    "note": ico('<path d="M9 18V5l11-2v13"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>'),
    "hand": ico('<path d="M3 12l4-4 5 3 5-3 4 4-7 7z"/><path d="M8 14l3 3"/><path d="M11 12l3 3"/>'),
    "mega": ico('<path d="M3 10v4h4l8 5V5L7 10z"/><path d="M18 9a4 4 0 010 6"/>'),
}

# ---------------- era tracker ----------------
ERAS = ["Blog", "YouTube", "Amazon Influencer", "Creator Connections", "What's next?"]


def era(cid, idx, T, dur=5):
    c = Card(cid, dur)
    chips = []
    for n, e in enumerate(ERAS):
        on = n == idx
        past = n < idx
        st = (f"background:{TERRA};color:#FFFDF8;border-color:{TERRA}" if on else
              f"background:{PAPER};color:{SAGE_D if past else MUTED};border-color:{BORDER}")
        chips.append(f'<span id="e{n}" style="display:inline-block;font-weight:600;font-size:26px;padding:9px 18px;border-radius:999px;border:1px solid;{st};box-shadow:{SHADOW}">{E(e)}</span>')
        if n < len(ERAS) - 1:
            chips.append(f'<span id="a{n}" style="display:inline-block;width:22px;height:3px;background:{BORDER};vertical-align:middle;margin:0 6px"></span>')
    c.add(f'<div id="row" style="position:absolute;left:96px;top:70px;white-space:nowrap">{"".join(chips)}</div>')
    c.a('tl.from("#row span",{opacity:0,y:-14,duration:.35,ease:"power2.out",stagger:.05},0)')
    c.a(f'tl.fromTo("#e{idx}",{{scale:1}},{{scale:1.12,duration:.25,yoyo:true,repeat:1,ease:"power1.inOut"}},.6)')
    c.a(f'tl.to("#row",{{opacity:0,y:-14,duration:.4,ease:"power2.in"}},{dur-.45})')
    add(c, T)


# ---------------- side card with image ----------------
def imgcard(cid, dur, kicker, head, img, iw, ih, chips=(), T=0, top=150):
    c = Card(cid, dur)
    ch = "".join(f'<span class="chip" id="c{n}">{E(t)}</span>' for n, (t, _) in enumerate(chips))
    c.add(f'<div class="panel" id="p" style="left:96px;top:{top}px;width:760px;padding:28px 34px 30px 44px"><div class="bar" id="br"></div>'
          f'<div class="kick" id="k">{E(kicker)}</div><div class="head" id="h" style="margin-top:8px">{words(head)}</div>'
          f'<div id="im" style="margin-top:20px;width:{iw}px;height:{ih}px;border-radius:12px;overflow:hidden;border:1px solid {BORDER}">'
          f'<img src="assets/{img}" style="width:{iw}px;height:auto;display:block"/></div>'
          f'<div style="margin-top:4px">{ch}</div></div>')
    c.a('tl.from("#p",{opacity:0,y:40,duration:.5,ease:"power2.out"},0)')
    c.a('tl.from("#br",{scaleY:0,duration:.5,ease:"power3.out"},.15)')
    c.a('tl.from("#k",{opacity:0,x:-20,duration:.4},.25)')
    c.a('tl.from("#h .w",{opacity:0,y:18,duration:.45,ease:"power3.out",stagger:.06},.35)')
    c.a('tl.from("#im",{opacity:0,y:24,scale:.96,duration:.55,ease:"power2.out"},.6)')
    c.a(f'tl.to("#im img",{{y:-{max(0, ih*0.0)}px,scale:1.04,transformOrigin:"50% 0%",duration:{dur-1.5},ease:"sine.inOut"}},1)')
    for n, (_, at) in enumerate(chips):
        c.a(f'tl.from("#c{n}",{{opacity:0,scale:.7,duration:.35,ease:"back.out(2)"}},{at})')
    c.a(f'tl.to("#p",{{opacity:0,y:24,duration:.4,ease:"power2.in"}},{dur-.45})')
    add(c, T)


# ================= cards =================
# 01 three Novembers (full)
T0 = 0.0
c = full("01-novembers", 32.6, "My Amazon income, every November", "Same traffic. Very different paychecks.", [({"different"}, "acc")],
         src="Source: my Amazon earnings and clicks reports, Nov 2024–2026")
yrs = [("2024", 6335, 22604, 0.8, 3.6), ("2025", 18606, 21731, 8.2, 10.6), ("2026", 9100, 22243, 15.4, 20.0)]
X0, BW, GAP, BASE, H = 150, 230, 140, 800, 440
mx = 20000
g = []
for k, (y, v, clk, tb, tv) in enumerate(yrs):
    x = X0 + k * (BW + GAP)
    h = v / mx * H
    g.append(f'<div id="b{k}" style="position:absolute;left:{x}px;top:{BASE-h:.0f}px;width:{BW}px;height:{h:.0f}px;border-radius:14px 14px 4px 4px;background:{TERRA if k==1 else SAGE};transform-origin:50% 100%"></div>')
    g.append(f'<div id="v{k}" class="hero" style="position:absolute;left:{x-40}px;width:{BW+80}px;text-align:center;top:{BASE-h-100:.0f}px;font-size:72px;color:{TERRA_D if k==1 else SAGE_D}">$0</div>')
    g.append(f'<div id="y{k}" style="position:absolute;left:{x}px;width:{BW}px;text-align:center;top:{BASE+16}px;font-weight:600;font-size:34px;color:{INK}">{y}</div>')
c.add("".join(g))
for k, (y, v, clk, tb, tv) in enumerate(yrs):
    c.a(f'tl.from("#y{k}",{{opacity:0,y:12,duration:.35}},{tb-.3})')
    c.a(f'tl.from("#b{k}",{{scaleY:0,duration:.9,ease:"power3.out"}},{tb})')
    c.a(f'tl.from("#v{k}",{{opacity:0,y:20,duration:.4}},{tv-.2})')
    c.a(countup(f"v{k}", v, tv - .2, 1.0, 0, "$", ""))
# clicks line at "If we look at my traffic" (25.1)
pts = []
for k, (y, v, clk, tb, tv) in enumerate(yrs):
    cx = X0 + k * (BW + GAP) + BW / 2
    cy = 935 - (clk - 22000) / 60
    pts.append((cx, cy, clk))
d = "M" + " L".join(f"{x:.0f},{y:.0f}" for x, y, _ in pts)
c.add(f'<svg id="cl" style="position:absolute;left:0;top:0" width="1920" height="1080"><path id="clp" d="{d}" fill="none" stroke="{INK}" stroke-width="6" stroke-dasharray="1000" stroke-dashoffset="1000" pathLength="1000"/>'
      + "".join(f'<circle id="cd{k}" cx="{x:.0f}" cy="{y:.0f}" r="12" fill="{INK}"/>' for k, (x, y, _) in enumerate(pts)) + '</svg>')
c.add("".join(f'<div id="cn{k}" style="position:absolute;left:{x-110:.0f}px;width:220px;text-align:center;top:{y-24:.0f}px;font-weight:700;font-size:28px;color:{INK};background:{PAPER};border:1px solid {BORDER};border-radius:10px;padding:4px 0">{clk/1000:.1f}K clicks</div>' for k, (x, y, clk) in enumerate(pts)))
c.a('tl.from("#cl",{opacity:0,duration:.3},25.1)')
c.a('tl.to("#clp",{strokeDashoffset:0,duration:1.6,ease:"power1.inOut"},25.2)')
for k in range(3):
    c.a(f'tl.from("#cd{k}",{{scale:0,transformOrigin:"50% 50%",duration:.3,ease:"back.out(2)"}},{25.2+k*.6})')
    c.a(f'tl.from("#cn{k}",{{opacity:0,y:10,duration:.35}},{25.4+k*.6})')
callout(c, "co", 1330, 300, 490, "Amazon onsite clicks", 22, 0, "~", "K", "every November, all three years", 28.8, INK)
add(c, T0)

# 02 title
add(title("02-title", 9.6, "Amazon keeps changing.", "How do we adapt?", "This video"), 37.0)

# eras
era("03-era-blog", 0, 55.5)
imgcard("04-blog", 13, "Where it started", "Tutorial Geek blog", "blog.jpg", 680, 420, [("Amazon affiliate links", 63.3 - 58.3), ("Ads paid the most", 72.6 - 58.3)], T=58.3, top=150)
era("05-era-youtube", 1, 81.7)
imgcard("06-channel", 14, "Then YouTube", "Tutorial Geek channel", "channel.jpg", 680, 390, [("313 videos", 3.5), ("16.4K subscribers", 4.2), ("Reviews → GoTechGeek", 94.5 - 87.0)], T=87.0, top=150)
add(side("07-halo", 8, "My first big review", "", hero=(159707, 0, "", ""), herolab="views · hoverboard review, 10 years ago", top=200), 102.0)
era("08-era-influencer", 2, 141.9)
add(side("09-quantity", 13, "2024 · Amazon Influencer", "Quantity was king", [({"quantity"}, "acc")],
         items=[("More videos", 159.1 - 151.1), ("More product pages", 159.8 - 151.1), ("More money", 160.8 - 151.1)], top=190), 151.1)

# 11 Creator Connections (full)
c = full("11-creator-connections", 24.6, "2025 · Creator Connections", "Quality was king", [({"quality"}, "acc")],
         src="Creator Connections share of my November income · average earnings per click")
for k, (y, v) in enumerate([("2024", 23), ("2025", 75)]):
    yy = 330 + k * 200
    c.add(f'<div id="ly{k}" style="position:absolute;left:96px;top:{yy+20}px;font-weight:600;font-size:34px">{y}</div>'
          f'<div style="position:absolute;left:230px;top:{yy}px;width:900px;height:90px;border-radius:12px;background:#EFE7DA"></div>'
          f'<div id="bb{k}" style="position:absolute;left:230px;top:{yy}px;width:{900*v/100:.0f}px;height:90px;border-radius:12px;background:{TERRA if k else SAGE};transform-origin:0 50%"></div>'
          f'<div id="bv{k}" class="hero" style="position:absolute;left:{250+900*v/100:.0f}px;top:{yy+4}px;font-size:72px;color:{TERRA_D if k else SAGE_D}">0%</div>')
    c.a(f'tl.from("#ly{k}",{{opacity:0,x:-16,duration:.35}},{1.0+k*1.6})')
    c.a(f'tl.from("#bb{k}",{{scaleX:0,duration:1.0,ease:"power3.out"}},{1.1+k*1.6})')
    c.a(countup(f"bv{k}", v, 1.1 + k * 1.6, 1.0, 0, "", "%"))
c.add(f'<div id="ccl" style="position:absolute;left:230px;top:740px;font-size:30px;color:{MUTED}">of my November income came from Creator Connections</div>')
c.a('tl.from("#ccl",{opacity:0,duration:.5},3.6)')
c.add(f'<div class="panel" id="ep" style="left:1330px;top:280px;width:490px;padding:24px 28px 26px 30px"><div class="kick">Earnings per click</div>'
      f'<div style="display:flex;align-items:baseline;gap:18px;margin-top:8px"><span id="ep1" class="hero" style="font-size:84px;color:{SAGE_D}">0¢</span><span style="font-size:48px;color:{MUTED}">→</span><span id="ep2" class="hero" style="font-size:84px;color:{TERRA_D}">0¢</span></div>'
      f'<div class="herolab">Nov 2024 → Nov 2025, with the same ~22K clicks</div></div>')
c.a('tl.from("#ep",{opacity:0,y:30,duration:.5,ease:"back.out(1.4)"},8.0)')
c.a(countup("ep1", 15, 8.1, 1.0, 0, "", "¢"))
c.a(countup("ep2", 52, 9.4, 1.2, 0, "", "¢"))
add(c, 178.5)

# 12 2026 what changed
add(side("12-2026", 25.4, "2026", "A lot changed with Amazon", [({"changed"}, "acc")],
         items=[("-Less data to work with", 209.0 - 203.4), ("-Campaigns filling up fast", 223.4 - 203.4)], top=190), 203.4)

# 13 campaigns fully claimed (full, recreated)
c = full("13-fully-claimed", 32.0, "Creator Connections · Dec 2, 2026", "Fully claimed in a day", [({"fully", "claimed"}, "acc")],
         src="Recreated from my Creator Connections page. Campaigns started Dec 1.")
camps = [("WANLIPO", "A13 dash cam", "10.2%"), ("WANLIPO", "A13 dash cam", "10.1%"), ("WOLFBOX", "K7 Pro dual 4K dash cam", "15%")]
for k, (b, t, r) in enumerate(camps):
    x = 96 + k * 395
    c.add(f'<div class="panel" id="cp{k}" style="box-sizing:border-box;left:{x}px;top:270px;width:365px;height:460px;padding:22px 22px">'
          f'<div style="height:150px;border-radius:12px;background:#EFE7DA;display:flex;align-items:center;justify-content:center">{ico("<rect x=\'3\' y=\'7\' width=\'14\' height=\'11\' rx=\'2\'/><circle cx=\'10\' cy=\'12.5\' r=\'3\'/><path d=\'M17 10l4-2v9l-4-2\'/>").replace("64","96")}</div>'
          f'<div style="font-weight:700;font-size:32px;margin-top:18px">{b}</div><div style="font-size:26px;color:{MUTED};margin-top:4px">{E(t)}</div>'
          f'<div style="font-size:28px;color:{BODY};margin-top:14px">Commission <b>{r}</b></div><div style="font-size:28px;color:{BODY};margin-top:4px">Budget left <b>$5,000</b></div>'
          f'<div id="fc{k}" style="position:absolute;left:26px;right:26px;bottom:24px;text-align:center;font-weight:700;font-size:28px;letter-spacing:.06em;color:#FFFDF8;background:{TERRA_D};border-radius:10px;padding:12px 0">FULLY CLAIMED</div></div>')
    c.a(f'tl.from("#cp{k}",{{opacity:0,y:40,duration:.5,ease:"back.out(1.3)"}},{.8+k*.25})')
    c.a(f'tl.from("#fc{k}",{{opacity:0,scale:1.8,duration:.3,ease:"power4.in"}},{5.6+k*.35})')
c.add(f'<div class="panel" id="ax" style="box-sizing:border-box;left:1330px;top:270px;width:490px;padding:24px 30px"><div class="kick">Why</div>'
      f'<div class="head" style="font-size:38px;margin-top:10px">Auto-accept extensions grab every slot</div>'
      f'<div id="btn" style="margin-top:22px;display:inline-block;font-weight:700;font-size:30px;color:#FFFDF8;background:{INK};border-radius:10px;padding:12px 26px">Accept all</div>'
      f'<div id="acc" style="margin-top:14px">' + "".join(f'<span style="display:inline-block;font-weight:600;font-size:24px;color:{SAGE_D};background:#EEF1E9;border:1px solid #D5DCCB;border-radius:999px;padding:6px 14px;margin:8px 8px 0 0">Accepted ✓</span>' for _ in range(6)) + '</div></div>')
c.a('tl.from("#ax",{opacity:0,y:30,duration:.5,ease:"back.out(1.4)"},9.6)')
c.a('tl.to("#btn",{scale:.9,duration:.08,yoyo:true,repeat:5,ease:"power1.inOut"},10.4)')
c.a('tl.from("#acc span",{opacity:0,scale:.6,duration:.25,ease:"back.out(2)",stagger:.22},10.6)')
c.add(f'<div id="bud" class="big" style="position:absolute;left:96px;top:780px;font-size:50px">$5,000 budgets untouched. <span class="acc">Slots already gone.</span></div>')
c.a('tl.from("#bud",{opacity:0,y:20,duration:.5},25.0)')
add(c, 229.0)

# 14 upper carousel change (side)
add(side("14-carousel", 8.0, "Another big change", "The upper carousel", [({"carousel"}, "acc")], top=190), 261.2)

# 15 weed puller (full, real public page)
c = full("15-weed-puller", 24.5, "Real example · popular weed puller", "Amazon isn't showing the best videos", [({"best"}, "acc")],
         src="Amazon product page, Dec 2026. Other creators' names blurred.")
W_, H_ = 1150, round(1150 * 797 / 1833)
c.add(f'<div class="panel" id="ws" style="left:96px;top:270px;width:{W_}px;height:{H_}px;overflow:hidden;padding:0"><img src="assets/weed.jpg" style="width:{W_}px;display:block"/>'
      f'<div id="hl1" style="position:absolute;left:{W_*1419/1833:.0f}px;top:{H_*110/797:.0f}px;width:{W_*345/1833:.0f}px;height:{H_*82/797:.0f}px;border:5px solid {SAGE_D};border-radius:10px"></div>'
      f'<div id="hl2" style="position:absolute;left:{W_*1419/1833:.0f}px;top:{H_*255/797:.0f}px;width:{W_*345/1833:.0f}px;height:{H_*450/797:.0f}px;border:5px solid {TERRA_D};border-radius:10px"></div></div>')
c.a('tl.from("#ws",{opacity:0,y:30,duration:.6},.6)')
c.a('tl.from("#hl1",{opacity:0,scale:1.15,duration:.4,ease:"back.out(2)"},5.4)')
c.a('tl.from("#hl2",{opacity:0,scale:1.08,duration:.4,ease:"back.out(2)"},11.2)')
callout(c, "w1", 1330, 270, 490, "Seller's video", 3326, 0, "", "", "helpful votes", 5.6, SAGE_D)
callout(c, "w2", 1330, 478, 490, "Videos shown next to it", 0, 0, "", "", "helpful votes each", 11.4, TERRA_D)
add(c, 269.2)

# 16 old strategy
add(side("16-strategy", 14.2, "My old strategy", "Win the #1 spot on the upper carousel", [({"#1"}, "acc")],
         stamp="No longer realistic", stamp_at=305.6 - 293.7, top=190), 293.7)

# 17 dash cams
add(side("17-dashcams", 39.8, "Still working", "Dash cams", [({"dash", "cams"}, "acc")],
         items=[("New videos: doing well", 326.0 - 308.4), ("Amazon seems to favor newer videos", 334.2 - 308.4), ("-Older videos: slowing down", 341.8 - 308.4)], top=190), 308.4)

# 18 recap (full)
c = full("18-recap", 29.6, "What worked, year by year", "The strategy keeps changing", [({"changing"}, "acc")])
cols = [("2024", "Make lots of videos", SAGE, 353.8), ("2025", "Auto-accept campaigns + one great video", TERRA, 359.2), ("2026", "Those strategies stop working", INK, 371.7)]
for k, (y, t, col, at) in enumerate(cols):
    x = 96 + k * 395
    c.add(f'<div class="panel" id="rc{k}" style="box-sizing:border-box;left:{x}px;top:280px;width:365px;height:380px;padding:30px 30px"><div style="height:8px;width:80px;border-radius:4px;background:{col}"></div>'
          f'<div class="hero" style="font-size:80px;margin-top:20px;color:{col if k<2 else INK}">{y}</div><div class="head" style="font-size:40px;margin-top:18px">{E(t)}</div></div>')
    c.a(f'tl.from("#rc{k}",{{opacity:0,y:40,duration:.55,ease:"back.out(1.3)"}},{at-348.4})')
c.add(f'<div id="rq" class="big" style="position:absolute;left:96px;top:720px;font-size:56px"><span class="acc">So: adapt and pivot</span></div>')
c.a('tl.from("#rq",{opacity:0,y:20,duration:.5},28.6)')
add(c, 348.4)

era("19-era-next", 4, 378.1)

# 20 Sponsored Products for Creators
c = Card("20-spc", 19.2)
c.add(f'<div class="panel" id="p" style="left:96px;top:190px;width:820px;padding:30px 36px 34px 46px"><div class="bar" id="br"></div>'
      f'<div class="kick" id="k">New from Amazon</div><div class="head" id="h" style="margin-top:10px">{words("Sponsored Products for Creators", [({"sponsored","products"}, "acc")])}</div>'
      f'<div class="li" id="i0"><div class="dot">{CHECK}</div><div>Paid per click, even without a sale</div></div>'
      f'<div id="tiles" style="display:flex;gap:16px;margin-top:26px">'
      + "".join(f'<div id="t{n}" style="flex:1;background:#FFFDF8;border:1px solid {BORDER};border-radius:12px;padding:16px 18px"><div style="font-size:24px;color:{MUTED}">{a}</div><div id="tv{n}" class="hero" style="font-size:52px;margin-top:6px;color:{SAGE_D}">{b}</div></div>'
                for n, (a, b) in enumerate([("Clicks", "533"), ("Earnings", "$161.79"), ("Per click", "$0.30")]))
      + f'</div><div id="tn" style="font-size:24px;color:{MUTED};margin-top:12px">My Creator Connections page · last 30 days</div></div>')
c.a('tl.from("#p",{opacity:0,y:40,duration:.5,ease:"power2.out"},0)')
c.a('tl.from("#br",{scaleY:0,duration:.5},.15)')
c.a('tl.from("#k",{opacity:0,x:-20,duration:.4},.25)')
c.a('tl.from("#h .w",{opacity:0,y:18,duration:.45,ease:"power3.out",stagger:.06},.35)')
c.a(f'tl.from("#i0",{{opacity:0,x:-24,duration:.4}},{391.2-383.3})')
c.a(f'tl.from("#i0 .dot",{{scale:0,duration:.35,ease:"back.out(2.2)"}},{391.3-383.3})')
c.a(f'tl.from("#tiles > div",{{opacity:0,y:20,duration:.4,stagger:.15,ease:"back.out(1.6)"}},{394.8-383.3})')
c.a(f'tl.from("#tn",{{opacity:0,duration:.4}},{395.5-383.3})')
c.a(f'tl.to("#p",{{opacity:0,y:24,duration:.4,ease:"power2.in"}},{19.2-.45})')
add(c, 383.3)

# 21 other places (full, icon grid; official logos used if graphics-src/logos/*.png exist)
c = full("21-platforms", 43.0, "Beyond Amazon onsite", "Other places to share your links", [({"other", "places"}, "acc")])
tiles = [("pinterest", "Pinterest", "Pins with links", "pin", 406.3), ("facebook", "Facebook", "Posts · Groups · Reels", "people", 411.0),
         ("instagram", "Instagram", "Reels · Stories", "camera", 414.0), ("blog", "Blog", "Old school still works", "pencil", 419.8),
         ("email", "Email newsletter", "An audience you own", "mail", 422.1), ("walmart", "Walmart", "Creator program", "cart", 433.1),
         ("tiktok", "TikTok", "Shop affiliate", "note", 433.7), ("trybe", "Trybe", "Brand campaigns", "people", 435.0),
         ("sponsored", "Sponsored videos", "Paid brand deals", "mega", 437.9)]
for n, (key, name, sub, ic, at) in enumerate(tiles):
    x = 96 + (n % 3) * 395
    y = 255 + (n // 3) * 245
    c.add(f'<div class="panel" id="pt{n}" style="box-sizing:border-box;left:{x}px;top:{y}px;width:365px;height:220px;padding:22px 24px">'
          f'<div style="position:relative;width:76px;height:76px;border-radius:16px;background:#F3ECE0;display:flex;align-items:center;justify-content:center">{I[ic]}'
          f'<img src="assets/logos/{key}.png" onload="this.previousElementSibling.style.display=\'none\'" onerror="this.remove()" style="position:absolute;left:6px;top:6px;width:64px;height:64px;object-fit:contain"/></div>'
          f'<div style="font-weight:700;font-size:34px;margin-top:16px">{E(name)}</div><div style="font-size:26px;color:{MUTED};margin-top:4px">{E(sub)}</div></div>')
    c.a(f'tl.from("#pt{n}",{{opacity:0,scale:.85,y:20,duration:.45,ease:"back.out(1.8)"}},{at-402.6})')
add(c, 402.6)

# 22 big lesson
add(title("22-adapt", 11.0, "Adapt and adjust,", "constantly.", "The big lesson"), 445.7)
add(side("23-lifespan", 12.0, "Rule of thumb", "Any one method might last a year or two", [({"year", "or", "two"}, "acc")], top=190), 459.3)
add(side("24-opportunities", 31.0, "Keep looking", "New opportunities", [({"opportunities"}, "acc")],
         items=[("-Not every one will work", 484.6 - 476.9), ("Some might be a great pivot", 487.5 - 476.9), ("Build skills that transfer", 503.6 - 476.9)], top=190), 476.9)
add(side("25-same-video", 18.5, "The trap", "Same video, every time?", [({"same"}, "acc")],
         body="Then you're not building skills you can take to other platforms.", stamp="Left behind", stamp_at=531.8 - 517.4, top=190), 517.4)
add(side("26-next", 22.8, "Coming in my next video", "My Black Friday experiments", [({"black", "friday"}, "acc")],
         chips=[("Real data", 556.0 - 544.6), ("Wins and failures", 567.8 - 544.6)], top=190), 544.6)
add(side("27-expect", 19.8, "What to expect", "When you experiment", [({"experiment"}, "acc")],
         items=[("Some success", 574.4 - 568.0), ("-A lot more failures", 577.0 - 568.0), ("New skills for what's next", 583.7 - 568.0)], top=190), 568.0)
add(side("28-comment", 11.5, "Your turn", "What's your latest experiment?", [({"experiment?"}, "acc")], body="Tell me in the comments.", top=220), 588.0)

# ---------- write ----------
shutil.rmtree(OUT, ignore_errors=True)
man = []
for card, T in cards:
    m = write(card, "mp4" if card.full else "mov")
    m["T"] = T
    man.append(m)
json.dump(man, open("/root/ir/gfx/manifest.json", "w"), indent=1)
print(len(man), sum(1 for m in man if m["full"]))
for m in man: print(m["id"], m["T"], m["dur"], m["format"])

# keep overlays clear of McKay's face (right edge <= ~960px)
ZOOM = {"02-title": 0.86, "22-adapt": 0.86, "16-strategy": 0.84, "20-spc": 0.95}
for cid, z in ZOOM.items():
    f = os.path.join(os.path.expanduser(OUT), cid, "index.html")
    s = open(f).read().replace("</head>", f"<style>#clip{{zoom:{z}}}</style></head>", 1)
    open(f, "w").write(s)
