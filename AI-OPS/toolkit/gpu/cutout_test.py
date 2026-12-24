import time,sys,os,json,glob
import torch,numpy as np
from PIL import Image
from torchvision import transforms
from transformers import AutoModelForImageSegmentation
IN=sys.argv[1]; OUT=sys.argv[2]
t=time.time()
m=AutoModelForImageSegmentation.from_pretrained("ZhengPeng7/BiRefNet",trust_remote_code=True).cuda().eval().half()
res={"load_s":round(time.time()-t,1),"imgs":{}}
tf=transforms.Compose([transforms.Resize((1024,1024)),transforms.ToTensor(),transforms.Normalize([0.485,0.456,0.406],[0.229,0.224,0.225])])
for f in sorted(glob.glob(os.path.join(IN,"*.png"))):
    im=Image.open(f).convert("RGB"); t=time.time()
    with torch.no_grad():
        p=m(tf(im).unsqueeze(0).cuda().half())[-1].sigmoid().float().cpu()[0,0]
    torch.cuda.synchronize(); dt=time.time()-t
    mask=Image.fromarray((p.numpy()*255).astype(np.uint8)).resize(im.size)
    cut=im.copy(); cut.putalpha(mask)
    b=os.path.splitext(os.path.basename(f))[0]
    cut.save(os.path.join(OUT,b+"_cutout.png"))
    bg=Image.new("RGBA",im.size,(15,20,26,255)); bg.alpha_composite(cut)
    side=Image.new("RGB",(im.width*2,im.height)); side.paste(im,(0,0)); side.paste(bg.convert("RGB"),(im.width,0))
    side.resize((side.width//2,side.height//2)).save(os.path.join(OUT,b+"_compare.jpg"),quality=85)
    res["imgs"][b]=round(dt,2)
json.dump(res,open(os.path.join(OUT,"cutout_results.json"),"w"),indent=1); print(res)
