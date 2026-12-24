import sys; sys.path.insert(0,"/root/mock")
from mk import make, cropm
INK="#1B2230"; GB="#5D6B82"; GBL="#A9B6C9"; GP="#6C6888"; GPL="#B8B3CF"; OFF="#EEF1F6"; MUT="#AEB7C6"
def tape(x,y,rot,bg,fg,txt,size=56,pad="14px 28px"):
    return (f'<div class="abs" style="left:{x}px;top:{y}px;transform:rotate({rot}deg);background:{bg};padding:{pad};'
            f'box-shadow:0 6px 16px rgba(0,0,0,.35), inset 0 2px 0 rgba(255,255,255,.20), inset 0 -3px 0 rgba(0,0,0,.20);'
            f'clip-path:polygon(0 4%,2% 0,98% 6%,100% 0,100% 96%,97% 100%,3% 94%,0 100%)">'
            f'<span style="font-family:JBM;font-weight:800;font-size:{size}px;letter-spacing:.18em;color:{fg};white-space:nowrap;'
            f'text-shadow:0 2px 0 rgba(0,0,0,.22),0 -1px 0 rgba(255,255,255,.25)">{txt}</span></div>')
arrow=lambda x,y,d,head: f'<svg class="abs" style="left:{x}px;top:{y}px" width="220" height="100"><path d="{d}" stroke="{OFF}" stroke-width="5" fill="none" stroke-linecap="round"/><path d="{head}" stroke="{OFF}" stroke-width="5" fill="none" stroke-linecap="round"/></svg>'
SCRIM=lambda x,y,w,h: f'<div class="abs" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;background:radial-gradient(ellipse at 50% 50%,rgba(12,16,24,.62),rgba(12,16,24,0) 70%)"></div>'
HS="text-shadow:0 3px 18px rgba(0,0,0,.65),0 1px 2px rgba(0,0,0,.6)"

# --- recolored tapes ---
make("B1b-tape-title-greyblue","",tape(110,620,-3,GB,OFF,"SHADOWGPS",78)+tape(150,742,1.5,GBL,INK,"MINI GPS TRACKER",48)+tape(160,840,-1.5,GP,OFF,"TESTED · 1 WEEK",30,"8px 18px"))
make("B2b-tape-callouts-greyblue","",tape(1330,700,-4,GB,OFF,"SOS BUTTON",44)+arrow(1150,700,"M190 30 C150 40 110 50 30 48","M42 36 L24 48 L42 60")
     +tape(470,360,3,GPL,INK,"STATUS LEDS",40)+arrow(800,360,"M10 30 C70 20 130 40 190 60","M174 46 L192 62 L170 70"))

# --- card replacements (same content) ---
# V1 floating type, no box
make("V1-floating-type","",SCRIM(1080,40,860,420)+f'''
<div class="abs" style="left:1250px;top:110px;width:600px">
 <div style="font-family:JBM;font-weight:700;font-size:24px;letter-spacing:.18em;color:{GBL};{HS}"><span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:{GBL};margin-right:12px"></span>TRIP HISTORY</div>
 <div style="font-family:BC;font-weight:800;font-size:96px;line-height:.92;color:{OFF};margin-top:10px;{HS}">ROUTE REPLAYS</div>
 <div style="height:4px;width:420px;background:linear-gradient(90deg,{GBL},rgba(169,182,201,0));margin:14px 0"></div>
 <div style="font-family:BC;font-weight:700;font-size:56px;color:{GPL};{HS}">KEPT FOR 1 YEAR</div>
 <div style="font-family:JBM;font-weight:500;font-size:24px;color:{MUT};margin-top:8px;{HS}">EVERY TRIP  /  PLAYBACK  /  WEB + APP</div></div>''')
# V2 tape kicker + floating headline
make("V2-tape-kicker","",SCRIM(1080,40,860,420)+tape(1250,100,-2.5,GB,OFF,"TRIP HISTORY",30,"8px 18px")+f'''
<div class="abs" style="left:1256px;top:175px;width:600px">
 <div style="font-family:BC;font-weight:800;font-size:92px;line-height:.92;color:{OFF};{HS}">ROUTE REPLAYS<br/><span style="color:{GPL}">KEPT 1 YEAR</span></div>
 <div style="font-family:JBM;font-weight:500;font-size:24px;color:{MUT};margin-top:14px;{HS}">EVERY TRIP · PLAYBACK</div></div>''')
# V3 corner brackets on scrim
make("V3-brackets",f"",f'''
<div class="abs" style="left:1236px;top:96px;width:590px;height:300px;background:rgba(14,18,26,.55);backdrop-filter:blur(6px)"></div>
{cropm(1222,82,618,328,GBL,30)}
<div class="abs" style="left:1268px;top:122px;width:540px">
 <div style="display:flex;justify-content:space-between;font-family:JBM;font-weight:700;font-size:24px;letter-spacing:.16em"><span style="color:{GBL}">TRIP HISTORY</span><span style="color:{MUT}">02</span></div>
 <div style="font-family:BC;font-weight:800;font-size:84px;line-height:.95;color:{OFF};margin-top:10px">ROUTE REPLAYS<br/><span style="color:{GPL}">KEPT 1 YEAR</span></div>
 <div style="font-family:JBM;font-weight:500;font-size:24px;color:{MUT};margin-top:12px">EVERY TRIP · PLAYBACK</div></div>''')
