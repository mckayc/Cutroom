#!/usr/bin/env python3
"""Graphics coverage planner.

Extracts product facts from _ai/products/*.md, matches them against the
a-roll transcript and b-roll index with the local LLM, and writes a
graphics plan for McKay approval: _ai/graphics-plan.md and .json.
Graphics are pre-rendered only after approval.

Usage: aiops.py graphics-plan <project>
"""
import argparse, hashlib, json, os, re, subprocess, sys, urllib.request
from datetime import datetime
from pathlib import Path
import sys as _sys
from pathlib import Path as _P
_sys.path.insert(0, str(_P(__file__).resolve().parents[3] / "scripts"))
from product_files import product_files  # noqa: E402  (Product Info folder, or _ai/products in older projects)
import graphics_placement  # noqa: E402  (top-left default zone hints)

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


def _local_prompt(name, default):
    """The prompt the local model gets, from playbooks/<playbook>/prompts/<name>.md (editable in
    Cutroom: Instructions on the step). Falls back to the built-in text if the file is missing."""
    import hashlib
    from pathlib import Path as _P
    f = _P(__file__).resolve().parents[1] / "prompts" / f"{name}.md"
    try:
        t = f.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n")
    except OSError:
        return default, ""
    try:  # McKay's rules from Cutroom "Direct the AI" (2026-12-17); default rules switched off are left out
        import sys as _sys
        _sys.path.insert(0, str(_P(__file__).resolve().parents[3] / "scripts")); import directions as _dir
        t = _dir.apply(name, t)
    except Exception as _e:  # noqa: BLE001
        print(f"Your rules were not added ({_e}); using the default instructions.")
    return t, ("" if t == default else "+" + hashlib.sha1(t.encode()).hexdigest()[:6])


PROMPT_VERSION = "graphics-plan-v2"
RULES, _PV = _local_prompt("graphics-plan", RULES_DEFAULT := """You plan on-screen graphics for a GoTechGeek product review video.
Given product facts, the a-roll transcript with timestamps, and b-roll
descriptions, classify every fact and propose graphics only for gaps.
Reply with JSON only:
{"facts":[{"fact_index":0,"fact":"copy the numbered fact exactly","status":"said|shown|partial|missing",
  "importance":1-5,"evidence":"timestamp or b-roll segment, or empty",
  "graphic":null or {"headline":"max 6 words, ALL CAPS ok","kicker":"short label",
    "detail":"one short line","card_type":"V1|V2|V3|V4|B1|B2|A1|E1|E3|E4",
    "anchor_quote":"exact transcript words it should appear over, or empty",
    "anchor_time_seconds":0,"hold_seconds":6,"zone":"top-left"}}],
 "summary":"two sentences on coverage and biggest gaps"}

Rules:
- Return exactly one entry per numbered fact, with its fact_index. Never add,
  split, merge, or invent facts. Copy each fact text exactly as given.
- said: McKay states it on camera. shown: visible in b-roll. partial:
  mentioned without the key number or detail. missing: never covered.
- Value test: a graphic must add information McKay does not say, from product information: specs, capacity, compatibility, counts, warnings, comparisons. Propose only for partial or missing facts importance 4 to 5, or said facts importance 5 with a number worth seeing. Skip anything repeating narration or a previous graphic. Shown in b-roll: no graphic.
  Unimportant gaps get graphic null, they go to the end-card summary.
- Long talking-head stretches earn info cards (V1-V4). Steady top-down
  shots earn callouts (B2) and dimension lines (A1). Never propose a
  graphic over b-roll that already shows the thing.
- No exact prices. Relative tiers only: budget, $, $$, premium, $$$$.
- A graphic is about the product he is talking about at its anchor. A fact that every product shares (care,
  age range, materials they all have) is anchored where he talks about that topic, or not at all.
- zone is only a hint and defaults to top-left: the build checks the indexed empty and free zones, face and product position, texture and motion for the shot under the graphic, uses top-right only when top-left is busy or covered, uses bottom-left only when both top corners are busy and bottom-left is indexed clear, and never auto-chooses bottom-right.
- Graphic text short, plain, specific. Real numbers from the facts only.
  Never invent a spec.
- anchor_time_seconds is in the source file named in the transcript.""")
PROMPT_VERSION += _PV



def _u(d):
    """Record local-LLM token usage for the edit log (AIOPS_USAGE_FILE is set by aiops.py)."""
    try:
        f = os.environ.get("AIOPS_USAGE_FILE")
        if f and isinstance(d, dict) and d.get("usage"):
            u = d["usage"]
            with open(f, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"stage": os.environ.get("AIOPS_STAGE", ""),
                                     "in": u.get("prompt_tokens", 0), "out": u.get("completion_tokens", 0)}) + "\n")
    except Exception:
        pass
    return d

def extract_facts(md_text):
    title = ""
    facts = []
    section = ""
    for line in md_text.splitlines():
        if line.startswith("# ") and not title:
            title = line[2:].strip()
        elif line.startswith("## "):
            section = line[3:].strip().lower()
        elif line.startswith("- ") and section.startswith("about"):
            facts.append(line[2:].strip())
    return title, facts


def _examples(area, context):
    """McKay's approved examples for this area (AI-OPS/learning, Review page in Cutroom), most relevant first."""
    try:
        import learning
        return learning.examples_block(area, context)
    except Exception:
        return ""


# Variety state for this run (2026-12-19), set in main() from scripts/variety.py.
VAR = {"level": "off", "params": {}, "rng": None, "seed": None, "rotated": 0, "borderline_kept": 0}


def _var_init(project):
    try:
        import variety
        lv, prm = variety.params(project)
        VAR.update(level=lv, params=prm, seed=variety.seed_for(project),
                   rng=variety.rng(project, "graphics-plan"))
        print(f"Variety: {lv}, seed {VAR['seed']}")
    except Exception as e:  # noqa: BLE001
        print(f"Variety unavailable ({e}); planning deterministically.")


def llm(payload_messages, base, model, temperature=None, seed=None):
    msgs = [dict(m) for m in payload_messages]
    if msgs and msgs[0].get("role") == "system":
        msgs[0]["content"] += _examples("graphics", " ".join(m["content"] for m in msgs[1:])[:6000])
    payload = {"model": model,
               "temperature": VAR["params"].get("graphics_temp", 0.1) if temperature is None else temperature,
               "max_tokens": 4000,
               "chat_template_kwargs": {"enable_thinking": False},
               "messages": msgs}
    _seed = VAR.get("seed") if seed is None else seed
    if _seed is not None and VAR["level"] != "off":
        payload["seed"] = int(_seed)   # llama.cpp seed: best effort reproducibility
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        resp_ctx = urllib.request.urlopen(req, timeout=900)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"LLM HTTP {e.code}: {e.read()[:500]}")
    with resp_ctx as resp:
        text = _u(json.loads(resp.read()))["choices"][0]["message"]["content"]
    i = text.find("{")
    if i < 0:
        raise ValueError(f"no JSON in model reply: {text[:200]}")
    try:   # the first complete JSON object; the model sometimes adds a second one or notes after it (2026-12-18)
        return json.JSONDecoder().raw_decode(text[i:])[0]
    except ValueError:
        return json.loads(re.sub(r",\s*([}\]])", r"\1", re.search(r"\{.*\}", text, re.S).group(0)))


