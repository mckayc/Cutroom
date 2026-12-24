# nwm ONE illustrated scenes (built on /root/ph/gfx g.py + illus.py)
import sys; sys.path.insert(0,"/root/ph/gfx")
from g import *
from illus import *

def G(id_,x,y,inner,s=1):  # outer transform, inner animatable group
    return f'<g transform="translate({x},{y}) scale({s})"><g id="{id_}">{inner}</g></g>'
def pop(id_,at,d=.35): return f'tl.from("#{id_}",{{opacity:0,scale:.6,transformOrigin:"50% 50%",duration:{d},ease:"back.out(2)"}},{at})'
def fade(id_,at,d=.3): return f'tl.from("#{id_}",{{opacity:0,duration:{d}}},{at})'
def show(id_,at,d=.3): return f'tl.to("#{id_}",{{opacity:1,duration:{d}}},{at})'
def hide(id_,at,d=.3): return f'tl.to("#{id_}",{{opacity:0,duration:{d}}},{at})'
def draw(id_,at,d=.8): return f'tl.fromTo("#{id_}",{{attr:{{"stroke-dashoffset":1}}}},{{attr:{{"stroke-dashoffset":0}},duration:{d},ease:"power1.inOut"}},{at})'
DR='pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"'

def head(col=GB):  # side-profile head with open-ear headphones, centred at 0,0, facing right
    return (f'<circle cx="0" cy="0" r="58" fill="#2A3242" stroke="{OFF}" stroke-width="3"/>'
            f'<path d="M50 -12 L70 6 L52 12" fill="#2A3242" stroke="{OFF}" stroke-width="3" stroke-linejoin="round"/>'
            f'<path d="M-62 -6 A64 64 0 0 1 40 -58" fill="none" stroke="{col}" stroke-width="9" stroke-linecap="round"/>'
            f'<circle cx="-8" cy="8" r="24" fill="none" stroke="{col}" stroke-width="7"/><circle cx="-8" cy="8" r="8" fill="{GBL}"/>')
def person(col="#3A4356"):
    return (f'<circle cx="0" cy="-34" r="26" fill="{col}" stroke="{OFF}" stroke-width="3"/>'
            f'<path d="M-40 40 Q-40 0 0 0 Q40 0 40 40 Z" fill="{col}" stroke="{OFF}" stroke-width="3"/>')
def note(x,y,s=1,col=GPL):
    return f'<g transform="translate({x},{y}) scale({s})"><ellipse cx="0" cy="0" rx="9" ry="7" fill="{col}" transform="rotate(-20)"/><path d="M8 -2 V-34 L22 -28" stroke="{col}" stroke-width="4" fill="none"/></g>'
def arcs(pre,cx,cy,n,r0,step,col=GBL,sw=5,ang=50,op=0):
    import math
    out=""
    for k in range(n):
        r=r0+k*step; a=math.radians(ang)
        out+=f'<path id="{pre}{k}" d="M{cx+r*math.cos(a):.0f} {cy-r*math.sin(a):.0f} A{r} {r} 0 0 1 {cx+r*math.cos(a):.0f} {cy+r*math.sin(a):.0f}" stroke="{col}" stroke-width="{sw}" fill="none" stroke-linecap="round" opacity="{op}"/>'
    return out
def arcs_anim(pre,n,at,dur,period=1.0):
    reps=max(0,int((dur-at)/period)-1)
    return [f'tl.fromTo("#{pre}{k}",{{opacity:0}},{{opacity:.95,duration:{period*0.4},repeat:{reps},yoyo:true,repeatDelay:{period*0.2}}},{at+k*0.15})' for k in range(n)]
def laptop(x,y,s=1):
    return f'<g transform="translate({x},{y}) scale({s})"><rect x="-50" y="-38" width="100" height="64" rx="5" fill="{INK}" stroke="{GBL}" stroke-width="3"/><rect x="-42" y="-30" width="84" height="48" fill="#4A5366"/><path d="M-64 28 H64 L56 38 H-56 Z" fill="{GBL}"/></g>'
