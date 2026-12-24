import sys; sys.path.insert(0,"/root/ph/gfx")
import g
from g import *
from illus import panel, txt, ring, ring_anim
g.OUT="/root/ak2/gfx/cards"
TR="transform:translate(-33px,-1px) scale(.7);transform-origin:0 0"
DK="#11151D"; MID="#2A3140"; DIM="#4A5366"
def count(id_,to,at,d=1.0):
    return f'(function(){{var o={{v:0}};tl.to(o,{{v:{to},duration:{d},ease:"power2.out",onUpdate:function(){{document.getElementById("{id_}").textContent=Math.round(o.v)}}}},{at})}})()'
def pop(id_,at,s=.6): return f'tl.from("#{id_}",{{opacity:0,scale:{s},transformOrigin:"50% 50%",duration:.4,ease:"back.out(2)"}},{at})'
def fade(id_,at,d=.35): return f'tl.from("#{id_}",{{opacity:0,duration:{d}}},{at})'
def lab(id_,x,y,t,size=26,col=OFF,anchor="middle"):
    return f'<g id="{id_}">'+txt(x,y,t,size,col,anchor)+'</g>'
def module(x,y,s=1,id_="mod"):
    return (f'<g id="{id_}" transform="translate({x},{y}) scale({s})"><rect x="-120" y="-80" width="240" height="160" rx="18" fill="{MID}" stroke="{OFF}" stroke-width="3"/>'
            f'<rect x="-70" y="-62" width="140" height="62" rx="6" fill="{DK}" stroke="{GBL}" stroke-width="2"/>'
            f'<circle id="{id_}k" cx="60" cy="38" r="22" fill="{DK}" stroke="{OFF}" stroke-width="3"/><line id="{id_}kl" x1="60" y1="38" x2="60" y2="20" stroke="{OFF}" stroke-width="4" stroke-linecap="round"/>'
            +"".join(f'<rect x="{-100+k*30}" y="{20+(k//4)*0}" width="22" height="14" rx="3" fill="{DIM}"/>' for k in range(4))
            +"".join(f'<rect x="{-100+k*30}" y="44" width="22" height="14" rx="3" fill="{DIM}"/>' for k in range(4))+'</g>')

# ---------------- scenes ----------------
def s_kits(cid,T,dur):
    s=module(200,230,1.25)
    s+=f'<text id="scr" x="200" y="200" font-family="JBM" font-weight="800" font-size="40" fill="{GPL}" text-anchor="middle">K01</text>'
    rows=[("n0",20,"PRESET KITS",0.6),("n1",20,"USER KITS",2.2),("n2",460,"SOUNDS",3.8)]
    for k,(i,v,l,at) in enumerate(rows):
        y=120+k*110
        s+=f'<g id="g{k}"><text id="{i}" x="440" y="{y+20}" font-family="BC" font-weight="800" font-size="96" fill="{OFF}">0</text>'+txt(600 if v>99 else 545,y+8,l,28,GBL)+'</g>'
    b,an=panel("KITS & SOUNDS",s)
    an+=[pop("mod",0.3,.8),'tl.to("#modkl",{rotation:300,svgOrigin:"60 38",duration:3,ease:"power1.inOut"},0.8)']
    an+=[f'(function(){{var o={{v:1}};tl.to(o,{{v:20,duration:3,ease:"power1.inOut",onUpdate:function(){{var n=Math.round(o.v);document.getElementById("scr").textContent="K"+(n<10?"0":"")+n}}}},0.8)}})()']
    for k,(i,v,l,at) in enumerate(rows): an+=[f'tl.from("#g{k}",{{opacity:0,x:-20,duration:.35}},{at})',count(i,v,at,1.0 if v<99 else 1.4)]
    g.XF[cid]=TR; card(cid,T,dur,b,an)

