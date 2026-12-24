import json, sys
sys.path.insert(0, "/root/ir/gfx")
import gen
from gen import *
gen.OUT = "/root/bfx/gfx/projects"
cards = []
def add(c, T): cards.append((c, round(T, 2)))

# ---------- opening (talking head, he sits right; cards go left) ----------
add(title("01-title", 6.5, "I did what Amazon wants", "for Black Friday.", "My Black Friday experiment"), 0.4)

add(side("02-amazon-wants", 15, "Before every big sale event", "Amazon wants creators to push the deals", [({"push"}, "acc")],
         items=[("Tell your audience what's on sale", 28.7-23.0), ("Prepare content ahead of time", 33.6-23.0), ("Amazon gives us the tools", 35.8-23.0)], top=170), 23.0)

add(side("03-experiment", 14, "This year", "Do what Amazon wants. See what happens.", [({"happens."}, "acc")],
         chips=[("6 videos", 1.2), ("2 weeks of results", 1.6), ("Some successes", 63.5-55.5), ("Some failures", 66.5-55.5)], top=170), 55.5)

# ---------- screen share: a handful of lower-left titles ----------
for cid, T, n, r in [
    ("S1-deals", 92.5, "Experiment 1: The deals video", "Price history for every Black Friday deal"),
    ("S2-dashcam", 193.0, "Experiment 2: Dash cam guide", "Black Friday deals + features to look for"),
    ("S3-projector", 321.0, "Same format: Projectors", "3 products per video"),
    ("S4-security", 356.0, "Same format: Security cameras", "Published later, fewer views"),
    ("S5-robovac", 372.5, "Same format: Robot vacuum + mop", ""),
    ("S6-webcam", 421.8, "Same format: Webcams", ""),
]:
    add(lower(cid, 4.5, n, r) if r else lower(cid, 4.5, n, "Buyer's guide, 3 products"), T)

# ---------- talking head: data graphics ----------
add(side("04-dual-purpose", 26, "The goal", "Dual-purpose videos", [({"dual-purpose"}, "acc")],
         items=[("Useful during Black Friday", 436.5-430.5), ("Still useful after", 439.5-430.5),
                ("Can go up on Amazon product pages", 448.1-430.5), ("Reused b-roll I already had", 452.1-430.5)], top=150), 430.5)

c = Card("05-time", 26)
c.add(f'<div class="panel" id="p" style="left:96px;top:170px;width:760px;padding:30px 36px 34px 46px"><div class="bar" id="br"></div>'
      f'<div class="kick" id="k">Time per video: about 2 hours</div>'
      f'<div style="margin-top:6px">' + "".join(f'<span class="chip" id="c{n}">{t}</span>' for n, t in enumerate(["Research", "Outline", "Record", "Edit"])) + '</div>'
      f'<div id="mul" style="margin-top:26px;font-size:32px;color:{BODY}">× 6 videos =</div>'
      f'<div class="hero" id="hero" style="margin-top:6px;color:{TERRA_D}">12–15 hours</div>'
      f'<div class="herolab" id="hl">about two full workdays</div></div>')
c.a('tl.from("#p",{opacity:0,y:40,duration:.5,ease:"power2.out"},0)')
c.a('tl.from("#br",{scaleY:0,duration:.5,ease:"power3.out"},.15)')
c.a('tl.from("#k",{opacity:0,x:-20,duration:.4},.25)')
for n, at in enumerate([460.2, 463.3, 466.8, 467.8]):
    c.a(f'tl.from("#c{n}",{{opacity:0,scale:.7,duration:.35,ease:"back.out(2)"}},{at-457.5:.2f})')
c.a(f'tl.from("#mul",{{opacity:0,x:-16,duration:.4}},{476.7-457.5:.2f})')
c.a(f'tl.from("#hero",{{opacity:0,scale:.85,duration:.5,ease:"back.out(1.6)"}},{483.0-457.5:.2f}-.4)')
c.a(f'tl.from("#hl",{{opacity:0,y:10,duration:.4}},{483.6-457.5:.2f})')
c.a('tl.to("#p",{opacity:0,y:24,duration:.4,ease:"power2.in"},25.55)')
# extend so the hero has time on screen
c.dur = 30; c.js[-1] = 'tl.to("#p",{opacity:0,y:24,duration:.4,ease:"power2.in"},29.55)'
add(c, 457.5)

add(side("06-youtube", 12, "On YouTube: all 6 videos", "", hero=(5.72, 2, "$", ""), herolab="in AdSense, from 1,923 views",
         stamp="FLOP", stamp_at=6.5, top=200), 505.0)

