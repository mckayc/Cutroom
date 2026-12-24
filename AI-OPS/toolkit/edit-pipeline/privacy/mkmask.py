import numpy as np,subprocess,sys,json
# keyframes: t, x1,x2,y1,y2 in 240x135 thumb coords
K=json.load(open(sys.argv[1])); dur=float(sys.argv[2]); out=sys.argv[3]; win=json.load(open(sys.argv[4]))
W,H=480,270; fps=30; P=6
enc=subprocess.Popen(["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","gray","-s",f"{W}x{H}","-r","30","-i","-","-c:v","libx264","-crf","12","-preset","ultrafast","-pix_fmt","yuv420p",out],stdin=subprocess.PIPE)
ts=[k[0] for k in K]
for f in range(int(dur*fps)+1):
    t=f/fps; m=np.zeros((H,W),np.uint8)
    if any(a<=t<=b for a,b in win):
        b=np.array([np.interp(t,ts,[k[i] for k in K]) for i in range(1,5)])
        x1,x2,y1,y2=(b+np.array([-P,P,-P,P]))*2
        m[max(0,int(y1)):int(y2),max(0,int(x1)):int(x2)]=255
    enc.stdin.write(m.tobytes())
enc.stdin.close(); enc.wait(); print("ok",out)
