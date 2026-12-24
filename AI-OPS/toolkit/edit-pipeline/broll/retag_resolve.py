# exec() in run_script_unsafe with V, PROJ, TLNAME, optional TAGMAP={prod:filekey}, AVOID=[(a,b,corner_bad,corner_good)], MARKERS=[(sec,color,name,note,durframes)]
import json,os
F=json.load(open(V+r"\Delete\_claude\plan\final.json"))
TAGMAP=globals().get("TAGMAP",{}); AVOID=globals().get("AVOID",[]); MARKERS=globals().get("MARKERS",[])
pm=resolve.GetProjectManager(); pm.SaveProject()
pr=pm.LoadProject(PROJ)
tl=[pr.GetTimelineByIndex(i) for i in range(1,pr.GetTimelineCount()+1) if pr.GetTimelineByIndex(i).GetName()==TLNAME][0]
pr.SetCurrentTimeline(tl); mp=pr.GetMediaPool(); root=mp.GetRootFolder()
tb=[f for f in root.GetSubFolderList() if f.GetName()=="Name Tags"][0]
old=tl.GetItemListInTrack("video",4) or []
if old: tl.DeleteClips(old)
mp.SetCurrentFolder(tb)
tags={c.GetClipProperty("File Path"):c for c in (tb.GetClipList() or []) if c.GetClipProperty("File Path").endswith(".mov")}
need=set()
for x in F["items"]:
    c=x["corner"]
    for a,b,bad,good in AVOID:
        if x["a"]<b and x["b"]>a and c==bad: c=good
    x["_c"]=c; x["_f"]=os.path.join(V,"graphics","tags",f'{TAGMAP.get(x["prod"],x["prod"])}_{c}.mov'); need.add(x["_f"])
new=[p for p in need if p not in tags]
if new:
    for c in mp.ImportMedia(new) or []: tags[c.GetClipProperty("File Path")]=c
st=tl.GetStartFrame(); ok=0
for x in F["items"]:
    L=round((x["b"]-x["a"])*30)
    if mp.AppendToTimeline([{"mediaPoolItem":tags[x["_f"]],"startFrame":0,"endFrame":L,"trackIndex":4,"recordFrame":st+round(x["a"]*30),"mediaType":1}]): ok+=1
for s,col,nm,note,d in MARKERS: tl.AddMarker(round(s*30),col,nm,note,d)
pm.SaveProject()
v2=tl.GetItemListInTrack("video",2); v4=tl.GetItemListInTrack("video",4)
mism=[(a.GetStart(),a.GetDuration(),b.GetStart(),b.GetDuration()) for a,b in zip(v2,v4) if a.GetStart()!=b.GetStart() or a.GetDuration()!=b.GetDuration()]
result={"tags":ok,"n":len(F["items"]),"v4":len(v4),"mismatch":mism[:5]}
