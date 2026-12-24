"""Compare two runs of the b-roll index and A-roll framing on the same project (e.g. Qwen4 vs Qwen3.5 4B).
Usage: python model_compare.py <baseline _ai folder> <new _ai folder>
Matches segments by clip and start time, then reports per field how often they agree, plus time per segment."""
import json, sys, statistics
from pathlib import Path


def segs(ai, kind):
    d = json.loads((Path(ai) / f"{kind}-index.json").read_text(encoding="utf-8"))
    out = {}
    for c in d["clips"]:
        for s in c["segments"]:
            out[(c["source_file"], round(s["start"]))] = s
    return d, out


def fz(v):
    return tuple(sorted(v or [])) if isinstance(v, list) else v


FIELDS = {"broll": ["product", "shot_type", "usable", "activity", "empty_area"],
          "aroll": ["showing_product", "product_shown", "shot_type", "face.position", "free_zones", "steady"]}


PRODUCT_WORDS = []   # first word of each product name (e.g. peko, rilo, sova), filled from the project's product key


def prod(v):
    """Which product(s) an answer names, ignoring wording: 'several' for 2+, 'none', or the product's first word."""
    t = str(v or "").lower()
    hits = sorted({w for w in PRODUCT_WORDS if w in t})
    if len(hits) > 1 or "several" in t:
        return "several"
    if hits:
        return hits[0]
    return "none" if t in ("", "none") else "other: " + t[:30]


def get(s, f):
    for k in f.split("."):
        s = (s or {}).get(k) if isinstance(s, dict) else None
    return prod(s) if f in ("product", "product_shown") else fz(s)


base, new = sys.argv[1], sys.argv[2]
try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "playbooks" / "broll-index" / "scripts"))
    from evaluate_broll import product_names
    PRODUCT_WORDS = sorted({n.split()[0].lower() for n in product_names(Path(sys.argv[3]) if len(sys.argv) > 3 else Path(new).parent)})
except Exception as e:
    print("product names not found:", e)
for kind in ("broll", "aroll"):
    try:
        bd, b = segs(base, kind); nd, n = segs(new, kind)
    except OSError as e:
        print(kind, "missing:", e); continue
    common = [k for k in n if k in b]
    print(f"\n== {kind}: baseline {bd.get('model')} vs new {nd.get('model')}, {len(common)} matching segments "
          f"(baseline {len(b)}, new {len(n)})")
    for f in FIELDS[kind]:
        agree = sum(get(b[k], f) == get(n[k], f) for k in common)
        print(f"  {f:16s} agree {agree}/{len(common)}")
    for label, d in (("baseline", b), ("new", n)):
        t = [s.get("processing_seconds", 0) for s in d.values() if not s.get("reused_from")]
        if t:
            print(f"  {label:8s} AI calls {len(t)}, median {statistics.median(t):.1f} s, total {sum(t) / 60:.1f} min"
                  + (f", reused {sum(1 for s in d.values() if s.get('reused_from'))}, strips {sum(1 for s in d.values() if s.get('strip'))}" if label == "new" else ""))
    diffs = [k for k in common if any(get(b[k], f) != get(n[k], f) for f in FIELDS[kind][:2])]
    for k in diffs[:12]:
        print(f"  DIFF {k[0].split('/')[-1]} @{k[1]}s: " + "; ".join(
            f"{f}: {get(b[k], f)} -> {get(n[k], f)}" for f in FIELDS[kind][:3] if get(b[k], f) != get(n[k], f)))
