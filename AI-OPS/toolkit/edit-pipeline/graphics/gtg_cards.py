import os, shutil, json
FONTS="/root/mock/fonts"; GSAP="/root/sg/gfx/cards/02-updates/assets/gsap.min.js"; OUT="/root/ph/gfx/cards"
INK="#1B2230"; GB="#5D6B82"; GBL="#A9B6C9"; GP="#6C6888"; GPL="#B8B3CF"; OFF="#EEF1F6"; MUT="#AEB7C6"
HS="text-shadow:0 3px 18px rgba(0,0,0,.7),0 1px 2px rgba(0,0,0,.6)"
CSS="""@font-face{font-family:"JBM";src:url(assets/jetbrains-mono-latin-500-normal.woff2);font-weight:500}
@font-face{font-family:"JBM";src:url(assets/jetbrains-mono-latin-700-normal.woff2);font-weight:700}
@font-face{font-family:"JBM";src:url(assets/jetbrains-mono-latin-800-normal.woff2);font-weight:800}
@font-face{font-family:"BC";src:url(assets/barlow-condensed-latin-700-normal.woff2);font-weight:700}
@font-face{font-family:"BC";src:url(assets/barlow-condensed-latin-800-normal.woff2);font-weight:800}
html,body{margin:0;padding:0;width:1920px;height:1080px;overflow:hidden;background:transparent}
#root{position:relative;width:1920px;height:1080px;overflow:hidden}.abs{position:absolute}
.tape{position:absolute;box-shadow:0 6px 16px rgba(0,0,0,.35),inset 0 2px 0 rgba(255,255,255,.2),inset 0 -3px 0 rgba(0,0,0,.2);
clip-path:polygon(0 4%,2% 0,98% 6%,100% 0,100% 96%,97% 100%,3% 94%,0 100%);white-space:nowrap}
.tape span{font-family:JBM;font-weight:800;letter-spacing:.18em;text-shadow:0 2px 0 rgba(0,0,0,.22),0 -1px 0 rgba(255,255,255,.25)}
.bc{font-family:BC;font-weight:800;text-transform:uppercase}.mono{font-family:JBM;font-weight:700;letter-spacing:.14em;text-transform:uppercase}
"""
CARDS=[]
def card(cid,T,dur,body,anim):
    d=f"{OUT}/{cid}"; os.makedirs(d+"/assets",exist_ok=True)
    for f in os.listdir(FONTS): shutil.copy(os.path.join(FONTS,f),d+"/assets/")
    shutil.copy(GSAP,d+"/assets/")
    json.dump({"$schema":"https://hyperframes.heygen.com/schema/hyperframes.json","paths":{"blocks":"compositions","components":"compositions/components","assets":"assets"}},open(d+"/hyperframes.json","w"))
    json.dump({"id":cid,"name":cid},open(d+"/meta.json","w"))
    js=";\n".join(anim+[f'tl.to("#all",{{opacity:0,duration:.35,ease:"power2.in"}},{dur-0.4})'])
    open(d+"/index.html","w").write(f"""<!doctype html><html><head><meta charset="UTF-8"/><script src="assets/gsap.min.js"></script><style>{CSS}</style></head><body>
<div id="root" data-composition-id="card" data-width="1920" data-height="1080" data-start="0" data-duration="{dur}">
<div id="card-clip" class="clip" data-start="0" data-duration="{dur}" data-track-index="1" data-track-kind="graphics" data-layout-allow-overlap><div id="all">{body}</div></div></div>
<script>window.__timelines=window.__timelines||{{}};var tl=gsap.timeline({{paused:true}});{js};window.__timelines["card"]=tl;</script></body></html>""")
    CARDS.append({"id":cid,"T":T,"dur":dur,"full":False})
def tape(id_,x,y,rot,bg,fg,txt,size,pad="12px 26px"):
    return f'<div id="{id_}" class="tape" style="left:{x}px;top:{y}px;transform:rotate({rot}deg);background:{bg};padding:{pad}"><span style="font-size:{size}px;color:{fg}">{txt}</span></div>'
def slap(id_,at,rot): return f'tl.from("#{id_}",{{opacity:0,scale:1.35,rotation:{rot+7},duration:.3,ease:"back.out(2.6)"}},{at})'
def scrim(x,y,w,h): return f'<div class="abs sc" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;background:radial-gradient(ellipse at 50% 50%,rgba(12,16,24,.34),rgba(12,16,24,0) 70%)"></div>'
def brackets(x,y,w,h,c=GBL,s=30):
    out=""
    for k,(xx,yy,a,b,dx,dy) in enumerate([(x,y,"left","top",-14,-14),(x+w-s,y,"right","top",14,-14),(x,y+h-s,"left","bottom",-14,14),(x+w-s,y+h-s,"right","bottom",14,14)]):
        out+=f'<div class="abs br" data-dx="{dx}" data-dy="{dy}" style="left:{xx}px;top:{yy}px;width:{s}px;height:{s}px;border-{a}:3px solid {c};border-{b}:3px solid {c}"></div>'
    return out
