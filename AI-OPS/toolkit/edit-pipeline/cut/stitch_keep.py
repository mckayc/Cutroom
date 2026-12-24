# stitch_keep.py <dir>: keep.json + rv.wav -> cut.wav
import json,sys,wave,numpy as np
D=sys.argv[1];K=json.load(open(D+'/keep.json'))
w=wave.open(D+'/rv.wav');a=np.frombuffer(w.readframes(w.getnframes()),np.int16)
out=np.concatenate([a[int(s*16000):int(e*16000)] for s,e,_ in K])
o=wave.open(D+'/cut.wav','wb');o.setnchannels(1);o.setsampwidth(2);o.setframerate(16000);o.writeframes(out.tobytes());o.close()
print(len(out)/16000)
