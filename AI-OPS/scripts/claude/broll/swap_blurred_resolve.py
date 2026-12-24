# exec in run_script_unsafe with V,PROJ,TLNAME: swaps dash footage on V2 for broll-blurred copies (blur_jobs.json), keeps zoom/tilt
import json,os
F=json.load(open(V+r"\Delete\_claude\plan\final.json")); J=json.load(open(V+r"\Delete\_claude\plan\blur_jobs.json"))
pm=resolve.GetProjectManager(); pm.SaveProject(); pr=pm.LoadProject(PROJ)
tl=[pr.GetTimelineByIndex(i) for i in range(1,pr.GetTimelineCount()+1) if pr.GetTimelineByIndex(i).GetName()==TLNAME][0]
pr.SetCurrentTimeline(tl); mp=pr.GetMediaPool(); root=mp.GetRootFolder()
b=[f for f in root.GetSubFolderList() if f.GetName()=="B-Roll Blurred"]; b=b[0] if b else mp.AddSubFolder(root,"B-Roll Blurred"); mp.SetCurrentFolder(b)
have={c.GetClipProperty("File Path"):c for c in (b.GetClipList() or [])}
new=[j["out"] for j in J if os.path.exists(j["out"]) and j["out"] not in have]
if new:
    for c in mp.ImportMedia(new) or []: have[c.GetClipProperty("File Path")]=c
st=tl.GetStartFrame(); v2={it.GetStart():it for it in tl.GetItemListInTrack("video",2)}
done=0; miss=[]
for j in J:
    x=F["items"][j["idx"]]; rec=st+round(x["a"]*30)
    it=v2.get(rec); c=have.get(j["out"])
    if not it or not c: miss.append(j["idx"]); continue
    if "broll-blurred" in it.GetMediaPoolItem().GetClipProperty("File Path"): continue
    L=it.GetDuration(); zx=it.GetProperty("ZoomX"); ti=it.GetProperty("Tilt")
    tl.DeleteClips([it])
    fps=float(c.GetClipProperty("FPS") or 30)
    n=mp.AppendToTimeline([{"mediaPoolItem":c,"startFrame":0,"endFrame":round(L*fps/30),"trackIndex":2,"recordFrame":rec,"mediaType":1}])
    if n:
        n[0].SetProperty("ZoomX",zx); n[0].SetProperty("ZoomY",zx); n[0].SetProperty("Tilt",ti); n[0].SetClipColor("Orange"); done+=1
pm.SaveProject()
result={"swapped":done,"missing":miss,"v2":len(tl.GetItemListInTrack("video",2))}