def s_songs(cid,T,dur,mute_at,keep_at):
    s=""; lanes=[("BASS",GB),("KEYS",GP),("DRUMS",GBL)]
    for k,(n,c) in enumerate(lanes):
        y=90+k*95
        s+=txt(40,y+42,n,26,OFF)+f'<g id="ln{k}"><rect x="170" y="{y}" width="590" height="66" rx="8" fill="{DK}" stroke="{DIM}" stroke-width="2"/>'
        s+=f'<g clip-path="url(#cl{k})"><g id="sc{k}">'+"".join(f'<rect x="{180+j*46}" y="{y+33-hh/2}" width="30" height="{hh}" rx="4" fill="{c}"/>' for j,hh in enumerate([(14+(j*37+k*11)%40) for j in range(26)]))+'</g></g></g>'
        s+=f'<clipPath id="cl{k}"><rect x="172" y="{y+2}" width="586" height="62"/></clipPath>'
    s+=f'<line x1="330" y1="80" x2="330" y2="370" stroke="{OFF}" stroke-width="3"/>'
    s+=f'<g id="mt" opacity="0"><rect x="170" y="280" width="590" height="66" rx="8" fill="{INK}" opacity=".82"/>'+txt(465,323,"DRUMS MUTED",28,GPL,"middle")+'</g>'
    s+=f'<g id="mb" transform="translate(110,410)"><rect x="-70" y="-24" width="140" height="42" rx="21" fill="{DIM}" stroke="{OFF}" stroke-width="2"/>'+txt(0,6,"MUTE",22,OFF,"middle")+'</g>'
    b,an=panel("PLAY-ALONG SONGS",s,"YOU PLAY THE DRUMS",mute_at+0.8)
    an+=[f'tl.fromTo("#sc{k}",{{x:0}},{{x:-460,duration:{dur},ease:"none"}},0)' for k in range(3)]
    an+=[f'tl.to("#mb rect",{{attr:{{fill:"{GPL}"}},duration:.15}},{mute_at})',f'tl.to("#mt",{{opacity:1,duration:.3}},{mute_at})',
         f'tl.to("#mb rect",{{attr:{{fill:"{DIM}"}},duration:.15}},{keep_at})',f'tl.to("#mt",{{opacity:0,duration:.3}},{keep_at})',
         f'tl.to("#cap",{{opacity:0,duration:.3}},{keep_at})']
    g.XF[cid]=TR; card(cid,T,dur,b,an)

def s_quiet(cid,T,dur,cap_at):
    s=f'<path d="M120 200 L400 50 L680 200Z" fill="{GB}" stroke="{OFF}" stroke-width="3"/><rect x="150" y="200" width="500" height="230" fill="{MID}" stroke="{OFF}" stroke-width="3"/>'
    s+=f'<line x1="150" y1="310" x2="650" y2="310" stroke="{OFF}" stroke-width="3"/>'
    s+=f'<circle cx="700" cy="60" r="34" fill="{OFF}"/><circle cx="716" cy="50" r="30" fill="#151B26"/>'
    s+="".join(f'<g><rect x="{x}" y="262" width="110" height="34" rx="8" fill="{GBL}"/><rect x="{x}" y="250" width="30" height="20" rx="6" fill="{OFF}"/></g>' for x in (200,470))
    s+="".join(f'<text id="z{k}" x="{280+k*10}" y="{240-k*22}" font-family="BC" font-weight="800" font-size="{26+k*8}" fill="{GPL}">Z</text>' for k in range(3))
    s+="".join(f'<text id="y{k}" x="{550+k*10}" y="{240-k*22}" font-family="BC" font-weight="800" font-size="{26+k*8}" fill="{GPL}">Z</text>' for k in range(3))
    # little kit downstairs
    s+=f'<g id="kit"><ellipse cx="400" cy="395" rx="40" ry="16" fill="{DK}" stroke="{OFF}" stroke-width="2"/><ellipse cx="335" cy="370" rx="26" ry="10" fill="{DK}" stroke="{OFF}" stroke-width="2"/><ellipse cx="465" cy="370" rx="26" ry="10" fill="{DK}" stroke="{OFF}" stroke-width="2"/><line x1="290" y1="350" x2="330" y2="345" stroke="{GBL}" stroke-width="4"/></g>'
    s+="".join(f'<path id="w{k}" d="M{400-30-k*22} {350-k*6} q{30+k*22} -{20+k*8} {60+k*44} 0" stroke="{GBL}" stroke-width="3" fill="none" opacity="0"/>' for k in range(2))
    s+=lab("mm",400,40,"MIDNIGHT PRACTICE",24,GBL)
    b,an=panel("QUIET ENOUGH AT NIGHT",s,"MESH HEADS · NO BOOM",cap_at)
    for k in range(3):
        an+=[f'tl.fromTo("#z{k}",{{opacity:0,y:10}},{{opacity:1,y:-6,duration:.8,repeat:{int(dur/1.6)},yoyo:true}},{0.4+k*0.3})',f'tl.fromTo("#y{k}",{{opacity:0,y:10}},{{opacity:1,y:-6,duration:.8,repeat:{int(dur/1.6)},yoyo:true}},{0.6+k*0.3})']
    an+=[f'tl.fromTo("#w{k}",{{opacity:0}},{{opacity:.9,duration:.25,repeat:{int(dur/0.7)},yoyo:true,repeatDelay:.2}},{0.8+k*0.15})' for k in range(2)]
    g.XF[cid]=TR; card(cid,T,dur,b,an)