def hp_icon(x,y,s=1,col=GBL):
    return (f'<g transform="translate({x},{y}) scale({s})"><path d="M-44 10 V-4 A44 44 0 0 1 44 -4 V10" fill="none" stroke="{col}" stroke-width="8" stroke-linecap="round"/>'
            f'<circle cx="-44" cy="22" r="20" fill="none" stroke="{col}" stroke-width="7"/><circle cx="44" cy="22" r="20" fill="none" stroke="{col}" stroke-width="7"/></g>')

# ---------------- scenes ----------------
def s_psz(cid,T,dur,swap=6.5):
    s=txt(200,60,"TYPICAL OPEN-EAR",22,MUT,"middle")+txt(600,60,"nwm ONE · PSZ",22,GBL,"middle")
    s+=f'<line x1="400" y1="40" x2="400" y2="400" stroke="{GB}" stroke-width="2" stroke-dasharray="6 8"/>'
    s+=G("h1",110,230,head(),.9)+arcs("la",150,230,4,40,38,GBL,5,45)+G("p1",330,250,person(),.9)
    s+=f'<g id="q1" opacity="0">'+txt(330,170,"I HEAR IT!",20,OFF,"middle")+'</g>'
    s+=G("h2",480,230,head(),.9)
    s+=f'<path id="w1" d="M520 230 q15 -40 30 0 t30 0 t30 0 t30 0 t30 0" stroke="{GBL}" stroke-width="5" fill="none" {DR}/>'
    s+=f'<path id="w2" d="M520 230 q15 40 30 0 t30 0 t30 0 t30 0 t30 0" stroke="{GPL}" stroke-width="5" fill="none" stroke-dasharray="1" pathLength="1" stroke-dashoffset="1"/>'
    s+=f'<path id="fl" d="M670 230 H700" stroke="{OFF}" stroke-width="5" opacity="0"/>'
    s+=G("p2",740,250,person(),.9)+f'<g id="q2" opacity="0">'+txt(740,170,"NOTHING",20,OFF,"middle")+'</g>'
    s+=f'<g id="lg" opacity="0">'+txt(560,330,"SOUND",18,GBL,"middle")+txt(560,355,"+ OPPOSITE WAVE",18,GPL,"middle")+txt(560,380,"= SILENCE",18,OFF,"middle")+'</g>'
    b,an=panel("WHY THEY DON'T LEAK",s,"OPPOSITE WAVE CANCELS THE LEAK",swap+2.6)
    an+=[pop("h1",0.3),pop("p1",0.5)]+arcs_anim("la",4,0.7,swap+1.5,0.9)+[show("q1",1.6)]
    an+=[pop("h2",swap),pop("p2",swap+0.2),draw("w1",swap+0.4,.7),draw("w2",swap+1.3,.7),
         'tl.to(["#w1","#w2"],{opacity:.25,duration:.4},'+str(swap+2.2)+')',show("fl",swap+2.2),show("lg",swap+2.2),show("q2",swap+2.6)]
    card(cid,T,dur,b,an)

def s_drivers(cid,T,dur):
    s=G("tw",210,220,f'<circle r="52" fill="#2A3242" stroke="{OFF}" stroke-width="4"/><circle r="18" fill="{GBL}"/>'+ring("tr",0,0,GBL))
    s+=txt(210,330,"12 MM TWEETER",24,OFF,"middle")+txt(210,362,"CRISP HIGHS",20,MUT,"middle")
    s+=G("wf",560,210,f'<circle r="130" fill="#2A3242" stroke="{OFF}" stroke-width="4"/><circle r="70" fill="#3A4356" stroke="{GBL}" stroke-width="3"/><circle r="26" fill="{GBL}"/>'+ring("wr",0,0,GPL))
    s+=txt(560,380,"35 MM WOOFER",24,OFF,"middle")+txt(560,412,"DEEP LOWS",20,MUT,"middle")
    b,an=panel("2-WAY DRIVERS",s)
    an+=[pop("tw",0.4),pop("wf",1.0),ring_anim("tr",0.8,70,int(dur/0.45),0.45).replace("r:8","r:52"),ring_anim("wr",1.4,190,int(dur/1.1),1.1).replace("r:8","r:130"),
         'tl.fromTo("#wf",{scale:1},{scale:1.03,transformOrigin:"50% 50%",duration:.25,yoyo:true,repeat:'+str(int(dur/0.5))+'},1.4)']
    card(cid,T,dur,b,an)

