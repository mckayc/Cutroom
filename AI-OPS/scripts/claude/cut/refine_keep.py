# refine_keep.py <dir> : keep.json (word-timing based) -> keep2.json snapped to real audio:
#  - boundaries moved to the quietest point within +-0.45 s (never inside a word if a gap exists)
#  - pauses >= 0.30 s inside kept segments removed (0.10 s head / 0.14 s tail kept)
import json,sys,wave
import numpy as np
D=sys.argv[1]
w=wave.open(D+'/rv.wav');a=np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(np.float32)/32768
hop=160;n=len(a)//hop;db=20*np.log10(np.sqrt((a[:n*hop].reshape(n,hop)**2).mean(1))+1e-9)
sp=db>-45
def sm(x,k=3): return np.convolve(x,np.ones(k)/k,'same')
dbs=sm(db)
K=json.load(open(D+'/keep.json'))
def snap(t,kind):
    i=int(round(t*100))
    if not sp[max(0,i-2):i+3].any(): return t
    lo,hi=(i-22,i+8) if kind=='s' else (i-8,i+22)
    lo,hi=max(0,lo),min(n-1,hi)
    cand=[j for j in range(lo,hi) if not sp[j]]
    if cand: return min(cand,key=lambda j:abs(j-i))/100
    return (lo+int(np.argmin(dbs[lo:hi])))/100
segs=[]
for s,e,t in K:
    s2,e2=snap(s,'s'),snap(e,'e')
    if e2-s2<0.15: continue
    segs.append([s2,e2])
# split on internal pauses and tighten heads/tails
out=[]
for s,e in segs:
    i0,i1=int(s*100),int(e*100); m=sp[i0:i1]
    # islands of speech (merge gaps < 0.30 s)
    isl=[];st=None;last=None
    for k,v in enumerate(m):
        if v:
            if st is None: st=k
            elif k-last>30: isl.append((st,last)); st=k
            last=k
    if st is not None: isl.append((st,last))
    isl=[(x,y) for x,y in isl if y-x>=6 or (y-x>=3 and len(isl)==1)]
    for x,y in isl:
        a0=i0+x; b0=i0+y+1
        h=0
        while h<10 and a0-h-1>=0 and not sp[a0-h-1]: h+=1
        t=0
        while t<14 and b0+t<n and not sp[b0+t]: t+=1
        out.append([round((a0-h)/100,2),round((b0+t)/100,2)])
out.sort()
fin=[]
for s,e in out:
    if fin and s<fin[-1][1]: fin[-1][1]=max(fin[-1][1],e)
    else: fin.append([s,e])
json.dump([[s,e,''] for s,e in fin],open(D+'/keep2.json','w'))
# metrics
inside=0;pau=0
for s,e in fin:
    if sp[max(0,int(s*100)-2):int(s*100)+3].any(): inside+=1
    if sp[int(e*100)-3:int(e*100)+2].any(): inside+=1
print('old',len(K),round(sum(e-s for s,e,_ in K),1),'new',len(fin),round(sum(e-s for s,e in fin),1),'boundaries in speech',inside)
aa=np.frombuffer(wave.open(D+'/rv.wav').readframes(10**9),np.int16)
o=wave.open(D+'/cut2.wav','wb');o.setnchannels(1);o.setsampwidth(2);o.setframerate(16000)
o.writeframes(np.concatenate([aa[int(s*16000):int(e*16000)] for s,e in fin]).tobytes());o.close()
