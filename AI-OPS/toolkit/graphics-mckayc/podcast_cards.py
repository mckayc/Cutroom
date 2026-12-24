import sys,json; sys.path.insert(0,'/root/ir/gfx')
import gen
from gen import Card,E,words,TERRA,TERRA_D
gen.OUT='/root/rb/gfx/projects'
def qcard(cid,dur,q,acc=()):
    c=Card(cid,dur)
    c.add(f'<div style="position:absolute;left:0;right:0;top:56px;display:flex;justify-content:center">'
          f'<div class="panel" id="p" style="position:relative;padding:22px 40px 26px 52px;max-width:1500px">'
          f'<div class="bar" id="br" style="top:18px;bottom:18px"></div>'
          f'<div class="big" id="h" style="font-size:64px">{words(q,acc)}</div></div></div>')
    c.a('tl.from("#p",{opacity:0,y:-40,duration:.4,ease:"power3.out"},0)')
    c.a('tl.from("#br",{scaleY:0,duration:.4,ease:"power3.out"},.1)')
    c.a('tl.from("#h .w",{opacity:0,y:16,duration:.35,ease:"power3.out",stagger:.05},.12)')
    c.a(f'tl.to("#p",{{scale:1.02,duration:{dur-0.8},ease:"sine.inOut"}},.5)')
    c.a(f'tl.to("#p",{{opacity:0,y:-20,duration:.25,ease:"power2.in"}},{dur-.28})')
    return gen.write(c,'mov')
if __name__=='__main__':
    spec=json.load(open(sys.argv[1]))
    print([qcard(s['id'],s['dur'],s['q'],tuple((tuple(a[0]),a[1]) for a in s.get('acc',[]))) for s in spec])

def scard(cid,dur,kick,q,acc=()):
    c=Card(cid,dur)
    c.add(f'<div style="position:absolute;left:0;right:0;top:48px;display:flex;justify-content:center">'
          f'<div class="panel" id="p" style="position:relative;padding:16px 40px 24px 52px;max-width:1500px;text-align:center">'
          f'<div class="bar" id="br" style="top:16px;bottom:16px"></div>'
          f'<div id="k" style="font-family:InterB;font-weight:700;font-size:22px;letter-spacing:.18em;color:{TERRA_D};margin-bottom:4px">{kick}</div>'
          f'<div class="big" id="h" style="font-size:56px">{words(q,acc)}</div></div></div>')
    c.a('tl.from("#p",{opacity:0,y:-40,duration:.4,ease:"power3.out"},0)')
    c.a('tl.from("#br",{scaleY:0,duration:.4,ease:"power3.out"},.1)')
    c.a('tl.from("#k",{opacity:0,x:-12,duration:.3},.15)')
    c.a('tl.from("#h .w",{opacity:0,y:16,duration:.35,ease:"power3.out",stagger:.05},.25)')
    c.a(f'tl.to("#p",{{opacity:0,y:-20,duration:.3,ease:"power2.in"}},{dur-.32})')
    return gen.write(c,'mov')
