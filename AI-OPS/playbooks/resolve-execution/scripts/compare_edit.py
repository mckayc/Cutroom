#!/usr/bin/env python3
"""Compare McKay's edited timeline with the original footage and with what the AI proposed.

Reads his timeline from Resolve (read only; reopens whatever he had open), then measures:
  cuts      word by word: AI cut / he kept (over-cut), he cut / AI kept (missed), per AI cut reason
            how often he agreed; his padding around words and the pauses he keeps vs the AI's
  runtime   raw, AI, his
  a/b roll  face on screen %, b-roll shots, shot length, reuse, opening on b-roll; vs the AI plan
  graphics  kept, deleted, moved, added vs the AI's rendered graphics
Writes _ai/compare/<timeline>.json and .md (Cutroom shows them; Claude reads the .md).

Usage: aiops.py compare-edit <project> --timeline "<name>"
"""
import argparse, json, re, statistics, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from resolve_build import connect, project_name, source_root, version_number, FPS  # noqa: E402

VIDEO = {".mkv", ".mp4", ".mov", ".avi", ".mts", ".m2ts", ".webm"}


def read_timeline(project, tl_name):
    resolve = connect(launch=False)
    pm = resolve.GetProjectManager()
    cur = pm.GetCurrentProject(); cur_name = cur.GetName() if cur else None
    ct = cur.GetCurrentTimeline() if cur else None; ct_name = ct.GetName() if ct else None
    name = project_name(project)
    if cur_name != name:
        pm.SaveProject()
    pr = pm.LoadProject(name) if cur_name != name else cur
    tl = next((pr.GetTimelineByIndex(i) for i in range(1, pr.GetTimelineCount() + 1)
               if pr.GetTimelineByIndex(i).GetName() == tl_name), None) if pr else None
    if not tl:
        raise SystemExit(f"Timeline '{tl_name}' not found in the Resolve project '{name}'.")
    st = tl.GetStartFrame()
    fps = float(tl.GetSetting("timelineFrameRate") or FPS)
    tracks = {}; track_names = {}
    for i in range(1, tl.GetTrackCount("video") + 1):
        items = []
        for it in tl.GetItemListInTrack("video", i) or []:
            mpi = it.GetMediaPoolItem()
            path = mpi.GetClipProperty("File Path") if mpi else ""
            cf = float((mpi.GetClipProperty("FPS") if mpi else 0) or fps)
            items.append({"path": path, "name": it.GetName(), "cfps": cf, "src_in": it.GetSourceStartFrame(),
                          "src_out": it.GetSourceEndFrame(), "rec": (it.GetStart() - st) / fps,
                          "dur": it.GetDuration() / fps, "enabled": it.GetClipEnabled() if hasattr(it, "GetClipEnabled") else True})
        tracks[i] = items
        track_names[i] = tl.GetTrackName("video", i) if hasattr(tl, "GetTrackName") else f"V{i}"
    length = (tl.GetEndFrame() - st) / fps
    if cur_name and cur_name != name:
        p0 = pm.LoadProject(cur_name)
        if p0 and ct_name:
            for i in range(1, p0.GetTimelineCount() + 1):
                if p0.GetTimelineByIndex(i).GetName() == ct_name:
                    p0.SetCurrentTimeline(p0.GetTimelineByIndex(i))
    return tracks, length, track_names


def union(rs):
    out = []
    for a, b in sorted(rs):
        if out and a <= out[-1][1] + 0.02:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def inside(t, rs):
    return any(a <= t <= b for a, b in rs)


def pct(xs, q):
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 3)


def pad_stats(ranges, words):
    heads, tails, gaps = [], [], []
    for a, b in ranges:
        ws = [w for w in words if a <= (w["start"] + w["end"]) / 2 <= b]
        if not ws:
            continue
        heads.append(max(0.0, ws[0]["start"] - a)); tails.append(max(0.0, b - ws[-1]["end"]))
        gaps += [y["start"] - x["end"] for x, y in zip(ws, ws[1:]) if y["start"] - x["end"] > 0.15]
    return {"head_median": pct(heads, .5), "tail_median": pct(tails, .5),
            "pause_median": pct(gaps, .5), "pause_p90": pct(gaps, .9), "pause_max": round(max(gaps), 2) if gaps else None,
            "pauses_over_0_5": sum(g > 0.5 for g in gaps)}


FILLERS = {"um", "uh", "like", "well", "you know", "i mean", "kind of", "sort of", "basically", "so yeah", "yeah"}
STARTERS = {"and", "so", "but", "then", "and then", "and so", "or", "also", "now", "okay", "ok", "alright", "honestly"}


def norm(t):
    return re.sub(r"[^a-z0-9' ]", "", t.lower()).split()


