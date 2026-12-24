import sys,cv2
from ultralytics import YOLOWorld
from ultralytics import settings as _s; _s.update({"weights_dir": r"D:\AI\LLMs\vision"})
im=cv2.imread(sys.argv[1]); m=YOLOWorld(r"D:\AI\LLMs\vision\yolov8x-worldv2.pt")
for cls in (["license plate"],["car license plate","number plate"]):
    m.set_classes(cls)
    for sz in (1280,1920,2560):
        r=m.predict(im,imgsz=sz,conf=0.03,verbose=False,device=0)[0]
        print(cls,sz,[(int(b[0]),int(b[1]),int(b[2]-b[0]),int(b[3]-b[1]),round(float(c),3)) for b,c in zip(r.boxes.xyxy.cpu().numpy(),r.boxes.conf.cpu().numpy())][:8],flush=True)
