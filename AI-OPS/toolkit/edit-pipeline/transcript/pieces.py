import json,subprocess,re,os
ch=json.load(open('rv_chunks.json'))
T={}
for l in open('rv_segtxt.txt'):
    i,t=l.rstrip('\n').split('|',1); T[int(i)]=t.strip()
def junk(t):
    s=re.sub(r'\[.*?\]|\(.*?\)|\*.*?\*','',t).strip().lower()
    return s in ('','and dry.','and dry','form.') or len(s.split())<2 and s.endswith('dry.')
speech=[i for i in range(len(ch)) if not junk(T[i])]
o=subprocess.run(['ffmpeg','-hide_banner','-i','rv.wav','-af','silencedetect=n=-42dB:d=0.08','-f','null','-'],capture_output=True,text=True).stderr
S=[];cur=None
for l in o.split('\n'):
    if 'silence_start' in l: cur=float(l.split('silence_start: ')[1])
    if 'silence_end' in l: S.append((cur,float(l.split('silence_end: ')[1].split()[0])))
P=[]
for i in speech:
    a,b=ch[i]; a0=max(0,a-0.1); b0=b+0.22
    cuts=[(s+e)/2 for s,e in S if a0+0.2<(s+e)/2<b0-0.2]
    pts=[a0]+cuts+[b0]
    for x,y in zip(pts,pts[1:]):
        if y-x>0.12: P.append([round(x,3),round(y,3),i])
os.makedirs('pc',exist_ok=True)
out=[]
for n,(x,y,i) in enumerate(P):
    subprocess.run(['ffmpeg','-v','error','-y','-ss',str(x),'-to',str(y),'-i','rv.wav','-af','apad=pad_dur=0.7','pc/p.wav'])
    t=subprocess.run(['/root/whisper.cpp/build/bin/whisper-cli','-m','/root/models/ggml-base.en.bin','-t','2','-nt','-np','-f','pc/p.wav'],capture_output=True,text=True).stdout.replace('\n',' ').strip()
    out.append([x,y,i,t])
    if n%20==0: json.dump(out,open('pieces.json','w'))
json.dump(out,open('pieces.json','w'))
open('PDONE','w').write('1')
