import json,re
P=json.load(open('pieces.json'))
def norm(t):
    t=re.sub(r'\[.*?\]|\(.*?\)|\*.*?\*','',t.lower())
    return re.findall(r"[a-z0-9']+",t)
W=[norm(p[3]) for p in P]
drop=set(); why={}
for i in range(len(P)):
    w=W[i]
    if not w or w in (['and','dry'],['dry'],['you']) : drop.add(i); why[i]='noise'; continue
for i in range(len(P)):
    if i in drop: continue
    w=W[i]
    for j in range(i+1,min(i+5,len(P))):
        if j in drop: continue
        v=W[j]
        k=min(2,len(w),len(v))
        if k and w[:k]==v[:k] and len(w)<=len(v)+3 and (len(w)<=12):
            for m in range(i,j):
                if m not in drop: drop.add(m); why[m]=f'restart->{j}'
            break
json.dump(sorted(drop),open('drop.json','w'))
for n,(x,y,i,t) in enumerate(P):
    print(f"{n:03d} c{i:03d} {x:7.2f}-{y:7.2f} {'X '+why[n][:10] if n in drop else '  '+' '*10} {t[:110]}")
