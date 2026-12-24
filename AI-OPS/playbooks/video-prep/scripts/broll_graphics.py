#!/usr/bin/env python3
"""Graphics over quiet b-roll (McKay's feedback 2026-12-16, muvori fidget toys).

Runs after broll_plan.py (it is called at the end of the broll-plan step). Finds b-roll shots in
_ai/broll-plan.json that are long enough, show one product clearly (name tag set) and have an empty
corner (empty_zones from the b-roll index), then has the local AI write one short fact card per shot
about THAT product, from facts McKay never says on camera. Renders the cards with the v1 floating-type
template into the empty corner and writes _ai/broll-graphics.json (+ .md). resolve_build.py places
them on V5 by timeline time and keeps the name tag out of the card's corner.

2026-12-16 (McKay's feedback): a title card over a still opening shot; fact cards only with facts specific to
the product on screen; facts every product shares (care, age) only where he talks about that topic ("topic"
slots, corner chosen at build time when the A-roll is on screen); spec lists on long shots with an empty side.
Rendered as 1 s masters in the project's style (scripts/gfx.py); resolve_build.py makes the clips.

Usage: python broll_graphics.py <project> [--no-llm] [--no-render] [--dry-run]
"""
import argparse, json, os, re, subprocess, sys, urllib.request
from pathlib import Path
import sys as _sys
from pathlib import Path as _P
_sys.path.insert(0, str(_P(__file__).resolve().parents[3] / "scripts"))
from product_files import product_files  # noqa: E402  (Product Info folder, or _ai/products in older projects)

# Version work roots: the project arg is the WORK root. Default version work root is the
# project root; version N>=2 work root is <project>/version N (holds _ai, Assets, Edit Log)
# and source footage stays at the SOURCE root: AIOPS_SOURCE_ROOT if set, else the parent of
# a "version N" work root that has A-Roll/B-Roll, else the work root itself.
def version_number(work):
    try:
        n = int(os.environ.get("AIOPS_VERSION") or 0)
    except ValueError:
        n = 0
    if n >= 1:
        return n
    m = re.fullmatch(r"version (\d+)", Path(work).name, re.I)
    return int(m.group(1)) if m else 1


def source_root(work):
    work = Path(work)
    env = os.environ.get("AIOPS_SOURCE_ROOT")
    if env:
        return Path(env)
    if re.fullmatch(r"version \d+", work.name, re.I) and ((work.parent / "A-Roll").is_dir() or (work.parent / "B-Roll").is_dir()):
        return work.parent
    return work


def resolve_source(work, rel):
    """A relative source path stored in an index/manifest (A-Roll/Review.mkv) against the source root."""
    p = Path(rel)
    if p.is_absolute():
        return p
    src = source_root(work) / p
    return src if src.exists() or not (Path(work) / p).exists() else Path(work) / p


HERE = Path(__file__).resolve().parent
AI_OPS = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(AI_OPS / "playbooks" / "broll-plan" / "scripts"))

MIN_SHOT = 4.0          # seconds of b-roll needed for a card
SPEC_SHOT = 6.0         # a shot this long with a whole empty side gets a spec list (infographic); was 7.5 (2026-12-16: more)
LEAD_IN = 0.5           # card starts this long after the shot starts
MAX_HOLD = 6.0          # card length
GAP = 4.0               # seconds between any two graphics (was 5)
SKIP_START = 6.0        # never over the hero open
SECONDS_PER_CARD = 45.0 # graphics default over A-roll (2026-12-24): b-roll cards are the exception
HEADLINE_CHARS = 16     # fits one line of the 96 px headline inside a corner
DETAIL_CHARS = 34
CORNERS = ["top-left", "top-right", "bottom-left"]  # bottom-right is never auto-chosen (2026-12-24)
SKIP_INFO = ("asin", "best sellers", "manufacturer", "part number", "brand name", "number of items",
             "unit count", "number of packs", "item dimensions", "customer reviews", "date first")

