# transcribe.py <audio.wav|video> [<more files>...] --out <dir> [--prompt "brand words"] [--model large-v3-turbo]
# GPU faster-whisper. Writes <name>.json (segments + words, seconds) and <name>.txt ([start-end] text) per input.
import sys,os,json,time,subprocess,argparse
import torch,numpy as np
import sys as _s; from pathlib import Path as _P; _s.path.insert(0,str(_P(__file__).resolve().parents[2]/'scripts'))
from whisper_cuda import register_cuda_dlls; register_cuda_dlls()
from faster_whisper import WhisperModel
ap=argparse.ArgumentParser(); ap.add_argument('files',nargs='+'); ap.add_argument('--out',required=True)
ap.add_argument('--prompt',default=None); ap.add_argument('--model',default='large-v3-turbo')
a=ap.parse_args(); os.makedirs(a.out,exist_ok=True)
def load(f):
    raw=subprocess.run(['ffmpeg','-v','error','-i',f,'-vn','-ac','1','-ar','16000','-f','s16le','-'],capture_output=True,creationflags=0x08000000).stdout
    return np.frombuffer(raw,np.int16).astype(np.float32)/32768.0
m=WhisperModel(a.model,device='cuda',compute_type='float16')
for f in a.files:
    t=time.time(); aud=load(f)
    segs,info=m.transcribe(aud,beam_size=5,word_timestamps=True,language='en',initial_prompt=a.prompt,vad_filter=False)
    S=[{'start':round(s.start,3),'end':round(s.end,3),'text':s.text.strip(),'words':[{'start':round(w.start,3),'end':round(w.end,3),'word':w.word.strip(),'p':round(w.probability,3)} for w in (s.words or [])]} for s in segs]
    b=os.path.join(a.out,os.path.splitext(os.path.basename(f))[0])
    json.dump({'file':f,'duration':info.duration,'model':a.model,'segments':S},open(b+'.json','w',encoding='utf-8'),indent=0)
    open(b+'.txt','w',encoding='utf-8').write('\n'.join('[%.2f-%.2f] %s'%(s['start'],s['end'],s['text']) for s in S))
    print('done',f,round(info.duration,1),'s audio in',round(time.time()-t,1),'s',flush=True)
