# privacy_blur.py <jobs.json> : jobs=[{"in":path,"ss":sec,"t":sec,"out":path}] -> blurred copies (plates, street signs) via YOLO-World (official ultralytics weights)
import json,sys,subprocess,os,time
import numpy as np, cv2
from ultralytics import YOLOWorld
J=json.load(open(sys.argv[1]))
from ultralytics import settings as _s; _s.update({"weights_dir": r"D:\AI\LLMs\vision"})
m=YOLOWorld(r"D:\AI\LLMs\vision\yolov8x-worldv2.pt"); m.set_classes(["car","truck","street sign","license plate"])  # 0,1 vehicles -> plate zone
log=[]
for k,j in enumerate(J):
    if os.path.exists(j["out"]) and os.path.getsize(j["out"])>10000: continue
    pr=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,r_frame_rate','-of','csv=p=0',j["in"]],capture_output=True,text=True).stdout.strip().split(',')
    W,H=int(pr[0]),int(pr[1]); a,b=pr[2].split('/'); fps=float(a)/float(b)
    sc=1280/W; w2,h2=1280,int(round(H*sc/2)*2)
    def rd(scale):
        vf=['-vf',f'scale={w2}:{h2}'] if scale else []
        return subprocess.Popen(['ffmpeg','-v','error','-ss',str(j["ss"]),'-t',str(j["t"]),'-i',j["in"]]+vf+['-f','rawvideo','-pix_fmt','bgr24','-'],stdout=subprocess.PIPE)
    d1=rd(True); n=0; det={}
    while True:
        buf=d1.stdout.read(w2*h2*3)
        if len(buf)<w2*h2*3: break
        if n%2==0:
            r=m.predict(np.frombuffer(buf,np.uint8).reshape(h2,w2,3),imgsz=1280,conf=0.15,verbose=False,device=0)[0]
            L=[]
            for bb,cl in zip(r.boxes.xyxy.cpu().numpy(),r.boxes.cls.cpu().numpy()):
                x1,y1,x2,y2=bb; bw,bh=x2-x1,y2-y1
                if cl in (0,1):
                    if bw<0.055*w2: continue
                    L.append((x1+0.28*bw,y1+0.48*bh,x1+0.72*bw,y1+0.9*bh))
                elif bw*bh<0.08*w2*h2: L.append((x1,y1,x2,y2))
            det[n]=[tuple(v/sc for v in b) for b in L]
        n+=1
    d1.wait()
    boxes=[[] for _ in range(n)]
    for i,bx in det.items():
        for d in range(-4,5):
            if 0<=i+d<n: boxes[i+d]+=bx
    enc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',f'{fps}','-i','-','-c:v','hevc_nvenc','-preset','p5','-cq','20','-pix_fmt','yuv420p',j["out"]],stdin=subprocess.PIPE)
    d2=rd(False); fs=W*H*3; nb=0; i=0
    while True:
        buf=d2.stdout.read(fs)
        if len(buf)<fs: break
        f=np.frombuffer(buf,np.uint8).reshape(H,W,3).copy()
        for x1,y1,x2,y2 in (boxes[i] if i<n else []):
            w,h=x2-x1,y2-y1; x1=int(max(0,x1-0.1*w)); x2=int(min(W,x2+0.1*w)); y1=int(max(0,y1-0.1*h)); y2=int(min(H,y2+0.1*h))
            if x2-x1<4 or y2-y1<4: continue
            roi=f[y1:y2,x1:x2]; s=max(3,(max(x2-x1,y2-y1)//4)|1)
            f[y1:y2,x1:x2]=cv2.GaussianBlur(cv2.resize(cv2.resize(roi,(max(1,(x2-x1)//8),max(1,(y2-y1)//8))),(x2-x1,y2-y1)),(s,s),0); nb+=1
        enc.stdin.write(f.tobytes()); i+=1
    frames=range(i); dec=d2
    enc.stdin.close(); enc.wait(); dec.wait()
    log.append((j["out"],len(frames),nb)); print('done',k,os.path.basename(j["out"]),len(frames),nb,flush=True)
json.dump(log,open(os.path.splitext(sys.argv[1])[0]+'_log.json','w'))
print('ALLDONE',flush=True)
