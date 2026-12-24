import subprocess,numpy as np,json,sys
# clips: [timeline_start, timeline_end, source_start_frame, file]
clips=json.loads(sys.argv[1]); out=[]
for ts,te,ss,f in clips:
    a=ss/30; d=(te-ts)/30
    r=subprocess.run(["ffmpeg","-nostdin","-v","error","-ss",f"{a:.3f}","-t",f"{d:.3f}","-i",f,"-vf","fps=10,scale=160:90,format=gray","-f","rawvideo","-"],capture_output=True).stdout
    fr=np.frombuffer(r,np.uint8).reshape(-1,90,160).astype(np.int16)
    m=[float(np.abs(fr[i]-fr[i-1]).mean()) for i in range(1,len(fr))]
    out.append({"ts":ts,"te":te,"file":f,"motion":[round(x,2) for x in m]})
import os; os.makedirs("Delete/_claude",exist_ok=True); json.dump(out,open("Delete/_claude/motion.json","w")); print(len(out))
