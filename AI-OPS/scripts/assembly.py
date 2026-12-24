"""Shared timeline order for every script (b-roll plan, Resolve build, Cutroom review).

Reads _ai/cut-list.json and, if present, _ai/project-plan.json (from McKay's instructions):
  aroll_order  - main A-roll files in the order McKay wants (others follow in name order)
  banana_fill  - [{"in_file": "Review.mkv", "banana_index": 0, "insert_files": ["1.mkv", ...]}]
                 the edited insert files replace that banana hold on V1, in that order.
Returns pieces in timeline order, each {"file", "start", "end", "kind": aroll|hold|insert,
"tl_start", "tl_end", "insert_of"?, "hold_index"?}, so every script maps time the same way.
"""
import json
import re
import sys
from pathlib import Path


def natural(name):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(name))]


def _match(name, files):
    """Match a file named by McKay or the AI ('1', '1.mkv', 'A-Roll/1.mkv') to a cut-list source_file."""
    n = Path(str(name)).name.lower()
    for f in files:
        b = Path(f).name.lower()
        if n in (b, Path(b).stem):
            return f
    return None


def load_plan(project):
    p = Path(project) / "_ai" / "project-plan.json"
    if not p.is_file():
        return {}
    try:
        plan = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError) as e:
        print(f"WARNING assembly: {p} is corrupt or unreadable ({e}); "
              "ignoring the project plan, so A-roll order and banana fills will NOT be applied. "
              "Fix or re-run project-plan before building.", file=sys.stderr)
        return {}
    if not isinstance(plan, dict):
        print(f"WARNING assembly: {p} is not a JSON object; ignoring the project plan, "
              "so A-roll order and banana fills will NOT be applied.", file=sys.stderr)
        return {}
    return plan


