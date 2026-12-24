# GoTechGeek 2026 illustrated scenes (line-art SVG in a bracketed panel), HyperFrames + GSAP
from g import *
PX,PY,PW,PH=70,70,800,450
ROAD="#3A4150"; LINE="#C9D2DF"
def panel(title,svg,caption=None,cap_at=None,x=PX,y=PY):
    b=f'<div id="pbg" class="abs" style="left:{x}px;top:{y}px;width:{PW}px;height:{PH}px;background:rgba(14,18,26,.74);border-radius:6px;overflow:hidden"><svg width="{PW}" height="{PH}" viewBox="0 0 {PW} {PH}">{svg}</svg></div>'
    b+=brackets(x-14,y-14,PW+28,PH+28)+tape("tp",x+20,y-34,-2,GB,OFF,title,26,"7px 16px")
    an=['tl.from("#pbg",{opacity:0,scale:.96,duration:.4,ease:"power2.out"},0)']+BR_ANIM+[slap("tp",0.2,-2)]
    if caption:
        b+=tape("cap",x+PW-30-len(caption)*19,y+PH-28,1.5,GBL,INK,caption,26,"8px 18px")
        an.append(slap("cap",cap_at,1.5))
    return b,an
def car(id_,x,y,col=GB,rot=0,s=1):
    return (f'<g id="{id_}" transform="translate({x},{y}) rotate({rot}) scale({s})"><rect x="-38" y="-19" width="76" height="38" rx="11" fill="{col}" stroke="{OFF}" stroke-width="2"/>'
            f'<rect x="8" y="-14" width="16" height="28" rx="4" fill="{INK}" opacity=".75"/><rect x="-26" y="-14" width="12" height="28" rx="4" fill="{INK}" opacity=".55"/></g>')
def phone(id_,x,y,s=1,on=False):
    c=GPL if on else "#4A5366"
    return (f'<g id="{id_}" transform="translate({x},{y}) scale({s})"><rect x="-11" y="-19" width="22" height="38" rx="5" fill="{INK}" stroke="{GBL}" stroke-width="2"/>'
            f'<rect id="{id_}s" x="-8" y="-15" width="16" height="27" rx="2" fill="{c}"/></g>')
def ring(id_,cx,cy,col=GBL): return f'<circle id="{id_}" cx="{cx}" cy="{cy}" r="8" fill="none" stroke="{col}" stroke-width="3" opacity="0"/>'
def ring_anim(id_,at,R,reps,period=1.1): return f'tl.fromTo("#{id_}",{{attr:{{r:8}},opacity:.95}},{{attr:{{r:{R}}},opacity:0,duration:{period*0.9},ease:"power1.out",repeat:{reps},repeatDelay:{period*0.1}}},{at})'
def pin(id_,x,y,col,label,lcol=INK):
    return (f'<g id="{id_}" transform="translate({x},{y})"><path d="M0 0 C-22 -30 -24 -44 -24 -52 A24 24 0 1 1 24 -52 C24 -44 22 -30 0 0Z" fill="{col}" stroke="{OFF}" stroke-width="2.5"/>'
            f'<circle cx="0" cy="-52" r="9" fill="{INK}"/><g transform="translate(30,-78)"><rect x="0" y="0" width="{len(label)*15+26}" height="38" rx="4" fill="{col}"/>'
            f'<text x="13" y="27" font-family="JBM" font-weight="800" font-size="22" letter-spacing="2" fill="{lcol}">{label}</text></g></g>')
def pin_drop(id_,at): return f'tl.from("#{id_}",{{y:-120,opacity:0,duration:.55,ease:"bounce.out"}},{at})'
def cardicon(id_,x,y,s=1):
    return (f'<g id="{id_}" transform="translate({x},{y}) scale({s})"><rect x="-18" y="-12" width="36" height="24" rx="3" fill="#11151D" stroke="{OFF}" stroke-width="2"/>'
            f'<path d="M-3 -5 a7 7 0 0 1 0 10 M2 -8 a11 11 0 0 1 0 16" stroke="{OFF}" stroke-width="2" fill="none"/></g>')
def cloud(id_,x,y):
    return (f'<g id="{id_}" transform="translate({x},{y})"><path d="M-46 18 a22 22 0 0 1 6 -42 a30 30 0 0 1 56 -6 a22 22 0 0 1 28 48 Z" fill="{GP}" stroke="{OFF}" stroke-width="2.5"/></g>')
def txt(x,y,t,size=22,col=OFF,anchor="start",id_=""):
    return f'<text {f"id=\"{id_}\"" if id_ else ""} x="{x}" y="{y}" font-family="JBM" font-weight="800" font-size="{size}" letter-spacing="2" fill="{col}" text-anchor="{anchor}">{t}</text>'
def stars(n): return ""

