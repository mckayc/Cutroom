import json, shutil, os
from akillus import *
shutil.rmtree(g.OUT, ignore_errors=True)
TRT="transform:translate(1060px,40px);transform-origin:0 0"
# 01 title: tapes in the door area, top-right
g.XF["01-title"]="transform:translate(1000px,30px)"
t_title("01-title",0.8,6.0,[(30,40,-2,OFF,INK,"AKLOT B-CORE 647",64,"14px 30px"),(90,150,1.5,GB,OFF,"ACOUSTIC-STYLE E-DRUMS",36,"10px 24px")])
s_kits("02-kits",27.0,8.0)
s_songs("03-songs",53.0,26.5,58.5-53.0,79.1-53.0)
g.XF["04-looks"]="transform:translate(1060px,40px)"
t_float("04-looks",125.0,5.6,"ACOUSTIC-STYLE","WOOD-SHELL DRUMS",'16" KICK · 12" SNARE',x=96,y=50,size=72,w=760)
s_quiet("05-quiet",131.0,16.5,145.3-131.0)
s_velocity("06-velocity",148.2,15.6)
s_choke("07-choke",165.0,7.0,1.4)
s_hihat("08-hihat",172.6,16.0,181.4-172.6,183.5-172.6,185.0-172.6)
g.XF["09-kick"]="transform:translate(1060px,40px)"
t_float("09-kick",201.4,6.5,"VELOCITY-SENSITIVE",'16" WOODEN KICK',"REAL KICK PEDAL",x=96,y=50,size=72,w=760)
s_layout("10-layout",212.6,17.0,217.6-212.6,226.6-212.6)
s_rim("11-rimshots",230.0,13.5,232.4-230.0,[(0.6,0),(1.3,0),(3.0,1),(3.8,1),(6.5,0),(7.2,1),(8.0,1),(9.2,0),(10.0,1),(11.0,1)])
s_menu("12-module",253.0,15.0,[("CHANGE THE KIT","KIT 07",0.4),("ANY DRUM'S SOUND","SNARE",258.4-253.0),("PER-DRUM SENSITIVITY","SENS 6",264.4-253.0)])
s_ports("13-ports",268.4,16.5,[("out",0.2),("usb",273.0-268.4),("midi",277.0-268.4),("ph",282.1-268.4)])
s_inbox("14-inbox",286.0,36.0,[("phones","HEADPHONES",0.4),("sticks","2 PAIRS STICKS",290.5-286.0),("bag","STICK BAG",292.1-286.0),("throne","DRUM THRONE",295.5-286.0),("key","DRUM KEY",298.9-286.0),("book","LESSON BOOK",307.3-286.0),("guide","ASSEMBLY GUIDE",318.4-286.0)])
# setup order
g.XF["15-setup"]=""
t_chain("15-setup",330.4,22.0,"SETUP ORDER",[(96,316,"1 · MAIN BAR","",GB,OFF),(502,382,"2 · TOM HOLDERS","",GB,OFF),(974,624,"3 · CYMBAL + HI-HAT STANDS","",GP,OFF)],y=150,size=28)
g.XF["16-oops"]=""
t_pills("16-oops",348.0,6.5,[("SKIP THE ORDER? +30 SEC PER STAND",GPL,INK,"JBM",30,"12px 26px",0)],x=96,y=250)
t_pills_at("17-stands",373.2,9.0,[("INDEPENDENT STANDS",GP,OFF,"JBM",28,"10px 22px",0),("SNARE",GB,OFF,"BC",44,"6px 26px",30),("4TH TOM",GB,OFF,"BC",44,"6px 26px",30),("EVERY CYMBAL",GB,OFF,"BC",44,"6px 26px",30)],[0.1,1.3,2.4,4.1],x=40,y=60)
t_pills_at("18-feel",411.3,10.0,[("MESH HEADS: PLAY GREAT",GBL,INK,"JBM",26,"12px 24px",0),("RUBBER CYMBALS: LESS REAL",GP,OFF,"JBM",26,"12px 24px",0)],[0.2,3.0],x=30,y=430)
t_speclist("19-recap",426.3,16.0,"AKLOT B-CORE 647","SPECS",[("DRUMS","WOOD SHELLS · MESH"),("KICK / SNARE",'16" / 12" DUAL-ZONE'),("TOMS",'2× 10" + 2× 12"'),("CYMBALS",'HI-HAT · 2 CRASH · RIDE'),("MODULE","460 SOUNDS · 40 KITS"),("I/O","USB-MIDI · MIDI · OUT")],x=1000,y=96,w=860,labw=270)
# t_pills/t_speclist anim timing: delay 17-stands item 1..3 to speech
man=[{"id":c["id"],"T":c["T"],"dur":c["dur"],"full":False} for c in g.CARDS]
json.dump(man,open("/root/ak2/gfx/manifest.json","w"),indent=1)
for m in man: print(f'{m["T"]:7.1f} {m["dur"]:5.1f} {m["id"]}')