def s_velocity(cid,T,dur):
    s=f'<ellipse cx="260" cy="330" rx="190" ry="60" fill="{DK}" stroke="{OFF}" stroke-width="3"/><ellipse cx="260" cy="322" rx="160" ry="46" fill="#1E2532"/>'
    s+="".join(f'<line x1="{120+j*20}" y1="300" x2="{120+j*20}" y2="345" stroke="#2C3444" stroke-width="2"/>' for j in range(15))
    s+=f'<g id="stk"><line x1="290" y1="300" x2="480" y2="90" stroke="#D8C3A5" stroke-width="12" stroke-linecap="round"/></g>'
    s+=ring("rp",290,318)
    for j in range(10):
        s+=f'<rect id="m{j}" x="620" y="{390-j*30}" width="90" height="22" rx="3" fill="{DIM}"/>'
    s+=f'<text id="vl" x="665" y="70" font-family="BC" font-weight="800" font-size="44" fill="{OFF}" text-anchor="middle">LIGHT</text>'
    b,an=panel("VELOCITY-SENSITIVE",s,"SOFT HIT = SOFT SOUND",2.0)
    t=0.6
    seq=[(3,"LIGHT",18),(3,"LIGHT",18),(9,"HARD",55),(9,"HARD",55),(3,"LIGHT",18),(9,"HARD",55)]
    k=0
    while t<dur-1.5:
        n,lbl,ang=seq[k%len(seq)]
        an+=[f'tl.fromTo("#stk",{{rotation:-{ang}}},{{rotation:0,svgOrigin:"480 90",duration:.18,ease:"power2.in"}},{t:.2f})',
             f'tl.to("#stk",{{rotation:-{ang},svgOrigin:"480 90",duration:.3,ease:"power1.out"}},{t+0.2:.2f})',
             f'tl.fromTo("#rp",{{attr:{{r:8}},opacity:.9}},{{attr:{{r:{40+n*12}}},opacity:0,duration:.5}},{t+0.18:.2f})',
             f'tl.set("#vl",{{textContent:"{lbl}"}},{t+0.18:.2f})']
        for j in range(10):
            an.append(f'tl.set("#m{j}",{{attr:{{fill:"{(GBL if j<6 else GPL) if j<n else DIM}"}}}},{t+0.18:.2f})')
        k+=1; t+=1.05
    an.insert(0,f'tl.set("#stk",{{rotation:-18,svgOrigin:"480 90"}},0)')
    g.XF[cid]=TR; card(cid,T,dur,b,an)