def s_openear(cid,T,dur):
    s=G("hd",420,240,head(),1.25)+note(470,150,1.1)+note(505,175,.9)
    s+=G("sp",130,110,f'<rect x="-70" y="-34" width="140" height="62" rx="14" fill="{GPL}"/><path d="M-20 26 L-34 48 L0 28" fill="{GPL}"/>'+txt(0,8,"LUNCH!",24,INK,"middle"))
    s+=G("cr",130,350,car("c0",0,0,GB,0,1.3))
    s+=G("bd",700,120,f'<path d="M-30 0 Q-15 -20 0 0 Q15 -20 30 0" stroke="{OFF}" stroke-width="4" fill="none"/>'+txt(0,40,"OUTSIDE",18,MUT,"middle"))
    for k,(a,b2,c,d) in enumerate(((210,130,330,200),(210,330,330,270),(650,150,520,200))):
        s+=f'<line id="ar{k}" x1="{a}" y1="{b2}" x2="{c}" y2="{d}" stroke="{OFF}" stroke-width="3" stroke-dasharray="4 10" stroke-linecap="round"/>'
    b,an=panel("OPEN-EAR = STILL AWARE",s,"YOU HEAR THE WORLD TOO",3.0)
    an+=[pop("hd",0.3),pop("sp",1.0),pop("cr",1.4),pop("bd",1.8)]+[fade(f"ar{k}",1.2+k*0.4) for k in range(3)]
    an+=['tl.to("[id^=ar]",{attr:{"stroke-dashoffset":-28},duration:1,repeat:'+str(int(dur))+',ease:"none"},1.2)']
    card(cid,T,dur,b,an)

def s_allday(cid,T,dur):
    s=f'<circle cx="230" cy="220" r="140" fill="#2A3242" stroke="{OFF}" stroke-width="5"/>'
    s+="".join(f'<line x1="230" y1="{92 if k%3==0 else 100}" x2="230" y2="110" stroke="{OFF}" stroke-width="{5 if k%3==0 else 3}" transform="rotate({k*30} 230 220)"/>' for k in range(12))
    s+=f'<line id="hh" x1="230" y1="220" x2="230" y2="150" stroke="{GBL}" stroke-width="8" stroke-linecap="round"/><line id="mh" x1="230" y1="220" x2="230" y2="118" stroke="{OFF}" stroke-width="5" stroke-linecap="round"/><circle cx="230" cy="220" r="9" fill="{OFF}"/>'
    s+=f'<rect x="470" y="140" width="250" height="110" rx="14" fill="none" stroke="{OFF}" stroke-width="5"/><rect x="722" y="175" width="16" height="40" rx="4" fill="{OFF}"/>'
    s+=f'<rect id="bf" x="482" y="152" width="226" height="86" rx="8" fill="{GBL}"/>'
    s+=txt(595,300,"UP TO 20 HRS",34,OFF,"middle")+f'<g id="qc" opacity="0">'+txt(595,350,"5 MIN CHARGE = 1 HR",22,GPL,"middle")+'</g>'
    b,an=panel("WORN ALL DAY",s)
    an+=['tl.to("#mh",{rotation:1440,svgOrigin:"230 220",duration:'+str(dur-1.5)+',ease:"none"},0.4)',
         'tl.to("#hh",{rotation:120,svgOrigin:"230 220",duration:'+str(dur-1.5)+',ease:"none"},0.4)',
         'tl.to("#bf",{attr:{width:150},duration:'+str(dur-1.5)+',ease:"none"},0.4)',show("qc",dur*0.45)]
    card(cid,T,dur,b,an)

