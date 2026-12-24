#!/usr/bin/env python3
"""OCR a video every N seconds and report any sensitive terms / address patterns still readable."""
import sys, re, subprocess, numpy as np, cv2, json
inp, every, terms = sys.argv[1], float(sys.argv[2]), [t.lower() for t in sys.argv[3].split(",") if t]
ADDR = re.compile(r"(\b\d{3,6}\s*[NSEW]\b|\b\w+\s+(Dr|Rd|Ln|Ct|St|Ave|Blvd|Cir|Pkwy)\b|\b\d{5}\b)", re.I)
pr = json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=width,height","-of","json",inp]))["streams"][0]
W,H = pr["width"], pr["height"]
p = subprocess.Popen(["ffmpeg","-nostdin","-v","error","-i",inp,"-vf",f"fps=1/{every}","-f","rawvideo","-pix_fmt","gray","-"],stdout=subprocess.PIPE)
k=0; hits=[]
while True:
    raw=p.stdout.read(W*H)
    if len(raw)<W*H: break
    g=np.frombuffer(raw,np.uint8).reshape(H,W)
    for img in (g,255-g):
        big=cv2.resize(img,None,fx=1.6,fy=1.6,interpolation=cv2.INTER_CUBIC)
        txt=subprocess.run(["tesseract","stdin","stdout","--psm","11"],input=cv2.imencode(".png",big)[1].tobytes(),capture_output=True).stdout.decode(errors="ignore")
        low=txt.lower()
        found=[t for t in terms if t in low]+[m.group(0) for m in ADDR.finditer(txt)]
        if found: hits.append((round(k*every,1),sorted(set(found)))); break
    k+=1
print(json.dumps({"checked":k,"hits":hits}))
