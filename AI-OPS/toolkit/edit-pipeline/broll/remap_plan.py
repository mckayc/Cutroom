# remap_plan.py <video dir> : maps plan/final.json (built on keep.json timeline) onto the keep2.json timeline -> plan/final2.json
import json,sys,os
V=sys.argv[1]; W=V+'/Delete/_claude'
K1=json.load(open(W+'/keep.json')); K2=json.load(open(W+'/keep2.json')); F=json.load(open(W+'/plan/final.json'))
def cum(K):
    r=[];t=0
    for s,e,_ in K: r.append((t,t+e-s,s,e)); t+=e-s
    return r,t
C1,_=cum(K1); C2,end2=cum(K2)
def old2src(t):
    for a,b,s,e in C1:
        if a<=t<=b: return s+(t-a)
    return C1[-1][3]
def src2new(x,side):
    for a,b,s,e in C2:
        if s<=x<=e: return a+(x-s)
    if side=='a':
        for a,b,s,e in C2:
            if s>x: return a
        return end2
    best=0
    for a,b,s,e in C2:
        if e<x: best=b
    return best
cuts=[a for a,b,s,e in C2]+[end2]
items=[]
for x in F['items']:
    a=src2new(old2src(x['a']),'a'); b=src2new(old2src(x['b']),'b')
    if b-a<1.0: continue
    y=dict(x); y['a']=a; y['b']=b; y['src0']=x['src']
    c=[k for k in cuts if a<=k<=a+0.7]
    if c: y['src']+=c[0]-a; y['a']=c[0]
    items.append(y)
for i,y in enumerate(items):
    nxt=items[i+1]['a'] if i+1<len(items) else end2
    c=[k for k in cuts if y['b']<=k<=y['b']+1.0 and k<=nxt]
    if c: y['b']=c[0]
    if 0<nxt-y['b']<1.2: y['b']=nxt
    y['b']=min(y['b'],nxt)
    y['a'],y['b']=round(y['a'],3),round(y['b'],3)
items=[y for y in items if y['b']-y['a']>=0.8]
json.dump(dict(names=F['names'],items=items,map={'old2new':None},end=end2),open(W+'/plan/final2.json','w'),indent=0)
def oldtl2new(t): return round(src2new(old2src(t),'a'),3)
json.dump({'fn':'ok'},open(W+'/plan/remap_ok.json','w'))
cov=sum(y['b']-y['a'] for y in items)
print(os.path.basename(V),'items',len(F['items']),'->',len(items),'len',round(end2,1),'coverage',f'{100*cov/end2:.0f}%')
if len(sys.argv)>2:
    print(json.dumps([oldtl2new(float(t)) for t in sys.argv[2:]]))