BR_ANIM=['document.querySelectorAll(".br").forEach(function(e){tl.from(e,{x:+e.dataset.dx,y:+e.dataset.dy,opacity:0,duration:.35,ease:"power3.out"},0.05)})']

# ---- types ----
def t_title(cid,T,dur,strips):
    body="".join(tape(f"s{i}",*s) for i,s in enumerate(strips))
    card(cid,T,dur,body,[slap(f"s{i}",0.15+i*0.22,s[2]) for i,s in enumerate(strips)])

def t_test(cid,T,dur,num,label,days,x=96,y=86):
    # tape header + stubble ruler 0..8 days with marker
    W=560; ticks="".join(f'<div class="abs" style="left:{i*W/8:.0f}px;top:0;width:3px;height:{22 if i in (3,5,7) else 12}px;background:{GBL}"></div>' for i in range(9))
    labs="".join(f'<div class="abs mono" style="left:{i*W/8-20:.0f}px;top:28px;width:40px;text-align:center;font-size:22px;color:{OFF if i==days else MUT}">{i}{"+" if i==7 else ""}</div>' for i in (3,5,7))
    body=(scrim(x-120,y-60,W+300,300)+tape("tp",x,y,-2,GB,OFF,f"TEST {num:02d}",30,"8px 18px")
      +f'<div id="hd" class="abs bc" style="left:{x}px;top:{y+62}px;font-size:84px;line-height:.95;color:{OFF};{HS}">{label}</div>'
      +f'<div id="rl" class="abs" style="left:{x}px;top:{y+170}px;width:{W}px;height:60px"><div id="ln" class="abs" style="left:0;top:0;width:{W}px;height:3px;background:{GBL}"></div>{ticks}{labs}'
      +f'<div id="mk" class="abs" style="left:{days*W/8-14:.0f}px;top:-30px;width:0;height:0;border-left:14px solid transparent;border-right:14px solid transparent;border-top:22px solid {GPL}"></div></div>'
      +f'<div class="abs mono" id="dl" style="left:{x+W+24}px;top:{y+186}px;font-size:22px;color:{MUT}">DAYS OF STUBBLE</div>')
    card(cid,T,dur,body,[slap("tp",0.1,-2),'tl.from("#hd",{opacity:0,y:18,duration:.4,ease:"power3.out"},0.3)',
        'tl.from("#ln",{scaleX:0,transformOrigin:"0 50%",duration:.5,ease:"power2.out"},0.5)','tl.from("#rl > div:not(#ln)",{opacity:0,duration:.25,stagger:.03},0.7)',
        f'tl.from("#mk",{{x:-{days*W/8:.0f},duration:.9,ease:"power3.out"}},0.9)','tl.from("#dl",{opacity:0,duration:.3},1.0)'])

def t_float(cid,T,dur,kicker,head,sub="",x=96,y=96,size=96,w=900):
    words="".join(f'<span class="w" style="display:inline-block;margin-right:.22em">{t}</span>' for t in head.split())
    body=(scrim(x-140,y-80,w+280,size*1.0+300)+f'<div class="abs" style="left:{x}px;top:{y}px;width:{w}px">'
      f'<div id="k" class="mono" style="font-size:24px;color:{GBL};{HS}"><span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:{GBL};margin-right:12px"></span>{kicker}</div>'
      f'<div id="h" class="bc" style="font-size:{size}px;line-height:.95;color:{OFF};margin-top:10px;{HS}">{words}</div>'
      f'<div id="u" style="height:4px;width:420px;background:linear-gradient(90deg,{GBL},rgba(169,182,201,0));margin:14px 0"></div>'
      +(f'<div id="sb" class="bc" style="font-size:52px;color:{GPL};{HS}">{sub}</div>' if sub else "")+'</div>')
    card(cid,T,dur,body,['tl.from(".sc",{opacity:0,duration:.4},0)','tl.from("#k",{opacity:0,x:-16,duration:.35},0.1)',
        'tl.from("#h .w",{opacity:0,y:26,duration:.4,ease:"power3.out",stagger:.08},0.2)','tl.from("#u",{scaleX:0,transformOrigin:"0 50%",duration:.5},0.6)']
        +(['tl.from("#sb",{opacity:0,y:12,duration:.4},0.8)'] if sub else []))