PROMPT_DEFAULT = """You write on-screen graphics for McKay's product review video (GoTechGeek).
Each graphic sits in an empty corner for a few seconds. You get the VIDEO SUBJECT, SLOTS, FACTS per product
(numbered; [shared] means every product has it), what McKay SAYS, and GRAPHICS ALREADY USED.
Reply with JSON only:
{"cards":[
 {"slot":"S2","fact":"P1F4","kicker":"2-3 words","headline":"max 16 characters","detail":"max 34 characters"},
 {"slot":"S3","facts":["P2F1","P2F5"],"kicker":"2-3 words","rows":[["Weight","2.35 oz"],["Size","1.45 x 0.9 in"]]},
 {"slot":"S1","title":["max 18 characters","max 18 characters"],"sub":"max 30 characters","sub_bold":"max 22 characters"}]}
Slot types:
- fact: one fact about THE PRODUCT IN THE SLOT, specific to that product (never a [shared] fact).
  Prefer what makes it different and what McKay never says: mechanism, size, weight, materials, textures.
- spec: an infographic of 2-4 rows (short label, value) about the product in the slot. Real values from its facts only.
- topic: the slot names its fact (one every product shares, and McKay talks about it right then).
  Write the card for that fact; say it applies to all of them when that is true.
- title: the opening shot. title = the video subject in 2 short lines; sub + sub_bold = one interesting, true fact
  about the products (for example a number they share).
Rules:
- Graphics default over A-roll, not b-roll. Fill a slot only when the information is not visible in the shot and no A-roll graphic covers it. Leaving slots empty is correct. Two slots may use the same kind of fact for different products.
- Never reuse a fact. Never repeat a graphic already used.
- Concrete: real numbers and words from the facts. Never invent. If two facts give different numbers for the
  same thing, skip that thing.
- No prices, ratings, sales rank, marketing lines, or color (the viewer already sees the color).
- headline: the key value (for example "2.35 OZ", "8 METAL BALLS"). kicker: what it is about. detail: one short supporting line."""


def _local_prompt():
    f = AI_OPS / "playbooks" / "video-prep" / "prompts" / "broll-graphics.md"
    try:
        t = f.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n")
    except OSError:
        t = PROMPT_DEFAULT
    try:  # McKay's rules from Cutroom "Direct the AI" (2026-12-17)
        sys.path.insert(0, str(AI_OPS / "scripts")); import directions as _dir
        return _dir.apply("broll-graphics", t)
    except Exception as _e:  # noqa: BLE001
        print(f"Your rules were not added ({_e}); using the default instructions.")
        return t


def short_name(stem):
    title = re.sub(r"^[A-Z0-9]{10} - ", "", stem)
    return " ".join(re.split(r"[,.(]| - 20\d\d", title)[0].split()[:6]).strip()


def product_facts(ai):
    """name -> list of fact strings from the product file (About this item, box, product information)."""
    out = {}
    for f in product_files(source_root(ai.parent)):
        text = f.read_text(encoding="utf-8", errors="replace")
        facts, sec = [], ""
        for line in text.splitlines():
            if line.startswith("## "):
                sec = line[3:].strip().lower()
                continue
            s = line.strip()
            if sec == "about this item" and s.startswith("- "):
                facts.append(s[2:][:420])
            elif sec == "what's in the box" and s.startswith("- "):
                facts.append("In the box: " + s[2:][:120])
            elif sec == "product information" and s.startswith("- **"):
                kv = re.sub(r"\*\*", "", s[2:])
                if not any(k in kv.lower() for k in SKIP_INFO):
                    facts.append(kv[:160])
        out[short_name(f.stem)] = facts
    return out


def corner_for(empty):
    """A card corner inside the indexed empty zones, top-left by default
    (2026-12-24). Prefer a top corner whose whole side is empty, so the name
    tag still has the bottom corner of that side. Bottom-left only when it is
    the indexed clear corner and the top corners are not; bottom-right never."""
    e = set(empty or [])
    for side in ("left", "right"):
        if {f"top-{side}", side, f"bottom-{side}"} <= e:
            return f"top-{side}"
    for c in CORNERS:
        side = c.split("-")[1]
        if c in e and (side in e or f"{'bottom' if c.startswith('top') else 'top'}-{side}" in e):
            return c
    return next((c for c in CORNERS if c in e), None)