def s_choke(cid,T,dur,at=1.6):
    s=f'<g id="cy"><ellipse cx="330" cy="250" rx="230" ry="62" fill="#262D3A" stroke="{OFF}" stroke-width="3"/><ellipse cx="330" cy="244" rx="40" ry="12" fill="{DIM}"/></g>'
    s+=f'<line x1="330" y1="250" x2="330" y2="440" stroke="{GBL}" stroke-width="6"/>'
    s+="".join(f'<path id="a{k}" d="M{580+k*40} {170-k*20} q40 80 0 {160+k*40}" stroke="{GBL}" stroke-width="5" fill="none" opacity="0"/>' for k in range(3))
    s+=f'<g id="hd" opacity="0"><path d="M560 300 q-30 -40 -20 -80 q40 -10 60 20 l30 50 q10 30 -30 30Z" fill="#D8C3A5" stroke="{OFF}" stroke-width="2"/></g>'
    s+=f'<g id="ck" opacity="0">'+txt(330,110,"CHOKED",44,GPL,"middle")+'</g>'
    b,an=panel("CYMBAL CHOKE",s,"GRAB THE EDGE",at+0.5)
    an+=[f'tl.fromTo("#cy",{{rotation:-2}},{{rotation:2,svgOrigin:"330 250",duration:.12,repeat:{int(at/0.12)},yoyo:true}},0.3)']
    an+=[f'tl.fromTo("#a{k}",{{opacity:0}},{{opacity:1,duration:.2,repeat:{int(at/0.4)},yoyo:true}},{0.3+k*0.1})' for k in range(3)]
    an+=[f'tl.fromTo("#hd",{{opacity:0,x:60}},{{opacity:1,x:0,duration:.3}},{at})',f'tl.to("#a0,#a1,#a2",{{opacity:0,duration:.1}},{at+0.35})',f'tl.to("#ck",{{opacity:1,duration:.3}},{at+0.4})']
    g.XF[cid]=TR; card(cid,T,dur,b,an)

def s_hihat(cid,T,dur,o,so,c):
    s=f'<line x1="260" y1="60" x2="260" y2="400" stroke="{GBL}" stroke-width="6"/>'
    s+=f'<path d="M180 400 L260 360 L340 400" stroke="{GBL}" stroke-width="5" fill="none"/>'
    s+=f'<g id="pd"><rect x="200" y="405" width="120" height="22" rx="6" fill="{DIM}" stroke="{OFF}" stroke-width="2"/></g>'
    s+=f'<path d="M110 270 Q260 240 410 270 Q260 262 110 270Z" fill="#262D3A" stroke="{OFF}" stroke-width="3"/>'
    s+=f'<g id="top"><path d="M110 170 Q260 200 410 170 Q260 178 110 170Z" fill="#262D3A" stroke="{OFF}" stroke-width="3"/></g>'
    s+=txt(420,280,'12" BOTTOM',22,MUT)+f'<g id="tl2">'+txt(420,175,'12" TOP',22,MUT)+'</g>'
    for k,(n,y) in enumerate((("OPEN",130),("SEMI-OPEN",230),("CLOSED",330))):
        s+=f'<g id="L{k}">'+f'<rect x="560" y="{y-40}" width="200" height="56" rx="6" fill="{DK}" stroke="{DIM}" stroke-width="2"/>'+txt(660,y-3,n,26,MUT,"middle")+'</g>'
    b,an=panel("REAL TWO-PIECE HI-HAT",s)
    pos=[(o,0),(so,52),(c,88)]
    for k,(t,dy) in enumerate(pos):
        an+=[f'tl.to(["#top","#tl2"],{{y:{dy},duration:.35,ease:"power2.out"}},{t})',f'tl.to("#pd",{{rotation:{-dy/8:.1f},svgOrigin:"320 416",duration:.35}},{t})',
             f'tl.to("#L{k} rect",{{attr:{{fill:"{GB}",stroke:"{OFF}"}},duration:.2}},{t})',f'tl.to("#L{k} text",{{attr:{{fill:"{OFF}"}},duration:.2}},{t})']
        if k: an+=[f'tl.to("#L{k-1} rect",{{attr:{{fill:"{DK}",stroke:"{DIM}"}},duration:.2}},{t})',f'tl.to("#L{k-1} text",{{attr:{{fill:"{MUT}"}},duration:.2}},{t})']
    # loop through positions afterwards
    t=c+1.2; k=0
    while t<dur-1:
        dy=[0,52,88][k%3]; an.append(f'tl.to(["#top","#tl2"],{{y:{dy},duration:.3}},{t:.2f})'); t+=0.9; k+=1
    g.XF[cid]=TR; card(cid,T,dur,b,an)

