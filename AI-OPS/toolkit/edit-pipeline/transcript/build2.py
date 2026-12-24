import json,subprocess,sys
n=sys.argv[1]; cfg=json.loads(sys.argv[2])
d=f'/root/wt/{n}'
P=json.load(open(f'{d}/pieces.json')); drop=set(json.load(open(f'{d}/drop.json')))
drop-=set(cfg.get('undrop',[])); drop|=set(cfg.get('drop',[]))
OV={int(k):v for k,v in cfg.get('ov',{}).items()}; prot=cfg.get('protect',[])
K=[]
for i,(x,y,c,t) in enumerate(P):
    if i in drop: continue
    if i in OV:
        s,e=OV[i]; x=s if s is not None else x; y=e if e is not None else y
    if K and abs(K[-1][1]-x)<0.01 and K[-1][2]==c: K[-1][1]=y
    else: K.append([x,y,c])
for a,b in prot:  # merge everything inside protected spans
    K=[k for k in K if not (k[0]>=a and k[1]<=b)]+[[a,b,-1]]
K.sort()
o=subprocess.run(['ffmpeg','-hide_banner','-i',f'{d}/rv.wav','-af','silencedetect=n=-40dB:d=0.25','-f','null','-'],capture_output=True,text=True).stderr
Q=[];cur=None
for l in o.split('\n'):
    if 'silence_start' in l: cur=float(l.split('silence_start: ')[1])
    if 'silence_end' in l: Q.append((cur,float(l.split('silence_end: ')[1].split()[0])))
K2=[]
for s,e,c in K:
    segs=[[s,e]]
    if c!=-1:
        for a,b in Q:
            last=segs[-1]
            if b-a>=0.3 and a>last[0]+0.15 and b<last[1]-0.15:
                le=last[1]; last[1]=round(a+0.1,3); segs.append([round(b-0.1,3),le])
    K2+=segs
json.dump(K2,open(f'{d}/keep.json','w'))
print(n,len(K2),round(sum(b-a for a,b in K2),1))