# V4 stacked pills
pill=lambda x,y,bg,fg,txt,font,size,pad: f'<div class="abs" style="left:{x}px;top:{y}px;background:{bg};color:{fg};border-radius:999px;padding:{pad};font-family:{font};font-weight:800;font-size:{size}px;letter-spacing:.04em;white-space:nowrap;box-shadow:0 10px 28px rgba(0,0,0,.4)">{txt}</div>'
make("V4-pill-stack","",pill(1290,96,"rgba(27,34,48,.88)",GBL,"TRIP HISTORY","JBM",24,"10px 22px")
     +pill(1260,150,OFF,INK,"ROUTE REPLAYS","BC",84,"6px 40px 2px")+pill(1420,262,GP,OFF,"KEPT 1 YEAR","BC",64,"4px 34px 0")
     +pill(1300,356,"rgba(27,34,48,.88)",MUT,"EVERY TRIP · PLAYBACK","JBM",22,"10px 22px"))

# --- end-card / spec summary alternatives ---
SP=[("NETWORK","4G CELL"),("UPDATES","5 SEC"),("HISTORY","1 YEAR"),("BATTERY","UP TO 20 DAYS"),("CHARGE","USB-C"),("APPS","IOS · ANDROID · WEB")]
# E1 tape stack
cols=[(GB,OFF),(GBL,INK),(GP,OFF),(GPL,INK),(GB,OFF),(GBL,INK)]
make("E1-tape-stack","",tape(110,120,-2,INK,OFF,"SHADOWGPS · SPECS",34,"10px 22px")+"".join(
    tape(120+(i%2)*18,200+i*82,(-1.5 if i%2 else 1.2),cols[i][0],cols[i][1],f"{a}  {b}",30,"10px 22px") for i,(a,b) in enumerate(SP)))
# E2 inventory hang tag
rows="".join(f'<div style="display:flex;justify-content:space-between;border-bottom:2px dashed rgba(27,34,48,.35);padding:9px 0"><span style="color:#4a5466">{a}</span><span>{b}</span></div>' for a,b in SP)
make("E2-hang-tag","",f'''
<svg class="abs" style="left:300px;top:0" width="40" height="110"><path d="M20 0 C10 40 30 70 20 105" stroke="{GBL}" stroke-width="4" fill="none"/></svg>
<div class="abs" style="left:110px;top:96px;width:420px;transform:rotate(-3deg);transform-origin:50% 0">
 <div style="background:{GBL};color:{INK};padding:70px 34px 34px;font-family:JBM;font-weight:700;font-size:24px;
   clip-path:polygon(22% 0,78% 0,100% 9%,100% 100%,0 100%,0 9%);box-shadow:0 18px 40px rgba(0,0,0,.45)">
  <div class="abs" style="position:absolute;left:190px;top:22px;width:34px;height:34px;border-radius:50%;background:#2a2f3a;box-shadow:inset 0 0 0 6px {OFF}"></div>
  <div style="font-family:BC;font-weight:800;font-size:58px;line-height:1">SHADOWGPS</div>
  <div style="letter-spacing:.2em;color:#4a5466;margin:4px 0 14px">MINI GPS TRACKER</div>{rows}
  <div style="margin-top:16px;font-family:BC;font-weight:800;font-size:40px;color:{GP}">TESTED · GOTECHGEEK</div></div></div>''')
# E3 ruler band (bottom)
segs="".join(f'<div style="flex:1;padding:0 22px;border-left:3px solid {GBL};position:relative"><div style="font-family:JBM;font-weight:700;font-size:20px;color:{MUT};letter-spacing:.14em">{a}</div><div style="font-family:BC;font-weight:800;font-size:44px;color:{OFF};margin-top:2px;white-space:nowrap">{b}</div></div>' for a,b in SP)
ticks="".join(f'<div class="abs" style="left:{i*24}px;top:0;width:2px;height:{18 if i%5==0 else 9}px;background:{GBL}"></div>' for i in range(73))
make("E3-ruler-band","",f'''
<div class="abs" style="left:96px;top:832px;width:1728px;height:150px;background:rgba(14,18,26,.72);backdrop-filter:blur(8px)"></div>
<div class="abs" style="left:96px;top:832px;width:1728px;height:20px">{ticks}</div>
<div class="abs" style="left:96px;top:790px">{tape(0,0,-1.5,GB,OFF,"SHADOWGPS AT A GLANCE",26,"8px 18px")}</div>
<div class="abs" style="left:96px;top:868px;width:1728px;display:flex">{segs}</div>''')
# E4 dimension-leader list (test bench family)
lst="".join(f'''<div style="display:flex;align-items:center;margin:12px 0"><span style="width:170px;font-family:JBM;font-weight:700;font-size:24px;color:{MUT};letter-spacing:.12em">{a}</span>
 <span style="position:relative;flex:1;height:3px;background:{GBL};margin:0 16px"><span style="position:absolute;right:-2px;top:-9px;border-left:16px solid {GBL};border-top:10px solid transparent;border-bottom:10px solid transparent"></span><span style="position:absolute;left:0;top:-10px;width:3px;height:23px;background:{GBL}"></span></span>
 <span style="font-family:BC;font-weight:800;font-size:46px;color:{OFF};white-space:nowrap">{b}</span></div>''' for a,b in SP)
make("E4-dimension-list","",f'''<div class="abs" style="left:96px;top:96px;width:820px;height:470px;background:rgba(14,18,26,.58)"></div>{cropm(82,82,848,498,GBL,30)}
<div class="abs" style="left:130px;top:118px;width:760px"><div style="display:flex;justify-content:space-between;font-family:JBM;font-weight:700;font-size:24px;letter-spacing:.16em"><span style="color:{GBL}">TEST SUMMARY</span><span style="color:{MUT}">SHADOWGPS MINI</span></div>{lst}</div>''')
print("ok")