def s_layout(cid,T,dur,tom_at,cym_at):
    D=[("kick",400,385,58,'16" KICK',0.4,""),("snare",250,300,42,'12"',0.8,"SNARE"),("t1",340,190,34,'10"',1.2,""),("t2",460,190,34,'10"',1.4,""),("t3",560,300,40,'12"',1.6,""),("t4",655,385,40,'12"',tom_at,"4TH TOM")]
    C=[("hh",105,290,46,'12" HI-HAT',1.9),("c1",165,110,50,'12" CRASH',cym_at),("c2",610,95,50,'12" CRASH',cym_at+0.3),("rd",725,235,56,'14" RIDE',cym_at+0.6)]
    s=""
    for i,x,y,r,l,at in C:
        s+=f'<g id="{i}"><circle cx="{x}" cy="{y}" r="{r}" fill="#262D3A" stroke="{GPL}" stroke-width="3" stroke-dasharray="5 5"/><circle cx="{x}" cy="{y}" r="7" fill="{DIM}"/>'+txt(x,y-r-10,l,18,GPL,"middle")+'</g>'
    for i,x,y,r,l,at,sub in D:
        s+=f'<g id="{i}"><circle cx="{x}" cy="{y}" r="{r}" fill="{DK}" stroke="{OFF}" stroke-width="4"/><circle cx="{x}" cy="{y}" r="{r-8}" fill="none" stroke="#3A4458" stroke-width="2"/>'+txt(x,y+7,l,20,OFF,"middle")+(txt(x,y+r+22,sub,16,MUT,"middle") if sub else "")+'</g>'
    s+=ring("r4",655,385)
    b,an=panel("FULL-SIZE LAYOUT · TOP VIEW",s,"4 TOMS · 4 CYMBALS",cym_at+1.4)
    for i,x,y,r,l,at,*_ in D+C: an.append(pop(i,at,.3))
    an.append(ring_anim("r4",tom_at+0.3,90,2))
    g.XF[cid]=TR; card(cid,T,dur,b,an)

def s_rim(cid,T,dur,btn_at,hits):
    s=f'<circle cx="290" cy="240" r="170" fill="#C9D2DF" opacity=".15"/><circle id="rim" cx="290" cy="240" r="170" fill="none" stroke="{OFF}" stroke-width="14"/>'
    s+=f'<circle id="head" cx="290" cy="240" r="150" fill="{DK}"/>'+"".join(f'<line x1="{170+j*24}" y1="{240-((150**2-(170+j*24-290)**2)**.5):.0f}" x2="{170+j*24}" y2="{240+((150**2-(170+j*24-290)**2)**.5):.0f}" stroke="#262E3C" stroke-width="2"/>' for j in range(11))
    s+=f'<g id="stk"><line x1="0" y1="0" x2="230" y2="-170" stroke="#D8C3A5" stroke-width="12" stroke-linecap="round"/></g>'
    s+=f'<g transform="translate(640,240)"><rect x="-90" y="-60" width="180" height="120" rx="12" fill="{MID}" stroke="{OFF}" stroke-width="2"/><rect id="bt" x="-50" y="-22" width="100" height="44" rx="8" fill="{DIM}"/>'+txt(0,8,"RIM",24,OFF,"middle")+'</g>'
    s+=f'<text id="hl" x="290" y="60" font-family="BC" font-weight="800" font-size="44" fill="{OFF}" text-anchor="middle">HEAD</text>'
    b,an=panel("RIMSHOTS",s,"RIM BUTTON ON THE MODULE",btn_at+0.6)
    an.append(f'tl.set("#stk",{{x:300,y:260}},0)')
    for t,rim in hits:
        x,y=(434,330) if rim else (300,260)
        an+=[f'tl.to("#stk",{{x:{x},y:{y},duration:.15,ease:"power2.in"}},{t:.2f})',
             f'tl.fromTo("{"#rim" if rim else "#head"}",{{attr:{{"{"stroke" if rim else "fill"}":"{GPL if rim else "#3A4560"}"}}}},{{attr:{{"{"stroke" if rim else "fill"}":"{OFF if rim else DK}"}},duration:.45}},{t+0.15:.2f})',
             f'tl.set("#hl",{{textContent:"{"RIMSHOT" if rim else "HEAD"}"}},{t+0.15:.2f})']
    an+=[f'tl.to("#bt",{{attr:{{fill:"{GPL}"}},duration:.2}},{btn_at})']
    g.XF[cid]=TR; card(cid,T,dur,b,an)

