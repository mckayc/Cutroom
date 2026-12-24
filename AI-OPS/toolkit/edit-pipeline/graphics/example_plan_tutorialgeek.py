import sys,json,shutil; sys.path.insert(0,"/root/ph/gfx")
import g
g.OUT="/root/mh/gfx/cards"; shutil.rmtree(g.OUT,ignore_errors=True)
from g import *
t_title("01-title",0.5,5.0,[(96,720,-3,GB,OFF,"CAN YOU MICROWAVE",56),(130,820,2,GBL,INK,"A BURGER?",72),(150,935,-1.5,GP,OFF,"THE EXPERIMENT",28,"8px 18px")])
t_title("02-micro",11.5,3.3,[(96,800,-2,GB,OFF,"PANASONIC",48),(120,885,1.5,GBL,INK,"INVERTER MICROWAVE",36)])
t_title("03-setup",21.6,7.0,[(96,640,-2,GP,OFF,"THE SETUP",28,"8px 18px"),(96,710,-1.5,OFF,INK,"1 · PAPER TOWELS",40),(120,790,1.5,GBL,INK,"2 · CHOPSTICKS",40),(96,870,-1,GB,OFF,"3 · FROZEN PATTY",40)])
t_title("04-magic",32.4,3.3,[(96,860,-3,OFF,INK,"THE \"MAGIC\" BUTTON",48)])
t_title("05-round2",45.4,2.8,[(96,840,-4,GB,OFF,"ROUND 2",72)])
t_title("06-test",75.0,5.0,[(96,760,-2,GP,OFF,"THE REAL TEST",28,"8px 18px"),(96,830,-2,GB,OFF,"MICROWAVE",56),(140,915,1.5,GBL,INK,"vs PIZZA OVEN",44)])
t_compare("07-verdict",144.2,11.5,[("FLAVOR","GOOD","GOOD"),("CHAR","N","Y"),("MY PICK","N","Y"),("BEST FOR","1 BURGER","A BATCH")],w=700,cols=("MICROWAVE","GRILLED"),label="THE VERDICT",labw=200)
t_title("08-cleanup",165.4,5.0,[(96,800,-2,GP,OFF,"CLEANUP",28,"8px 18px"),(96,870,-1.5,OFF,INK,"TOSS THE PAPER TOWEL",44)])
json.dump(g.CARDS,open("/root/mh/gfx/cards.json","w"),indent=1); print(len(g.CARDS))
