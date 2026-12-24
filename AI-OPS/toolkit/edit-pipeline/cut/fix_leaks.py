# fix_leaks.py <dir>: compares transcript of cut2.wav (cut2.json) with the intended text (cut.json = transcript of the word-level cut)
# and removes words that leaked in at joins (extra words / repeats), snapping to energy dips. Rewrites keep2.json + cut2.wav.
import json,sys,re,wave,difflib
import numpy as np
D=sys.argv[1]; K=json.load(open(D+'/keep2.json'))
tok=lambda x:re.sub(r"[^a-z0-9']","",x.lower())
def words(p): J=json.load(open(p)); return [(x['word'].strip(),x['start'],x['end']) for s in J['segments'] for x in s['words'] if tok(x['word'])]
A=words(D+'/cut.json'); B=words(D+'/cut2.json')
ta=[tok(x[0]) for x in A]; tb=[tok(x[0]) for x in B]
w=wave.open(D+'/rv.wav');a=np.frombuffer(w.readframes(w.getnframes()),np.int16)
af=a.astype(np.float32)/32768; hop=160;n=len(af)//hop
db=20*np.log10(np.sqrt((af[:n*hop].reshape(n,hop)**2).mean(1))+1e-9); dbs=np.convolve(db,np.ones(3)/3,'same')
cum=[];t=0
for s,e,_ in K: cum.append((t,t+e-s,s)); t+=e-s
def src(tc):
    best=None
    for a0,b0,s in cum:
        if a0-0.02<=tc<=b0+0.02: return s+min(max(tc-a0,0),b0-a0)
    return None
def dip(ts):
    i=int(ts*100); lo,hi=max(0,i-10),min(n-1,i+10); return (lo+int(np.argmin(dbs[lo:hi])))/100
cuts=[]
for op,i1,i2,j1,j2 in difflib.SequenceMatcher(None,ta,tb,autojunk=False).get_opcodes():
    if (op=='insert' and 0<j2-j1<=14):
        s0=B[j1][1]-0.03; e0=B[j2][1] if j2<len(B) else B[j2-1][2]
        a0,b0=src(s0),src(e0)
        if a0 is None or b0 is None or b0<=a0: continue
        cuts.append((dip(a0),dip(b0),' '.join(x[0] for x in B[j1:j2])))
K1=json.load(open(D+'/keep.json')); cum1=[];t=0
for s,e,_ in K1: cum1.append((t,t+e-s,s)); t+=e-s
def src1(tc):
    for a0,b0,s in cum1:
        if a0-0.02<=tc<=b0+0.02: return s+min(max(tc-a0,0),b0-a0)
adds=[]
for op,i1,i2,j1,j2 in difflib.SequenceMatcher(None,ta,tb,autojunk=False).get_opcodes():
    if op=='delete' and i2-i1<=4:
        a0,b0=src1(A[i1][1]-0.05),src1(A[i2-1][2]+0.05)
        if a0 is not None and b0 is not None and 0<b0-a0<3: adds.append([a0,b0])
K=sorted(K+[[x,y,''] for x,y in adds]); M=[]
for s,e,_ in K:
    if M and s<=M[-1][1]+0.05: M[-1][1]=max(M[-1][1],e)
    else: M.append([s,e,''])
K=M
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
miss=[' '.join(ta[i1:i2]) for op,i1,i2,j1,j2 in difflib.SequenceMatcher(None,ta,tb,autojunk=False).get_opcodes() if op=='delete']
print(len(adds),'restored;',len(cuts),'removed:',' | '.join(c[2] for c in cuts)); print('  missing vs intended:',' | '.join(miss)[:600])
