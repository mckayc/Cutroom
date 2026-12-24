# index_broll.py <project dir> <work subdir> <broll file> [<broll file>...]
# Writes in <work>: <tag>.gray (10fps 160x90), motion.json, detail.json, thumbs, sheets/<tag>_NN.jpg (every 2 s), rv.wav, review sheet
import sys,os,subprocess,json,glob
import numpy as np
from PIL import Image,ImageDraw
P,W=sys.argv[1],sys.argv[2]; files=sys.argv[3:]
os.chdir(P); os.makedirs(W+'/sheets',exist_ok=True)
def run(c): subprocess.run(c,check=True)
REV=[f for f in os.listdir('.') if f.lower().startswith('review.')]
if REV and not os.path.exists(W+'/rv.wav'):
    src=REV[0]
    run(['ffmpeg','-v','error','-y','-i',src,'-vn','-ac','1','-ar','16000',W+'/rv.wav'])
M={};D={}
for f in files:
    tag='px' if 'Pixel' in f else 'obs' if 'OBS' in f else os.path.splitext(f)[0].replace(' ','_').replace('-','')
    g=W+f'/{tag}.gray'
    run(['ffmpeg','-v','error','-y','-i',f,'-vf','fps=10,scale=160:90,format=gray','-f','rawvideo',g])
    a=np.fromfile(g,np.uint8).reshape(-1,90,160).astype(np.int16)
    d=np.abs(np.diff(a,axis=0)).mean(axis=(1,2)); d=np.concatenate([[d[0]],d])
    M[tag]=[round(float(x),2) for x in np.convolve(d,np.ones(7)/7,'same')]
    D[tag]=[round(float(np.abs(np.diff(x,axis=0)).mean()+np.abs(np.diff(x,axis=1)).mean()),2) for x in a]
    td=W+f'/th_{tag}'; os.makedirs(td,exist_ok=True)
    wh=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height:stream_side_data=rotation','-of','default=nw=1',f],capture_output=True,text=True).stdout
    vals=dict(l.split('=',1) for l in wh.split() if '=' in l)
    w_,h_=int(vals.get('width',16)),int(vals.get('height',9))
    if abs(int(float(vals.get('rotation','0') or 0)))%180==90: w_,h_=h_,w_
    tw,th,cols,per=(320,180,6,30) if w_>=h_ else (180,320,10,30)
    run(['ffmpeg','-v','error','-y','-i',f,'-vf',f'fps=0.5,scale={tw}:{th}','-q:v','4',td+'/%04d.jpg'])
    fs=sorted(glob.glob(td+'/*.jpg'))
    for k in range(0,len(fs),per):
        g2=fs[k:k+per]; rows=(len(g2)+cols-1)//cols; im=Image.new('RGB',(cols*tw,rows*th)); dr=ImageDraw.Draw(im)
        for i,fn in enumerate(g2):
            t=(k+i)*2.0; x,y=(i%cols)*tw,(i//cols)*th; im.paste(Image.open(fn),(x,y))
            dr.rectangle([x,y,x+62,y+18],fill=(0,0,0)); dr.text((x+3,y+3),f"{int(t//60)}:{t%60:04.1f}",fill=(255,255,0))
        im.save(W+f'/sheets/{tag}_{k//per:02d}.jpg',quality=80)
json.dump(M,open(W+'/motion.json','w')); json.dump(D,open(W+'/detail.json','w'))
# review sheet every 8 s
if not REV: print('done (no review)'); sys.exit(0)
src=REV[0]
td=W+'/th_rv'; os.makedirs(td,exist_ok=True)
run(['ffmpeg','-v','error','-y','-i',src,'-vf','fps=0.125,scale=320:180','-q:v','5',td+'/%04d.jpg'])
fs=sorted(glob.glob(td+'/*.jpg')); im=Image.new('RGB',(1920,180*((len(fs)+5)//6))); dr=ImageDraw.Draw(im)
for i,fn in enumerate(fs):
    x,y=(i%6)*320,(i//6)*180; im.paste(Image.open(fn),(x,y)); dr.rectangle([x,y,x+40,y+18],fill=(0,0,0)); dr.text((x+3,y+3),str(i*8),fill=(255,255,0))
im.save(W+'/sheets/rv.jpg',quality=80)
print('done',{k:len(v)/10 for k,v in M.items()})