def s_menu(cid,T,dur,items):
    s=module(170,230,1.15)
    s+=f'<text id="scr" x="170" y="198" font-family="JBM" font-weight="800" font-size="30" fill="{GPL}" text-anchor="middle">KIT</text>'
    for k,(lbl,sc,at) in enumerate(items):
        y=110+k*110
        s+=f'<g id="it{k}"><rect x="360" y="{y-46}" width="400" height="76" rx="8" fill="{DK}" stroke="{GBL}" stroke-width="2"/><circle cx="398" cy="{y-8}" r="16" fill="{GB}"/>'+txt(430,y+2,lbl,26,OFF)+'</g>'
    b,an=panel("SOUND MODULE",s)
    an.append(pop("mod",0.3,.8))
    for k,(lbl,sc,at) in enumerate(items):
        an+=[f'tl.from("#it{k}",{{opacity:0,x:30,duration:.35}},{at})',f'tl.set("#scr",{{textContent:"{sc}"}},{at})',f'tl.to("#modkl",{{rotation:"+=120",svgOrigin:"60 38",duration:.4}},{at})']
    g.XF[cid]=TR; card(cid,T,dur,b,an)

def s_ports(cid,T,dur,items):
    s=f'<rect x="30" y="80" width="740" height="130" rx="16" fill="{MID}" stroke="{OFF}" stroke-width="3"/>'
    P=[("DC IN",90,"dc"),("MIDI OUT",200,"midi"),("MIX IN",310,"j"),("PHONES",410,"j"),("USB",510,"usb"),("OUT L",615,"j"),("OUT R",705,"j")]
    for k,(n,x,kind) in enumerate(P):
        if kind=="midi": sh=f'<circle cx="{x}" cy="145" r="30" fill="{DK}" stroke="{OFF}" stroke-width="3"/>'+"".join(f'<circle cx="{x+14*__import__("math").cos(a)}" cy="{145-14*__import__("math").sin(a)}" r="3.5" fill="{MUT}"/>' for a in [0.3,1.0,1.57,2.14,2.84])
        elif kind=="usb": sh=f'<rect x="{x-22}" y="125" width="44" height="40" rx="4" fill="{DK}" stroke="{OFF}" stroke-width="3"/><rect x="{x-12}" y="137" width="24" height="16" fill="{MUT}"/>'
        elif kind=="dc": sh=f'<rect x="{x-20}" y="125" width="40" height="40" rx="4" fill="{DK}" stroke="{OFF}" stroke-width="3"/><circle cx="{x}" cy="145" r="7" fill="{MUT}"/>'
        else: sh=f'<circle cx="{x}" cy="145" r="20" fill="{DK}" stroke="{OFF}" stroke-width="3"/><circle cx="{x}" cy="145" r="7" fill="{MUT}"/>'
        s+=f'<g id="p{k}">{sh}</g>'+txt(x,110,n,15,MUT,"middle")
    # destinations
    D={"out":("AMP / SPEAKERS",660,300),"usb":("COMPUTER · USB-MIDI",510,375),"midi":("5-PIN MIDI",200,300),"ph":("HEADPHONES",410,300)}
    for key,(lbl,x,yy) in D.items():
        lx=min(max(x,len(lbl)*8+24),800-len(lbl)*8-24)
        s+=f'<g id="d{key}"><line x1="{x}" y1="215" x2="{x}" y2="{yy-6}" stroke="{GPL}" stroke-width="4" stroke-dasharray="3 9" stroke-linecap="round"/><rect x="{lx-len(lbl)*8-14}" y="{yy}" width="{len(lbl)*16+28}" height="48" rx="6" fill="{GP}"/>'+txt(lx,yy+33,lbl,22,OFF,"middle")+'</g>'
    s+=ring("rg",0,0)
    b,an=panel("CONNECTIONS",s)
    idx={"out":[5,6],"usb":[4],"midi":[1],"ph":[3]}
    for key,at in items:
        an.append(f'tl.from("#d{key}",{{opacity:0,y:-20,duration:.4}},{at})')
        for k in idx[key]: an+=[f'tl.to("#p{k} > *:first-child",{{attr:{{stroke:"{GPL}"}},duration:.2}},{at})']
    g.XF[cid]=TR; card(cid,T,dur,b,an)