add(side("07-projector", 17, "Projector video · 3rd-party link", "", hero=(69.90, 2, "$", ""), herolab="from one $699 Optoma sale (10%)",
         chips=[("+ $5.69 from a related projector", 547.0-535.5)], top=200), 535.5)

# 08 full-screen: dash cam video, #1 on the carousel, the money
c = full("08-dashcam-win", 44, "The dash cam video on Amazon", "Often #1 in the upper carousel", [({"#1"}, "acc")],
         src="From my Amazon product page screenshots and earnings reports, Dec 8, 2026")
car = [("GoTechGeek", "What you should look for in a dash cam", "11 found this helpful", "#1", True),
       ("Another creator", "Older dash cam video", "9 found this helpful · 587 days old", "#2", False),
       ("Another creator", "Another dash cam video", "", "#3", False)]
c.add(f'<div class="panel" id="cw" style="left:96px;top:270px;width:1120px;padding:22px 26px 26px 26px">'
      f'<div style="font-weight:600;font-size:28px;color:{INK}">Related videos for this product</div>'
      f'<div style="display:flex;gap:20px;margin-top:16px">' +
      "".join(f'<div id="cv{k}" style="position:relative;flex:1;border:{"3px solid "+TERRA if me else "1px solid "+BORDER};border-radius:12px;padding:12px;background:#FFFDF8">'
              f'<div style="height:170px;border-radius:8px;background:{"#3A3530" if me else "#E9E1D3"};display:flex;align-items:center;justify-content:center">'
              f'<svg viewBox="0 0 24 24" width="64" height="64"><path d="M8 5l11 7-11 7z" fill="{"#FFFDF8" if me else "#B9AE9C"}"/></svg></div>'
              f'<div style="font-weight:700;font-size:24px;margin-top:10px;color:{INK}">{E(t)}</div>'
              f'<div style="font-size:22px;color:{MUTED};margin-top:4px">{E(who)}</div>'
              f'<div style="font-size:22px;color:{SAGE_D if me else MUTED};margin-top:4px;font-weight:600">{E(h)}</div>'
              f'<div id="rk{k}" style="position:absolute;left:-14px;top:-18px;font-family:Fraunces;font-weight:700;font-size:34px;color:#FFFDF8;background:{TERRA_D if me else "#B9AE9C"};border-radius:999px;padding:2px 16px">{r}</div></div>'
              for k, (who, t, h, r, me) in enumerate(car)) + '</div></div>')
c.a('tl.from("#cw",{opacity:0,y:30,duration:.5,ease:"power2.out"},1.2)')
for k in range(3):
    c.a(f'tl.from("#cv{k}",{{opacity:0,y:24,duration:.4,ease:"power2.out"}},{1.5+k*.2})')
c.a(f'tl.from("#rk0",{{opacity:0,scale:2,duration:.35,ease:"back.out(2)"}},{567.0-556.5:.2f})')
c.a(f'tl.to("#rk0",{{scale:1.15,yoyo:true,repeat:3,duration:.25}},{567.4-556.5:.2f})')
c.a(f'tl.from("#rk1,#rk2",{{opacity:0,duration:.3}},{567.0-556.5:.2f})')
rows = [("Dash cams", 621, TERRA, 576.9), ("Projector", 76, SAGE, 579.5), ("YouTube ads", 6, HONEY, 580.5)]
c.add(f'<div class="panel" id="mp" style="left:96px;top:716px;width:1120px;padding:20px 30px 22px 30px"><div class="kick">What the experiment earned</div>' +
      "".join(f'<div id="mr{k}" style="display:flex;align-items:center;gap:20px;margin-top:12px"><div style="width:190px;font-size:28px;color:{BODY}">{n}</div>'
              f'<div style="width:640px;height:34px"><div id="mb{k}" style="width:{max(8, v/621*640):.0f}px;height:34px;border-radius:8px;background:{col};transform-origin:0 50%"></div></div>'
              f'<div id="mv{k}" style="font-family:Fraunces;font-weight:700;font-size:36px;color:{SAGE_D}">${v}</div></div>' for k, (n, v, col, at) in enumerate(rows)) + '</div>')
c.a(f'tl.from("#mp",{{opacity:0,y:30,duration:.5}},{576.0-556.5:.2f})')
for k, (n, v, col, at) in enumerate(rows):
    c.a(f'tl.from("#mr{k}",{{opacity:0,x:-16,duration:.35}},{at-556.5:.2f})')
    c.a(f'tl.from("#mb{k}",{{scaleX:0,duration:.8,ease:"power3.out"}},{at-556.5+.1:.2f})')
    c.a(countup(f"mv{k}", v, round(at-556.5+.1, 2), .8, 0, "$", ""))
