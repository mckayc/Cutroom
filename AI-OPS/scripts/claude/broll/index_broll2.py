# index_broll2.py <src dir> <work dir> <tag> <file> <interval_s> [nomotion]
# Sheets: 8x6 thumbs 240x135, one every <interval_s> s, labelled with source time. Motion (10fps 160x90) unless nomotion.
import sys,os,subprocess,json,glob
import numpy as np
from PIL import Image,ImageDraw
S,W,tag,f,iv=sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4],float(sys.argv[5]); nom=len(sys.argv)>6
os.chdir(S); os.makedirs(W+'/sheets',exist_ok=True)
def run(c): subprocess.run(c,check=True)
if not nom and not os.path.exists(W+f'/{tag}.motion.json'):
    g=W+f'/{tag}.gray'
    run(['ffmpeg','-v','error','-y','-hwaccel','cuda','-i',f,'-vf','fps=10,scale=160:90,format=gray','-f','rawvideo',g])
    a=np.fromfile(g,np.uint8).reshape(-1,90,160).astype(np.int16)
    d=np.abs(np.diff(a,axis=0)).mean(axis=(1,2)); d=np.concatenate([[d[0]],d])
    M=[round(float(x),2) for x in np.convolve(d,np.ones(7)/7,'same')]
    D=[round(float(np.abs(np.diff(x,axis=0)).mean()+np.abs(np.diff(x,axis=1)).mean()),2) for x in a]
    json.dump(M,open(W+f'/{tag}.motion.json','w')); json.dump(D,open(W+f'/{tag}.detail.json','w')); os.remove(g)
td=W+f'/th_{tag}'; os.makedirs(td,exist_ok=True)
pre=['-skip_frame','nokey'] if nom else []
run(['ffmpeg','-v','error','-y','-hwaccel','cuda']+pre+['-i',f,'-vf',f'fps=1/{iv},scale=240:135','-q:v','4',td+'/%04d.jpg'])
fs=sorted(glob.glob(td+'/*.jpg')); cols,per,tw,th=8,48,240,135
for k in range(0,len(fs),per):
    g2=fs[k:k+per]; rows=(len(g2)+cols-1)//cols; im=Image.new('RGB',(cols*tw,rows*th)); dr=ImageDraw.Draw(im)
    for i,fn in enumerate(g2):
        t=(k+i)*iv; x,y=(i%cols)*tw,(i//cols)*th; im.paste(Image.open(fn),(x,y))
        dr.rectangle([x,y,x+58,y+16],fill=(0,0,0)); dr.text((x+3,y+2),f"{int(t//60)}:{int(t%60):02d}",fill=(255,255,0))
    im.save(W+f'/sheets/{tag}_{k//per:02d}.jpg',quality=82)
print('done',tag,len(fs),flush=True)
