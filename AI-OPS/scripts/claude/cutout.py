# cutout.py <image or dir> [...] --out <dir> [--bg 0F141A]
# GPU BiRefNet product cutout (pinned revision). Writes <name>_cutout.png (RGBA) and <name>_compare.jpg.
import sys,os,glob,argparse,time
import torch,numpy as np
from PIL import Image
from torchvision import transforms
from transformers import AutoModelForImageSegmentation
REV='e2bf8e4460fc8fa32bba5ea4d94b3233d367b0e4'
ap=argparse.ArgumentParser(); ap.add_argument('inputs',nargs='+'); ap.add_argument('--out',required=True); ap.add_argument('--bg',default='0F141A')
a=ap.parse_args(); os.makedirs(a.out,exist_ok=True)
fs=[]
for i in a.inputs: fs+=sorted(glob.glob(os.path.join(i,'*.png'))+glob.glob(os.path.join(i,'*.jpg'))) if os.path.isdir(i) else [i]
m=AutoModelForImageSegmentation.from_pretrained('ZhengPeng7/BiRefNet',revision=REV,trust_remote_code=True).cuda().eval().half()
tf=transforms.Compose([transforms.Resize((1024,1024)),transforms.ToTensor(),transforms.Normalize([0.485,0.456,0.406],[0.229,0.224,0.225])])
bgc=tuple(int(a.bg[i:i+2],16) for i in (0,2,4))+(255,)
for f in fs:
    im=Image.open(f).convert('RGB')
    with torch.no_grad(): p=m(tf(im).unsqueeze(0).cuda().half())[-1].sigmoid().float().cpu()[0,0].numpy()
    mask=Image.fromarray((p*255).astype(np.uint8)).resize(im.size,Image.LANCZOS)
    cut=im.copy(); cut.putalpha(mask); b=os.path.join(a.out,os.path.splitext(os.path.basename(f))[0])
    cut.save(b+'_cutout.png')
    bg=Image.new('RGBA',im.size,bgc); bg.alpha_composite(cut)
    s=Image.new('RGB',(im.width*2,im.height)); s.paste(im,(0,0)); s.paste(bg.convert('RGB'),(im.width,0))
    s.resize((s.width//2,s.height//2)).save(b+'_compare.jpg',quality=85); print('done',f,flush=True)