PRICE_RE = re.compile(r"\$\s?\d|\bprices?\b|\bpriced\b|\bdiscount|\b\d+\s?% off|\bon sale\b|\bdeal\b|\bcoupon", re.I)   # never on screen (Amazon), whatever the rules say


_WORD_NUMBERS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                 "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
                 "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
                 "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
                 "hundred": 100, "thousand": 1000}


def numbers_in(text):
    """Every number in text, as floats: digits (commas and decimals handled) and number words."""
    out = set()
    for m in re.findall(r"\d[\d,]*(?:\.\d+)?", str(text or "")):
        try:
            out.add(float(m.replace(",", "")))
        except ValueError:
            pass
    for w in re.findall(r"[a-z]+", str(text or "").lower()):
        if w in _WORD_NUMBERS:
            out.add(float(_WORD_NUMBERS[w]))
    return out


def graphic_numbers(g):
    """Numbers the viewer would read on the graphic (not its anchor, zone, type or file fields)."""
    skip = {"anchor_quote", "anchor_time_seconds", "hold_seconds", "zone", "element", "card_type",
            "image", "source_file", "timeline_seconds", "anchor_found", "anchor_cut", "approved"}
    texts = []
    def walk(x):
        if isinstance(x, str):
            texts.append(x)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)
        elif isinstance(x, dict):
            for k, v in x.items():
                if k not in skip:
                    walk(v)
    walk(g)
    return numbers_in(" ".join(texts))


