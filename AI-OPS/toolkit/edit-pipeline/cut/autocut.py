# autocut.py <dir with Review.json + rv.wav> [overrides.json]
# overrides: {"drop":[[s,e],...], "keep":[[s,e],...] (force keep words in range), "nodedupe":[[s,e]]}
# writes keep.json (source seconds), cut.txt (kept text with source times), dropped.txt
import json,sys,re,wave
import numpy as np
D=sys.argv[1]; O=json.load(open(sys.argv[2])) if len(sys.argv)>2 else {}
J=json.load(open(D+'/Review.json'))
w=wave.open(D+'/rv.wav'); a=np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(np.float32)/32768
hop=160; n=len(a)//hop; rms=np.sqrt((a[:n*hop].reshape(n,hop)**2).mean(1)+1e-12); db=20*np.log10(rms)
floor=np.percentile(db,10); thr=max(floor+12,-48)
sp=db>thr
W=[]
for s in J['segments']:
    for x in s['words']: W.append(dict(s=x['start'],e=x['end'],w=x['word'].strip(),p=x['p']))
def inr(t,R): return any(r[0]<=t<=r[1] for r in R)
def tok(x): return re.sub(r"[^a-z0-9']","",x.lower())
# hallucination filter
for x in W:
    i0,i1=max(0,int(x['s']*100)-20),max(int(x['e']*100),int(x['s']*100)+1)+20
    frac=sp[i0:i1].mean() if i1<=n else 0
    x['drop']= (frac<0.15) or (tok(x['w']) in ('you',) and x['p']<0.6 and frac<0.4)
    x['why']='silent' if x['drop'] else ''
    if inr(x['s'],O.get('drop',[])): x['drop']=True; x['why']='manual'
    if inr(x['s'],O.get('keep',[])): x['drop']=False; x['why']=''
K=[x for x in W if not x['drop']]
# restart dedupe: repeated n-gram (later copy wins)
changed=True
while changed:
    changed=False; T=[tok(x['w']) for x in K]
    for i in range(len(K)):
        if inr(K[i]['s'],O.get('nodedupe',[])) or inr(K[i]['s'],O.get('keep',[])): continue
        hit=None
        for m in range(6,1,-1):
            if i+m>len(K): continue
            g=T[i:i+m]
            if '' in g: continue
            for j in range(i+1,min(i+15,len(K)-m+1)):
                if T[j:j+m]==g:
                    gap=K[j]['s']-K[j-1]['e']
                    if (m>=3 and gap>0.15) or (m>=4) or (m==2 and j==i+2) or (m==2 and gap>0.5 and T[i] not in ('the','a','and','one','in','of')):
                        hit=j;break
            if hit: break
        if hit:
            for x in K[i:hit]:
                if not inr(x['s'],O.get('keep',[])): x['drop']=True; x['why']='restart'
            K2=[x for x in K if not x['drop']]
            if len(K2)<len(K): K=K2; changed=True; break
# build segments
segs=[]
for x in K:
    if segs and x['s']-segs[-1][1]<0.45: segs[-1][1]=x['e']; segs[-1][2].append(x['w'])
    else: segs.append([x['s'],x['e'],[x['w']]])
segs=[g for g in segs if not (len(g[2])<=2 and g[1]-g[0]<1.5 and not inr(g[0],O.get('keep',[])))]
out=[]
for k,(s,e,ws) in enumerate(segs):
    s2=max(s-0.12, segs[k-1][1]+0.05 if k else 0); e2=min(e+0.22, segs[k+1][0]-0.05 if k+1<len(segs) else e+0.22)
    out.append([round(s2,2),round(e2,2),' '.join(ws)])
for x in O.get('force',[]): out.append([x[0],x[1],'[forced]'])
out.sort()
json.dump(out,open(D+'/keep.json','w'),indent=0)
tot=sum(e-s for s,e,_ in out); t=0
with open(D+'/cut.txt','w') as f:
    for s,e,txt in out: f.write(f"{t:7.1f} | {s:7.2f}-{e:7.2f} | {txt}\n"); t+=e-s
with open(D+'/dropped.txt','w') as f:
    for x in W:
        if x['drop'] and x['why']!='silent': f.write(f"{x['s']:7.2f} {x['why']} {x['w']}\n")
print('segments',len(out),'kept',round(tot,1),'of',round(len(a)/16000,1),'thr',round(thr,1))
