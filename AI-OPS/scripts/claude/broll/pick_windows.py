# pick_windows.py <motion.json> <detail.json> <plan_in.json> <plan_out.json>
# plan_in: [[cut_a, cut_b, tag, lo, hi, note], ...]  (source range lo-hi in seconds, inside ONE camera clip)
# Picks the steadiest window of length cut_b-cut_a inside lo-hi, skipping windows with blank frames
# (detail < 3: empty table/floor, lens covered). Score = mean + 0.3*max of smoothed motion.
import json,sys
M=json.load(open(sys.argv[1])); D=json.load(open(sys.argv[2])); P=json.load(open(sys.argv[3]))
out=[]
for a,b,tag,lo,hi,note in P:
    L=b-a; best=None; x=lo
    if hi-lo<L: print("RANGE TOO SHORT",note,hi-lo,L); L=hi-lo; b=a+L
    while x+L<=hi+1e-6:
        m=M[tag][int(x*10):int((x+L)*10)]; d=D[tag][int(x*10):int((x+L)*10)]
        if m and min(d)>=3:
            sc=sum(m)/len(m)+0.3*max(m)
            if best is None or sc<best[0]: best=(sc,round(x,1),sum(m)/len(m),max(m),min(d))
        x+=0.2
    if best is None: print("NO CLEAN WINDOW",note); best=(0,lo,0,0,0)
    out.append([a,b,tag,best[1],note])
    print(f"{a:6.2f}-{b:6.2f} {tag} {best[1]:6.1f} mean{best[2]:5.1f} max{best[3]:5.1f} det{best[4]:4.1f} {note}")
json.dump(out,open(sys.argv[4],'w'))