def existing_windows(ai, with_zone=False):
    """Timeline windows of the quote-anchored graphics, found the same way resolve_build.py places them
    (anchor quote in the transcripts, else anchor time), mapped through the shared assembly."""
    try:
        sys.path.insert(0, str(AI_OPS / "scripts"))
        import assembly
        cut = json.loads((ai / "cut-list.json").read_text(encoding="utf-8"))
        pieces = assembly.build(ai.parent, cut)
        gp = ai / "graphics-plan.json"
        gplan = json.loads(gp.read_text(encoding="utf-8")) if gp.is_file() else {}
        norm = lambda t: re.sub(r"[^a-z0-9 ]", "", (t or "").lower()).split()
        tw = {}
        for f in cut["files"]:
            tp = list((ai / "transcripts").rglob(Path(f["source_file"]).stem + ".json"))
            if tp:
                tw[f["source_file"]] = json.loads(tp[0].read_text(encoding="utf-8"))["words"]
        out = []
        for p_ in gplan.get("products", []):
            for fact in p_.get("facts", []):
                g = fact.get("graphic")
                if not g or g.get("approved") is False:
                    continue
                q, hit = norm(g.get("anchor_quote"))[:5], None
                for f in cut["files"] if q else []:
                    ws = tw.get(f["source_file"], [])
                    toks = [(norm(w["word"]) or [""])[0] for w in ws]
                    k = next((i for i in range(len(toks) - len(q) + 1) if toks[i:i + len(q)] == q), None)
                    if k is not None:
                        hit = (f["source_file"], ws[k]["start"]); break
                if not hit:
                    a = float(g.get("anchor_time_seconds") or 0)
                    f = next((f for f in cut["files"] if f.get("duration_seconds", 0) > a), cut["files"][0])
                    hit = (f["source_file"], a)
                t = assembly.src_to_tl(pieces, *hit)
                if t is None:
                    t = assembly.next_kept(pieces, *hit)
                if t is not None:
                    w = (t, t + float(g.get("hold_seconds") or 6))
                    out.append(w + (g.get("zone") or "top-left",) if with_zone else w)
        return out
    except Exception as e:
        print(f"Note: could not place the anchored graphics ({e.__class__.__name__}: {e}); spacing only between new cards.")
        return []


def _examples(area, context):
    """McKay's approved examples for this area (AI-OPS/learning, Review page in Cutroom), most relevant first."""
    try:
        import learning
        return learning.examples_block(area, context)
    except Exception:
        return ""


def llm(system, user):
    base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1"); model = os.environ.get("AIOPS_LLM_MODEL", "qwen4")
    payload = {"model": model, "temperature": 0.2, "max_tokens": 3000, "chat_template_kwargs": {"enable_thinking": False},
               "messages": [{"role": "system", "content": system + _examples("graphics", user[:6000])}, {"role": "user", "content": user}]}
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        data = json.loads(r.read())
    try:
        f = os.environ.get("AIOPS_USAGE_FILE")
        if f and data.get("usage"):
            with open(f, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"stage": "broll-graphics", "in": data["usage"].get("prompt_tokens", 0),
                                     "out": data["usage"].get("completion_tokens", 0)}) + "\n")
    except Exception:
        pass
    m = re.search(r"\{.*\}", data["choices"][0]["message"]["content"], re.S)
    return json.loads(m.group(0)) if m else {}


def llm_up():
    base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1")
    try:
        urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5); return True
    except Exception:
        return False


def fit(text, n):
    """Upper case, cut at a word boundary to at most n characters (never mid-word)."""
    t = " ".join((text or "").upper().split())
    if len(t) <= n:
        return t
    cut = t[:n + 1].rsplit(" ", 1)[0]
    return cut.rstrip(",;:-/ ") if cut else t[:n]


def cut_words(text, n):
    """At most n characters, cut at a word boundary (never mid-word)."""
    t = " ".join((text or "").split())
    if len(t) <= n:
        return t
    return t[:n + 1].rsplit(" ", 1)[0].rstrip(",;:-/ ")


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:30]


def shared_facts(facts):
    """(product, fact) pairs whose fact (product names removed) appears for EVERY product, e.g. care or age range.
    McKay 2026-12-16: those are not about the product on screen; show them only where he talks about the topic."""
    names = list(facts)
    if len(names) < 2:
        return set()
    norm = lambda t, n: " ".join(re.sub(re.escape(n.split()[0]), "", t, flags=re.I).lower().split())
    common = set.intersection(*[{norm(f, n) for f in fl} for n, fl in facts.items()])
    return {(n, f) for n, fl in facts.items() for f in fl if norm(f, n) in common}


STOP = set("with that this from your their they into have will more than when what about each also just very".split())
SYN = {"clean": ["wash", "washable", "clean"], "wipe": ["wash", "wipe", "clean"], "years": ["age", "kids", "teen", "adult"],
       "silicone": ["silicone"], "metal": ["metal", "bearing"]}


def keywords(fact):
    words = [w for w in re.findall(r"[a-z]{4,}", fact.split(":", 1)[-1].lower()) if w not in STOP]
    out = set(words)
    for w in words:
        out.update(SYN.get(w, []))
    return out


