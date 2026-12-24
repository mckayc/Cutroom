# cut_ranges.py <dir> '<json [[cut2_start,cut2_end],...]>' : remove ranges given in cut2.wav time (from the CURRENT keep2.json)
import json,sys,wave,numpy as np
D=sys.argv[1]; R=json.loads(sys.argv[2]); K=json.load(open(D+'/keep2.json'))
w=wave.open(D+'/rv.wav');a=np.frombuffer(w.readframes(w.getnframes()),np.int16); af=a.astype(np.float32)/32768;n=len(af)//160
db=20*np.log10(np.sqrt((af[:n*160].reshape(n,160)**2).mean(1))+1e-9)
cum=[];t=0
for s,e,_ in K: cum.append((t,t+e-s,s)); t+=e-s
def src(tc):
    for a0,b0,s in cum:
        if a0-0.02<=tc<=b0+0.02: return s+min(max(tc-a0,0),b0-a0)
def dip(ts):
    i=int(ts*100); lo,hi=max(0,i-10),min(n-1,i+10); return (lo+int(np.argmin(db[lo:hi])))/100
cuts=[(dip(src(x)),dip(src(y))) for x,y in R]
new=[]
for s,e,_ in K:
    segs=[[s,e]]
    for c0,c1 in cuts:
        nx=[]
        for x,y in segs:
            if c1<=x or c0>=y: nx.append([x,y])
            else:
                if c0>x+0.05: nx.append([x,c0])
                if c1<y-0.05: nx.append([c1,y])
        segs=nx
    new+=[[round(x,2),round(y,2),''] for x,y in segs if y-x>0.12]
json.dump(new,open(D+'/keep2.json','w'))
o=wave.open(D+'/cut2.wav','wb');o.setnchannels(1);o.setsampwidth(2);o.setframerate(16000);o.writeframes(np.concatenate([a[int(s*16000):int(e*16000)] for s,e,_ in new]).tobytes());o.close()
print(cuts)