def build(project, cut=None, plan=None):
    project = Path(project)
    cut = cut or json.loads((project / "_ai" / "cut-list.json").read_text(encoding="utf-8"))
    plan = load_plan(project) if plan is None else plan
    by_file = {f["source_file"]: f for f in cut["files"]}
    names = list(by_file)
    fills = {}
    inserted = set()
    for bf in plan.get("banana_fill", []) or []:
        if not isinstance(bf, dict):
            print(f"WARNING assembly: banana_fill entry is not an object, skipped: {bf!r}", file=sys.stderr)
            continue
        host = _match(bf.get("in_file", ""), names)
        raw_ins = bf.get("insert_files", []) or []
        ins = []
        for x in raw_ins:
            m = _match(x, names)
            if not m or m == host:
                print(f"WARNING assembly: banana fill insert {x!r} for {bf.get('in_file')!r} "
                      "matches no other A-roll file, skipped.", file=sys.stderr)
            elif m not in ins:
                ins.append(m)
        try:
            idx = int(bf.get("banana_index", 0))
        except (TypeError, ValueError):
            print(f"WARNING assembly: banana_fill for {bf.get('in_file')!r} has a non-numeric "
                  f"banana_index {bf.get('banana_index')!r}, skipped.", file=sys.stderr)
            continue
        if host and ins:
            key = (host, idx)
            if key in fills:  # merge, never silently overwrite an earlier fill for the same hold
                print(f"WARNING assembly: duplicate banana_fill for {host} banana_index {idx}; "
                      "merging insert files in plan order.", file=sys.stderr)
                fills[key] += [m for m in ins if m not in fills[key]]
            else:
                fills[key] = list(ins)
            inserted.update(ins)
        elif raw_ins:
            print(f"WARNING assembly: banana_fill {bf!r} produced no usable insert files; "
                  "those files will not appear in the timeline.", file=sys.stderr)
    # Deterministic banana safety net (2026-12-23, GoTechGeek only): if a banana
    # hold exists, other A-roll files exist, and the plan filled nothing, the other
    # files go into the first banana instead of appending after the review.
    if not fills and len(names) > 1:
        dest = ""
        try:
            vs = json.loads((project / "_ai" / "video-style.json").read_text(encoding="utf-8"))
            dest = str(vs.get("destination") or vs.get("style") or "")
        except (OSError, ValueError):
            pass
        if dest == "GoTechGeek":
            hosts = [f for f in names if by_file[f].get("broll_inserts")]
            planned = {_match(x, names) for x in plan.get("aroll_order", []) or []}
            if len(hosts) == 1:
                host = hosts[0]
                ins = sorted([f for f in names if f != host and f not in planned],
                             key=natural)
                if ins and (not planned or host in planned):
                    fills[(host, 0)] = ins
                    inserted.update(ins)
                    print(f"assembly: banana rule applied, {', '.join(ins)} into "
                          f"the banana in {host}.", file=sys.stderr)
    order = [m for m in (_match(x, names) for x in plan.get("aroll_order", []) or []) if m]
    order = [f for i, f in enumerate(order) if f not in order[:i] and f not in inserted]
    order += sorted([f for f in names if f not in order and f not in inserted], key=natural)

    pieces, t = [], 0.0

    def add(file, a, b, kind, **kw):
        nonlocal t
        pieces.append({"file": file, "start": a, "end": b, "kind": kind, "tl_start": round(t, 3),
                       "tl_end": round(t + b - a, 3), **kw})
        t += b - a

    emitted_fills = set()   # (host, hold_index) already replaced by its insert block
    insert_blocks = {}      # (host, hold_index) -> number of insert blocks emitted
    for f in order:
        entry = by_file[f]
        holds = sorted(entry.get("broll_inserts", []), key=lambda h: h["source_time"])
        bounds = [(h["source_time"], max(h.get("source_end", h["source_time"]), h["source_time"]))
                  for h in holds]
        for k in entry["keep_ranges"]:
            # Split the keep range at every hold boundary it crosses, so a range that only
            # partly overlaps a hold neither swallows the fill nor repeats it.
            cuts = sorted({k["start"], k["end"]} |
                          {b for pair in bounds for b in pair if k["start"] < b < k["end"]})
            for a, b in zip(cuts, cuts[1:]):
                if b <= a:
                    continue
                mid = (a + b) / 2
                hi = next((i for i, (hs, he) in enumerate(bounds) if hs - 0.05 <= mid <= he + 0.05), None)
                if hi is None:
                    add(f, a, b, "aroll")
                elif (f, hi) in fills:
                    if (f, hi) not in emitted_fills:  # exactly one insert block per filled hold
                        emitted_fills.add((f, hi))
                        insert_blocks[(f, hi)] = insert_blocks.get((f, hi), 0) + 1
                        for ins in fills[(f, hi)]:
                            for kk in by_file[ins]["keep_ranges"]:
                                add(ins, kk["start"], kk["end"], "insert", insert_of=f, hold_index=hi)
                    # later keep ranges inside the same filled hold add nothing
                else:
                    add(f, a, b, "hold", hold_index=hi)
    # Self-check: a filled hold that produced no (or several) insert blocks, or an insert
    # file that never appears, means footage would silently vanish from the timeline.
    problems = []
    for (host, hi), ins in sorted(fills.items()):
        n = insert_blocks.get((host, hi), 0)
        if n != 1:
            problems.append(f"banana fill for {host} banana_index {hi} produced {n} insert blocks "
                            f"(expected 1); insert files: {', '.join(ins)}")
    for ins in sorted(inserted):
        n = sum(ins in v for v in fills.values())
        if n > 1:
            problems.append(f"insert file {ins} is assigned to {n} different banana holds, "
                            "so it would play more than once")
    present = {p["file"] for p in pieces}
    for ins in sorted(inserted):
        if ins not in present:
            problems.append(f"insert file {ins} does not appear in the timeline at all "
                            "(its banana hold may be cut, out of range, or it has no keep ranges)")
    for msg in problems:
        print(f"WARNING assembly: {msg}. Check _ai/project-plan.json and _ai/cut-list.json "
              "before building.", file=sys.stderr)
    return pieces


def src_to_tl(pieces, file, t):
    """Timeline seconds for source time t in file (None if that moment was cut)."""
    for p in pieces:
        if p["file"] == file and p["start"] - 0.01 <= t <= p["end"] + 0.01:
            return p["tl_start"] + (t - p["start"])
    return None


def next_kept(pieces, file, t):
    later = [p for p in pieces if p["file"] == file and p["start"] >= t]
    return min(later, key=lambda p: p["start"])["tl_start"] if later else None