def s_office(cid,T,dur,icons_at=6.1):
    s=G("me",170,250,person(GB)+f'<path d="M-30 -40 A32 32 0 0 1 30 -40" stroke="{GBL}" stroke-width="6" fill="none"/>',1.4)
    s+=G("co",620,250,person(),1.4)
    s+=G("bb",520,105,f'<rect x="-90" y="-34" width="180" height="62" rx="14" fill="{GPL}"/><path d="M40 26 L56 48 L20 28" fill="{GPL}"/>'+txt(0,8,"GOT A SEC?",22,INK,"middle"))
    s+=f'<path id="ha" d="M420 120 Q300 120 230 180" stroke="{OFF}" stroke-width="3" stroke-dasharray="4 10" fill="none"/>'
    for k,(lab,ic) in enumerate((("CALLS",phone("ph",0,0,1.3,True)),("VIDEO CALLS",laptop(0,0,.7)),("MUSIC",note(0,10,1.4)))):
        s+=G(f"ic{k}",250+k*150,380,ic+txt(0,52,lab,16,OFF,"middle"))
    b,an=panel("OFFICE FRIENDLY",s)
    an+=[pop("me",0.3),pop("co",0.6),pop("bb",1.2),fade("ha",1.5)]+[pop(f"ic{k}",icons_at+k*0.6) for k in range(3)]
    card(cid,T,dur,b,an)

def s_controls(cid,T,dur,t2=5.4,t3=7.5):
    s=f'<circle cx="260" cy="230" r="130" fill="none" stroke="{GB}" stroke-width="22"/><circle cx="260" cy="230" r="60" fill="#2A3242" stroke="{GBL}" stroke-width="4"/>'
    s+=f'<rect x="122" y="200" width="18" height="34" rx="6" fill="{OFF}" id="pw"/>'+txt(110,215,"POWER",16,OFF,"end")
    s+=f'<rect x="122" y="262" width="18" height="26" rx="6" fill="{GBL}"/><rect x="122" y="296" width="18" height="26" rx="6" fill="{GBL}"/>'+txt(110,300,"VOL",16,GBL,"end")
    s+=f'<circle id="tap" cx="131" cy="217" r="14" fill="none" stroke="{GPL}" stroke-width="4" opacity="0"/>'
    rows=[("POWER ×1","PLAY / PAUSE"),("POWER ×2","NEXT TRACK"),("POWER ×3","PREVIOUS"),("VOL + / -","ONE STEP"),("HOLD VOL","KEEP GOING")]
    for k,(a,b2) in enumerate(rows):
        s+=f'<g id="rw{k}">'+txt(420,110+k*62,a,22,MUT)+txt(590,110+k*62,b2,24,OFF)+'</g>'
    b,an=panel("BUTTON CONTROLS",s,"NO CUSTOM BUTTONS",dur-3.2)
    an+=[fade("rw0",0.6),fade("rw1",t2-0.3),fade("rw2",t3-0.3),fade("rw3",t3+1.4),fade("rw4",t3+2.0)]
    for t,n in ((0.8,1),(t2,2),(t3,3)):
        an+=[f'tl.fromTo("#tap",{{opacity:1,attr:{{r:10}}}},{{opacity:0,attr:{{r:34}},duration:.3,repeat:{n-1},repeatDelay:.05}},{t})']
    card(cid,T,dur,b,an)

def s_weight(cid,T,dur):
    s=f'<rect x="200" y="300" width="400" height="60" rx="10" fill="#2A3242" stroke="{OFF}" stroke-width="4"/><rect x="300" y="315" width="200" height="30" rx="4" fill="#11151D"/>'
    s+=f'<text id="rd" x="400" y="340" font-family="JBM" font-weight="800" font-size="26" fill="{GBL}" text-anchor="middle">0 G</text>'
    s+=G("hp",400,200,hp_icon(0,0,2.0))
    s+=txt(400,410,"ABOUT 185 G · 6.5 OZ",28,OFF,"middle")
    b,an=panel("FEATHER LIGHT",s)
    an+=['tl.from("#hp",{y:-120,opacity:0,duration:.6,ease:"bounce.out"},0.4)',
         'var o={v:0};tl.to(o,{v:185,duration:1.2,ease:"power2.out",onUpdate:function(){document.getElementById("rd").textContent=Math.round(o.v)+" G"}},1.0)']
    card(cid,T,dur,b,an)