def t_brackets(cid,T,dur,kicker,num,head,acc,sub,x=96,y=96,w=600,h=300,size=80):
    body=(f'<div id="bg" class="abs" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;background:rgba(14,18,26,.58);backdrop-filter:blur(6px)"></div>'
      +brackets(x-14,y-14,w+28,h+28)+f'<div class="abs" style="left:{x+30}px;top:{y+24}px;width:{w-60}px">'
      f'<div id="k" style="display:flex;justify-content:space-between" class="mono"><span style="font-size:24px;color:{GBL}">{kicker}</span><span style="font-size:24px;color:{MUT}">{num}</span></div>'
      f'<div id="h" class="bc" style="font-size:{size}px;line-height:.95;color:{OFF};margin-top:10px">{head}<br/><span style="color:{GPL}">{acc}</span></div>'
      +(f'<div id="sb" class="mono" style="font-size:24px;color:{MUT};margin-top:12px;letter-spacing:.06em">{sub}</div>' if sub else "")+'</div>')
    card(cid,T,dur,body,['tl.from("#bg",{opacity:0,duration:.35},0)']+BR_ANIM+['tl.from("#k",{opacity:0,duration:.3},0.25)',
        'tl.from("#h",{opacity:0,y:20,duration:.45,ease:"power3.out"},0.35)']+(['tl.from("#sb",{opacity:0,duration:.35},0.8)'] if sub else []))

def t_pills(cid,T,dur,items,x=96,y=96):
    # items: (text, bg, fg, font, size, pad, dx)
    body="";yy=y
    for i,(t,bg,fg,font,size,pad,dx) in enumerate(items):
        body+=f'<div id="p{i}" class="abs" style="left:{x+dx}px;top:{yy}px;background:{bg};color:{fg};border-radius:999px;padding:{pad};font-family:{font};font-weight:800;font-size:{size}px;letter-spacing:.04em;white-space:nowrap;box-shadow:0 10px 28px rgba(0,0,0,.4)">{t}</div>'
        yy+=int(size*1.25)+18
    card(cid,T,dur,body,[f'tl.from("#p{i}",{{opacity:0,scale:.6,x:-30,duration:.4,ease:"back.out(2)"}},{0.1+i*0.25})' for i in range(len(items))])

def t_speclist(cid,T,dur,kicker,right,rows,x=96,y=96,w=760,labw=200,at=None):
    lst="".join(f'''<div class="row" id="r{i}" style="display:flex;align-items:center;margin:12px 0"><span class="mono" style="width:{labw}px;font-size:24px;color:{MUT}">{a}</span>
 <span class="ar" style="position:relative;flex:1;height:3px;background:{GBL};margin:0 16px"><span style="position:absolute;right:-2px;top:-9px;border-left:16px solid {GBL};border-top:10px solid transparent;border-bottom:10px solid transparent"></span><span style="position:absolute;left:0;top:-10px;width:3px;height:23px;background:{GBL}"></span></span>
 <span class="bc" style="font-size:46px;color:{OFF};white-space:nowrap">{b}</span></div>''' for i,(a,b) in enumerate(rows))
    h=90+len(rows)*68
    body=(f'<div id="bg" class="abs" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;background:rgba(14,18,26,.6)"></div>'+brackets(x-14,y-14,w+28,h+28)
      +f'<div class="abs" style="left:{x+30}px;top:{y+22}px;width:{w-60}px"><div id="k" class="mono" style="display:flex;justify-content:space-between;font-size:24px"><span style="color:{GBL}">{kicker}</span><span style="color:{MUT}">{right}</span></div>{lst}</div>')
    at=at or [0.5+i*0.35 for i in range(len(rows))]
    an=['tl.from("#bg",{opacity:0,duration:.35},0)']+BR_ANIM+['tl.from("#k",{opacity:0,duration:.3},0.25)']
    for i,t in enumerate(at):
        an+= [f'tl.from("#r{i}",{{opacity:0,duration:.25}},{t})',f'tl.from("#r{i} .ar",{{scaleX:0,transformOrigin:"0 50%",duration:.45,ease:"power2.out"}},{t})']
    card(cid,T,dur,body,an)