# ---------- scenes ----------
def s_redlight(cid,T,dur):
    s=f'<rect x="0" y="190" width="800" height="90" fill="{ROAD}"/><rect x="470" y="0" width="90" height="450" fill="{ROAD}"/>'
    s+="".join(f'<rect x="{x}" y="233" width="30" height="4" fill="{LINE}" opacity=".6"/>' for x in range(10,460,60))
    s+=f'<rect x="458" y="190" width="6" height="90" fill="{OFF}" opacity=".8"/>'
    s+=f'<g transform="translate(445,120)"><rect x="-14" y="-40" width="28" height="74" rx="6" fill="{INK}" stroke="{OFF}" stroke-width="2"/><circle id="red" cx="0" cy="-22" r="9" fill="#E0565B"/><circle cx="0" cy="0" r="9" fill="#555"/><circle cx="0" cy="22" r="9" fill="#555"/><rect x="-2" y="34" width="4" height="40" fill="{OFF}"/></g>'
    s+=car("me",-60,258,GB)+cardicon("ci",-60,258,.8)
    others=[("c1",330,212,GBL),("c2",160,212,GBL),("c3",515,345,GBL,90),("c4",515,105,GBL,90),("c5",290,258,GBL),("c6",180,258,GBL)]
    for o in others: s+=car(o[0],o[1],o[2],o[3],o[4] if len(o)>4 else 0)
    ph=[("p1",330,170),("p2",160,170),("p3",585,345),("p4",585,105),("p5",290,312),("p6",180,312)]
    s+="".join(phone(i,x,y,.9) for i,x,y in ph)
    s+=ring("r1",400,258)+ring("r2",400,258)
    s+=pin("pin",400,236,GBL,"FOUND ✓")
    b,an=panel("APPLE FIND MY · RED LIGHT",s,"LOTS OF PHONES = FOUND",14.6)
    an+=[f'tl.fromTo("#me",{{attr:{{transform:"translate(-60,258)"}}}},{{attr:{{transform:"translate(400,258)"}},duration:3.2,ease:"power2.out"}},0.6)',
         f'tl.fromTo("#ci",{{attr:{{transform:"translate(-60,258) scale(.8)"}}}},{{attr:{{transform:"translate(400,258) scale(.8)"}},duration:3.2,ease:"power2.out"}},0.6)',
         'tl.fromTo("#red",{opacity:1},{opacity:.35,duration:.35,repeat:9,yoyo:true},9.4)',
         ring_anim("r1",10.0,330,7),ring_anim("r2",10.55,330,6)]
    for k,(i,x,y) in enumerate(ph):
        an+=[f'tl.to("#{i}s",{{attr:{{fill:"{GPL}"}},duration:.2}},{11.0+k*0.35})',f'tl.fromTo("#{i}",{{scale:.9}},{{scale:1.15,duration:.25,yoyo:true,repeat:1,transformOrigin:"50% 50%"}},{11.0+k*0.35})']
    an.append(pin_drop("pin",13.6))
    card(cid,T,dur,b,an)

def s_alone(cid,T,dur):
    s=f'<rect x="0" y="230" width="800" height="90" fill="{ROAD}"/>'+"".join(f'<rect x="{x}" y="273" width="30" height="4" fill="{LINE}" opacity=".6"/>' for x in range(10,800,60))
    s+="".join(f'<g opacity=".55"><path d="M{x} 225 l18 -40 l18 40z" fill="#3E5A4A"/></g>' for x in (60,180,330,520,690))
    s+=f'<g id="mv">{car("me",0,298,GB)}{cardicon("ci",0,298,.8)}{ring("r1",0,298)}{ring("r2",0,298)}</g>'
    s+=pin("pin",560,276,"#7E8796","NOT FOUND ✕",OFF)
    b,an=panel("GOOGLE FIND HUB · ON THE ROAD",s,"NO PHONES PICKED IT UP",7.6)
    an+=[f'tl.fromTo("#mv",{{x:-60}},{{x:860,duration:{dur-0.6},ease:"none"}},0.2)',ring_anim("r1",1.0,200,int((dur-2)/1.1)),ring_anim("r2",1.55,200,int((dur-2.5)/1.1)),
         f'tl.from("#pin",{{opacity:0,y:-30,duration:.4}},7.2)','tl.to("#pin",{opacity:.35,duration:.5,repeat:3,yoyo:true},8.0)']
    card(cid,T,dur,b,an)

def s_store(cid,T,dur):
    s=f'<rect x="0" y="370" width="800" height="80" fill="{ROAD}"/>'
    s+=f'<rect x="150" y="120" width="500" height="250" fill="#2A3140" stroke="{OFF}" stroke-width="3"/><rect x="150" y="90" width="500" height="40" fill="{GB}" stroke="{OFF}" stroke-width="3"/>'+txt(400,119,"SUPERSTORE",24,OFF,"middle")
    s+=f'<rect x="360" y="290" width="80" height="80" fill="{INK}" stroke="{OFF}" stroke-width="2"/>'
    s+="".join(f'<rect x="{x}" y="160" width="70" height="90" fill="#1E2430" stroke="#4A5366" stroke-width="2"/>' for x in (190,290,450,550))
    s+=f'<g id="wf"><circle cx="330" cy="225" r="16" fill="{GBL}"/><rect x="316" y="243" width="28" height="40" rx="10" fill="{GBL}"/></g>'+cardicon("ci",330,268,.6)
    s+=ring("r1",330,250)+ring("r2",330,250)
    s+=phone("p1",560,215,.85)+phone("p2",215,320,.85)
    s+=f'<g id="need" opacity="0">'+txt(400,62,"1 PHONE NEARBY · NEEDS SEVERAL",22,OFF,"middle")+'</g>'
    b,an=panel("GOOGLE FIND HUB · AT THE STORE",s,"NOT ENOUGH PHONES",6.0)
    an+=[ring_anim("r1",0.8,240,int((dur-1.5)/1.1)),ring_anim("r2",1.35,240,int((dur-2)/1.1)),
         f'tl.to("#p1s",{{attr:{{fill:"{GPL}"}},duration:.2,repeat:5,yoyo:true}},2.0)','tl.to("#need",{opacity:1,duration:.4},4.6)']
    card(cid,T,dur,b,an)

def s_church(cid,T,dur):
    s=f'<rect x="0" y="380" width="800" height="70" fill="{ROAD}"/>'
    s+=f'<rect x="230" y="170" width="340" height="210" fill="#2A3140" stroke="{OFF}" stroke-width="3"/><path d="M220 175 L400 70 L580 175Z" fill="{GB}" stroke="{OFF}" stroke-width="3"/>'
    s+=f'<rect x="375" y="10" width="50" height="70" fill="{GB}" stroke="{OFF}" stroke-width="3"/><path d="M370 12 L400 -20 L430 12Z" fill="{GP}"/><rect x="370" y="300" width="60" height="80" rx="28" fill="{INK}" stroke="{OFF}" stroke-width="2"/>'
    pts=[(270,230),(320,250),(470,230),(530,250),(290,320),(510,320),(400,215),(350,300),(450,300),(120,390),(680,390),(170,400),(630,400)]
    s+="".join(phone(f"p{k}",x,y,.75) for k,(x,y) in enumerate(pts))
    s+=cardicon("ci",400,265,.7)+ring("r1",400,265)
    s+=pin("pin",400,250,GBL,"FOUND ✓")
    b,an=panel("GOOGLE FIND HUB · CHURCH EVENT",s,"FINALLY FOUND",3.6)
    an+=[ring_anim("r1",0.6,300,3)]+[f'tl.to("#p{k}s",{{attr:{{fill:"{GPL}"}},duration:.15}},{1.0+k*0.12})' for k in range(len(pts))]+[pin_drop("pin",2.7)]
    card(cid,T,dur,b,an)

