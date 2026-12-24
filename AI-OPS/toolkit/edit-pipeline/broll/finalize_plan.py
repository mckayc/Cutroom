# finalize_plan.py <video dir (2026-.. - X)> : Delete/_claude/plan/plan.json + Delete/_claude/cum.json -> plan/final.json
# snaps to V1 cuts, merges short face gaps, picks the calmest corner for the name tag
import json,sys,subprocess,os
import numpy as np
V=sys.argv[1]; W=V+'/Delete/_claude'
P=json.load(open(W+'/plan/plan.json')); cum=json.load(open(W+'/cum.json'))
st=cum[0][2]; cuts=sorted(set([(r-st)/30 for s,e,r in cum]+[ (cum[-1][2]-st)/30+(cum[-1][1]-cum[-1][0]) ]))
end_tl=cuts[-1]
pl=sorted(P['plan'])
for i,c in enumerate(pl):
    a,b=c[0],c[1]; prevb=pl[i-1][1] if i else 0
    back=[x for x in cuts if a-1.5<=x<=a and x>=prevb]
    if back: c[3]=max(0,c[3]-(a-back[-1])); c[0]=back[-1]
    nexta=pl[i+1][0] if i+1<len(pl) else end_tl
    fw=[x for x in cuts if b<=x<=b+1.5 and x<=nexta]
    if fw: c[1]=fw[0]
for i in range(len(pl)-1):
    if 0<pl[i+1][0]-pl[i][1]<1.5: pl[i][1]=pl[i+1][0]
    if pl[i][1]>pl[i+1][0]: pl[i][1]=pl[i+1][0]
root=os.path.dirname(V)
def corner(path,t,prev):
    try:
        raw=subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',path,'-frames:v','1','-vf','scale=192:108,format=gray','-f','rawvideo','-'],capture_output=True,timeout=60).stdout
        a=np.frombuffer(raw,np.uint8).reshape(108,192).astype(float)
    except Exception: return 'tl'
    boxes={'tl':a[4:16,6:70],'tr':a[4:16,122:186],'bl':a[88:102,6:70],'br':a[88:102,122:186]}
    sc={k:v.std()+0.15*abs(v.mean()-128)*0 for k,v in boxes.items()}
    if prev in sc: sc[prev]+=4
    return min(sc,key=sc.get)
out=[];prev=None
for a,b,k,s in pl:
    path,prod,kind=P['src'][k]; full=V+'/'+path.replace('\\','/')
    cn=corner(full,s+(b-a)/2,prev)
    if kind=='foot' and cn in('bl','br'): cn='tl' if prev!='tl' else 'tr'
    prev=cn
    out.append(dict(a=round(a,3),b=round(b,3),key=k,src=round(s,3),path=path,prod=prod,kind=kind,corner=cn))
json.dump(dict(names=P['names'],items=out),open(W+'/plan/final.json','w'),indent=0)
cov=sum(x['b']-x['a'] for x in out); print('clips',len(out),'coverage',round(cov,1),'of',round(end_tl,1),f'{100*cov/end_tl:.0f}%')
from collections import Counter; print(Counter(x['corner'] for x in out), Counter(x['prod'] for x in out))