def t_compare(cid,T,dur,rows,x=96,y=90,w=720,cols=("5400","7600"),label="5400 vs 7600",labw=270):
    hdr=f'<div style="display:grid;grid-template-columns:{labw}px 1fr 1fr;gap:10px" class="mono"><span style="font-size:22px;color:{MUT}"></span><span style="font-size:30px;color:{GBL}">{cols[0]}</span><span style="font-size:30px;color:{GPL}">{cols[1]}</span></div>'
    def cell(v,c):
        if v=="Y": return f'<span style="display:inline-block;width:34px;height:34px;border-radius:50%;background:{c}"><svg viewBox="0 0 20 20" width="34" height="34"><path d="M5 10.5l3.2 3.2L15 7" fill="none" stroke="{INK}" stroke-width="2.6" stroke-linecap="round"/></svg></span>'
        if v=="N": return f'<span style="display:inline-block;width:30px;height:3px;background:{MUT};vertical-align:middle"></span>'
        return f'<span class="bc" style="font-size:40px;color:{OFF}">{v}</span>'
    lst="".join(f'<div class="row" id="r{i}" style="display:grid;grid-template-columns:{labw}px 1fr 1fr;gap:10px;align-items:center;padding:10px 0;border-bottom:2px solid rgba(169,182,201,.25)"><span class="mono" style="font-size:24px;color:{MUT}">{a}</span><span>{cell(b,GBL)}</span><span>{cell(c,GPL)}</span></div>' for i,(a,b,c) in enumerate(rows))
    h=120+len(rows)*64
    body=(f'<div id="bg" class="abs" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;background:rgba(14,18,26,.66)"></div>'+brackets(x-14,y-14,w+28,h+28)
      +tape("tp",x+20,y-36,-2,GB,OFF,label,30,"8px 18px")+f'<div class="abs" style="left:{x+30}px;top:{y+34}px;width:{w-60}px">{hdr}{lst}</div>')
    card(cid,T,dur,body,['tl.from("#bg",{opacity:0,duration:.35},0)']+BR_ANIM+[slap("tp",0.2,-2)]+[f'tl.from("#r{i}",{{opacity:0,x:-20,duration:.3}},{0.6+i*0.3})' for i in range(len(rows))])

def t_callouts(cid,T,dur,items):
    # items: dict(tape=(x,y,rot,bg,fg,txt,size), a=(x1,y1,x2,y2,bend), at=sec, sub=(x,y,txt) optional)
    body='<svg class="abs" style="left:0;top:0" width="1920" height="1080">'
    an=[]
    for i,it in enumerate(items):
        x1,y1,x2,y2,bend=it["a"]
        mx,my=(x1+x2)/2,(y1+y2)/2; dx,dy=x2-x1,y2-y1; L=(dx*dx+dy*dy)**.5
        cx,cy=mx-dy/L*bend,my+dx/L*bend
        # arrow head direction from control point to end
        hx,hy=x2-cx,y2-cy; hl=(hx*hx+hy*hy)**.5; ux,uy=hx/hl,hy/hl
        p1=(x2-ux*24-uy*14,y2-uy*24+ux*14); p2=(x2-ux*24+uy*14,y2-uy*24-ux*14)
        st=f'stroke="{OFF}" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round" filter="url(#sh)"'
        body+=f'<path id="ln{i}" d="M{x1} {y1} Q{cx:.0f} {cy:.0f} {x2} {y2}" {st} pathLength="1" stroke-dasharray="1" stroke-dashoffset="0"/>'
        body+=f'<path id="hd{i}" d="M{p1[0]:.0f} {p1[1]:.0f} L{x2} {y2} L{p2[0]:.0f} {p2[1]:.0f}" {st}/>'
        body+=f'<circle id="rg{i}" cx="{x2}" cy="{y2}" r="34" stroke="{GBL}" stroke-width="3" fill="none" opacity="0"/>'
        t=it["at"]
        an+=[slap(f"t{i}",t,it["tape"][2]),f'tl.fromTo("#ln{i}",{{attr:{{"stroke-dashoffset":1}}}},{{attr:{{"stroke-dashoffset":0}},duration:.45,ease:"power2.inOut"}},{t+0.25})',
             f'tl.from("#hd{i}",{{opacity:0,duration:.1}},{t+0.65})',
             f'tl.fromTo("#rg{i}",{{opacity:.9,attr:{{r:10}}}},{{opacity:0,attr:{{r:46}},duration:.7,ease:"power2.out"}},{t+0.7})',
             f'tl.fromTo("#rg{i}",{{opacity:.7,attr:{{r:10}}}},{{opacity:0,attr:{{r:46}},duration:.7,ease:"power2.out"}},{t+1.5})']
        if "sub" in it:
            an.append(f'tl.from("#sb{i}",{{opacity:0,y:10,duration:.35}},{t+0.5})')
    body+='<defs><filter id="sh" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#000" flood-opacity=".6"/></filter></defs></svg>'
    for i,it in enumerate(items):
        body+=tape(f"t{i}",*it["tape"])
        if "sub" in it:
            sx,sy,stxt=it["sub"]; body+=f'<div id="sb{i}" class="abs mono" style="left:{sx}px;top:{sy}px;font-size:24px;color:{OFF};background:rgba(14,18,26,.62);padding:6px 12px;white-space:nowrap">{stxt}</div>'
    card(cid,T,dur,body,an)