def side_empty(empty, corner):
    side = corner.split("-")[1]
    return {f"top-{side}", side, f"bottom-{side}"} <= set(empty or [])


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("project")
    ap.add_argument("--no-llm", action="store_true"); ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(); project = Path(args.project); ai = project / "_ai"
    plan = json.loads((ai / "broll-plan.json").read_text(encoding="utf-8"))
    items, lines = plan.get("items", []), plan.get("lines", [])
    broll_s = sum(i["tl_end"] - i["tl_start"] for i in items)
    cap = max(1, round(broll_s / SECONDS_PER_CARD))
    busy = existing_windows(ai)
    total = plan.get("timeline_seconds", 0)
    if total:
        busy.append((total - 8.5, total))  # end card
    free = lambda a, b: not any(a < y + GAP and b + GAP > x for x, y in busy)
    says = lambda a, b: " ".join(l["text"] for l in lines if l["end"] > a and l["start"] < b)[:200]
    slots = []
    # 0) title card over a still opening shot (McKay: a static top-down with nothing moving needs text)
    first = next((i for i in items if i["tl_start"] < 8 and i["tl_end"] - i["tl_start"] >= 2.5
                  and (i.get("motion") or 99) < 15 and not i.get("product")), None)
    if first:
        a = first["tl_start"] + 0.2; h = round(min(5.0, first["tl_end"] - a - 0.2), 2)
        slots.append({"kind": "title", "tl_start": round(a, 2), "hold": h, "item_tl_start": first["tl_start"], "product": "",
                      "corner": corner_for(first.get("empty_zones")) or "auto", "motion": first.get("motion") or 0})
        busy.append((a, a + h))
    # 1) topic slots (first: they match what he says): a fact every product shares (care, age...) goes where he talks about that topic
    facts = product_facts(ai)
    fid, ftxt = {}, []
    shared = shared_facts(facts)
    for pi, (name, fl) in enumerate(facts.items(), 1):
        ftxt.append(f"\n{name}:")
        for fi, fx in enumerate(fl, 1):
            fid[f"P{pi}F{fi}"] = (name, fx)
            ftxt.append(f"P{pi}F{fi}: {'[shared] ' if (name, fx) in shared else ''}{fx}")
    seen_topics = set()
    for k, (name, fx) in fid.items():
        if (name, fx) not in shared or len([s for s in slots if s["kind"] == "topic"]) >= 2:
            continue
        topic = fx.split(":", 1)[0].lower()
        if topic in seen_topics:
            continue
        kw = keywords(fx)
        ln = next((l for l in lines if kw & set(re.findall(r"[a-z]{4,}", l["text"].lower()))), None)
        if not ln:
            continue
        a = ln["start"]; h = round(min(MAX_HOLD, max(3.5, ln["end"] - ln["start"] + 1.5)), 2)
        if a < SKIP_START or not free(a, a + h):
            continue
        it = next((i for i in items if i["tl_start"] <= a + h / 2 < i["tl_end"]), None)
        slots.append({"kind": "topic", "tl_start": round(a, 2), "hold": h, "item_tl_start": it["tl_start"] if it else None,
                      "product": "", "fact_id": k, "corner": (corner_for(it.get("empty_zones")) if it else None) or "auto",
                      "motion": 0})
        busy.append((a, a + h)); seen_topics.add(topic)
    # 2) product slots: long, one product named on screen, empty corner, away from other graphics
    cands = []
    for it in items:
        dur = it["tl_end"] - it["tl_start"]
        corner = corner_for(it.get("empty_zones"))
        if dur < MIN_SHOT or not it.get("product") or not corner or it["tl_start"] < SKIP_START:
            continue
        t0 = it["tl_start"] + LEAD_IN; hold = round(min(MAX_HOLD, dur - LEAD_IN - 0.3), 2)
        kind = "spec" if dur >= SPEC_SHOT and side_empty(it.get("empty_zones"), corner) else "fact"
        cands.append({"kind": kind, "tl_start": round(t0, 2), "hold": hold, "item_tl_start": it["tl_start"],
                      "product": it["product"], "corner": corner, "motion": it.get("motion") or 0, "clip": it["clip"]})
    cands.sort(key=lambda c: (-c["hold"], c["motion"]))   # longest, calmest first
    n_prod = 0
    for spread in (True, False):  # first one slot per product, then the rest
        for c in cands:
            if n_prod >= cap or c in slots:
                continue
            if spread and any(s["product"] == c["product"] for s in slots):
                continue
            if not free(c["tl_start"], c["tl_start"] + c["hold"]):
                continue
            slots.append(c); busy.append((c["tl_start"], c["tl_start"] + c["hold"])); n_prod += 1
    slots.sort(key=lambda c: c["tl_start"])
    for i, s in enumerate(slots):
        s["id"] = f"S{i + 1}"
    print(f"B-roll {broll_s:.0f}s, cap {cap} product cards, {len(cands)} quiet shots with an empty corner; "
          f"{len(slots)} slots ({', '.join(s['kind'] for s in slots)})")
    for s in slots:
        print(f"  {s['id']} {s['kind']} {s['tl_start']:.1f}s for {s['hold']}s, {s['product'] or 'all'}, {s['corner']}")
    cards = []
    if slots and not args.no_llm:
        used = []
        gp = ai / "graphics-plan.json"
        if gp.is_file():
            for p in json.loads(gp.read_text(encoding="utf-8")).get("products", []):
                for f in p.get("facts", []):
                    g = f.get("graphic")
                    if g and g.get("approved") is not False and g.get("headline"):
                        used.append(f"{g['headline']} ({g.get('detail', '')})")
        subject = re.sub(r"^\d{4}-\d{2}-\d{2} - ", "", source_root(project).name)
        seen_f, seen_h = set(), set()
        by_id = {s["id"]: s for s in slots}
        bad = lambda t: re.search(r"\$|\bprice\b|\bstars?\b|\brating|\bcolou?r\b", t or "", re.I)
        topic_facts = [s["fact_id"] for s in slots if s["kind"] == "topic"]
        started = False
        for rnd in range(2):   # second round only for slots the local AI left empty
            todo = [s for s in slots if not s.get("card")]
            if not todo:
                break
            desc = []
            for s in todo:
                d = f"{s['id']} | {s['kind']} | " + (s["product"] or "all products")
                if s["kind"] == "topic":
                    d += f" | fact {s['fact_id']} (write kicker, headline, detail for it)"
                if s["kind"] == "title" and topic_facts:
                    d += f" | do not use {', '.join(topic_facts)} (another slot shows it)"
                if s["kind"] != "title":
                    d += f" | he says then: \"{says(s['tl_start'] - 2, s['tl_start'] + s['hold'])}\""
                desc.append(d)
            done_txt = [x["card"]["headline"] for x in slots if x.get("card")]
            user = (f"VIDEO SUBJECT: {subject}\n\nSLOTS (write one graphic for EACH):\n" + "\n".join(desc) + "\n\nFACTS:" + "\n".join(ftxt) +
                    "\n\nMcKAY SAYS (whole video):\n" + (" ".join(l.get("text", "") for l in lines)[:6000] or "(not available)") +
                    "\n\nGRAPHICS ALREADY USED:\n" + ("\n".join(used + done_txt) or "none"))
            if not llm_up():
                subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "start"]); started = True
            try:
                res = llm(_local_prompt(), user)
            except Exception as e:
                print(f"Local AI failed: {e}"); res = {}
            for c in res.get("cards", []):
                s = by_id.get(c.get("slot"))
                if not s or s.get("card"):
                    continue
                if s["kind"] == "title":
                    tl_ = [fit(x, 18) for x in (c.get("title") or [])[:2] if x]
                    if tl_ and not bad(" ".join(tl_) + (c.get("sub") or "")):
                        s["element"] = "title_card"
                        s["card"] = {"title": tl_, "sub": cut_words(c.get("sub"), 34), "sub_bold": cut_words(c.get("sub_bold"), 24),
                                     "headline": " ".join(tl_), "fact": "title"}
                    continue
                if s["kind"] == "spec":
                    ids = [x for x in (c.get("facts") or []) if x in fid]
                    rows = [[str(k)[:14], str(v)[:26]] for k, v in (c.get("rows") or [])[:4] if k and v]
                    if len(rows) >= 2 and (not ids or all(fid[x][0] == s["product"] for x in ids)) and not bad(json.dumps(rows)):
                        s["element"] = "spec_list"
                        s["card"] = {"kicker": fit(c.get("kicker") or s["product"].split()[0] + " specs", 24), "rows": rows,
                                     "headline": "spec list " + s["product"].split()[0], "fact": "; ".join(fid[x][1][:60] for x in ids)}
                        continue
                fkey = s.get("fact_id") if s["kind"] == "topic" else c.get("fact")
                f = fid.get(fkey)
                head = (c.get("headline") or "").strip().upper()
                if not f or fkey in seen_f or head in seen_h:
                    continue
                if s["kind"] not in ("topic",) and f[0] != s["product"]:
                    print(f"  dropped {s['id']}: fact {fkey} is about {f[0]}, shot shows {s['product']}"); continue
                if s["kind"] != "topic" and (f[0], f[1]) in shared:
                    print(f"  dropped {s['id']}: {fkey} is shared by every product (only where he talks about it)"); continue
                if not head or len(head) > HEADLINE_CHARS:
                    print(f"  dropped {s['id']}: headline '{head}' empty or longer than {HEADLINE_CHARS} characters"); continue
                if bad(head + " " + (c.get("detail") or "") + " " + (c.get("kicker") or "")):
                    print(f"  dropped {s['id']}: price, rating or color"); continue
                s["element"] = "fact_card"
                s["card"] = {"kicker": fit(c.get("kicker"), 24), "headline": head, "detail": d_ if len(d_ := " ".join((c.get("detail") or "").upper().split())) <= DETAIL_CHARS else "",
                             "fact": f[1]}
                seen_f.add(fkey); seen_h.add(head)
            print(f"Round {rnd + 1}: {sum(1 for x in slots if x.get('card'))} of {len(slots)} graphics written")
        if started or os.environ.get("AIOPS_STAGE") == "broll-plan":
            subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "stop"])
        cards = [s for s in slots if s.get("card")]
        print(f"Local AI wrote {len(cards)} of {len(slots)} graphics")
    if args.dry_run:
        for s in cards:
            print(f"  {s['id']} {s['element']} | {json.dumps(s['card'])[:160]}")
        return 0
    # 3) render: one 1 s master per graphic in the project's style; resolve_build makes the clip (length, corner)
    if cards and not args.no_render:
        sys.path.insert(0, str(AI_OPS / "scripts")); import gfx
        out_dir = project / "Assets" / "graphics" / "broll-cards"
        for s in cards:
            name = f"{int(round(s['tl_start'] * 10)):05d}_{s['kind']}_{slug(s['card']['headline'])}"
            m = out_dir / f"{name}.master.mov"
            fields = ({"title": s["card"]["title"], "sub": s["card"]["sub"], "sub_bold": s["card"]["sub_bold"]} if s["element"] == "title_card"
                      else {"kicker": s["card"]["kicker"], "rows": s["card"]["rows"]} if s["element"] == "spec_list"
                      else {"kicker": s["card"]["kicker"], "headline": s["card"]["headline"], "detail": s["card"]["detail"]})
            try:
                _, secs = gfx.render_master(project, s["element"], fields, m)
                s["master"] = str(m.relative_to(project)).replace("\\", "/")
                print(f"{'Rendered' if secs else 'Unchanged'} {m.name}" + (f" in {secs}s" if secs else ""))
            except Exception as e:
                print(f"FAILED {m.name}: {e}")
    keep = ("id", "kind", "element", "tl_start", "hold", "item_tl_start", "product", "corner", "card", "master")
    doc = {"source_root": str(source_root(project)), "version": version_number(project), "cap": cap, "broll_seconds": round(broll_s, 1),
           "cards": [{k: s[k] for k in keep if k in s} for s in cards if s.get("master") or args.no_render]}
    (ai / "broll-graphics.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    md = ["# Graphics over b-roll", "", f"{len(doc['cards'])} graphics (cap {cap} product cards for {broll_s:.0f}s of b-roll).", "",
          "| Time | Type | Product | Corner | Graphic | From fact |", "|---|---|---|---|---|---|"]
    for c in doc["cards"]:
        m_, s_ = divmod(c["tl_start"], 60)
        txt = (" / ".join(c["card"]["title"]) + " · " + c["card"]["sub"] + " " + c["card"]["sub_bold"] if c["element"] == "title_card"
               else "; ".join(f"{k}: {v}" for k, v in c["card"]["rows"]) if c["element"] == "spec_list"
               else f"{c['card']['kicker']} / **{c['card']['headline']}** / {c['card']['detail']}")
        md.append(f"| {int(m_):02d}:{s_:04.1f} ({c['hold']}s) | {c['element']} | {c['product'] or 'all'} | {c['corner']} | {txt} | {c['card']['fact'][:80]} |")
    (ai / "broll-graphics.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Wrote _ai/broll-graphics.json and .md: {len(doc['cards'])} graphics")
    return 0


if __name__ == "__main__":
    sys.exit(main())