def s_foam(cid,T,dur):
    s=G("f",210,210,f'<circle r="110" fill="#5A5148" stroke="{OFF}" stroke-width="4"/><circle r="50" fill="#1C2330"/>'
        f'<path d="M-80 -40 l20 10 -10 14 M60 -70 l-12 22 14 6 M70 50 l-20 -6 6 20 M-60 70 l14 -14 8 12" stroke="#1C2330" stroke-width="5" fill="none"/>')
    s+="".join(f'<rect id="cb{k}" x="{150+k*30}" y="{330}" width="8" height="8" fill="#8A7E70"/>' for k in range(5))
    s+=txt(210,400,"FOAM WEARS OUT",22,MUT,"middle")
    s+=G("r",590,210,f'<circle r="110" fill="none" stroke="{GB}" stroke-width="40"/><circle r="110" fill="none" stroke="{OFF}" stroke-width="3"/>'
        f'<path id="sh" d="M-70 -84 A110 110 0 0 1 20 -108" stroke="{OFF}" stroke-width="8" stroke-linecap="round" fill="none" opacity=".7"/>')
    s+=txt(590,400,"RUBBER LASTS",22,OFF,"middle")
    b,an=panel("NO FOAM TO WEAR OUT",s)
    an+=[pop("f",0.3),pop("r",1.0)]+[f'tl.fromTo("#cb{k}",{{y:-120,opacity:1}},{{y:0,opacity:0,duration:1.2,repeat:{int(dur/1.6)},repeatDelay:.4,ease:"power1.in"}},{0.6+k*0.25})' for k in range(5)]
    card(cid,T,dur,b,an)

def s_usb(cid,T,dur,far=12.6):
    s=hp_icon(130,200,1.4)+phone("ph",330,210,2.0,True)+laptop(650,200,1.6)
    s+=f'<path id="c1" d="M190 230 Q260 300 330 250" stroke="{OFF}" stroke-width="5" fill="none" {DR}/>'
    s+=f'<g id="ok" opacity="0">'+txt(330,140,"PHONE: PLENTY",20,OFF,"middle")+'</g>'
    s+=dimline("dl",190,330,600,330,"1.2 M CABLE",300,315).replace('<g id="dl">','<g id="dl" opacity="0">')
    s+=f'<g id="lg" opacity="0">'+txt(650,300,"PC: GO LONGER",20,GPL,"middle")+'</g>'
    b,an=panel("USB-C WIRED AUDIO",s,"CHARGES + PLAYS OVER USB-C",2.2)
    an+=[draw("c1",0.5,.7),show("ok",1.2),show("dl",far-1.5),show("lg",far)]
    card(cid,T,dur,b,an)

def s_multipoint(cid,T,dur,steps):
    s=hp_icon(400,250,1.6)+G("ph",140,250,phone("p0",0,0,2.4,True))+G("lp",660,250,laptop(0,0,1.3))
    s+=f'<line id="l1" x1="190" y1="250" x2="320" y2="250" stroke="{GBL}" stroke-width="5" stroke-dasharray="3 10" stroke-linecap="round" opacity="0"/>'
    s+=f'<line id="l2" x1="480" y1="250" x2="590" y2="250" stroke="{GPL}" stroke-width="5" stroke-dasharray="3 10" stroke-linecap="round" opacity="0"/>'
    s+=f'<g id="x1" opacity="0">'+txt(140,330,"BT OFF",20,MUT,"middle")+'</g>'
    labels=["1 · PAIR PHONE","2 · PHONE BLUETOOTH OFF","3 · PAIR COMPUTER","4 · PHONE BLUETOOTH ON"]
    for k,l in enumerate(labels): s+=f'<g id="st{k}" opacity="0">'+txt(400,90,l,28,OFF,"middle")+'</g>'
    s+=f'<g id="dn" opacity="0">'+txt(400,400,"BOTH CONNECTED",28,GPL,"middle")+'</g>'
    b,an=panel("MULTIPOINT SETUP",s)
    a1,a2,a3,a4=steps
    an+=[pop("ph",0.3),pop("lp",0.5)]
    an+=[show("st0",a1),show("l1",a1+.2)]
    an+=[hide("st0",a2),show("st1",a2),hide("l1",a2+.2),'tl.to("#ph",{opacity:.4,duration:.3},'+str(a2+.2)+')',show("x1",a2+.2)]
    an+=[hide("st1",a3),show("st2",a3),show("l2",a3+.2)]
    an+=[hide("st2",a4),show("st3",a4),'tl.to("#ph",{opacity:1,duration:.3},'+str(a4+.2)+')',hide("x1",a4+.2),show("l1",a4+.3),show("dn",a4+1.2)]
    an+=['tl.to(["#l1","#l2"],{attr:{"stroke-dashoffset":-26},duration:1,repeat:'+str(int(dur))+',ease:"none"},'+str(a1)+')']
    card(cid,T,dur,b,an)

