# exec() inside Resolve run_script_unsafe with V (video folder), PROJ, TLNAME set. Places final.json b-roll on V2/A2 and name tags on V4.
import json,os
F=json.load(open(V+r"\Delete\_claude\plan\final.json"))
pm=resolve.GetProjectManager(); pm.SaveProject()
pr=pm.LoadProject(PROJ)
tl=[pr.GetTimelineByIndex(i) for i in range(1,pr.GetTimelineCount()+1) if pr.GetTimelineByIndex(i).GetName()==TLNAME][0]
pr.SetCurrentTimeline(tl)
mp=pr.GetMediaPool(); root=mp.GetRootFolder()
def bin_(n):
    for f in root.GetSubFolderList() or []:
        if f.GetName()==n: return f
    return mp.AddSubFolder(root,n)
bb=bin_("B-Roll"); tb=bin_("Name Tags")
have={c.GetClipProperty("File Path"):c for c in (bb.GetClipList() or [])}
mp.SetCurrentFolder(bb)
need=sorted(set(V+"\\"+x["path"] for x in F["items"]))
new=[p for p in need if p not in have]
if new:
    for c in mp.ImportMedia(new) or []: have[c.GetClipProperty("File Path")]=c
mp.SetCurrentFolder(tb)
tags={c.GetClipProperty("File Path"):c for c in (tb.GetClipList() or [])}
tp=[os.path.join(V,"graphics","tags",f) for f in os.listdir(V+r"\graphics\tags")]
if len(tags)<len(tp):
    for c in mp.ImportMedia([p for p in tp if p not in tags]) or []: tags[c.GetClipProperty("File Path")]=c
st=tl.GetStartFrame(); log=[]
for x in F["items"]:
    c=have[V+"\\"+x["path"]]; fps=float(c.GetClipProperty("FPS") or 30)
    L=round((x["b"]-x["a"])*30); s0=round(x["src"]*fps); s1=s0+round(L*fps/30)
    rec=st+round(x["a"]*30)
    has_a=bool(c.GetClipProperty("Audio Codec"))
    infos=[{"mediaPoolItem":c,"startFrame":s0,"endFrame":s1,"trackIndex":2,"recordFrame":rec,"mediaType":1}]
    if has_a: infos.append({"mediaPoolItem":c,"startFrame":s0,"endFrame":s1,"trackIndex":2,"recordFrame":rec,"mediaType":2})
    its=mp.AppendToTimeline(infos) or []
    if its:
        its[0].SetClipColor("Orange")
        if len(its)>1: tl.SetClipsLinked(its,True)
        z=x.get("zoom")
        if z: its[0].SetProperty("ZoomX",z[0]); its[0].SetProperty("ZoomY",z[0]); its[0].SetProperty("Tilt",z[1])
    tg=tags.get(os.path.join(V,"graphics","tags",f'{x["prod"]}_{x["corner"]}.png'))
    t2=mp.AppendToTimeline([{"mediaPoolItem":tg,"startFrame":0,"endFrame":L,"trackIndex":4,"recordFrame":rec,"mediaType":1}]) if tg else None
    log.append((x["a"],len(its),bool(t2)))
tl.SetTrackEnable("audio",2,False)
pm.SaveProject()
result={"n":len(log),"bad":[l for l in log if l[1]==0 or not l[2]][:10],"v2":len(tl.GetItemListInTrack("video",2)),"v4":len(tl.GetItemListInTrack("video",4))}