def transcript_chunks(text, size=11000, overlap=1000):
    """Audit fix: the old 12k char cut silently hid the back half of long transcripts, so later
    facts were classified missing. Chunk with overlap instead; callers merge the results."""
    text = text or ""
    if len(text) <= size:
        return [text] if text else []
    chunks, start = [], 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            nl = text.rfind("\n", start + size // 2, end)
            if nl > start:
                end = nl
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return chunks


def merge_fact_plans(plans):
    """Merge per-chunk classifications of the same facts: a fact said in any chunk is said."""
    rank = {"missing": 0, "partial": 1, "shown": 2, "said": 3}
    by_idx = {}
    for plan in plans:
        for e in plan.get("facts", []) if isinstance(plan, dict) else []:
            if isinstance(e.get("fact_index"), int):
                by_idx.setdefault(e["fact_index"], []).append(e)
    facts = []
    for idx in sorted(by_idx):
        entries = by_idx[idx]
        best = max(entries, key=lambda e: rank.get(e.get("status"), 0))
        merged = dict(best)
        merged["importance"] = max((e.get("importance") or 1) for e in entries)
        ev = []
        for e in entries:
            if e.get("evidence") and e["evidence"] not in ev:
                ev.append(e["evidence"])
        merged["evidence"] = "; ".join(ev)[:400]
        with_g = [e for e in entries if e.get("graphic")]
        if with_g:
            merged["graphic"] = max(with_g, key=lambda e: e.get("importance") or 1)["graphic"]
        facts.append(merged)
    summary = next((pl.get("summary") for pl in plans if isinstance(pl, dict) and pl.get("summary")), "")
    return {"facts": facts, "summary": summary}


def fact_key(product, fact):
    norm = re.sub(r"[^a-z0-9 ]", "", f"{product or ''} {fact or ''}".lower())
    return hashlib.sha1(" ".join(norm.split()).encode()).hexdigest()[:16]


def _headline_slug(headline):
    return re.sub(r"[^a-z0-9]+", "-", str(headline or "").lower()).strip("-")[:40]


def load_reviewer_removals(ai):
    """Audit fix: graphics the reviewer removed must not resurrect on a replan. Removals are keyed
    by fact identity (product + fact text) and persisted in _ai/graphics-removed-facts.json.
    Sources merged: that file, approved=false graphics in the existing plan, and master files
    removed in Cutroom's graphics browser (_ai/graphics-removed.json, matched by headline slug)."""
    records = {}
    try:
        data = json.loads((ai / "graphics-removed-facts.json").read_text(encoding="utf-8"))
        for r in data if isinstance(data, list) else data.get("removed", []):
            if isinstance(r, dict) and r.get("key"):
                records[r["key"]] = r
    except (OSError, ValueError):
        pass
    try:
        old = json.loads((ai / "graphics-plan.json").read_text(encoding="utf-8"))
        for prod in old.get("products", []):
            for f in prod.get("facts", []):
                g = f.get("graphic") or {}
                if g.get("approved") is False or g.get("removed") is True or f.get("approved") is False:
                    k = fact_key(prod.get("product", ""), f.get("fact", ""))
                    records.setdefault(k, {"key": k, "kind": "fact", "product": prod.get("product", ""),
                                           "fact": f.get("fact", ""), "headline": g.get("headline", "")})
        for sct in old.get("sections", []):
            if sct.get("approved") is False or sct.get("removed") is True:
                k = fact_key("section", sct.get("name", ""))
                records.setdefault(k, {"key": k, "kind": "section", "product": "", "fact": sct.get("name", ""), "headline": sct.get("name", "")})
    except (OSError, ValueError):
        pass
    master_slugs = set()
    try:
        for name in json.loads((ai / "graphics-removed.json").read_text(encoding="utf-8")):
            master_slugs.add(_headline_slug(Path(str(name)).stem))
    except (OSError, ValueError):
        pass
    return records, master_slugs


def apply_reviewer_removals(results, sections, records, master_slugs):
    """Drop removed fact graphics and section titles from a fresh plan; learn slug matches."""
    dropped = 0
    for prod in results:
        for f in prod.get("facts", []):
            g = f.get("graphic")
            if not g:
                continue
            k = fact_key(prod.get("product", ""), f.get("fact", ""))
            slug = _headline_slug(g.get("headline"))
            slug_hit = bool(slug) and any(slug in ms or ms in slug for ms in master_slugs if ms)
            if k in records or slug_hit:
                if slug_hit and k not in records:
                    records[k] = {"key": k, "kind": "fact", "product": prod.get("product", ""),
                                  "fact": f.get("fact", ""), "headline": g.get("headline", "")}
                f["graphic"] = None
                f["evidence"] = (f.get("evidence") or "") + " [graphic removed by reviewer earlier: not replanned]"
                dropped += 1
    kept_sections = []
    for sct in sections:
        if fact_key("section", sct.get("name", "")) in records:
            dropped += 1
            print(f"  section '{sct.get('name')}' not replanned: removed by reviewer earlier")
        else:
            kept_sections.append(sct)
    if dropped:
        print(f"Reviewer removals honoured: {dropped} graphic(s) not replanned")
    return kept_sections


def enforce_plan(plan, facts, transcript=""):
    """Deterministic guardrails: the model cannot invent or inflate facts."""
    transcript_numbers = numbers_in(transcript)
    seen, cleaned = set(), []
    for entry in plan.get("facts", []):
        idx = entry.get("fact_index")
        if not isinstance(idx, int) or idx in seen or not 0 <= idx < len(facts):
            continue
        seen.add(idx)
        entry["fact"] = facts[idx]
        if entry.get("status") not in ("said", "shown", "partial", "missing"):
            entry["status"] = "missing"
        try:
            entry["importance"] = max(1, min(5, int(entry.get("importance", 1))))
        except (TypeError, ValueError):
            entry["importance"] = 1
        # 2026-12-22 McKay feedback: spec-heavy videos felt like they had no graphics because
        # said facts were skipped below importance 5. Said key specs (importance 4+) now earn
        # an on-screen graphic. Shown in b-roll: never.
        if entry["status"] == "shown" or entry["importance"] < 4 or (entry["status"] == "said" and entry["importance"] < 5):  # value test 2026-12-23
            entry["graphic"] = None
        g = entry.get("graphic")
        if g and PRICE_RE.search(json.dumps(g, ensure_ascii=False)):
            entry["graphic"] = g = None      # a price never goes on screen (code guard, 2026-12-17)
        if g:
            # Audit fix: every number on the graphic must appear in its fact or the transcript.
            allowed = numbers_in(entry["fact"]) | transcript_numbers
            bad = sorted(n for n in graphic_numbers(g) if not any(abs(n - a) < 1e-9 for a in allowed))
            if bad:
                entry["graphic"] = g = None
                entry["evidence"] = (entry.get("evidence") or "") + \
                    f" [graphic dropped: number(s) {', '.join(f'{n:g}' for n in bad)} not in the fact or transcript]"
        if g:
            rows = [[str(a)[:14], str(b)[:26]] for a, b in (r for r in (g.get("rows") or []) if isinstance(r, (list, tuple)) and len(r) == 2)][:4]
            if g.get("element") == "spec_list" and len(rows) >= 2:
                g["rows"] = rows
                if not (g.get("headline") or "").strip():   # the approval list and file names use the headline
                    g["headline"] = (g.get("kicker") or " / ".join(r[0] for r in rows))[:40]
            else:
                g["element"] = "fact_card"; g.pop("rows", None)
        cleaned.append(entry)
    for idx, fact in enumerate(facts):
        if idx not in seen:
            cleaned.append({"fact_index": idx, "fact": fact, "status": "missing",
                            "importance": 1, "evidence": "not classified by model",
                            "graphic": None})
    cleaned.sort(key=lambda e: e["fact_index"])
    plan["facts"] = cleaned
    return plan


def apply_density_cap(results, cap, reserved_windows=(), reserved_count=0, rng=None, rotate=False):
    """Keep only the highest-importance fact graphics, per the density guideline. Audit fix: the cap
    counts ALL graphic types (section titles and callouts are reserved against it) and a fact graphic
    that overlaps an already kept graphic in time is cut instead of stacking on screen."""
    proposed = [(f.get("importance", 0), i, f) for i, plan in enumerate(results)
                for f in plan.get("facts", []) if f.get("graphic")]
    if rotate and rng is not None:
        # Variety rotation: importance 5 always first; borderline importance 3-4
        # candidates are weighted-sampled into the remaining cap slots instead of
        # strict sort, so different good cards rotate in between runs.
        import math
        def _key(x):
            imp = x[0]
            if imp >= 5:
                return (0, 0.0)
            weight = 2.0 if imp >= 4 else 1.0
            return (1, -math.log(max(1e-9, rng.random())) / weight)
        proposed.sort(key=_key)
    else:
        proposed.sort(key=lambda x: -x[0])
    seen_headlines = set()
    kept_windows = list(reserved_windows)
    kept = 0
    for _imp, _i, f in proposed:
        g = f["graphic"]
        headline = (g.get("headline") or "").strip().upper()
        t = g.get("timeline_seconds")
        if not isinstance(t, (int, float)):
            t = g.get("anchor_time_seconds")
        window = (float(t), float(t) + float(g.get("hold_seconds") or 6)) if isinstance(t, (int, float)) else None
        overlaps = bool(window) and any(window[0] < b - 0.5 and a < window[1] - 0.5 for a, b in kept_windows)
        if kept + reserved_count >= cap or headline in seen_headlines or overlaps:
            f["graphic"] = None
            why = "overlaps a kept graphic" if overlaps and kept + reserved_count < cap else "density cap"
            f["evidence"] = (f.get("evidence") or "") + f" [graphic cut by {why}, end-card candidate]"
        else:
            seen_headlines.add(headline)
            if window:
                kept_windows.append(window)
            kept += 1
            if rotate and _imp < 5:
                VAR["borderline_kept"] += 1
    return kept


SECTIONS_PROMPT = """You split McKay's product review video into sections for section-title graphics.
Given the transcript with timestamps, find the 3 to 6 major points only where he clearly moves to a new part, for example:
unboxing or what is in the box, a new product, a test or demo, pros and cons, who it is for, final thoughts.
Never the very first sentence (the title card is there). The files are listed in the order they play:
sections must follow that order, and a closing section like final thoughts only near the end of the last file.
Reply with JSON only:
{"sections":[{"name":"2 to 3 plain words, at most 22 characters including spaces","anchor_quote":"exact words where the new part starts (4 to 10 words)",
  "anchor_time_seconds":0}]}"""


SECTION_NAME_MAX = 22   # the section_title template fits about 22 characters


def short_name(text, limit=SECTION_NAME_MAX):
    """Shorten at a word break, never mid-word ('Unboxing and first loo' -> 'Unboxing and first')."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit + 1].rsplit(" ", 1)[0] if " " in text[:limit + 1] else text[:limit]
    return cut.rstrip(" &,:;-/+")


def _norm(t):
    return re.sub(r"[^a-z0-9 ]", "", (t or "").lower()).split()


class Anchors:
    """Finds anchor quotes in the word-level transcripts (_ai/transcripts/<file>.json) and maps them to the
    timeline (scripts/assembly.py), so plan times are real instead of the model's guesses (2026-12-16:
    the model gave 1028 s for a quote in a 414 s file, and section times out of order)."""

    def __init__(self, project, ai):
        self.words, self.pieces = {}, []
        try:
            cut = json.loads((ai / "cut-list.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for f in cut.get("files", []):
            tp = list((ai / "transcripts").rglob(Path(f["source_file"]).stem + ".json"))
            if tp:
                try:
                    ws = json.loads(tp[0].read_text(encoding="utf-8"))["words"]
                except (OSError, ValueError, KeyError):
                    continue
                self.words[f["source_file"]] = (ws, [(_norm(w["word"]) or [""])[0] for w in ws])
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
            import assembly
            self.assembly = assembly
            self.pieces = assembly.build(project, cut)
        except Exception as e:
            print(f"Timeline order unavailable ({e}); anchors keep source times only.")

    def timeline_order(self, transcript):
        """Reorder the combined transcript's '# Transcript: <file>' blocks into timeline order (project-plan
        aroll_order), so the model reads the video as it will play, not in file-name order (Fitpolo:
        Review.mkv plays first, so its 'final thoughts' are mid-video, not the ending)."""
        order = []
        for p in self.pieces:
            if p["file"] not in order:
                order.append(p["file"])
        parts = re.split(r"\n(?=# Transcript: )", transcript)
        head, blocks = (parts[0], parts[1:]) if not parts[0].startswith("# Transcript: ") else ("", parts)
        if not order or len(blocks) < 2:
            return transcript
        def rank(b):
            name = b.split("\n", 1)[0][len("# Transcript: "):].strip()
            return order.index(name) if name in order else len(order)
        blocks = sorted(blocks, key=rank)
        note = "Files below are in the order they play in the video: " + ", ".join(Path(f).name for f in order) + ".\n\n"
        return (head.rstrip() + "\n\n" if head.strip() else "") + note + "\n".join(b.rstrip().rstrip("-").rstrip() + "\n\n---\n" for b in blocks)

    def ground(self, item):
        """Find item['anchor_quote'] in the transcripts. On a hit, set source_file, the exact
        anchor_time_seconds and timeline_seconds, and rewrite the quote to the transcript's own words
        (resolve_build matches its first 5 words exactly). Tries 5-, 4- then 3-word windows of the quote,
        because the model often paraphrases a word or two. Returns True when found."""
        q = _norm(item.get("anchor_quote"))
        if len(q) < 3 or not self.words:
            item["anchor_found"] = False
            return False
        for n in (5, 4, 3):
            for s in range(0, len(q) - n + 1):
                win = q[s:s + n]
                for f, (ws, toks) in self.words.items():
                    i = next((k for k in range(len(toks) - n + 1) if toks[k:k + n] == win), None)
                    if i is None:
                        continue
                    i0 = max(0, i - s)   # where the quote starts, given the window's offset in it
                    item["anchor_quote"] = " ".join(w["word"].strip() for w in ws[i0:i0 + max(len(q), 5)])
                    item["source_file"] = f
                    item["anchor_time_seconds"] = round(float(ws[i0]["start"]), 2)
                    item["anchor_found"] = True
                    if self.pieces:
                        t = self.assembly.src_to_tl(self.pieces, f, ws[i0]["start"])
                        item["anchor_cut"] = t is None   # the moment itself was cut: shows at the next kept moment
                        if t is None:
                            t = self.assembly.next_kept(self.pieces, f, ws[i0]["start"])
                        item["timeline_seconds"] = round(t, 2) if t is not None else None
                    return True
        item["anchor_found"] = False
        return False


SECTIONS_PROMPT_SIMPLE = """You split McKay's video into sections for section-title graphics.
Given the transcript with timestamps, find the 3 to 6 points where the topic clearly changes.
Never the very first sentence (the title card is there). Sections must follow the order they play.
Reply with JSON only:
{"sections":[{"name":"2 to 3 plain words, at most 22 characters including spaces","anchor_quote":"exact words where the new part starts (4 to 10 words)",
  "anchor_time_seconds":0}]}"""


def plan_sections(transcript, base, model, anchors=None, simple=False):
    """Section titles at the big topic changes (McKay 2026-12-16). Every title is checked against the
    transcript: a quote that is not found, or that falls in cut footage at the very end, is dropped; the
    rest are put in timeline order, spaced at least 30 s apart, and numbered in that order."""
    raw_sections = []
    chunks = transcript_chunks(transcript)
    for ci, chunk in enumerate(chunks):
        note = f" (part {ci + 1} of {len(chunks)} of the transcript)" if len(chunks) > 1 else ""
        try:
            import destinations as _dest
            d = llm([{"role": "system", "content": _dest.append_layers(SECTIONS_PROMPT_SIMPLE if simple else SECTIONS_PROMPT)},
                     {"role": "user", "content": f"TRANSCRIPT{note}:\n" + chunk}], base, model,
                    temperature=0.1, seed=0)   # section anchors stay deterministic at every variety level
            raw_sections += d.get("sections") or []
        except Exception as e:
            print(f"Section titles chunk {ci + 1} skipped: {e}")
    if not raw_sections:
        return []
    out, seen_sections = [], set()
    for sct in raw_sections[:24]:
        dedupe = (str(sct.get("name", "")).strip().lower(), str(sct.get("anchor_quote", "")).strip().lower()[:60])
        if dedupe in seen_sections:
            continue
        seen_sections.add(dedupe)
        name, q = short_name(sct.get("name")), str(sct.get("anchor_quote") or "").strip()
        if not name or len(q.split()) < 3:
            continue
        s = {"name": name, "anchor_quote": q, "anchor_time_seconds": sct.get("anchor_time_seconds") or 0}
        if anchors and anchors.words:
            if not anchors.ground(s):
                print(f"  section '{name}' dropped: quote not in transcript ({q[:60]})"); continue
            if anchors.pieces and s.get("timeline_seconds") is None:
                print(f"  section '{name}' dropped: its words were cut and nothing is kept after them"); continue
        out.append(s)
    if anchors and anchors.pieces:
        out.sort(key=lambda s: s.get("timeline_seconds") or 0)
        spaced = []
        for s in out:
            t = s.get("timeline_seconds") or 0
            if t < 10:
                print(f"  section '{s['name']}' dropped: at {t:.0f}s, where the title card is"); continue
            if spaced and t - (spaced[-1].get("timeline_seconds") or 0) < 45:  # major sections only
                print(f"  section '{s['name']}' dropped: only {t - spaced[-1]['timeline_seconds']:.0f}s after '{spaced[-1]['name']}'"); continue
            spaced.append(s)
        out = spaced
    out = out[:6]
    n = len(out)
    # McKay 2026-12-18: never number graphics. Section titles carry no "01 / 05" unless the style key
    # graphics.section_numbers is turned on.
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts")); import style as _st
        _nums = bool(_st.get("graphics.section_numbers", False))
    except Exception:
        _nums = False
    for i, sct in enumerate(out, 1):
        sct["num"] = f"{i:02d} / {n:02d}" if _nums else ""
    return out

# --- Rich titles, fact corrections, demo graphics (McKay 2026-12-23) ---
def feature_chips(product_texts, facts):
    """Short highlighted-feature chips from product information only. Deterministic
    extraction, no invented specs: resolution, size, ports, speeds, angles, counts."""
    text = "\n".join(product_texts or []) + "\n" + "\n".join(facts or [])
    chips, seen = [], set()
    def add(c):
        c = " ".join(str(c).split()).strip(" ,.;")
        if c and c.lower() not in seen and len(c) <= 34:
            seen.add(c.lower()); chips.append(c)
    m = re.search(r"native resolution[^0-9]{0,40}(\d{3,4})\s*[x*]\s*(\d{3,4})", text, re.I)
    if m: add(f"Native {m.group(1)} x {m.group(2)}")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:inch|in\.|\\\")\s*(IPS|LCD|OLED|screen|display|monitor)", text, re.I)
    if m: add(f"{m.group(1)} inch {m.group(2).upper() if len(m.group(2))<=4 else m.group(2)}")
    m = re.search(r"viewing angle[^0-9]{0,30}(\d{2,3})\s*(?:degrees|deg|\u00b0)", text, re.I)
    if m: add(f"{m.group(1)} degree viewing angle")
    for pat, fmt in [(r"(\d+(?:\.\d+)?)\s*Gbps\s*(USB[-\w.]*)", "{} Gbps {}"),
                     (r"(SD|Micro SD|microSD|TF)\s*(?:card\s*)?(?:slot|3\.0)", "{} card slot"),
                     (r"(\d+)\s*(?:x\s*)?(USB[-\w.]*)\s*(?:ports?|hub)", "{} x {}"),
                     (r"raise the angle[^0-9]{0,30}(\d+)\s*degrees", "Angle pad +{} degrees"),
                     (r"(\d+(?:\.\d+)?)\s*(?:hour|hr)s?\s*(?:battery|runtime|playtime)", "{} hour battery"),
                     (r"IP(\d{2})\b", "IP{} water resistance"),
                     (r"(\d+(?:\.\d+)?)\s*(?:lb|lbs|pounds?)\s*(?:capacity|load|max)", "{} lb capacity")]:
        for mm in re.finditer(pat, text, re.I):
            add(fmt.format(*[g for g in mm.groups() if g]))
            if len(chips) >= 8: break
    for kw in ("HDMI", "USB-C", "Thunderbolt", "Bluetooth", "Wi-Fi", "AUX", "Ethernet"):
        if re.search(r"\b" + re.escape(kw) + r"\b", text, re.I):
            add(kw)
    return chips[:8]


def enrich_sections(sections, chips, transcript):
    """Title plus supporting graphic: subtitle from what he discusses next, feature
    chips matched to the section topic, seeded variant. A repeated title always
    gets a different variant and subtitle than its previous appearance."""
    seen = {}; prev_variant = None; used_chips = set()
    for i, s in enumerate(sections):
        name = s.get("name", "")
        occ = seen.get(name.lower(), 0); seen[name.lower()] = occ + 1
        seed = int(hashlib.sha1(f"{name}|{VAR.get('seed')}".encode()).hexdigest()[:6], 16)
        s["variant"] = (seed + i + occ) % 4
        if s["variant"] == prev_variant:
            s["variant"] = (s["variant"] + 1) % 4
        prev_variant = s["variant"]
        words = {w for w in _norm(name + " " + s.get("anchor_quote", "")) if len(w) > 3}
        # Section-specific chips only, never repeated on a later graphic (2026-12-24).
        topic_words = set(words)
        if "port" in name.lower() or "dock" in name.lower():
            topic_words |= {"usb", "sd", "microsd", "card", "slot", "gbps", "hdmi", "aux", "ethernet"}
        if "resolution" in name.lower() or "size" in name.lower() or "screen" in name.lower():
            topic_words |= {"native", "inch", "ips", "viewing", "angle", "960", "640"}
        matched = [c for c in chips if c.lower() not in used_chips
                   and topic_words & {w for w in _norm(c) if len(w) > 3}]
        s["features"] = matched[:3]
        used_chips.update(c.lower() for c in s["features"])
        s["zone"] = "top-left"
        subs = ["What it does, and why it matters", "The details worth knowing",
                "How it works in real use", "What to look for here"]
        topic = name.lower()
        if "port" in topic or "dock" in topic:
            subs = ["Every connection, in one place", "Ports, slots and speeds"]
        elif "screen" in topic or "display" in topic or "size" in topic:
            subs = ["Small screen, real monitor", "Resolution, angle and readability"]
        elif "final" in topic or "thought" in topic or "verdict" in topic:
            subs = ["The short version", "Who this is for"]
        s["sub"] = subs[(seed + occ) % len(subs)]
    return sections


RES_CLAIMS = {"720p": (1280, 720), "1080p": (1920, 1080), "1440p": (2560, 1440),
              "4k": (3840, 2160), "2160p": (3840, 2160)}

def fact_corrections(transcript, product_texts, anchors, product_name=""):
    """Spoken claim inconsistent with product information gets a Correction graphic
    (McKay 2026-12-23), flagged so he can keep the graphic or cut the section.
    Deterministic: native resolution claims vs the product file."""
    text = "\n".join(product_texts or [])
    m = re.search(r"native resolution[^0-9]{0,40}(\d{3,4})\s*[x*]\s*(\d{3,4})", text, re.I)
    if not m:
        return []
    native = (int(m.group(1)), int(m.group(2)))
    virtual = bool(re.search(r"virtual resolution", text, re.I))
    out = []
    for line in transcript.splitlines():
        lm = re.match(r"\[[\d:.]+\]\s*(.+)", line.strip())
        if not lm:
            continue
        said = lm.group(1)
        claim = None
        cm = re.search(r"\b(720p|1080p|1440p|2160p|4k)\b", said, re.I)
        if cm and RES_CLAIMS[cm.group(1).lower()] != native:
            claim = cm.group(1)
        nm = re.search(r"native resolution[^0-9]{0,20}(\d{3,4})\s*(?:x|by)\s*(\d{3,4})", said, re.I)
        if nm and (int(nm.group(1)), int(nm.group(2))) != native:
            claim = f"{nm.group(1)} x {nm.group(2)}"
        if not claim:
            continue
        cor = {"element": "correction_card", "product": product_name,
               "headline": f"Native resolution is {native[0]} x {native[1]}",
               "detail": ("Higher resolutions are virtual, per the product information."
                          if virtual else "Per the product information, not " + claim + "."),
               "spoken_claim": claim, "anchor_quote": " ".join(said.split()[:10]),
               "hold_seconds": 6, "zone": "top-left"}
        if anchors and anchors.words:
            if not anchors.ground(cor):
                continue
        out.append(cor)
        break  # one correction per conflict, at the first claim
    return out


def demo_graphics(ai, transcript, chips, anchors, taken_windows, cutout=None):
    """Diagram graphics only (2026-12-24): a drawing that shows what words alone
    do not, anchored where he describes it. No generic demo card repeating the
    narration or the product already in his hand. Placement over A-roll is
    enforced at build time. Max 3, never overlapping a taken window."""
    sents = []
    for line in transcript.splitlines():
        lm = re.match(r"\[[\d:.]+\]\s*(.+)", line.strip())
        if lm and len(lm.group(1).split()) >= 5:
            sents.append(lm.group(1).strip())
    specs = [
        ("monitors", "Just another monitor", "Your setup",
         lambda low: ("monitor" in low and any(w in low for w in ("three", "four", "1, 2, 3", "one, two, three"))), []),
        ("cables", "One cable or two", "Connection",
         lambda low: ("usb-c" in low and "hdmi" in low and "plug" in low), ["Thunderbolt 3/4", "USB4", "DP Alt Mode"]),
        ("ports", "Dock ports", "Connections",
         lambda low: ("card slots" in low or "standard ports" in low), []),
        ("size", "Smaller than a phone", "Size",
         lambda low: ("world's smallest" in low or "teeny" in low), []),
    ]
    out = []
    for kind, headline, kicker, test, feats in specs:
        if len(out) >= 3:
            break
        for sent in sents:
            if not test(sent.lower()):
                continue
            cand = {"anchor_quote": " ".join(sent.split()[:10])}
            if anchors and anchors.words and not anchors.ground(cand):
                continue
            t = cand.get("timeline_seconds")
            if t is None:
                continue
            dm = {"element": "diagram_card", "kind": kind, "kicker": kicker,
                  "headline": headline, "features": feats,
                  "items": (["SD", "microSD", "USB-C", "2 x USB-A", "AUX"] if kind == "ports" else []),
                  "anchor_quote": cand["anchor_quote"],
                  "anchor_time_seconds": cand.get("anchor_time_seconds"),
                  "source_file": cand.get("source_file"), "timeline_seconds": t,
                  "hold_seconds": 5, "zone": "top-left", "placement": "aroll"}
            out.append(dm); taken_windows.append((t, t + 5)); break
    return out



def loaded_model_file():
    """The gguf the running llama-server loaded. Every model is served under the alias 'qwen4', so the
    alias alone does not say which model ran (2026-12-16: Gemma and Qwen3.5 runs both logged 'qwen4')."""
    f = Path(__file__).resolve().parents[3] / "logs" / "llama-server.model"
    try:
        return f.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    args = ap.parse_args()
    project = Path(args.project)
    ai = project / "_ai"
    _var_init(project)
    products = product_files(source_root(project))
    # Rule-based requirement (2026-12-21): graphics-plan requires_product_file
    # in destinations/<dest>/default-rules.json. GoTechGeek true; McKay C,
    # Podcast, TutorialGeek false, section-title graphics only there.
    try:
        import destinations as _dest
        destination = _dest.destination_for(project)
        requires_product = bool(_dest.requirements(destination, "graphics-plan").get("requires_product_file"))
    except Exception:
        destination, requires_product = "GoTechGeek", True
    simple = not requires_product
    if not products and requires_product:
        print("No product files in the Product Info folder. Put the Amazon product .md there (or in the project folder) and run Organize.")
        return 1
    if simple and not products:
        print(f"Destination {destination}: no product file required. Planning section-title graphics only.")
    transcript = ""
    tmd = ai / "aroll-transcript.md"
    if tmd.is_file():
        transcript = tmd.read_text(encoding="utf-8", errors="replace")
    broll = ""
    bidx = ai / "broll-index.json"
    if bidx.is_file():
        data = json.loads(bidx.read_text(encoding="utf-8"))
        lines = []
        for clip in data.get("clips", []):
            for s in clip.get("segments", []):
                lines.append(f"{clip['source_file']} {s['start']}-{s['end']}: "
                             f"{s.get('description', '')}")
        broll = "\n".join(lines)[:8000]
    base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1")
    model = os.environ.get("AIOPS_LLM_MODEL", "qwen4")
    # 2026-12-18: callouts / product labels / dimension lines on steady shots and the product cutout (local GPU).
    # BiRefNet runs before the LLM loads: they share the GPU.
    try:
        if simple:
            raise RuntimeError("section titles only for this destination")
        import topdown_graphics as _td
        try:
            urllib.request.urlopen(base.rstrip("/") + "/models", timeout=3)
            subprocess.call([sys.executable, str(Path(__file__).resolve().parents[3] / "scripts" / "llm_server.py"), "stop"])
        except Exception:
            pass
        td_prep = _td.prepare(project)
    except Exception as _e:  # noqa: BLE001
        print(f"Callouts and cutouts skipped: {_e}")
        _td, td_prep = None, {}
    try:
        urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5)
    except Exception:
        manager = Path(__file__).resolve().parents[3] / "scripts" / "llm_server.py"
        if subprocess.call([sys.executable, str(manager), "start"]) != 0:
            print("llama-server failed to start.")
            return 1
    model_file = loaded_model_file()
    print(f"Local model: {Path(model_file).parent.name if model_file else 'unknown'} ({Path(model_file).name or model})")
    anchors = Anchors(project, ai)
    if tmd.is_file():   # read again in timeline order; chunked below, never truncated (audit fix)
        transcript = anchors.timeline_order(tmd.read_text(encoding="utf-8", errors="replace"))
    removal_records, removed_master_slugs = load_reviewer_removals(ai)
    if removal_records:
        print(f"Reviewer removals on file: {len(removal_records)} (honoured on this replan)")
    results, all_facts, product_texts = [], [], []
    for p in products:
        _ptext = p.read_text(encoding="utf-8", errors="replace")
        product_texts.append(_ptext)
        title, facts = extract_facts(_ptext)
        all_facts.append((title, facts))
        print(f"{p.name}: {len(facts)} facts")
        if not facts:
            continue
        pp = ai / "project-plan.json"
        gnotes = json.loads(pp.read_text(encoding="utf-8")).get("graphics_notes", "") if pp.is_file() else ""
        chunks = transcript_chunks(transcript)
        if len(chunks) > 1:
            print(f"  transcript {len(transcript)} chars: classifying in {len(chunks)} chunks so later facts are seen")
        chunk_plans = []
        for ci, chunk in enumerate(chunks or [""]):
            note = (f"\n\nThis is part {ci + 1} of {len(chunks)} of the transcript. Classify every fact "
                    "from this part; a fact covered in another part will be merged in.") if len(chunks) > 1 else ""
            user = (f"PRODUCT: {title}\n\nFACTS:\n" +
                    "\n".join(f"{i}. {f}" for i, f in enumerate(facts)) +
                    f"\n\nTRANSCRIPT:\n{chunk}\n\nB-ROLL:\n{broll}" +
                    (f"\n\nMcKAY'S GRAPHICS WISHES (follow them): {gnotes}" if gnotes else "") + note)
            chunk_plans.append(llm([{"role": "system", "content": RULES},
                                    {"role": "user", "content": user}], base, model))
        plan = merge_fact_plans(chunk_plans) if len(chunk_plans) > 1 else chunk_plans[0]
        plan = enforce_plan(plan, facts, transcript)
        for f in plan["facts"]:
            g = f.get("graphic")
            if not g:
                continue
            # Audit fix: unanchored graphics are dropped, never placed by a guessed time.
            if not (g.get("anchor_quote") or "").strip():
                f["graphic"] = None
                f["evidence"] = (f.get("evidence") or "") + " [graphic dropped: no anchor quote, not guessing a time]"
            elif anchors.words and not anchors.ground(g):
                f["graphic"] = None
                f["evidence"] = (f.get("evidence") or "") + " [graphic dropped: anchor quote not found in transcript]"
            elif anchors.pieces and g.get("timeline_seconds") is None and g.get("anchor_found"):
                f["graphic"] = None
                f["evidence"] = (f.get("evidence") or "") + " [graphic dropped: anchor words were cut, nothing kept after them]"
            elif not anchors.words:
                f["evidence"] = (f.get("evidence") or "") + " [anchor not verified: no word-level transcript]"
        plan["product"] = title
        plan["product_file"] = p.name
        results.append(plan)
        proposed = sum(1 for f in plan.get("facts", []) if f.get("graphic"))
        print(f"  classified {len(plan.get('facts', []))} facts, "
              f"{proposed} graphics proposed")
    kept_seconds = None
    cutlist = ai / "cut-list.json"
    if cutlist.is_file():
        try:
            kept_seconds = json.loads(cutlist.read_text(encoding="utf-8")).get("total_kept_seconds")
        except (ValueError, OSError):
            kept_seconds = None
    try:  # Cutroom "Direct the AI" setting (2026-12-17), default 1.7 per minute
        import directions as _dir; _pm = min(1.5, float(_dir.setting("graphics-plan", "per_minute")))
    except Exception:  # noqa: BLE001
        _pm = 1.5
    cap = max(2, min(40, round(kept_seconds / 60 * _pm))) if kept_seconds else 8
    sections = plan_sections(transcript, base, model, anchors, simple=simple) if transcript else []
    print(f"Section titles: {len(sections)}" + (": " + ", ".join(x['name'] for x in sections) if sections else ""))
    overlays, td_log = [], []
    if _td and td_prep.get("moments"):
        print("Callouts and product labels (local vision):")
        try:
            overlays, td_log = _td.plan(project, td_prep, base, model, all_facts)
        except Exception as _e:  # noqa: BLE001
            print(f"  failed: {_e}")
    seen_lbl, deduped = set(), []
    for o in sorted(overlays, key=lambda x: x.get("timeline_seconds") or 0):
        key = re.sub(r"[^a-z0-9]", "", str(o.get("labels") or o.get("label") or o.get("headline") or "").lower())
        if key and key in seen_lbl:
            continue
        seen_lbl.add(key); deduped.append(o)
    overlays = deduped[:3]  # one label set per product, fewer denser graphics
    print(f"Callout / label shots: {len(overlays)}")
    sections = apply_reviewer_removals(results, sections, removal_records, removed_master_slugs)
    _chips = feature_chips(product_texts, [f for _t, fs in all_facts for f in fs]) if not simple else []
    if _chips:
        print("Highlighted features: " + ", ".join(_chips))
    sections = enrich_sections(sections, _chips, transcript)
    corrections = fact_corrections(transcript, product_texts, anchors,
                                   all_facts[0][0] if all_facts else "") if not simple else []
    for cor in corrections:
        print(f"Correction graphic: he says {cor['spoken_claim']}, product info says "
              f"{cor['headline']} at {cor.get('timeline_seconds')}s on timeline")
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts")); import progress as _prog
            _prog.question(str(project), f"Fact conflict: you say {cor['spoken_claim']} at about "
                           f"{cor.get('timeline_seconds')}s, but the product information says "
                           f"{cor['headline'].lower()}. A Correction graphic is placed there. "
                           "Keep it, or cut that section in your edit.")
        except Exception:
            pass
    _taken = [(float(s["timeline_seconds"]), float(s["timeline_seconds"]) + 4.0)
              for s in sections if isinstance(s.get("timeline_seconds"), (int, float))]
    _taken += [(float(c["timeline_seconds"]), float(c["timeline_seconds"]) + 6.0)
               for c in corrections if isinstance(c.get("timeline_seconds"), (int, float))]
    demos = demo_graphics(ai, transcript, _chips, anchors, _taken,
                          cutout=(td_prep or {}).get("cutout")) if not simple else []
    for dm in demos:
        print(f"Diagram graphic {dm.get('kind')}: {dm['headline']} at {dm.get('timeline_seconds')}s")
    # Diagrams replace duplicate text graphics (2026-12-24).
    _kinds = {d.get("kind") for d in demos}
    if "ports" in _kinds:
        sections = [x for x in sections if "port" not in x.get("name", "").lower()]
    sections = [x for x in sections if "final" not in x.get("name", "").lower()
                and "verdict" not in x.get("name", "").lower()]
    if corrections:  # correction card replaces a nearby size/resolution title
        _ct = corrections[0].get("timeline_seconds") or 0
        sections = [x for x in sections if abs((x.get("timeline_seconds") or 0) - _ct) > 6
                    or not any(w in x.get("name", "").lower() for w in ("size", "resolution", "screen"))]
    if corrections:  # deterministic Correction card replaces any LLM duplicate
        for _plan in results:
            for _f in _plan.get("facts", []):
                _g = _f.get("graphic") or {}
                if "correction" in (_g.get("headline") or "").lower() or "native" in (_g.get("headline") or "").lower():
                    _f["graphic"] = None
    if "cables" in _kinds:
        for _plan in results:
            for _f in _plan.get("facts", []):
                _g = _f.get("graphic") or {}
                if "cable" in (_g.get("headline") or "").lower():
                    _f["graphic"] = None
    # Density cap counts every graphic type: section titles first, then callouts, fact cards fill the rest.
    if len(sections) + len(overlays) > cap:
        keep_overlays = max(0, cap - len(sections))
        if keep_overlays < len(overlays):
            print(f"Density cap {cap}: dropping {len(overlays) - keep_overlays} callout(s) over the cap")
            overlays = overlays[:keep_overlays]
        if len(sections) > cap:
            print(f"Density cap {cap}: dropping {len(sections) - cap} section title(s) over the cap")
            sections = sections[:cap]
    reserved_windows = [(float(s["timeline_seconds"]), float(s["timeline_seconds"]) + 4.0)
                        for s in sections if isinstance(s.get("timeline_seconds"), (int, float))]
    reserved_windows += [(float(o["timeline_seconds"]), float(o["timeline_seconds"]) + float(o.get("hold_seconds") or 3))
                         for o in overlays if isinstance(o.get("timeline_seconds"), (int, float))]
    reserved_windows += [(float(d["timeline_seconds"]), float(d["timeline_seconds"]) + 7.0)
                         for d in demos if isinstance(d.get("timeline_seconds"), (int, float))]
    reserved_windows += [(float(c["timeline_seconds"]), float(c["timeline_seconds"]) + 6.0)
                         for c in corrections if isinstance(c.get("timeline_seconds"), (int, float))]
    kept_graphics = apply_density_cap(results, cap, reserved_windows, len(sections) + len(overlays) + len(demos),  # corrections exempt: accuracy
                                      rng=VAR["rng"], rotate=bool(VAR["params"].get("graphics_rotation")))
    if VAR["params"].get("graphics_rotation") and VAR["rng"] is not None:
        # Hold length varies within style rules. The zone hint stays in the top
        # corners with top-left the default (2026-12-24); the build makes the
        # final call from the indexed frame information.
        for plan in results:
            for f in plan.get("facts", []):
                g = f.get("graphic")
                if not g:
                    continue
                g["zone"] = VAR["rng"].choice(["top-left", "top-left", "top-right"])
                try:
                    hold = float(g.get("hold_seconds") or 6)
                except (TypeError, ValueError):
                    hold = 6.0
                g["hold_seconds"] = max(4.0, min(8.0, hold + VAR["rng"].choice([-1.0, 0.0, 1.0])))
                VAR["rotated"] += 1
    print(f"Density cap {cap} graphics for {kept_seconds or 'unknown'}s kept: {len(sections)} section titles, "
          f"{len(overlays)} callouts, {kept_graphics} fact graphics, {len(demos)} demo graphics, "
          f"{len(corrections)} correction graphics (exempt from cap) kept")
    try:   # persist reviewer removals keyed by fact identity, merged with what was already on file
        (ai / "graphics-removed-facts.json").write_text(
            json.dumps(sorted(removal_records.values(), key=lambda r: r.get("key", "")), indent=1), encoding="utf-8")
    except OSError as _e:
        print(f"Reviewer removals not persisted ({_e}); removed graphics may reappear on a replan")
    cutout = (td_prep or {}).get("cutout")
    if cutout:   # the product cutout goes on every spec panel
        for plan in results:
            for f in plan.get("facts", []):
                g = f.get("graphic")
                if g and g.get("element") == "spec_list":
                    g["image"] = cutout
    try:
        cutlist_sha1 = hashlib.sha1((ai / "cut-list.json").read_bytes()).hexdigest()
    except OSError:
        cutlist_sha1 = ""
    # One full product name graphic early, from the Amazon title first clause.
    _pname = None
    if all_facts and not simple:
        _title = re.split(r",|\s+for\s+", all_facts[0][0])[0].strip()
        _title = re.sub(r"(\d+(?:\.\d+)?)inch", r"\1-inch", _title)
        _title = _title.replace("USB C Hub", "USB-C Hub").replace("USB C ", "USB-C ")
        _first = next((ln.split("] ", 1)[1] for ln in transcript.splitlines()
                       if re.match(r"\[[\d:.]+\]\s*\S", ln.strip())), "")
        _pname = {"element": "product_name", "headline": _title,
                  "detail": "A mini monitor and USB-C dock" if "mini screen" in _title.lower() else "",
                  "anchor_quote": " ".join(_first.split()[:10]), "hold_seconds": 5,
                  "zone": "top-left", "placement": "aroll"}
    _verdict = None
    if all_facts and not simple:
        _alltext = " ".join(product_texts).lower()
        _native = next((c for c in _chips if c.lower().startswith("native ")), "")
        if "mini screen" in _alltext and "dock" in _alltext:
            _rows = [["Best for", "An extra desk display"], ["Skip if", "You need readable text"],
                     ["Know", _native or "Text stays small"]]
        else:
            _rows = [["Best for", "The use shown here"], ["Skip if", "You need more than this"],
                     ["Know", _chips[0] if _chips else "Check the specs"]]
        _last = [ln.split("] ", 1)[1] for ln in transcript.splitlines()
                 if re.match(r"\[[\d:.]+\]\s*\S", ln.strip())]
        _verdict = {"element": "verdict_card", "rows": _rows,
                    "anchor_quote": " ".join((_last[-3] if len(_last) >= 3 else (_last[-1] if _last else "")).split()[:10]),
                    "hold_seconds": 6, "zone": "top-left", "placement": "aroll"}
    # Zone hints from the local AI are normalized: top-left by default, never a
    # bottom corner hint (2026-12-24). The build picks the final corner from
    # the indexed frame information.
    for _plan in results:
        for _fact in _plan.get("facts", []):
            _g = _fact.get("graphic")
            if _g:
                _g["zone"] = graphics_placement.normalize_zone(_g.get("zone"))
    doc = {"product_name": _pname, "verdict": _verdict, "project": str(project), "source_root": str(source_root(project)), "version": version_number(project), "sections": sections, "overlays": overlays, "corrections": corrections, "demos": demos, "feature_chips": _chips, "cutout": cutout, "topdown_log": td_log,
           "cutlist_sha1": cutlist_sha1, "cut_list_total_kept_seconds": kept_seconds,
           "generated_at": datetime.now().isoformat(timespec="seconds"),
           "model": model, "model_file": model_file, "prompt_version": PROMPT_VERSION,
           "status": "awaiting McKay approval", "products": results,
           "variety": {"seed": VAR.get("seed"), "level": VAR.get("level"),
                       "borderline_kept": VAR.get("borderline_kept", 0),
                       "zone_hold_varied": VAR.get("rotated", 0)}}
    (ai / "graphics-plan.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")

    def when(x):
        """Timeline time when known, else the source time, with the file it is in."""
        src = f"{Path(x['source_file']).stem} {x.get('anchor_time_seconds', '?')}s" if x.get("source_file") else f"{x.get('anchor_time_seconds', '?')}s (guessed)"
        tl = x.get("timeline_seconds")
        return (f"{tl:.0f}s on timeline ({src})" if isinstance(tl, (int, float)) else src) + (", words cut: next kept moment" if x.get("anchor_cut") else "")

    md = ["# Graphics plan, awaiting approval", "",
          f"Variety: {VAR.get('level')}, seed {VAR.get('seed')} "
          f"({VAR.get('borderline_kept', 0)} borderline graphics rotated in). "
          f"Same seed reproduces these choices.", "",
          f"Local model: {Path(model_file).parent.name if model_file else model}. Times are timeline seconds after the cut list, with the source file and time.", ""]
    for plan in results:
        md += [f"## {plan['product'][:100]}", "", plan.get("summary", ""), "",
               "| Fact | Status | Importance | Graphic |",
               "|---|---|---|---|"]
        for f in plan.get("facts", []):
            g = f.get("graphic")
            # The prompt (prompts/graphics-plan.md) asks for "element" since 2026-12-16; older plans used card_type.
            kind = (g.get("element") or g.get("card_type") or "fact_card") if g else ""
            gtext = (f"{kind} \"{g.get('headline', '')}\" at {when(g)}, hold "
                     f"{g.get('hold_seconds', '?')}s, {g.get('zone', '')}"
                     if g else "-")
            md.append(f"| {f['fact'][:90]} | {f['status']} | "
                      f"{f.get('importance', '?')} | {gtext} |")
        md.append("")
    if sections:
        md += ["## Section titles", "", "| # | Title | Starts at | Quote |", "|---|---|---|---|"]
        md += [f"| {s.get('num', '')} | {s.get('name', '')} | {when(s)} | {s.get('anchor_quote', '')} |"
               for s in sections]
        md.append("")
    if corrections:
        md += ["## Correction graphics (fact conflicts)", ""]
        md += [f"- He says {c['spoken_claim']}; graphic: Correction, {c['headline']}. {c['detail']} "
               f"At {when(c)}. Keep the graphic or cut that section." for c in corrections]
        md.append("")
    if _pname:
        md += ["## Product name (once, early, over A-roll)", "", f"- {_pname['headline']}", ""]
    if demos:
        md += ["## Diagram graphics (over A-roll, few words)", ""]
        md += [f"- {d['kind']}: {d['headline']} at {when(d)}" for d in demos]
        md.append("")
    if _verdict:
        md += ["## Verdict card (replaces spec summary)", ""]
        md += [f"- {k}: {v}" for k, v in _verdict["rows"]] + [""]
    md += ["## Callouts and product labels (local vision AI)", ""]
    md += [f"- {l}" for l in td_log] or ["- No steady top-down shot long enough, or the setting is 0."]
    md += ["", f"Product cutout for spec panels: {cutout or 'none'}", ""]
    (ai / "graphics-plan.md").write_text(
        "\n".join(md).replace("\u2014", ","), encoding="utf-8")
    print("Wrote _ai/graphics-plan.json and _ai/graphics-plan.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
