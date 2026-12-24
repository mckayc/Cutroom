# exec in run_script_unsafe with V,PROJ,TLNAME, TAGMAP, AVOID, MARKERS(new tl secs), GFX=[(file,a,b)], BLUR(bool)
import json,os
W=V+r"\Delete\_claude"; K=json.load(open(W+r"\keep2.json")); F=json.load(open(W+r"\plan\final2.json"))
TAGMAP=globals().get("TAGMAP",{}); AVOID=globals().get("AVOID",[]); MARKERS=globals().get("MARKERS",[]); GFX=globals().get("GFX",[]); BLUR=globals().get("BLUR",False)
pm=resolve.GetProjectManager(); pm.SaveProject(); pr=pm.LoadProject(PROJ)
pr.SetCurrentTimeline(pr.GetTimelineByIndex(1))
for i in range(1,pr.GetTimelineCount()+1):
    t=pr.GetTimelineByIndex(i)
    if t.GetName()==TLNAME: t.SetName(TLNAME+" (first cut)")
mp=pr.GetMediaPool(); root=mp.GetRootFolder()
def allclips(f,acc):
    for c in f.GetClipList() or []: acc[c.GetClipProperty("File Path")]=c
    for s in f.GetSubFolderList() or []: allclips(s,acc)
    return acc
C=allclips(root,{})
def clip(p,binname):
    if p in C: return C[p]
    b=[f for f in root.GetSubFolderList() if f.GetName()==binname]; b=b[0] if b else mp.AddSubFolder(root,binname)
    mp.SetCurrentFolder(b); c=mp.ImportMedia([p])[0]; C[p]=c; return c
mp.SetCurrentFolder(root)
tl=mp.CreateEmptyTimeline(TLNAME); pr.SetCurrentTimeline(tl)
while tl.GetTrackCount("video")<5: tl.AddTrack("video")
if tl.GetTrackCount("audio")<2: tl.AddTrack("audio","stereo")
for i,nm in enumerate(["A-Roll","B-Roll 1","B-Roll 2","Text","Graphics"],1): tl.SetTrackName("video",i,nm)
tl.SetTrackName("audio",1,"A-Roll"); tl.SetTrackName("audio",2,"B-Roll")
st=tl.GetStartFrame(); rev=clip(V+r"\Review.mkv","")
rec=st; infos=[]
for s,e,_ in K:
    a=int(round(s*30)); b=int(round(e*30))
    if b<=a: continue
    infos.append({"mediaPoolItem":rev,"startFrame":a,"endFrame":b,"trackIndex":1,"recordFrame":rec,"mediaType":1})
    infos.append({"mediaPoolItem":rev,"startFrame":a,"endFrame":b,"trackIndex":1,"recordFrame":rec,"mediaType":2}); rec+=b-a
its=mp.AppendToTimeline(infos) or []
for k in range(0,len(its)-1,2): tl.SetClipsLinked([its[k],its[k+1]],True)
jobs={}
if BLUR:
    for j in json.load(open(W+r"\plan\blur_jobs.json")): jobs[j["idx"]]=j
old=json.load(open(W+r"\plan\final.json"))["items"]
okb=0
for x in F["items"]:
    L=round((x["b"]-x["a"])*30); r0=st+round(x["a"]*30)
    blurred=None
    if BLUR and x["kind"]=="foot":
        for i,o in enumerate(old):
            if o["key"]==x["key"] and abs(o["src"]-x["src0"])<0.01 and i in jobs: blurred=(jobs[i]["out"],x["src"]-x["src0"]); break
    if blurred and os.path.exists(blurred[0]):
        c=clip(blurred[0],"B-Roll Blurred"); s0off=blurred[1]
    else:
        c=clip(V+"\\"+x["path"],"B-Roll"); s0off=None
    fps=float(c.GetClipProperty("FPS") or 30)
    s0=round((s0off if s0off is not None else x["src"])*fps); s1=s0+round(L*fps/30)
    inf=[{"mediaPoolItem":c,"startFrame":s0,"endFrame":s1,"trackIndex":2,"recordFrame":r0,"mediaType":1}]
    if c.GetClipProperty("Audio Codec"): inf.append({"mediaPoolItem":c,"startFrame":s0,"endFrame":s1,"trackIndex":2,"recordFrame":r0,"mediaType":2})
    v=mp.AppendToTimeline(inf) or []
    if v:
        okb+=1; v[0].SetClipColor("Orange")
        if len(v)>1: tl.SetClipsLinked(v,True)
        if x["kind"]=="foot":
            z,ti=(1.15,-80.0) if "70Mai" in x["path"] else (1.12,-60.0)
            v[0].SetProperty("ZoomX",z); v[0].SetProperty("ZoomY",z); v[0].SetProperty("Tilt",ti)
    cn=x["corner"]
    for a,b,bad,good in AVOID:
        if x["a"]<b and x["b"]>a and cn==bad: cn=good
    tg=clip(os.path.join(V,"graphics","tags",f'{TAGMAP.get(x["prod"],x["prod"])}_{cn}.mov'),"Name Tags")
    mp.AppendToTimeline([{"mediaPoolItem":tg,"startFrame":0,"endFrame":L,"trackIndex":4,"recordFrame":r0,"mediaType":1}])
for f,a,b in GFX:
    g=clip(f,"Graphics"); mp.AppendToTimeline([{"mediaPoolItem":g,"startFrame":0,"endFrame":round((b-a)*30),"trackIndex":5,"recordFrame":st+round(a*30),"mediaType":1}])
tl.SetTrackEnable("audio",2,False)
for s,col,nm,note,d in MARKERS: tl.AddMarker(round(s*30),col,nm,note,d)
pm.SaveProject()
result={"v1":len(tl.GetItemListInTrack("video",1)),"broll":okb,"n":len(F["items"]),"v4":len(tl.GetItemListInTrack("video",4)),"len":round((rec-st)/30,1)}