def s_mic(cid,T,dur):
    s=G("hd",200,220,head(),1.3)
    s+=f'<path id="bm" d="M270 230 L560 150 L560 310 Z" fill="{GB}" opacity="0"/>'
    s+=G("mc",600,230,f'<rect x="-22" y="-40" width="44" height="70" rx="22" fill="{OFF}"/><path d="M-32 0 A32 32 0 0 0 32 0 M0 32 V52" stroke="{OFF}" stroke-width="4" fill="none"/>')
    s+=G("nz",640,330,f'<path d="M-60 0 l12 -16 12 16 12 -16 12 16 12 -16 12 16 12 -16 12 16" stroke="{GPL}" stroke-width="4" fill="none"/>'+txt(0,40,"SHAVER NOISE",16,GPL,"middle"))
    s+=f'<g id="xx" opacity="0"><path d="M690 252 l26 26 m0 -26 l-26 26" stroke="{OFF}" stroke-width="6"/></g>'
    s+=txt(400,90,"BEAMFORMING MIC",26,OFF,"middle")
    b,an=panel("MAGIC FOCUS VOICE",s,"FOCUSES ON YOUR VOICE",3.0)
    an+=[pop("hd",0.3),'tl.to("#bm",{opacity:.55,duration:.5},0.8)',pop("mc",0.6),pop("nz",1.6),show("xx",2.4)]
    card(cid,T,dur,b,an)

def t_volume(cid,T,dur,levels,status,x=930,y=56):
    # levels: [(t,pct)], status: [(t,text)]
    w=430
    body=f'<div id="bg" class="abs" style="left:{x}px;top:{y}px;width:{w}px;height:170px;background:rgba(14,18,26,.72)"></div>'+brackets(x-14,y-14,w+28,198)
    body+=f'<div class="abs mono" style="left:{x+24}px;top:{y+16}px;font-size:22px;color:{GBL}">VOLUME</div>'
    body+=f'<div class="abs" style="left:{x+24}px;top:{y+52}px;width:{w-48}px;height:30px;background:#2A3242"><div id="vb" style="width:0%;height:100%;background:linear-gradient(90deg,{GBL},{GPL})"></div></div>'
    body+=f'<div class="abs mono" style="left:{x+24}px;top:{y+100}px;font-size:20px;color:{MUT}">CAN SHE HEAR IT?</div>'
    for k,(t,txt_) in enumerate(status):
        body+=f'<div id="s{k}" class="abs bc" style="left:{x+24}px;top:{y+122}px;font-size:40px;color:{OFF};opacity:0">{txt_}</div>'
    an=['tl.from("#bg",{opacity:0,duration:.35},0)']+BR_ANIM
    for t,p in levels: an.append(f'tl.to("#vb",{{width:"{p}%",duration:.6,ease:"power2.out"}},{t})')
    for k,(t,_) in enumerate(status):
        an.append(f'tl.to("#s{k}",{{opacity:1,duration:.3}},{t})')
        if k: an.append(f'tl.to("#s{k-1}",{{opacity:0,duration:.2}},{t-0.2})')
    card(cid,T,dur,body,an)