c.add(f'<div class="panel" id="tot" style="left:1308px;top:300px;width:548px;padding:24px 28px 26px 30px;box-sizing:border-box">'
      f'<div class="kick">Total so far</div><div class="hero" id="totv" style="font-size:96px;margin-top:8px;color:{TERRA_D}">$702.39</div>'
      f'<div class="herolab">in about 2 weeks</div></div>')
c.a(f'tl.from("#tot",{{opacity:0,y:30,duration:.5,ease:"back.out(1.4)"}},{582.0-556.5:.2f})')
c.a(countup("totv", 702.39, round(582.1-556.5, 2), 1.3, 2, "$", "", comma=False))
add(c, 556.5)

add(side("09-per-hour", 17.5, "$702 ÷ 12–15 hours", "", hero=(50, 0, "≈ $", "/hr"), herolab="for my time, and it's still growing",
         chips=[("+ $60 since yesterday", 609.7-600.5)], top=200), 600.5)

add(side("10-why", 20, "Why it paid off", "Amazon's carousel favors newer videos", [({"newer"}, "acc")],
         items=[("Fresh videos get placed", 629.0-617.0), ("-Likely gone in a week or two", 635.9-617.0)], top=170), 617.0)

# 11 full-screen: who each type of video is for
c = full("11-who-for", 48, "My big takeaway", "Which Black Friday video fits you?", [({"you?"}, "acc")])
cols = [("Black Friday deals videos", TERRA, "Best if...", [("You already curate deals", 654.2), ("You have a big audience", 667.0), ("-Small channels: probably not", 675.5)]),
        ("Evergreen buyer's guides", SAGE_D, "Great for smaller channels. They...", [("Work during the sale", 684.5), ("Keep working after it", 692.0), ("Can earn on Amazon pages", 696.0)])]
for k, (h, col, sub, its) in enumerate(cols):
    x = 96 + k * 600
    c.add(f'<div class="panel" id="col{k}" style="left:{x}px;top:290px;width:560px;height:410px;box-sizing:border-box;padding:28px 30px">'
          f'<div style="height:8px;width:90px;border-radius:4px;background:{col}"></div>'
          f'<div class="head" style="font-size:40px;margin-top:14px">{E(h)}</div>'
          f'<div style="font-size:26px;color:{MUTED};margin-top:4px">{E(sub)}</div>' +
          "".join((f'<div class="li" id="l{k}{n}"><div class="dot" style="background:{TERRA}"><svg viewBox="0 0 20 20"><path d="M6 6l8 8M14 6l-8 8" fill="none" stroke="#FFFDF8" stroke-width="3" stroke-linecap="round"/></svg></div><div>{E(t[1:])}</div></div>'
                   if t.startswith("-") else f'<div class="li" id="l{k}{n}"><div class="dot">{CHECK}</div><div>{E(t)}</div></div>') for n, (t, _) in enumerate(its)) + '</div>')
    c.a(f'tl.from("#col{k}",{{opacity:0,y:30,duration:.5,ease:"power2.out"}},{(its[0][1]-651.5)-.6:.2f})')
    for n, (t, at) in enumerate(its):
        c.a(f'tl.from("#l{k}{n}",{{opacity:0,x:-20,duration:.4}},{at-651.5:.2f})')
        c.a(f'tl.from("#l{k}{n} .dot",{{scale:0,duration:.35,ease:"back.out(2.2)"}},{at-651.5+.1:.2f})')
add(c, 651.5)

add(side("12-biggest-win", 34, "My biggest success", "Finally making videos I'd put off for years", [({"finally"}, "acc")],
         items=[("Dash cam features video: done", 709.0-701.0), ("Let Prime Day and Black Friday push you to make more", 732.5-701.0)], top=150), 701.0)

add(side("13-next-time", 20, "Next Prime Day and Black Friday", "Same style again", [({"again"}, "acc")],
         items=[("Reuse b-roll I already have", 756.6-748.0), ("Add graphics with real info", 762.0-748.0), ("Follow-up video in 2–3 months", 3.0)], top=170), 748.0)

add(side("14-comment", 9.5, "Tell me in the comments", "Did you try anything different this Black Friday?", [({"different"}, "acc")], top=200), 775.0)

man = []
for c, T in cards:
    m = write(c, "mp4" if c.full else "mov"); m["T"] = T; man.append(m)
json.dump(man, open("/root/bfx/gfx/manifest.json", "w"), indent=1)
for m in man: print(f'{m["T"]:7.1f} {m["dur"]:5.1f} {"FULL" if m["full"] else "    "} {m["id"]}')
