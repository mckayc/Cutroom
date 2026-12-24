import sys; sys.path.insert(0,"/root/nw/gfx"); sys.path.insert(0,"/root/ph/gfx")
from nwillus import *

def proj(x,y,s=1,rot=0,id_="pj"):
    inner=(f'<rect x="-46" y="-30" width="92" height="60" rx="12" fill="#E9E2D6" stroke="{OFF}" stroke-width="3"/>'
           f'<circle cx="-14" cy="0" r="17" fill="{INK}" stroke="#C9A27A" stroke-width="4"/><circle cx="-14" cy="0" r="7" fill="{GBL}"/>'
           f'<rect x="12" y="-5" width="24" height="10" rx="5" fill="{INK}"/>')
    return f'<g transform="translate({x},{y}) rotate({rot}) scale({s})"><g id="{id_}">{inner}</g></g>'

def s_sideproj(cid,T,dur,cap_at=4.5):
    s=f'<rect x="230" y="60" width="340" height="14" rx="4" fill="{OFF}"/>'+txt(400,48,"SCREEN",18,MUT,"middle")
    s+=f'<g id="ghost" opacity=".35">'+proj(400,330,1.2,-90,"pg")+f'<path d="M400 300 L240 80 M400 300 L560 80" stroke="{GBL}" stroke-width="2" stroke-dasharray="6 8"/></g>'
    s+=f'<g id="side" opacity="0">'+proj(150,330,1.2,-60,"ps")
    s+=f'<path id="bm" d="M175 300 L232 76 L568 76 Z" fill="{GBL}" opacity=".22"/>'
    s+=f'<path d="M150 330 L150 150" stroke="{OFF}" stroke-width="2" stroke-dasharray="5 7"/><path d="M150 210 A120 120 0 0 1 210 226" stroke="{GPL}" stroke-width="5" fill="none"/>'
    s+=txt(220,205,"30°",30,GPL)+'</g>'
    s+=f'<g id="ok" opacity="0">'+txt(400,150,"STILL SHARP",28,OFF,"middle")+'</g>'
    s+=txt(620,300,"NO NEED TO",20,MUT,"middle")+txt(620,330,"CENTER IT",20,MUT,"middle")
    b,an=panel("SIDE PROJECTION",s,"UP TO 30° LEFT OR RIGHT",cap_at)
    an+=[pop("pg",0.3),'tl.to("#ghost",{opacity:.15,duration:.4},1.3)',show("side",1.4),pop("ps",1.4),show("ok",2.6)]
    card(cid,T,dur,b,an)

def s_keystone(cid,T,dur,t2=3.6,t3=6.2):
    trap="250,110 600,80 640,330 210,300"; rect="230,95 620,95 620,320 230,320"
    s=f'<g id="img" style="filter:blur(7px)"><polygon id="pg" points="{trap}" fill="{GBL}" opacity=".85"/>'
    s+=f'<polygon id="pin" points="{trap}" fill="none" stroke="{OFF}" stroke-width="4"/>'
    s+='<g opacity=".9">'+"".join(f'<circle cx="{320+k*70}" cy="205" r="{18+(k%2)*8}" fill="none" stroke="{INK}" stroke-width="5"/>' for k in range(4))+'</g></g>'
    for k,(x,y) in enumerate(((230,95),(620,95),(620,320),(230,320))):
        s+=f'<g id="c{k}" opacity="0"><path d="M{x-14} {y} h28 M{x} {y-14} v28" stroke="{GPL}" stroke-width="5"/></g>'
    for k,l in enumerate(("1 · AUTO FOCUS","2 · READS THE ANGLE","3 · AUTO KEYSTONE")):
        s+=f'<g id="l{k}" opacity="0">'+txt(425,395,l,28,OFF,"middle")+'</g>'
    s+=f'<g id="ck" opacity="0"><circle cx="700" cy="95" r="30" fill="{GPL}"/><path d="M686 95 l10 11 l20 -22" stroke="{INK}" stroke-width="6" fill="none"/></g>'
    b,an=panel("AUTOMATIC SETUP",s)
    an+=[fade("img",0.3),show("l0",0.5),'tl.to("#img",{filter:"blur(0px)",duration:1.6,ease:"power2.out"},0.9)',
         hide("l0",t2-0.2),show("l1",t2)]+[show(f"c{k}",t2+0.2+k*0.15) for k in range(4)]
    an+=[hide("l1",t3-0.2),show("l2",t3),f'tl.to(["#pg","#pin"],{{attr:{{points:"{rect}"}},duration:1.2,ease:"power2.inOut"}},{t3+0.2})',pop("ck",t3+1.6)]
    card(cid,T,dur,b,an)