def icon(kind,x,y):
    c=OFF
    if kind=="phones": return f'<path d="M{x-34} {y+14} v-14 a34 34 0 0 1 68 0 v14" stroke="{c}" stroke-width="6" fill="none"/><rect x="{x-44}" y="{y+6}" width="20" height="34" rx="8" fill="{GBL}"/><rect x="{x+24}" y="{y+6}" width="20" height="34" rx="8" fill="{GBL}"/>'
    if kind=="sticks": return f'<line x1="{x-36}" y1="{y+34}" x2="{x+30}" y2="{y-34}" stroke="#D8C3A5" stroke-width="8" stroke-linecap="round"/><line x1="{x-22}" y1="{y+38}" x2="{x+40}" y2="{y-26}" stroke="#D8C3A5" stroke-width="8" stroke-linecap="round"/><text x="{x+44}" y="{y+40}" font-family="BC" font-weight="800" font-size="30" fill="{GPL}">×2</text>'
    if kind=="bag": return f'<rect x="{x-14}" y="{y-38}" width="28" height="80" rx="8" fill="{GB}" stroke="{c}" stroke-width="3"/><line x1="{x}" y1="{y-38}" x2="{x}" y2="{y-50}" stroke="{c}" stroke-width="3"/>'
    if kind=="throne": return f'<ellipse cx="{x}" cy="{y-20}" rx="40" ry="14" fill="{GBL}" stroke="{c}" stroke-width="3"/><line x1="{x}" y1="{y-6}" x2="{x}" y2="{y+22}" stroke="{c}" stroke-width="5"/><path d="M{x-34} {y+42} L{x} {y+22} L{x+34} {y+42}" stroke="{c}" stroke-width="5" fill="none"/>'
    if kind=="key": return f'<rect x="{x-30}" y="{y-24}" width="60" height="16" rx="6" fill="{GBL}"/><rect x="{x-7}" y="{y-12}" width="14" height="52" rx="3" fill="{c}"/>'
    if kind=="book": return f'<rect x="{x-32}" y="{y-38}" width="64" height="80" rx="4" fill="{GP}" stroke="{c}" stroke-width="3"/><line x1="{x-18}" y1="{y-18}" x2="{x+18}" y2="{y-18}" stroke="{c}" stroke-width="3"/><line x1="{x-18}" y1="{y-4}" x2="{x+18}" y2="{y-4}" stroke="{c}" stroke-width="3"/>'
    if kind=="guide": return f'<rect x="{x-32}" y="{y-38}" width="64" height="80" rx="4" fill="{GB}" stroke="{c}" stroke-width="3"/><path d="M{x-14} {y+18} l14 -30 l14 30" stroke="{c}" stroke-width="3" fill="none"/>'
    if kind=="module": return module(x,y,.32,"mi")

def s_inbox(cid,T,dur,items):
    s=""
    for k,(kind,lbl,at) in enumerate(items):
        col,row=k%4,k//4; x=110+col*195; y=130+row*190
        s+=f'<g id="b{k}"><rect x="{x-85}" y="{y-75}" width="170" height="170" rx="10" fill="{DK}" stroke="{DIM}" stroke-width="2"/>{icon(kind,x,y-8)}'+txt(x,y+76,lbl,18,OFF,"middle")+'</g>'
    b,an=panel("IN THE BOX",s)
    for k,(kind,lbl,at) in enumerate(items): an.append(pop(f"b{k}",at,.5))
    g.XF[cid]=TR; card(cid,T,dur,b,an)

def t_pills_at(cid,T,dur,items,ats,x=96,y=96):
    body="";yy=y
    for i,(t,bg,fg,font,size,pad,dx) in enumerate(items):
        body+=f'<div id="p{i}" class="abs" style="left:{x+dx}px;top:{yy}px;background:{bg};color:{fg};border-radius:999px;padding:{pad};font-family:{font};font-weight:800;font-size:{size}px;letter-spacing:.04em;white-space:nowrap;box-shadow:0 10px 28px rgba(0,0,0,.4)">{t}</div>'
        yy+=int(size*1.25)+18
    card(cid,T,dur,body,[f'tl.from("#p{i}",{{opacity:0,scale:.6,x:-30,duration:.4,ease:"back.out(2)"}},{a})' for i,a in enumerate(ats)])
