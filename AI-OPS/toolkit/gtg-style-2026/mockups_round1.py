import os, shutil, json
FONTS = "/root/mock/fonts"
GSAP = "/root/sg/gfx/cards/02-updates/assets/gsap.min.js"
CSS_FONTS = """
@font-face{font-family:"JBM";src:url(assets/jetbrains-mono-latin-500-normal.woff2);font-weight:500}
@font-face{font-family:"JBM";src:url(assets/jetbrains-mono-latin-700-normal.woff2);font-weight:700}
@font-face{font-family:"JBM";src:url(assets/jetbrains-mono-latin-800-normal.woff2);font-weight:800}
@font-face{font-family:"BC";src:url(assets/barlow-condensed-latin-700-normal.woff2);font-weight:700}
@font-face{font-family:"BC";src:url(assets/barlow-condensed-latin-800-normal.woff2);font-weight:800}
@font-face{font-family:"BC";src:url(assets/barlow-condensed-latin-500-normal.woff2);font-weight:500}
html,body{margin:0;padding:0;width:1920px;height:1080px;overflow:hidden;background:transparent}
#root{position:relative;width:1920px;height:1080px;overflow:hidden;font-family:"Inter",sans-serif}
.abs{position:absolute}
"""
def make(name, css, body):
    d = f"/root/mock/proj/{name}"; os.makedirs(d + "/assets", exist_ok=True)
    for f in os.listdir(FONTS): shutil.copy(os.path.join(FONTS, f), d + "/assets/")
    shutil.copy(GSAP, d + "/assets/")
    json.dump({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json","paths":{"blocks":"compositions","components":"compositions/components","assets":"assets"}}, open(d+"/hyperframes.json","w"))
    json.dump({"id":name,"name":name}, open(d+"/meta.json","w"))
    open(d+"/index.html","w").write(f"""<!doctype html><html><head><meta charset="UTF-8"/><script src="assets/gsap.min.js"></script>
<style>{CSS_FONTS}{css}</style></head><body>
<div id="root" data-composition-id="card" data-width="1920" data-height="1080" data-start="0" data-duration="2">
<div id="card-clip" class="clip" data-start="0" data-duration="2" data-track-index="1" data-track-kind="graphics" data-layout-allow-overlap>
{body}
</div></div>
<script>window.__timelines=window.__timelines||{{}};var tl=gsap.timeline({{paused:true}});tl.to({{}},{{duration:2}});window.__timelines["card"]=tl;</script>
</body></html>""")

CLAY="#C07A4A"; SAND="#D8C3A5"; INK="#0F141A"; PAPER="#F4F6F8"; BLUE="#3B82F6"; MUTED="#9AA8B8"

# ---------- A1: Test bench - dimension lines on product ----------
tick = lambda x,y,w,h: f'<div class="abs" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;background:{PAPER}"></div>'
cropm = lambda x,y,w,h,c=PAPER,s=22: "".join(f'<div class="abs" style="left:{xx}px;top:{yy}px;width:{s}px;height:{s}px;border-{a}:3px solid {c};border-{b}:3px solid {c}"></div>' for xx,yy,a,b in [(x,y,"left","top"),(x+w-s,y,"right","top"),(x,y+h-s,"left","bottom"),(x+w-s,y+h-s,"right","bottom")])
make("A1-testbench-dims", f"""
.lbl{{font-family:JBM;font-weight:700;font-size:26px;letter-spacing:.12em;color:{PAPER};text-transform:uppercase}}
.hdr{{font-family:JBM;font-weight:800;font-size:24px;letter-spacing:.16em;color:{INK};background:{CLAY};padding:8px 14px}}
.dim{{font-family:JBM;font-weight:700;font-size:30px;color:{PAPER};background:rgba(15,20,26,.78);padding:4px 12px;letter-spacing:.06em}}
""", f"""
<div class="abs" style="left:96px;top:80px;display:flex;align-items:stretch;box-shadow:0 10px 30px rgba(0,0,0,.35)">
  <div class="hdr">TEST 01</div>
  <div class="lbl" style="background:rgba(15,20,26,.82);padding:8px 16px;border:2px solid {CLAY};border-left:none">SIZE &amp; BUILD</div></div>
<!-- vertical dimension (height) -->
<div class="abs" style="left:860px;top:272px;width:3px;height:676px;background:{PAPER}"></div>
{tick(840,272,44,3)}{tick(840,945,44,3)}
<div class="abs" style="left:851px;top:272px;width:0;height:0;border-left:11px solid transparent;border-right:11px solid transparent;border-bottom:20px solid {PAPER}"></div>
<div class="abs" style="left:851px;top:928px;width:0;height:0;border-left:11px solid transparent;border-right:11px solid transparent;border-top:20px solid {PAPER}"></div>
<div class="dim abs" style="left:700px;top:585px;transform:rotate(-90deg);transform-origin:50% 50%">3.07 IN</div>
<!-- horizontal dimension (width) -->
<div class="abs" style="left:928px;top:228px;width:340px;height:3px;background:{PAPER}"></div>
{tick(928,208,3,44)}{tick(1266,208,3,44)}
<div class="dim abs" style="left:1028px;top:168px">1.57 IN</div>
<!-- callout to button with crop-mark frame -->
<div class="abs" style="left:1135px;top:740px;width:330px;height:3px;background:{CLAY}"></div>
<div class="abs" style="left:1120px;top:727px;width:28px;height:28px;border-radius:50%;border:3px solid {CLAY}"></div>
<div class="abs" style="left:1465px;top:676px;padding:20px 26px;background:rgba(15,20,26,.72);width:360px">
  <div style="font-family:JBM;font-weight:700;font-size:22px;color:{CLAY};letter-spacing:.14em">01.A</div>
  <div style="font-family:BC;font-weight:800;font-size:54px;line-height:1;color:{PAPER};margin-top:6px">SOS BUTTON</div>
  <div style="font-family:JBM;font-weight:500;font-size:24px;color:{MUTED};margin-top:8px">SENDS AN SOS ALERT</div></div>
{cropm(1452,663,386,152,CLAY)}
""")

# ---------- A2: Test bench - result card ----------
ruler = "".join(f'<div class="abs" style="left:{i*22}px;bottom:0;width:2px;height:{24 if i%5==0 else 12}px;background:{MUTED}"></div>' for i in range(29))
make("A2-testbench-result", f"""
.card{{position:absolute;left:1230px;top:96px;width:594px;padding:28px 32px 30px;background:rgba(15,20,26,.80);border:2px solid rgba(244,246,248,.55)}}
""", f"""
<div class="card">
  <div style="display:flex;justify-content:space-between;font-family:JBM;font-weight:700;font-size:24px;letter-spacing:.14em">
    <span style="color:{CLAY}">TEST 04 · BATTERY</span><span style="color:{MUTED}">RESULT</span></div>
  <div style="font-family:BC;font-weight:800;font-size:110px;line-height:.95;color:{PAPER};margin-top:14px">20 <span style="font-size:60px;color:{SAND}">DAYS</span></div>
  <div style="font-family:JBM;font-weight:500;font-size:24px;color:{MUTED};margin-top:6px">CLAIMED MAX · LONGER UPDATE INTERVAL</div>
  <div class="abs" style="position:relative;height:30px;margin-top:22px">{ruler}
    <div class="abs" style="left:0;bottom:30px;width:420px;height:10px;background:{CLAY}"></div>
    <div class="abs" style="left:150px;bottom:30px;width:3px;height:26px;background:{PAPER}"></div></div>
  <div style="display:flex;justify-content:space-between;font-family:JBM;font-weight:700;font-size:22px;color:{PAPER};margin-top:12px">
    <span>0</span><span style="color:{SAND}">▲ ~7 DAYS @ 5-SEC UPDATES</span><span>28</span></div>
</div>
{cropm(1214,80,626,354,PAPER,26)}
""")

# ---------- B1: Label tape title ----------
def tape(x,y,rot,bg,fg,txt,size=56,pad="14px 28px"):
    return (f'<div class="abs" style="left:{x}px;top:{y}px;transform:rotate({rot}deg);background:{bg};padding:{pad};'
            f'box-shadow:0 6px 16px rgba(0,0,0,.35), inset 0 2px 0 rgba(255,255,255,.18), inset 0 -3px 0 rgba(0,0,0,.18);'
            f'clip-path:polygon(0 4%,2% 0,98% 6%,100% 0,100% 96%,97% 100%,3% 94%,0 100%)">'
            f'<span style="font-family:JBM;font-weight:800;font-size:{size}px;letter-spacing:.18em;color:{fg};'
            f'text-shadow:0 2px 0 rgba(0,0,0,.25),0 -1px 0 rgba(255,255,255,.25)">{txt}</span></div>')
make("B1-labeltape-title", "", tape(110,620,-3,CLAY,"#FFF6EC","SHADOWGPS",78)+tape(150,742,1.5,SAND,INK,"MINI GPS TRACKER",48)
     + tape(160,840,-1.5,INK,SAND,"TESTED · 1 WEEK",30,"8px 18px"))

# ---------- B2: Label tape callouts on product ----------
make("B2-labeltape-callouts", "", tape(1330,700,-4,CLAY,"#FFF6EC","SOS BUTTON",44)
     + f'<svg class="abs" style="left:1150px;top:700px" width="200" height="80"><path d="M190 30 C150 40 110 50 30 48" stroke="#FFF6EC" stroke-width="5" fill="none" stroke-linecap="round"/><path d="M42 36 L24 48 L42 60" stroke="#FFF6EC" stroke-width="5" fill="none" stroke-linecap="round"/></svg>'
     + tape(470,360,3,SAND,INK,"STATUS LEDS",40)
     + f'<svg class="abs" style="left:800px;top:360px" width="210" height="90"><path d="M10 30 C70 20 130 40 190 60" stroke="#FFF6EC" stroke-width="5" fill="none" stroke-linecap="round"/><path d="M174 46 L192 62 L170 70" stroke="#FFF6EC" stroke-width="5" fill="none" stroke-linecap="round"/></svg>')

# ---------- C1: refined current card (clay, condensed, print-in scanline) ----------
make("C1-refined-card", f"""
.p{{position:absolute;left:1234px;top:96px;width:590px;background:rgba(15,20,26,.90);border-radius:4px;padding:26px 30px 30px 38px;
   box-shadow:0 18px 48px rgba(0,0,0,.45);overflow:hidden}}
.bar{{position:absolute;left:0;top:0;bottom:0;width:8px;background:{CLAY}}}
.tg{{font-family:JBM;font-weight:700;font-size:24px;letter-spacing:.16em;color:{SAND}}}
.hh{{font-family:BC;font-weight:800;font-size:72px;line-height:.95;color:{PAPER};text-transform:uppercase;margin-top:10px}}
.ch{{display:inline-block;font-family:JBM;font-weight:700;font-size:24px;color:{PAPER};border:2px solid {CLAY};padding:8px 14px;margin:18px 12px 0 0}}
.scan{{position:absolute;left:0;right:0;top:250px;height:4px;background:{CLAY};box-shadow:0 0 18px {CLAY}}}
.cover{{position:absolute;left:0;right:0;top:254px;bottom:0;background:linear-gradient(rgba(15,20,26,.0),rgba(15,20,26,.95) 30%)}}
""", f"""<div class="p"><div class="bar"></div><div class="tg">TRIP HISTORY</div>
<div class="hh">Route replays<br/><span style="color:{CLAY}">kept 1 year</span></div>
<div><span class="ch">EVERY TRIP</span><span class="ch">PLAYBACK</span></div>
</div>""")

# ---------- D1: spec receipt ----------
lines=[("NETWORK","4G CELL"),("UPDATES","5 SEC"),("HISTORY","1 YEAR"),("BATTERY","20 DAYS"),("CHARGE","USB-C"),("APPS","iOS/AND/WEB")]
rows="".join(f'<div style="display:flex;justify-content:space-between"><span>{a}</span><span style="flex:1;overflow:hidden;white-space:nowrap;color:#9a8f7f;margin:0 8px">..........................</span><span>{b}</span></div>' for a,b in lines)
make("D1-spec-receipt", f"""
.r{{position:absolute;left:150px;top:-10px;width:430px;padding:40px 30px 50px;background:#F3EEE4;color:#1d1b18;font-family:JBM;font-weight:700;font-size:26px;line-height:1.55;
   transform:rotate(-1.5deg);box-shadow:0 18px 40px rgba(0,0,0,.45);
   clip-path:polygon(0 0,100% 0,100% calc(100% - 16px),95% 100%,90% calc(100% - 16px),85% 100%,80% calc(100% - 16px),75% 100%,70% calc(100% - 16px),65% 100%,60% calc(100% - 16px),55% 100%,50% calc(100% - 16px),45% 100%,40% calc(100% - 16px),35% 100%,30% calc(100% - 16px),25% 100%,20% calc(100% - 16px),15% 100%,10% calc(100% - 16px),5% 100%,0 calc(100% - 16px))}}
""", f"""<div class="r"><div style="text-align:center;font-weight:800;font-size:34px;letter-spacing:.14em">GOTECHGEEK</div>
<div style="text-align:center;font-size:20px;color:#6d655a;letter-spacing:.2em">TEST RECEIPT #0412</div>
<div style="border-top:3px dashed #1d1b18;margin:16px 0"></div>
<div style="font-weight:800;font-size:30px">SHADOWGPS MINI</div>{rows}
<div style="border-top:3px dashed #1d1b18;margin:16px 0"></div>
<div style="display:flex;justify-content:space-between;font-weight:800;font-size:30px"><span>DAYS TESTED</span><span>7</span></div>
<div style="text-align:center;font-size:20px;letter-spacing:.3em;margin-top:18px">||| || ||| | |||| || |</div></div>""")
print("ok")
