import time,sys,json,os
import torch
import sys as _s; from pathlib import Path as _P; _s.path.insert(0,str(_P(__file__).resolve().parents[2]/'scripts'))
from whisper_cuda import register_cuda_dlls; register_cuda_dlls()
from faster_whisper import WhisperModel
A=sys.argv[1]; OUT=sys.argv[2]
import wave,numpy as np
w=wave.open(A); AUD=np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(np.float32)/32768.0
res={"cuda":torch.cuda.is_available(),"gpu":torch.cuda.get_device_name(0) if torch.cuda.is_available() else None}
for name,ct in [("base.en","float16"),("large-v3-turbo","float16")]:
    t=time.time(); m=WhisperModel(name,device="cuda",compute_type=ct); tl=time.time()-t
    t=time.time(); segs,info=m.transcribe(AUD,beam_size=5,word_timestamps=True,language="en")
    segs=list(segs); tt=time.time()-t
    txt=" ".join(s.text.strip() for s in segs)
    res[name]={"load_s":round(tl,1),"transcribe_s":round(tt,1),"audio_s":round(info.duration,1),"words":sum(len(s.words or []) for s in segs)}
    open(os.path.join(OUT,"whisper_%s.txt"%name),"w",encoding="utf-8").write("\n".join("[%.2f-%.2f] %s"%(s.start,s.end,s.text.strip()) for s in segs))
    del m; torch.cuda.empty_cache()
json.dump(res,open(os.path.join(OUT,"whisper_results.json"),"w"),indent=1); print(res)
