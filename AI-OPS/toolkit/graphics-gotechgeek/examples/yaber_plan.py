import sys,shutil,json; sys.path.insert(0,"/root/yb/gfx"); sys.path.insert(0,"/root/ph/gfx")
import g
g.OUT="/root/yb/gfx/cards"; shutil.rmtree(g.OUT,ignore_errors=True)
from g import *
from ybillus import *
SM="transform:translate(34px,24px) scale(.78);transform-origin:0 0"
for c in ("02-sideproj","03-keystone","04-jbl","07-bright","11-cast","15-throw"): g.XF[c]=SM
t_title("01-title",0.3,4.5,[(96,110,-3,GB,OFF,"YABER L3",60),(130,205,2,GBL,INK,"SMART PROJECTOR REVIEW",36)])
s_sideproj("02-sideproj",23.0,9.0,cap_at=4.0)
s_keystone("03-keystone",33.3,10.2,t2=3.6,t3=6.2)
s_jbl("04-jbl",93.5,21.0,vol_at=15.9)
t_title("05-btspeaker",116.3,5.5,[(96,110,-2,GB,OFF,"BONUS",44),(130,185,1.5,GBL,INK,"WORKS AS A BLUETOOTH SPEAKER",32)])
t_callouts("06-front",143.2,4.3,[dict(tape=(980,40,-2,GB,OFF,"AUTO FOCUS SENSORS",30),a=(1150,104,1320,540,-30),at=0.2),
                                  dict(tape=(1460,40,2,GB,OFF,"SOUND BY JBL",30),a=(1600,104,1645,520,20),at=0.9)],acol=INK)
s_bright("07-bright",150.8,7.7)
t_speclist("08-res",163.2,9.0,"RESOLUTION","4K IN, 1080P OUT",[("INPUT","UP TO 4K"),("NATIVE","1080P"),("HDR","HDR10")],x=96,y=96,w=720,labw=170)
t_pills("09-apps",201.7,7.0,[("NETFLIX · YOUTUBE · PRIME VIDEO BUILT IN",GB,OFF,"BC",40,"14px 30px",0),("+ 1,000+ FREE LIVE TV CHANNELS",GBL,INK,"BC",36,"12px 28px",40)])
t_title("10-vidaa",216.5,4.2,[(96,110,-2,GB,OFF,"RUNS VIDAA OS",44)])
s_cast("11-cast",235.6,7.0)
t_callouts("12-ports",247.0,6.0,[dict(tape=(40,40,-2,GB,OFF,"IR RECEIVER",30),a=(200,104,355,392,-20),at=0.2),
   dict(tape=(420,40,2,GB,OFF,"2× HDMI (1 ARC)",30),a=(560,104,545,385,15),at=1.0),
   dict(tape=(760,150,-2,GB,OFF,"USB",30),a=(800,214,790,382,-10),at=1.8),
   dict(tape=(1010,40,2,GB,OFF,"AUDIO OUT",30),a=(1060,104,895,362,20),at=2.6)],acol=INK)
t_title("13-handle",266.0,5.0,[(96,110,-2,GB,OFF,"MAGNETIC HANDLE",44),(130,185,1.5,GBL,INK,"SNAPS INTO PLACE",30)])
t_title("14-foot",283.8,5.0,[(96,110,-2,GB,OFF,"PUSH-BUTTON FOOT",44),(130,185,1.5,GBL,INK,"NO SCREWING TO ADJUST",30)])
s_throw("15-throw",293.0,7.0,t2=2.8)
t_speclist("16-recap",318.0,10.6,"YABER L3","RECAP",[("BRIGHTNESS","1,200 ISO LUMENS"),("PICTURE","NATIVE 1080P"),("PLACEMENT","±30° SIDE PROJECTION"),("SOUND","JBL + DOLBY AUDIO"),("SETUP","AUTO FOCUS + KEYSTONE")],x=96,y=96,w=900,labw=210)
json.dump(g.CARDS,open("/root/yb/gfx/cards.json","w"),indent=1); print(len(g.CARDS))
