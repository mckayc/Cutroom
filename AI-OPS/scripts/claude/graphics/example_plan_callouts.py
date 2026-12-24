import sys,json; sys.path.insert(0,"/root/ph/gfx")
from g import *
t_callouts("14-sides",129.3,4.3,[
 dict(tape=(200,150,-3,GB,OFF,"5400",54),a=(420,190,560,150,-30),at=0.15),
 dict(tape=(1530,150,3,GPL,INK,"7600",54),a=(1520,190,1420,140,30),at=0.45)])
t_callouts("15-channels",192.3,6.8,[
 dict(tape=(120,300,-3,GB,OFF,"HAIR-GUIDING CHANNELS",40),a=(560,380,800,450,-50),at=0.2),
 dict(tape=(200,760,2,GPL,INK,"CATCHES LONGER STUBBLE",34),a=(850,790,1105,765,-40),at=2.4)])
t_callouts("17-glide",414.8,9.2,[
 dict(tape=(1340,230,-3,GB,OFF,"NANO SKINGLIDE",40),a=(1330,280,1240,370,50),at=0.4,sub=(1352,318,"COATING · 7600 ONLY")),
 dict(tape=(1340,600,2,GPL,INK,"250K MICRO-BEADS",36),a=(1330,650,1120,690,-40),at=2.6,sub=(1352,688,"PER CM² · 30% SMOOTHER CLAIM")),])
json.dump(CARDS,open("/root/ph/gfx/cards2.json","w"),indent=1); print(CARDS)