def s_town_city(cid,T,dur):
    s=f'<line x1="400" y1="30" x2="400" y2="420" stroke="{GBL}" stroke-width="2" stroke-dasharray="6 8" opacity=".5"/>'
    s+=txt(200,50,"MY AREA",22,GBL,"middle")+f'<g id="cityl" opacity="0">'+txt(600,50,"BIG CITY",22,GPL,"middle")+'</g>'
    s+="".join(f'<g transform="translate({x},{y})"><path d="M-34 0 L0 -30 L34 0 Z" fill="{GB}" stroke="{OFF}" stroke-width="2"/><rect x="-28" y="0" width="56" height="42" fill="#2A3140" stroke="{OFF}" stroke-width="2"/></g>' for x,y in ((90,170),(250,230),(130,330),(300,350)))
    s+=f'<path d="M0 410 H400" stroke="{ROAD}" stroke-width="16"/>'
    s+=phone("t1",180,280,.8)+phone("t2",330,190,.8)
    bl=[(430,170,60,240),(500,110,70,300),(580,150,55,260),(645,90,75,320),(730,160,60,250)]
    s+=f'<g id="city" opacity="0">'+"".join(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#2A3140" stroke="{OFF}" stroke-width="2"/>' for x,y,w,h in bl)
    cp=[(460,230),(535,170),(610,260),(690,150),(760,240),(470,330),(545,300),(620,350),(700,290),(760,350),(530,380),(680,390)]
    s+="".join(phone(f"c{k}",x,y,.7) for k,(x,y) in enumerate(cp))+'</g>'
    b,an=panel("IT DEPENDS WHERE YOU LIVE",s,"MORE PHONES = BETTER TRACKING",8.6)
    an+=['tl.to("#t1s",{attr:{fill:"%s"},duration:.3,repeat:3,yoyo:true},1.2)'%GPL,'tl.to("#t2s",{attr:{fill:"%s"},duration:.3,repeat:3,yoyo:true},1.6)',
         'tl.to(["#city","#cityl"],{opacity:1,duration:.5},7.4)']+[f'tl.to("#c{k}s",{{attr:{{fill:"{GPL}"}},duration:.15}},{8.0+k*0.1})' for k in range(len(cp))]
    card(cid,T,dur,b,an)

def s_network(cid,T,dur):
    s=cardicon("w",110,260,2.2)+txt(110,345,"YOUR WALLET",20,OFF,"middle")
    s+=phone("np",320,260,2.0)+txt(320,345,"STRANGER'S PHONE",20,OFF,"middle")
    s+=cloud("cl",510,250)+txt(520,345,"ENCRYPTED",20,OFF,"middle")
    s+=phone("yp",700,260,2.0)+f'<g id="ypin" transform="translate(700,268) scale(.45)"><path d="M0 0 C-22 -30 -24 -44 -24 -52 A24 24 0 1 1 24 -52 C24 -44 22 -30 0 0Z" fill="{GBL}"/></g>'+txt(700,345,"YOUR PHONE",20,OFF,"middle")
    for k,(a,b2) in enumerate(((150,290),(350,455),(570,665))):
        s+=f'<line id="l{k}" x1="{a}" y1="255" x2="{b2}" y2="255" stroke="{OFF}" stroke-width="3" stroke-dasharray="2 10" stroke-linecap="round"/><circle id="d{k}" cx="{a}" cy="255" r="7" fill="{GBL}"/>'
    b,an=panel("HOW IT FINDS YOUR WALLET",s)
    for k,i in enumerate(("w","np","cl","yp")): an.append(f'tl.from("#{i}",{{opacity:0,scale:.6,transformOrigin:"50% 50%",duration:.35,ease:"back.out(2)"}},{0.3+k*0.7})')
    for k,(a,b2) in enumerate(((150,290),(350,455),(570,665))):
        an+=[f'tl.from("#l{k}",{{opacity:0,duration:.25}},{0.7+k*0.7})',f'tl.fromTo("#d{k}",{{attr:{{cx:{a}}}}},{{attr:{{cx:{b2}}},duration:.55,ease:"power1.in",repeat:{int((dur-2.5)/1.0)},repeatDelay:.45}},{0.9+k*0.7})']
    an.append('tl.from("#ypin",{opacity:0,y:-30,duration:.4,ease:"bounce.out"},2.8)')
    card(cid,T,dur,b,an)

def s_charge(cid,T,dur):
    s=f'<ellipse cx="260" cy="300" rx="150" ry="46" fill="#11151D" stroke="{OFF}" stroke-width="3"/><ellipse cx="260" cy="292" rx="120" ry="32" fill="#1C2330"/>'
    s+=f'<g id="cd"><rect x="170" y="200" width="180" height="110" rx="10" fill="#11151D" stroke="{OFF}" stroke-width="3" transform="skewX(-12)"/></g>'
    s+="".join(f'<path id="w{k}" d="M{230-k*0} {180-k*24} q30 -18 60 0" stroke="{GBL}" stroke-width="4" fill="none" opacity="0"/>' for k in range(3))
    s+=f'<rect x="520" y="130" width="140" height="240" rx="16" fill="none" stroke="{OFF}" stroke-width="4"/><rect x="565" y="112" width="50" height="20" rx="4" fill="{OFF}"/>'
    s+=f'<rect id="fill" x="532" y="358" width="116" height="0" rx="8" fill="{GBL}"/>'
    s+=f'<g id="lbl" opacity="0">'+txt(590,410,"2–3 MONTHS",30,OFF,"middle")+'</g>'
    b,an=panel("QI WIRELESS CHARGING",s,"~1 HOUR TO FULL",5.2)
    an+=['tl.from("#cd",{y:-80,opacity:0,duration:.6,ease:"power2.out"},0.5)']+[f'tl.fromTo("#w{k}",{{opacity:0}},{{opacity:.9,duration:.3,repeat:{int(dur/1.2)},yoyo:true,repeatDelay:.3}},{1.2+k*0.2})' for k in range(3)]
    an+=['tl.to("#fill",{attr:{y:142,height:216},duration:3.0,ease:"power1.inOut"},1.4)','tl.to("#lbl",{opacity:1,duration:.4},4.2)']
    card(cid,T,dur,b,an)

def s_sound(cid,T,dur):
    s=cardicon("c",230,225,4.0)
    s+="".join(f'<path id="a{k}" d="M{330+k*55} {150-k*25} a{110+k*45} {110+k*45} 0 0 1 0 {150+k*50}" stroke="{GBL}" stroke-width="6" fill="none" stroke-linecap="round" opacity="0"/>' for k in range(3))
    s+=f'<g id="db" opacity="0">'+f'<text x="560" y="250" font-family="BC" font-weight="800" font-size="120" fill="{OFF}">85</text>'+txt(560,300,"dB+ RINGER",28,GBL)+'</g>'
    b,an=panel("PLAY SOUND",s,"FIND IT BY EAR",3.2)
    an+=['tl.fromTo("#c",{rotation:-3,transformOrigin:"50% 50%"},{rotation:3,duration:.08,repeat:'+str(int((dur-1)/0.08))+',yoyo:true},0.6)']
    an+=[f'tl.fromTo("#a{k}",{{opacity:0}},{{opacity:1,duration:.25,repeat:{int(dur/0.9)},yoyo:true,repeatDelay:.2}},{0.6+k*0.18})' for k in range(3)]
    an.append('tl.to("#db",{opacity:1,duration:.4},1.4)')
    card(cid,T,dur,b,an)

def dimline(id_,x1,y1,x2,y2,label,lx,ly):
    return (f'<g id="{id_}"><line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{OFF}" stroke-width="3"/>'
            + (f'<line x1="{x1}" y1="{y1-16}" x2="{x1}" y2="{y1+16}" stroke="{OFF}" stroke-width="3"/><line x1="{x2}" y1="{y2-16}" x2="{x2}" y2="{y2+16}" stroke="{OFF}" stroke-width="3"/>' if y1==y2 else
               f'<line x1="{x1-16}" y1="{y1}" x2="{x1+16}" y2="{y1}" stroke="{OFF}" stroke-width="3"/><line x1="{x2-16}" y1="{y2}" x2="{x2+16}" y2="{y2}" stroke="{OFF}" stroke-width="3"/>')
            + f'<g transform="translate({lx},{ly})"><rect x="-6" y="-30" width="{len(label)*19+20}" height="42" rx="3" fill="{INK}" opacity=".85"/><text x="4" y="2" font-family="JBM" font-weight="800" font-size="28" letter-spacing="2" fill="{OFF}">{label}</text></g></g>')

def t_cardback(cid,T,dur):
    svg='<svg class="abs" style="left:0;top:0" width="1920" height="1080">'
    svg+=dimline("dw",750,915,1175,915,"54 MM",900,975)+dimline("dh",1225,213,1225,870,"85.6 MM",1250,555)
    svg+='</svg>'
    body=svg
    an=['tl.from("#dw",{opacity:0,scaleX:0,transformOrigin:"50% 50%",duration:.45,ease:"power2.out"},0.2)',
        'tl.from("#dh",{opacity:0,scaleY:0,transformOrigin:"50% 50%",duration:.45,ease:"power2.out"},0.5)']
    card(cid,T,dur,body,an)

def s_switch(cid,T,dur):
    s=cloud("cA",150,200)+txt(150,290,"FIND MY",24,OFF,"middle")+cloud("cB",650,200)+txt(650,290,"FIND HUB",24,OFF,"middle")
    s+=cardicon("cd",400,210,2.6)
    s+=f'<line id="lA" x1="345" y1="205" x2="210" y2="205" stroke="{GBL}" stroke-width="5" stroke-dasharray="4 10" stroke-linecap="round"/>'
    s+=f'<line id="lB" x1="455" y1="205" x2="590" y2="205" stroke="{GPL}" stroke-width="5" stroke-dasharray="4 10" stroke-linecap="round" opacity="0"/>'
    s+=f'<g id="rs" opacity="0"><rect x="300" y="320" width="200" height="50" rx="25" fill="{GP}"/>'+txt(400,354,"RESET ×4",26,OFF,"middle")+'</g>'
    s+=f'<g id="x" opacity="0"><path d="M380 150 l40 40 M420 150 l-40 40" stroke="#E0565B" stroke-width="6"/></g>'
    b,an=panel("ONE NETWORK AT A TIME",s,"RESET TO SWITCH",3.0)
    an+=['tl.from("#cd",{opacity:0,scale:.6,transformOrigin:"50% 50%",duration:.35,ease:"back.out(2)"},0.3)','tl.from(["#cA","#cB"],{opacity:0,duration:.4,stagger:.15},0.4)',
         'tl.from("#lA",{opacity:0,duration:.3},0.9)','tl.to("#rs",{opacity:1,duration:.25},1.8)','tl.to("#cd",{rotation:-6,duration:.07,repeat:7,yoyo:true,transformOrigin:"50% 50%"},1.8)',
         'tl.to("#lA",{opacity:0,duration:.25},2.4)','tl.to("#lB",{opacity:1,duration:.3},2.7)','tl.to("#rs",{opacity:0,duration:.25},3.2)']
    card(cid,T,dur,b,an)

def s_usecases(cid,T,dur):
    items=[("WALLET",130),("PASSPORT",320),("LUGGAGE",500),("BACKPACK",680)]
    s=f'<g id="i0" transform="translate(130,200)"><rect x="-60" y="-40" width="120" height="80" rx="10" fill="{GB}" stroke="{OFF}" stroke-width="3"/><path d="M-60 -10 H60" stroke="{OFF}" stroke-width="2"/><rect x="-20" y="-55" width="40" height="28" rx="3" fill="#11151D" stroke="{OFF}" stroke-width="2"/></g>'
    s+=f'<g id="i1" transform="translate(320,200)"><rect x="-45" y="-60" width="90" height="120" rx="6" fill="{GP}" stroke="{OFF}" stroke-width="3"/><circle cx="0" cy="-10" r="22" fill="none" stroke="{OFF}" stroke-width="3"/><path d="M-22 -10 H22 M0 -32 V12" stroke="{OFF}" stroke-width="2"/></g>'
    s+=f'<g id="i2" transform="translate(500,210)"><rect x="-55" y="-50" width="110" height="100" rx="10" fill="{GB}" stroke="{OFF}" stroke-width="3"/><path d="M-20 -50 V-70 H20 V-50" fill="none" stroke="{OFF}" stroke-width="4"/><line x1="40" y1="-60" x2="58" y2="-20" stroke="{OFF}" stroke-width="2"/><rect x="48" y="-22" width="24" height="34" rx="3" fill="#11151D" stroke="{OFF}" stroke-width="2"/></g>'
    s+=f'<g id="i3" transform="translate(680,200)"><path d="M-45 -30 Q-45 -70 0 -70 Q45 -70 45 -30 V55 H-45 Z" fill="{GP}" stroke="{OFF}" stroke-width="3"/><rect x="-28" y="5" width="56" height="34" rx="5" fill="none" stroke="{OFF}" stroke-width="2"/></g>'
    s+="".join(txt(x,315,n,22,OFF,"middle") for n,x in items)
    b,an=panel("WHERE YOU COULD USE IT",s,"CARD-THIN · 2.85 MM",2.2)
    an+=[f'tl.from("#i{k}",{{opacity:0,y:30,duration:.35,ease:"back.out(2)"}},{0.3+k*0.35})' for k in range(4)]
    card(cid,T,dur,b,an)

def s_leftbehind(cid,T,dur):
    s=f'<rect x="0" y="330" width="800" height="120" fill="#262C38"/>'
    s+=f'<g transform="translate(250,250)"><rect x="-110" y="0" width="220" height="16" fill="{GB}" stroke="{OFF}" stroke-width="2"/><rect x="-8" y="16" width="16" height="70" fill="{GB}"/><rect x="-60" y="84" width="120" height="10" fill="{GB}"/></g>'
    s+=f'<g transform="translate(230,236)"><rect x="-32" y="-14" width="64" height="28" rx="5" fill="#5B4636" stroke="{OFF}" stroke-width="2"/></g>'+ring("r1",230,236)+ring("r2",230,236)
    s+=f'<g id="ps"><circle cx="0" cy="250" r="18" fill="{GBL}"/><rect x="-16" y="272" width="32" height="60" rx="12" fill="{GBL}"/><rect x="18" y="282" width="12" height="20" rx="3" fill="{INK}" stroke="{OFF}" stroke-width="1.5"/><rect x="-14" y="330" width="10" height="40" fill="{GBL}"/><rect x="4" y="330" width="10" height="40" fill="{GBL}"/></g>'
    s+=cloud("cl",560,110)+f'<line id="up" x1="0" y1="270" x2="520" y2="125" stroke="{OFF}" stroke-width="3" stroke-dasharray="2 10" opacity="0"/>'
    s+=phone("yp",720,230,2.2,on=True)+f'<g id="pp" opacity="0" transform="translate(720,235) scale(.5)"><path d="M0 0 C-22 -30 -24 -44 -24 -52 A24 24 0 1 1 24 -52 C24 -44 22 -30 0 0Z" fill="{GB}"/></g>'
    s+=txt(720,330,"YOUR PHONE",20,OFF,"middle")
    b,an=panel("LEFT IT BEHIND?",s,"ANY NEARBY PHONE ON THE NETWORK HELPS",7.5)
    an+=[ring_anim("r1",0.5,160,int((dur-1)/1.1)),ring_anim("r2",1.05,160,int((dur-1.5)/1.1)),
         f'tl.fromTo("#ps",{{x:-60}},{{x:480,duration:{dur-1},ease:"none"}},0.3)',
         'tl.to("#up",{opacity:1,duration:.3},4.0)','tl.to("#up",{attr:{x1:270},duration:.01},4.0)',
         'tl.from("#pp",{opacity:0,y:-40,duration:.5,ease:"bounce.out"},5.0)','tl.to("#pp",{opacity:1,duration:.01},5.0)']
    card(cid,T,dur,b,an)

def t_whofor(cid,T,dur):
    def col(x,id_,title,bg,fg,items,t0):
        h=tape(id_,x,110,-2,bg,fg,title,30,"8px 18px")
        h+=f'<div id="{id_}b" class="abs" style="left:{x}px;top:180px;width:470px;height:{70+len(items)*66}px;background:rgba(14,18,26,.72)"></div>'
        h+=f'<div class="abs mono" id="{id_}k" style="left:{x+24}px;top:196px;font-size:22px;color:{MUT}">GREAT IF…</div>'
        for k,it in enumerate(items):
            h+=f'<div id="{id_}{k}" class="abs" style="left:{x+24}px;top:{236+k*66}px;font-family:BC;font-weight:800;font-size:44px;text-transform:uppercase;color:{OFF}">{it}</div>'
        a=[slap(id_,t0,-2),f'tl.from("#{id_}b",{{opacity:0,duration:.35}},{t0})',f'tl.from("#{id_}k",{{opacity:0,duration:.3}},{t0+0.3})']+[f'tl.from("#{id_}{k}",{{opacity:0,x:-20,duration:.3}},{t0+0.6+k*0.45})' for k in range(len(items))]
        return h,a
    h1,a1=col(70,"ca","APPLE FIND MY",GB,OFF,["You use an iPhone","Lots of iPhones nearby","Quieter towns too"],0.2)
    h2,a2=col(1380,"cb","GOOGLE FIND HUB",GPL,INK,["You use Android","No iPhone at home","Busy, crowded places"],1.4)
    tip=tape("tip",1330,520,1.5,GBL,INK,"TIP: USE FIND HUB 'ALL AREAS'",20,"8px 16px")
    card(cid,T,dur,h1+h2+tip,a1+a2+[slap("tip",3.6,1.5)])

# ---------- pen scenes ----------
def pen_svg(id_,x,y,L=560,bolt_id=None):
    s=f'<g id="{id_}" transform="translate({x},{y})">'
    s+=f'<path d="M0 0 L40 -10 L{L-60} -14 Q{L} -14 {L} 0 Q{L} 14 {L-60} 14 L40 10 Z" fill="#8A93A3" stroke="{OFF}" stroke-width="2.5"/>'
    s+=f'<path d="M0 0 L40 -10 L40 10 Z" fill="#C8A86B" stroke="{OFF}" stroke-width="2"/>'
    s+=f'<rect x="{L*0.45}" y="-6" width="{L*0.3}" height="12" rx="3" fill="#3A4150" stroke="{OFF}" stroke-width="1.5"/>'
    s+=f'<rect x="{L*0.62}" y="-30" width="10" height="20" fill="#8A93A3" stroke="{OFF}" stroke-width="1.5"/><rect x="{L*0.62}" y="-34" width="70" height="7" rx="3" fill="#8A93A3" stroke="{OFF}" stroke-width="1.5"/>'
    if bolt_id: s+=f'<g transform="translate({L*0.55},0)"><g id="{bolt_id}"><rect x="-4" y="-6" width="8" height="12" fill="{OFF}"/><rect x="-4" y="0" width="8" height="42" rx="3" fill="#B5BECC" stroke="{OFF}" stroke-width="1.5"/><circle cx="0" cy="48" r="11" fill="#B5BECC" stroke="{OFF}" stroke-width="2"/></g></g>'
    s+='</g>'
    return s
def s_bolt(cid,T,dur):
    s=pen_svg("pn",110,210,580,"bh")
    s+=f'<g id="tip" opacity="0"><path d="M110 210 L82 210" stroke="{OFF}" stroke-width="4"/><circle cx="80" cy="210" r="4" fill="{OFF}"/></g>'
    s+=f'<g id="aBack" opacity="0"><path d="M450 330 H560" stroke="{GBL}" stroke-width="5"/><path d="M548 318 L562 330 L548 342" stroke="{GBL}" stroke-width="5" fill="none"/>'+txt(500,375,"PULL BACK",24,GBL,"middle")+'</g>'
    s+=f'<g id="aFwd" opacity="0"><path d="M560 330 H450" stroke="{GPL}" stroke-width="5"/><path d="M462 318 L448 330 L462 342" stroke="{GPL}" stroke-width="5" fill="none"/>'+txt(500,375,"PUSH FORWARD",24,GPL,"middle")+'</g>'
    s+=f'<g id="lbl" opacity="0">'+txt(70,150,"TIP OUT",24,OFF)+'</g>'
    b,an=panel("THE BOLT ACTION",s,"LOAD · EXTEND · RETRACT",4.0)
    an+=['tl.from("#pn",{opacity:0,x:-40,duration:.5},0.3)']
    for k in range(2):
        t=1.0+k*2.6
        an+=[f'tl.to("#aBack",{{opacity:1,duration:.2}},{t})',f'tl.to("#bh",{{x:110,duration:.5,ease:"power2.inOut"}},{t+0.1})',f'tl.to("#aBack",{{opacity:0,duration:.2}},{t+0.9})',
             f'tl.to("#aFwd",{{opacity:1,duration:.2}},{t+1.0})',f'tl.to("#bh",{{x:0,duration:.35,ease:"power3.in"}},{t+1.1})',f'tl.to("#aFwd",{{opacity:0,duration:.2}},{t+2.1})',
             f'tl.to(["#tip","#lbl"],{{opacity:{1 if k==0 else 0},duration:.15}},{t+1.45})']
    # final position: tip out
    an.append(f'tl.to(["#tip","#lbl"],{{opacity:1,duration:.15}},{1.0+2.6+1.45})')
    card(cid,T,dur,b,an)

def s_weight(cid,T,dur):
    s=f'<g id="front"><path d="M100 200 L140 190 L380 186 L380 214 L140 210 Z" fill="#8A93A3" stroke="{OFF}" stroke-width="2.5"/><path d="M100 200 L140 190 L140 210 Z" fill="#C8A86B"/></g>'
    s+=f'<g id="back"><rect x="420" y="188" width="260" height="24" rx="10" fill="#8A93A3" stroke="{OFF}" stroke-width="2.5" opacity=".9"/></g>'
    s+=f'<g id="w1" opacity="0"><path d="M200 300 L330 300 L310 250 L220 250 Z" fill="{GB}" stroke="{OFF}" stroke-width="2"/>'+txt(265,288,"HEAVY",22,OFF,"middle")+'</g>'
    s+=f'<g id="w2" opacity="0"><path d="M520 300 L580 300 L572 276 L528 276 Z" fill="{GPL}" stroke="{OFF}" stroke-width="2"/>'+txt(550,335,"LIGHT",20,GPL,"middle")+'</g>'
    s+=f'<path id="beam" d="M150 360 H650" stroke="{OFF}" stroke-width="4"/><path d="M400 360 L380 395 H420 Z" fill="{OFF}"/>'
    b,an=panel("WHERE THE WEIGHT IS",s,"MOSTLY IN THE FRONT",2.4)
    an+=['tl.from("#front",{opacity:0,x:40,duration:.4},0.3)','tl.from("#back",{opacity:0,x:-40,duration:.4},0.5)','tl.to("#back",{x:30,duration:.6,ease:"power2.out"},0.9)',
         'tl.to("#w1",{opacity:1,duration:.3},1.3)','tl.to("#w2",{opacity:1,duration:.3},1.6)','tl.to("#beam",{rotation:-8,transformOrigin:"400px 360px",duration:.6,ease:"back.out(2)"},1.9)']
    card(cid,T,dur,b,an)

def s_lines(cid,T,dur,x=1050,y=70):
    s=f'<rect x="40" y="40" width="720" height="370" rx="4" fill="#F2F0EA"/>'
    s+=f'<path id="l1" d="M90 160 C220 110 330 210 460 150 S650 120 710 150" stroke="#1C1F26" stroke-width="2" fill="none" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"/>'
    s+=f'<path id="l2" d="M90 300 C220 250 330 350 460 290 S650 260 710 290" stroke="#1C1F26" stroke-width="7" fill="none" stroke-linecap="round" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"/>'
    s+=f'<g id="t1" opacity="0">'+txt(90,95,"LIGHT PRESSURE → LIGHT LINE",20,"#3A4150")+'</g><g id="t2" opacity="0">'+txt(90,380,"PRESS HARDER → THICK LINE",20,"#3A4150")+'</g>'
    b,an=panel("LINE TEST",s,"SMOOTH BLACK INK",4.4,x=x,y=y)
    an+=['tl.to("#t1",{opacity:1,duration:.3},0.4)','tl.to("#l1",{attr:{"stroke-dashoffset":0},duration:1.2,ease:"power1.inOut"},0.5)',
         'tl.to("#t2",{opacity:1,duration:.3},2.6)','tl.to("#l2",{attr:{"stroke-dashoffset":0},duration:1.2,ease:"power1.inOut"},2.7)']
    card(cid,T,dur,b,an)

def s_clickclack(cid,T,dur,x=1050,y=90):
    def burst(id_,cx,cy,r,word,col,rot):
        pts=" ".join(f"{cx+(r if i%2==0 else r*0.62)*__import__('math').cos(i*3.14159/9):.0f},{cy+(r if i%2==0 else r*0.62)*__import__('math').sin(i*3.14159/9):.0f}" for i in range(18))
        return f'<g id="{id_}" transform="rotate({rot} {cx} {cy})"><polygon points="{pts}" fill="{col}" stroke="{INK}" stroke-width="4"/><text x="{cx}" y="{cy+18}" text-anchor="middle" font-family="BC" font-weight="800" font-size="{int(r*0.62)}" fill="{INK}">{word}</text></g>'
    body=f'<div class="abs" style="left:{x}px;top:{y}px"><svg width="820" height="420" viewBox="0 0 820 420">'+burst("b1",230,190,150,"CLICK!",GBL,-8)+burst("b2",580,240,135,"CLACK!",GPL,7)+'</svg></div>'
    an=['tl.from("#b1",{scale:0,transformOrigin:"230px 190px",duration:.35,ease:"back.out(3)"},0.2)','tl.from("#b2",{scale:0,transformOrigin:"580px 240px",duration:.35,ease:"back.out(3)"},0.9)',
        'tl.to("#b1",{scale:1.08,transformOrigin:"230px 190px",duration:.12,yoyo:true,repeat:5},1.4)','tl.to("#b2",{scale:1.08,transformOrigin:"580px 240px",duration:.12,yoyo:true,repeat:5},1.6)']
    card(cid,T,dur,body,an)

def s_colors(cid,T,dur):
    cols=[("GRAY","#8A93A3","#8A93A3"),("BLACK GOLD","#1C1F26","#C8A86B"),("BLACK GRAY","#1C1F26","#8A93A3"),("BLACK SILVER","#1C1F26","#D7DCE3"),("WOOD","#7A5232","#C8A86B")]
    s=""
    for k,(n,a,b2) in enumerate(cols):
        y=60+k*70
        s+=f'<g id="c{k}"><path d="M60 {y} L90 {y-9} L560 {y-12} Q600 {y-12} 600 {y} Q600 {y+12} 560 {y+12} L90 {y+9} Z" fill="{a}" stroke="{OFF}" stroke-width="2"/><rect x="330" y="{y-12}" width="140" height="24" fill="{b2}" opacity=".85"/>'+txt(625,y+8,n,22,OFF)+'</g>'
    b,an=panel("ALSO COMES IN",s)
    an+=[f'tl.from("#c{k}",{{opacity:0,x:-40,duration:.35}},{0.3+k*0.3})' for k in range(len(cols))]
    card(cid,T,dur,b,an)

# ---------- christmas light controllers ----------
BULBS=["#E0565B","#F2C14E","#5FB36B","#5B8FE0","#E07BD0","#F2C14E"]
def bulbs_svg(x0,y0):
    s=f'<path d="M{x0} {y0} Q{x0+60} {y0+40} {x0+120} {y0} T{x0+240} {y0} T{x0+360} {y0}" stroke="#2E5E3A" stroke-width="4" fill="none"/>'
    for k in range(6):
        x=x0+20+k*62; y=y0+(18 if k%2==0 else 8)
        s+=f'<ellipse id="bb{k}" cx="{x}" cy="{y+18}" rx="11" ry="16" fill="#3A4150" stroke="{OFF}" stroke-width="1.5"/><rect x="{x-6}" y="{y-2}" width="12" height="8" fill="#2E5E3A"/>'
    return s
def bulbs_on(at,on=True):
    return [f'tl.to("#bb{k}",{{attr:{{fill:"{BULBS[k] if on else "#3A4150"}"}},duration:.12}},{at+k*0.05})' for k in range(6)]
def s_howitworks(cid,T,dur,kind):
    s=f'<g transform="translate(40,120)"><rect x="0" y="0" width="90" height="130" rx="8" fill="#F2F0EA" stroke="{OFF}" stroke-width="2"/><rect x="28" y="30" width="8" height="22" fill="#3A4150"/><rect x="54" y="30" width="8" height="22" fill="#3A4150"/><circle cx="45" cy="80" r="6" fill="#3A4150"/></g>'+txt(85,290,"WALL",18,MUT,"middle")
    s+=f'<rect x="180" y="150" width="150" height="80" rx="12" fill="{"#2E6B45" if kind=="touch" else "#F2F0EA"}" stroke="{OFF}" stroke-width="2.5"/><rect x="230" y="175" width="10" height="22" fill="#1C1F26"/><rect x="262" y="175" width="10" height="22" fill="#1C1F26"/>'+txt(255,262,"CONTROLLER",18,MUT,"middle")
    s+=f'<line x1="130" y1="190" x2="180" y2="190" stroke="{OFF}" stroke-width="4"/><line x1="330" y1="190" x2="400" y2="120" stroke="#2E5E3A" stroke-width="4"/>'
    s+=bulbs_svg(400,95)+txt(580,190,"YOUR TREE LIGHTS",18,MUT,"middle")
    s+=f'<path id="cord" d="M255 230 C255 320 420 330 520 330" stroke="#2E5E3A" stroke-width="4" fill="none" stroke-dasharray="3 9"/>'
    s+=f'<circle id="sig" cx="255" cy="230" r="9" fill="{GBL}" opacity="0"/>'
    if kind=="touch":
        s+=f'<g id="orn" transform="translate(560,330)"><circle r="42" fill="#C8A86B" stroke="{OFF}" stroke-width="3"/><rect x="-8" y="-58" width="16" height="16" fill="#C8A86B" stroke="{OFF}" stroke-width="2"/><path d="M-14 -6 h28 M0 -20 v34" stroke="#7A5232" stroke-width="5"/></g>'
        s+=f'<g transform="translate(660,400)"><g id="fing"><path d="M0 0 l-46 -36" stroke="#F0C8A8" stroke-width="20" stroke-linecap="round"/></g></g>'
        s+=ring("tp",590,350,GPL)+txt(560,425,"TOUCH",22,OFF,"middle")
        cyc=[]
        for k,(t,on) in enumerate(((1.0,True),(3.2,False),(5.4,True))):
            if t+1.2>dur-0.5: break
            cyc+=[f'tl.fromTo("#fing",{{x:20,y:16}},{{x:0,y:0,duration:.25,yoyo:true,repeat:1}},{t})',ring_anim("tp",t+0.25,46,0,0.6),
                  f'tl.fromTo("#sig",{{attr:{{cx:520,cy:330}},opacity:1}},{{attr:{{cx:255,cy:230}},duration:.6,ease:"power1.in"}},{t+0.35})',f'tl.to("#sig",{{opacity:0,duration:.1}},{t+0.95})']+bulbs_on(t+0.95,on)
        title="HOW IT WORKS · TOUCH"
    else:
        s+=f'<g id="orn" transform="translate(570,330)"><rect x="-16" y="-50" width="32" height="70" rx="5" fill="#F2F0EA" stroke="{OFF}" stroke-width="2.5"/><path d="M0 -50 C-12 -66 -6 -82 0 -92 C6 -82 12 -66 0 -50Z" fill="#F2C14E" stroke="{OFF}" stroke-width="2"/><circle cx="0" cy="-30" r="4" fill="#1C1F26"/></g>'
        s+="".join(f'<path id="pf{k}" d="M{700+k*10} {250+k*18} q-40 -10 -80 4" stroke="{GBL}" stroke-width="5" fill="none" stroke-linecap="round" opacity="0"/>' for k in range(3))
        s+=txt(570,425,"BLOW",22,OFF,"middle")
        cyc=[]
        for t,on in ((1.0,True),(3.4,False),(5.8,True)):
            if t+1.2>dur-0.5: break
            cyc+=[f'tl.fromTo("#pf{k}",{{opacity:0,x:30}},{{opacity:1,x:-20,duration:.35,yoyo:true,repeat:1}},{t+k*0.08})' for k in range(3)]
            cyc+=[f'tl.fromTo("#sig",{{attr:{{cx:520,cy:330}},opacity:1}},{{attr:{{cx:255,cy:230}},duration:.6,ease:"power1.in"}},{t+0.5})',f'tl.to("#sig",{{opacity:0,duration:.1}},{t+1.1})']+bulbs_on(t+1.1,on)
        title="HOW IT WORKS · BLOW"
    b,an=panel(title,s)
    card(cid,T,dur,b,an+cyc)

def s_sparkle(cid,T,dur,word,x=96,y=110):
    import math,random
    random.seed(3)
    stars=""
    for k in range(14):
        cx=x+random.randint(0,700); cy=y+random.randint(0,300); r=random.randint(10,24)
        pts=" ".join(f"{cx+(r if i%2==0 else r*0.35)*math.cos(i*math.pi/4-math.pi/2):.0f},{cy+(r if i%2==0 else r*0.35)*math.sin(i*math.pi/4-math.pi/2):.0f}" for i in range(8))
        stars+=f'<polygon id="st{k}" points="{pts}" fill="{["#F2C14E",OFF,GPL][k%3]}" opacity="0"/>'
    body=f'<svg class="abs" style="left:0;top:0" width="1920" height="1080">{stars}</svg>'+tape("w",x+60,y+120,-3,GB,OFF,word,64,"14px 30px")
    an=[slap("w",0.3,-3)]+[f'tl.fromTo("#st{k}",{{opacity:0,scale:.2,transformOrigin:"50% 50%"}},{{opacity:1,scale:1,duration:.3,yoyo:true,repeat:{int((dur-1)/0.7)},repeatDelay:.1}},{0.2+k*0.12})' for k in range(14)]
    card(cid,T,dur,body,an)

def s_bursts(cid,T,dur,words,x=1050,y=90):
    import math
    cols=[GBL,GPL,"#F2C14E",OFF]
    pos=[(200,170,140,-8),(560,150,120,7),(380,330,115,-4),(700,330,100,9)]
    svg=""
    for k,w in enumerate(words[:4]):
        cx,cy,r,rot=pos[k]
        pts=" ".join(f"{cx+(r if i%2==0 else r*0.62)*math.cos(i*math.pi/9):.0f},{cy+(r if i%2==0 else r*0.62)*math.sin(i*math.pi/9):.0f}" for i in range(18))
        fs=int(r*0.55) if len(w)<=6 else int(r*0.4)
        svg+=f'<g id="b{k}" transform="rotate({rot} {cx} {cy})"><polygon points="{pts}" fill="{cols[k]}" stroke="{INK}" stroke-width="4"/><text x="{cx}" y="{cy+fs*0.35}" text-anchor="middle" font-family="BC" font-weight="800" font-size="{fs}" fill="{INK}">{w}</text></g>'
    body=f'<div class="abs" style="left:{x}px;top:{y}px"><svg width="860" height="480" viewBox="0 0 860 480">{svg}</svg></div>'
    an=[]
    for k in range(min(4,len(words))):
        cx,cy=pos[k][0],pos[k][1]; t=0.2+k*0.6
        an+=[f'tl.from("#b{k}",{{scale:0,transformOrigin:"{cx}px {cy}px",duration:.35,ease:"back.out(3)"}},{t})',f'tl.to("#b{k}",{{scale:1.07,transformOrigin:"{cx}px {cy}px",duration:.14,yoyo:true,repeat:3}},{t+0.5})']
    card(cid,T,dur,body,an)