def s_jbl(cid,T,dur,vol_at=15.9):
    s=""
    for k,x in enumerate((210,590)):
        s+=G(f"sp{k}",x,190,f'<circle r="95" fill="#2A3242" stroke="{OFF}" stroke-width="4"/><circle r="55" fill="#3A4356" stroke="{GBL}" stroke-width="3"/><circle r="20" fill="{GBL}"/>'+ring(f"r{k}",0,0,GBL))
    s+=txt(400,180,"SOUND BY",18,MUT,"middle")+txt(400,215,"JBL",40,OFF,"middle")+txt(400,245,"DOLBY AUDIO",18,GBL,"middle")
    s+=txt(110,355,"VOLUME",20,MUT)+f'<rect x="230" y="335" width="440" height="26" rx="4" fill="#2A3242"/><rect id="vb" x="230" y="335" width="0" height="26" rx="4" fill="{GPL}"/>'
    s+=f'<g id="vt" opacity="0">'+txt(330,405,"~20% WAS ENOUGH",26,OFF)+'</g>'
    b,an=panel("BUILT-IN SPEAKERS",s)
    an+=[pop("sp0",0.3),pop("sp1",0.5)]
    for k in range(2): an.append(ring_anim(f"r{k}",0.9+k*0.3,150,int(dur/0.9),0.9))
    an+=['tl.fromTo(["#sp0","#sp1"],{scale:1},{scale:1.04,transformOrigin:"50% 50%",duration:.22,yoyo:true,repeat:'+str(int(dur/0.45))+'},0.9)',
         f'tl.to("#vb",{{attr:{{width:88}},duration:.8,ease:"power2.out"}},{vol_at})',show("vt",vol_at+0.4)]
    card(cid,T,dur,b,an)

def s_bright(cid,T,dur):
    s=f'<rect x="80" y="110" width="290" height="170" fill="#9AA0A8"/><rect x="110" y="135" width="230" height="120" fill="#B9C6D2"/>'
    s+=f'<circle cx="225" cy="195" r="34" fill="#D6C9B8"/>'+txt(225,320,"LIGHTS ON",22,OFF,"middle")+txt(225,350,"WATCHABLE",18,MUT,"middle")
    s+=f'<rect x="430" y="110" width="290" height="170" fill="#0B0E14"/><rect x="460" y="135" width="230" height="120" fill="{GB}"/>'
    s+=f'<circle cx="575" cy="195" r="34" fill="{GPL}"/><circle cx="575" cy="195" r="16" fill="#F2B33D"/>'+txt(575,320,"LIGHTS OFF",22,OFF,"middle")+txt(575,350,"VIVID",18,MUT,"middle")
    s+=G("sun",225,70,"".join(f'<line x1="0" y1="-30" x2="0" y2="-40" stroke="#F2B33D" stroke-width="4" transform="rotate({k*45})"/>' for k in range(8))+'<circle r="18" fill="#F2B33D"/>')
    s+=G("moon",575,70,f'<path d="M8 -20 A22 22 0 1 0 14 16 A17 17 0 1 1 8 -20Z" fill="{OFF}"/>')
    s+=txt(400,410,"1,200 ISO LUMENS · SGS-CERTIFIED",24,GBL,"middle")
    b,an=panel("BRIGHTNESS",s)
    an+=[pop("sun",0.4),pop("moon",0.9),'tl.to("#sun",{rotation:90,svgOrigin:"0 0",duration:'+str(dur-1)+',ease:"none"},0.4)']
    card(cid,T,dur,b,an)

def s_cast(cid,T,dur):
    s=phone("ph",150,230,3.2,True)
    s+=f'<rect x="420" y="100" width="320" height="190" rx="6" fill="#2A3242" stroke="{OFF}" stroke-width="4"/><rect id="scr" x="435" y="115" width="290" height="160" fill="{GPL}" opacity="0"/>'
    s+=arcs("w",210,230,4,30,40,GBL,5,35)
    s+=f'<g id="a1" opacity="0">'+txt(580,350,"AIRPLAY 2",26,OFF,"middle")+'</g><g id="a2" opacity="0">'+txt(580,390,"MIRACAST",26,GBL,"middle")+'</g>'
    b,an=panel("CAST YOUR PHONE",s)
    an+=[pop("ph",0.3)]+arcs_anim("w",4,0.7,dur-0.6,0.8)+[show("scr",1.6),show("a1",1.8),show("a2",2.3)]
    card(cid,T,dur,b,an)

def s_throw(cid,T,dur,t2=2.8):
    s=proj(90,300,1.0,0,"p0")
    s+=f'<line id="s1" x1="300" y1="215" x2="300" y2="385" stroke="{OFF}" stroke-width="10"/>'
    s+=f'<g id="g1" opacity="0">'+dimline("d1",90,345,300,345,"3.5 FT",130,335)+txt(300,200,"40 IN",22,GBL,"middle")+'</g>'
    s+=f'<line id="s2" x1="700" y1="70" x2="700" y2="385" stroke="{OFF}" stroke-width="10" opacity="0"/>'
    s+=f'<path id="bm" d="M120 300 L300 220 L300 380 Z" fill="{GBL}" opacity=".25"/>'
    s+=f'<g id="g2" opacity="0">'+dimline("d2",90,415,700,415,"8.4 FT",330,405)+txt(700,58,"200 IN",22,GPL,"middle")+'</g>'
    b,an=panel("THROW DISTANCE",s)
    an+=[pop("p0",0.3),show("g1",0.7),show("s2",t2),f'tl.to("#bm",{{attr:{{d:"M120 300 L700 70 L700 385 Z"}},duration:.9,ease:"power2.inOut"}},{t2})',show("g2",t2+0.5)]
    card(cid,T,dur,b,an)