def classify(span, words):
    """Why McKay (or the AI) removed this: repeat/restart, sentence starter, filler, aside, timing noise, other."""
    toks = norm(span["words"])
    txt = " ".join(toks)
    after = [w for w in words if span["end"] < w["start"] <= span["end"] + 6][:14]
    before = [w for w in words if span["start"] - 3 <= w["start"] < span["start"]]
    at = norm(" ".join(w["word"] for w in after))
    if toks and len(toks) >= 1:
        grams = {tuple(toks[i:i + 2]) for i in range(len(toks) - 1)} | ({(toks[0],)} if len(toks) == 1 else set())
        nxt = {tuple(at[i:i + 2]) for i in range(len(at) - 1)} | ({(at[0],)} if at else set())
        if len(toks) >= 2 and grams & nxt or (len(toks) == 1 and at[:1] == toks):
            return "repeat"
    if txt in FILLERS or all(t in {"um", "uh", "like", "i", "mean", "you", "know"} for t in toks):
        return "filler"
    prev_end = before[-1]["word"].strip() if before else "."
    if txt in STARTERS and (re.search(r"[.!?,]$", prev_end) or not before):
        return "starter"
    if len(toks) >= 12:
        return "aside"
    if len(toks) == 1 and before and not re.search(r"[.!?,]$", prev_end):
        return "timing"
    return "other"


