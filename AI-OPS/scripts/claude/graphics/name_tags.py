# name_tags.py <out dir> '<json {key:[title, sub_or_empty]}>' -> <key>_<corner>.png (1920x1080 RGBA)
import sys,json,os
from PIL import Image,ImageDraw,ImageFont
O=sys.argv[1]; N=json.loads(sys.argv[2]); os.makedirs(O,exist_ok=True)
F=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','..','style','fonts-ttf')+os.sep
ft=ImageFont.truetype(F+'barlow-condensed-latin-800-normal.ttf',46); fs=ImageFont.truetype(F+'jetbrains-mono-latin-500-normal.ttf',20)
for k,(t,s) in N.items():
    d0=ImageDraw.Draw(Image.new('RGBA',(10,10)))
    tw=d0.textbbox((0,0),t,font=ft)[2]; sw=d0.textbbox((0,0),s,font=fs)[2] if s else 0
    w=max(tw,sw)+22+24+6; h=84 if s else 62
    for c in ['tl','tr','bl','br']:
        im=Image.new('RGBA',(1920,1080),(0,0,0,0))
        x=64 if c[1]=='l' else 1920-64-w; y=56 if c[0]=='t' else 1080-72-h
        # soft shadow
        sh=Image.new('RGBA',(1920,1080),(0,0,0,0)); ImageDraw.Draw(sh).rounded_rectangle([x+3,y+5,x+w+3,y+h+5],10,fill=(0,0,0,90))
        from PIL import ImageFilter; im=Image.alpha_composite(im,sh.filter(ImageFilter.GaussianBlur(8)))
        d=ImageDraw.Draw(im)
        d.rounded_rectangle([x,y,x+w,y+h],10,fill=(28,37,48,235),outline=(58,70,86,255),width=1)
        d.rectangle([x,y+10,x+6,y+h-10],fill=(59,130,246,255))
        tx=x+6+22
        if s:
            d.text((tx,y+9),t,font=ft,fill=(244,246,248,255)); d.text((tx,y+55),s,font=fs,fill=(154,168,184,255))
        else:
            d.text((tx,y+8),t,font=ft,fill=(244,246,248,255))
        im.save(f'{O}/{k}_{c}.png')
print('done',len(N))
