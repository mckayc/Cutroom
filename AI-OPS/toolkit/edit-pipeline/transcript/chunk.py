import json,subprocess,os,sys
name=sys.argv[1]; dur=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',name+'.wav']))
out=subprocess.run(['ffmpeg','-hide_banner','-i',name+'.wav','-af','silencedetect=n=-38dB:d=0.5','-f','null','-'],capture_output=True,text=True).stderr
S=[];cur=None
for l in out.split('\n'):
    if 'silence_start' in l: cur=float(l.split('silence_start: ')[1])
    if 'silence_end' in l: S.append((cur or 0,float(l.split('silence_end: ')[1].split()[0]))); cur=None
if cur is not None: S.append((cur,dur))
ch=[];prev=0.0
for s,e in S:
    if s-prev>0.15: ch.append([prev,s])
    prev=e
if dur-prev>0.15: ch.append([prev,dur])
json.dump(ch,open(name+'_chunks.json','w'))
os.makedirs(name+'_seg',exist_ok=True)
for i,(a,b) in enumerate(ch):
    subprocess.run(['ffmpeg','-v','error','-y','-ss',str(max(0,a-0.1)),'-to',str(b+0.1),'-i',name+'.wav','-af','apad=pad_dur=0.6',f'{name}_seg/{i:03d}.wav'])
o=subprocess.run(['ffmpeg','-hide_banner','-i',name+'.wav','-af','silencedetect=n=-40dB:d=0.12','-f','null','-'],capture_output=True,text=True).stderr
open(name+'_micro.txt','w').write("\n".join(l.split('] ')[1] for l in o.split('\n') if 'silence_' in l and '] ' in l))
print(name,len(ch),round(sum(b-a for a,b in ch),1),round(dur,1))