def text_in(words, ranges, a, b):
    return " ".join(w["word"].strip() for w in words if a <= w["start"] <= b and inside((w["start"] + w["end"]) / 2, ranges))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("project"); ap.add_argument("--timeline", required=True)
    args = ap.parse_args()
    project = Path(args.project); ai = project / "_ai"
    tracks, length, track_names = read_timeline(project, args.timeline)
    cut = json.loads((ai / "cut-list.json").read_text(encoding="utf-8")) if (ai / "cut-list.json").is_file() else None
    trans = {}
    for t in (ai / "transcripts").rglob("*.json"):
        d = json.loads(t.read_text(encoding="utf-8"))
        al = ai / "aligned" / (t.stem + ".json")      # exact word times + recovered repeats, as the cut list used
        if al.is_file():
            d = {**d, "words": json.loads(al.read_text(encoding="utf-8"))["words"]}
        trans[Path(d["source_file"]).name.lower()] = d
    aroll_names = set(trans)
    # ---- cuts
    his = {}
    for track in tracks.values():
        for it in track:
            n = Path(it["path"]).name.lower()
            if n in aroll_names:
                his.setdefault(n, []).append((it["src_in"] / it["cfps"], it["src_out"] / it["cfps"]))
    files, spans, reasons = [], [], {}
    tot = {"raw": 0.0, "ai": 0.0, "his": 0.0}
    his_pad_all, ai_pad_all = [], []
    agree_words = {"both_kept": 0, "both_cut": 0, "ai_overcut": 0, "ai_missed": 0}
    for n, d in sorted(trans.items()):
        words = d.get("words", [])
        raw = d.get("duration_seconds", 0)
        h = union(his.get(n, []))
        entry = next((f for f in (cut or {}).get("files", []) if Path(f["source_file"]).name.lower() == n), None)
        a = union([(k["start"], k["end"]) for k in entry["keep_ranges"]]) if entry else None
        removals = entry.get("removals", []) if entry else []
        tot["raw"] += raw; tot["his"] += sum(y - x for x, y in h)
        if a is not None:
            tot["ai"] += sum(y - x for x, y in a)
        used = bool(h)
        files.append({"file": n, "raw": round(raw, 1), "his": round(sum(y - x for x, y in h), 1),
                      "ai": round(sum(y - x for x, y in a), 1) if a is not None else None, "used": used})
        if not used:
            continue  # he did not use this file at all (or used it as b-roll): no word comparison
        files[-1]["his_ranges"] = [[round(x, 3), round(y, 3)] for x, y in h]
        files[-1]["ai_ranges"] = [[round(x, 3), round(y, 3)] for x, y in a] if a is not None else None
        his_pad_all.append(pad_stats(h, words))
        if a is not None:
            ai_pad_all.append(pad_stats(a, words))
            cur = None
            for w in words:
                m = (w["start"] + w["end"]) / 2
                hk, ak = inside(m, h), inside(m, a)
                key = "both_kept" if hk and ak else "both_cut" if not hk and not ak else "ai_overcut" if hk else "ai_missed"
                agree_words[key] += 1
                if key in ("ai_overcut", "ai_missed"):
                    if cur and cur["type"] == key and w["start"] - cur["end"] < 1.0:
                        cur["end"] = w["end"]; cur["words"] += " " + w["word"].strip()
                    else:
                        cur = {"file": n, "source_file": d["source_file"], "type": key, "start": round(w["start"], 2),
                               "end": round(w["end"], 2), "words": w["word"].strip()}
                        spans.append(cur)
                else:
                    cur = None
            for s in spans:
                if s["file"] == n:
                    s["category"] = classify(s, words)
                    s["ai_text"] = text_in(words, a, s["start"] - 2.5, s["end"] + 2.5)
                    s["his_text"] = text_in(words, h, s["start"] - 2.5, s["end"] + 2.5)
                    r = next((r for r in removals if r["start"] - 0.1 <= s["start"] <= r["end"] + 0.1), None)
                    e = next((e for e in entry.get("mckay_edits", []) if e["start"] - 0.1 <= s["start"] <= e["end"] + 0.1), None)
                    s["ai_reason"] = (r.get("reason") if r else f"{e['by']} edit: {e['why'][:60]}" if e
                                      else ("trimmed as a pause (word timing)" if s["type"] == "ai_overcut" else ""))
            for r in removals:
                rw = [w for w in words if r["start"] <= (w["start"] + w["end"]) / 2 <= r["end"]]
                if rw:
                    hc = sum(not inside((w["start"] + w["end"]) / 2, h) for w in rw) / len(rw)
                    rs = reasons.setdefault(r.get("reason", "other"), {"ai_cuts": 0, "he_agreed": 0, "examples_kept": []})
                    rs["ai_cuts"] += 1
                    if hc >= 0.5:
                        rs["he_agreed"] += 1
                    elif len(rs["examples_kept"]) < 4:
                        rs["examples_kept"].append(r.get("words", "")[:80])
    for v in reasons.values():
        v["agree_percent"] = round(100 * v["he_agreed"] / v["ai_cuts"]) if v["ai_cuts"] else None
    avg = lambda L, k: round(statistics.median([x[k] for x in L if x[k] is not None]), 3) if [x for x in L if x[k] is not None] else None
    pad_keys = ["head_median", "tail_median", "pause_median", "pause_p90", "pause_max"]
    padding = {"his": {k: avg(his_pad_all, k) for k in pad_keys}, "ai": {k: avg(ai_pad_all, k) for k in pad_keys}}
    # ---- a/b roll
    def is_broll_track(i):
        n = (track_names.get(i) or "").lower()
        return ("b-roll" in n or "broll" in n) if n else i in (2, 3)
    broll_tracks = [i for i in tracks if is_broll_track(i)] or [i for i in (2, 3) if i in tracks]
    broll = [it for i in broll_tracks for it in tracks.get(i, []) if Path(it["path"]).suffix.lower() in VIDEO
             and "graphics" not in it["path"].lower().replace("\\", "/") and it.get("enabled", True)]
    per_track = {}
    for i in sorted(tracks):
        its = [it for it in tracks[i] if it.get("enabled", True)]
        cov_i = union([(it["rec"], it["rec"] + it["dur"]) for it in its])
        per_track[track_names.get(i) or f"V{i}"] = {"track": i, "clips": len(its),
            "coverage_percent": round(100 * sum(min(b, length) - a for a, b in cov_i if a < length) / length) if length else None}
    cover = union([(it["rec"], it["rec"] + it["dur"]) for it in broll])
    covered = sum(min(b, length) - a for a, b in cover if a < length)
    shots = [it["dur"] for it in broll]
    reuse = 0
    for i, x in enumerate(broll):
        for y in broll[i + 1:]:
            if x["path"] == y["path"] and not (x["src_out"] <= y["src_in"] or y["src_out"] <= x["src_in"]):
                reuse += 1
    v1_aroll_as_broll = sum(1 for it in tracks.get(1, []) if Path(it["path"]).name.lower() not in aroll_names
                            and Path(it["path"]).suffix.lower() in VIDEO)
    bp = json.loads((ai / "broll-plan.json").read_text(encoding="utf-8")) if (ai / "broll-plan.json").is_file() else None
    # jump cuts the viewer sees: an A-roll cut with A-roll on screen on both sides (no b-roll, no graphic over it)
    v1 = sorted(tracks.get(1, []), key=lambda it: it["rec"])
    gcover = [(it["rec"], it["rec"] + it["dur"]) for i, tr in tracks.items() if i >= 5 for it in tr]
    jumps = [round(b["rec"], 1) for a_, b in zip(v1, v1[1:])
             if abs(a_["rec"] + a_["dur"] - b["rec"]) < 0.05 and not inside(b["rec"] - 0.03, cover) and not inside(b["rec"] + 0.03, cover)]
    jumps_gfx = [t for t in jumps if inside(t, gcover)]
    ab = {"his": {"face_percent": round(100 * (1 - covered / length)) if length else None, "broll_shots": len(shots),
                  "shot_median": pct(shots, .5), "shot_min": pct(shots, 0), "shot_max": pct(shots, 1), "reused_shots": reuse,
                  "opens_on_broll": inside(0.3, cover), "broll_on_v1": v1_aroll_as_broll,
                  "visible_jump_cuts": [t for t in jumps if t not in jumps_gfx], "jump_cuts_under_graphics": jumps_gfx},
          "ai": ({"face_percent": 100 - bp.get("coverage_percent", 0), "broll_shots": len(bp["items"]),
                  "shot_median": pct([i["tl_end"] - i["tl_start"] for i in bp["items"]], .5)} if bp else None)}
    # ---- graphics
    gfx_his = [Path(it["path"]).name for i, tr in tracks.items() if i >= 4 for it in tr
               if Path(it["path"]).suffix.lower() == ".mov" and "\\tags\\" not in it["path"] and "/tags/" not in it["path"]]
    gdir = project / "Assets" / "graphics"
    gfx_ai = sorted(p.name for p in gdir.glob("*.mov") if not p.name.startswith("unplaced_") and not p.stem.endswith("_prores")) if gdir.is_dir() else []
    man = json.loads((ai / "build-manifest.json").read_text(encoding="utf-8")) if (ai / "build-manifest.json").is_file() else {}
    ai_rec = {g["file"]: g["record"] / FPS for g in man.get("graphics", [])}
    his_rec = {Path(it["path"]).name: it["rec"] for i, tr in tracks.items() if i >= 4 for it in tr}
    graphics = {"his_count": len(gfx_his), "ai_count": len(gfx_ai), "per_minute_his": round(len(gfx_his) / (length / 60), 2) if length else None,
                "kept": [g for g in gfx_ai if g in gfx_his], "deleted": [g for g in gfx_ai if g not in gfx_his],
                "added": [g for g in gfx_his if g not in gfx_ai],
                "moved": [{"file": g, "ai_s": round(ai_rec[g], 1), "his_s": round(his_rec[g], 1)} for g in gfx_his
                          if g in ai_rec and g in his_rec and abs(ai_rec[g] - his_rec[g]) > 1.0]}
    tag_count = sum(1 for tr in tracks.values() for it in tr if "tags" in it["path"].lower())
    cats = {}
    for s_ in spans:
        c = cats.setdefault(s_["type"], {}).setdefault(s_.get("category", "other"), {"count": 0, "words": 0})
        c["count"] += 1; c["words"] += len(s_["words"].split())
    res = {"version": version_number(project), "work_root": str(project), "source_root": str(source_root(project)),
           "categories": cats, "timeline": args.timeline, "compared": time.strftime("%Y-%m-%d %H:%M"), "length": round(length, 1),
           "runtime": {k: round(v, 1) for k, v in tot.items()}, "files": files, "words": agree_words,
           "reasons": reasons, "padding": padding, "spans": spans[:600], "aroll_broll": ab, "graphics": graphics,
           "name_tags_his": tag_count, "per_track": per_track}
    out = ai / "compare"; out.mkdir(exist_ok=True)
    safe = re.sub(r'[\\/:*?"<>|]', "_", args.timeline)
    (out / f"{safe}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    fm = lambda s: f"{int(s // 60)}:{s % 60:04.1f}" if s is not None else "-"
    md = [f"# Compare: {args.timeline}", "", f"Runtime: raw {fm(tot['raw'])}, AI {fm(tot['ai'])}, McKay {fm(tot['his'])} (timeline {fm(length)}).", "",
          f"Words: both kept {agree_words['both_kept']}, both cut {agree_words['both_cut']}, AI cut but McKay kept {agree_words['ai_overcut']}, "
          f"McKay cut but AI kept {agree_words['ai_missed']}.", "", "## AI cut reasons (did McKay agree?)", ""]
    md += [f"- {k}: {v['he_agreed']}/{v['ai_cuts']} ({v['agree_percent']}%)" + (f"; kept e.g. {v['examples_kept']}" if v["examples_kept"] else "")
           for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]["ai_cuts"])]
    md += ["", "## Padding and pauses (seconds, median)", "", f"- McKay: {padding['his']}", f"- AI: {padding['ai']}", "",
           "## A-roll vs b-roll", "", f"- McKay: {ab['his']}", f"- AI plan: {ab['ai']}", f"- Per track: {per_track}", "", "## Graphics", "", f"- {graphics}", "",
           "## Where they differ (first 60)", ""]
    md += [f"- {s['file']} {fm(s['start'])} {'AI cut, McKay kept' if s['type'] == 'ai_overcut' else 'McKay cut, AI kept'}: "
           f"\"{s['words'][:90]}\"" + (f" ({s.get('ai_reason')})" if s.get("ai_reason") else "") for s in spans[:60]]
    (out / f"{safe}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Wrote _ai/compare/{safe}.md: AI over-cut {agree_words['ai_overcut']} words, missed {agree_words['ai_missed']}; "
          f"face {ab['his']['face_percent']}% vs AI {ab['ai']['face_percent'] if ab['ai'] else '-'}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
