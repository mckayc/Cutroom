# fix_doubles.py <dir>: reads keep2.json + cut2.json (transcript of cut2.wav), removes the first copy of
# immediately repeated words/phrases ("but not but not", "and and"), snapping to energy dips. Rewrites keep2.json + cut2.wav.
import json,sys,re,wave
import numpy as np
D=sys.argv[1]; K=json.load(open(D+'/keep2.json')); J=json.load(open(D+'/cut2.json'))
OK={'much','very','so','really'}  # intentional repeats when single word
w=wave.open(D+'/rv.wav');a=np.frombuffer(w.readframes(w.getnframes()),np.int16)
af=a.astype(np.float32)/32768; hop=160;n=len(af)//hop
db=20*np.log10(np.sqrt((af[:n*hop].reshape(n,hop)**2).mean(1))+1e-9); dbs=np.convolve(db,np.ones(3)/3,'same')
cum=[];t=0
for s,e,_ in K: cum.append((t,t+e-s,s)); t+=e-s
def src(tc):
    for a0,b0,s in cum:
        if a0<=tc<=b0: return s+(tc-a0)
    return None
def dip(ts):
    i=int(ts*100); lo,hi=max(0,i-12),min(n-1,i+12); return (lo+int(np.argmin(dbs[lo:hi])))/100
W=[(x['word'].strip(),x['start'],x['end']) for s in J['segments'] for x in s['words']]
T=[re.sub(r"[^a-z0-9']","",x[0].lower()) for x in W]
cuts=[];i=0
while i<len(T)-1:
    hit=0
    for m in (4,3,2,1):
        if i+2*m<=len(T) and T[i:i+m]==T[i+m:i+2*m] and all(T[i:i+m]) and not (m==1 and T[i] in OK):
            hit=m;break
    if hit:
        a0,b0=src(W[i][1]),src(W[i+hit][1])
        if a0 is not None and b0 is not None and 0<b0-a0<3:
            cuts.append((dip(a0),dip(b0),' '.join(x[0] for x in W[i:i+2*hit])))
        i+=2*hit
    else: i+=1
# subtract
new=[]
for s,e,_ in K:
    segs=[[s,e]]
    for c0,c1,_ in cuts:
        nxt=[]
        for x,y in segs:
            if c1<=x or c0>=y: nxt.append([x,y])
            else:
                if c0>x+0.05: nxt.append([x,c0])
                if c1<y-0.05: nxt.append([c1,y])
        segs=nxt
    new+=[[round(x,2),round(y,2),''] for x,y in segs if y-x>0.12]
json.dump(new,open(D+'/keep2.json','w'))
out=np.concatenate([a[int(s*16000):int(e*16000)] for s,e,_ in new])
o=wave.open(D+'/cut2.wav','wb');o.setnchannels(1);o.setsampwidth(2);o.setframerate(16000);o.writeframes(out.tobytes());o.close()
print(len(cuts),'fixed:',' | '.join(c[2] for c in cuts))
