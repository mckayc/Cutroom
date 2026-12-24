r"""Publishing info: one Markdown file with chapters, title ideas, thumbnail text,
search keywords and, before recording, an outline with hooks. Two stages (McKay 2026-12-16):

  plan  (Prep group, "Publishing info: plan"): works in an empty folder with just the product .md files and notes.
        Uses the A-roll words too once they exist. NEVER writes chapters: times change during editing.
  final (Deliver group, "Publishing info: final", after Export video): transcribes the exported MP4 with
        faster-whisper, then writes everything again with chapters at real times of the finished video.

Every run rewrites the whole file from the newest info (McKay: "It should update new each time it gets new info").
No description intro, disclosure or products-in-video link block is generated, for any destination:
McKay adds those himself. The generated description part is chapters only.
Notes to keep belong in _ai/mckay-notes.md (or another .md note in the project folder): they are read every run.
Each previous version is kept in _ai/publishing/. Local AI only (Qwen on llama-server).

Usage: aiops.py publish-info <project> [--no-llm]        (plan)
       aiops.py publish-final <project> [--no-llm]       (final; needs the exported MP4 in the project folder)
"""
import argparse, json, os, re, subprocess, sys, time, urllib.request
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


AI_OPS = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(AI_OPS / "scripts"))
OUT_NAME = "Publishing Info.md"
OWN_OUTPUTS = {OUT_NAME.lower(), "edit log.md", "cut review.md", "review feedback.md"}
PROMPT_FILE = Path(__file__).resolve().parents[1] / "prompts" / "publish-info.md"


def _with_rules(t):
    """McKay's rules from Cutroom "Direct the AI" (2026-12-17)."""
    try:
        import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts")); import directions as _dir
        return _dir.apply("publish-info", t.replace("\r\n", "\n").rstrip("\n"))
    except Exception as _e:  # noqa: BLE001
        print(f"Your rules were not added ({_e}); using the default instructions.")
        return t
ASIN_RE = re.compile(r"\b(B0[A-Z0-9]{8})\b")


def _u(d):
    try:
        f = os.environ.get("AIOPS_USAGE_FILE")
        if f and d.get("usage"):
            with open(f, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"stage": os.environ.get("AIOPS_STAGE", "publish-info"),
                                     "in": d["usage"].get("prompt_tokens", 0), "out": d["usage"].get("completion_tokens", 0)}) + "\n")
    except Exception:
        pass
    return d


def compact(text, limit):
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)          # images
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text if len(text) <= limit else text[:limit] + "\n[...]"


DP_RE = re.compile(r"amazon\.[a-z.]+/(?:[^\s/]+/)?(?:dp|gp/product)/(B0[A-Z0-9]{8})", re.I)
FIELD_RE = re.compile(r"\bASIN\b[^A-Z0-9\n]{0,12}(B0[A-Z0-9]{8})")
NOT_PRODUCT = ("outline", "description", "titles", "thumbnail", "publishing", "edit log", "notes", "ideas", "script")


def product_asin(p, text):
    """ASIN if this .md is a product file: the ASIN in the file name (McKay's Amazon exports are named
    'B0XXXXXXXX - Product name - date.md'), else an amazon.com/dp/ link or an 'ASIN:' field near the top,
    unless the name says it is one of his own documents (outline, description, notes...)."""
    m = ASIN_RE.search(p.name)
    if m:
        return m.group(1)
    if any(w in p.name.lower() for w in NOT_PRODUCT):
        return None
    head = text[:4000]
    m = DP_RE.search(head) or FIELD_RE.search(head)
    return m.group(1) if m else None


def gather(project):
    # project is the work root: _ai notes are per version, product files and flat notes are
    # source input at the source root. Publishing Info.md is written to the work root.
    ai = project / "_ai"
    source = source_root(project)
    info, notes, outline_files, asins = [], [], [], {}
    files = [p for p in sorted(source.glob("*.md")) if p.name.lower() not in OWN_OUTPUTS]
    if source != project:   # notes dropped in this version's work root count too
        files += [p for p in sorted(project.glob("*.md")) if p.name.lower() not in OWN_OUTPUTS]
    seen = {str(p) for p in files}
    for pf in product_files(source) + (product_files(project) if source != project else []):
        if str(pf) not in seen and pf.parent not in (source, project):
            files.append(pf); seen.add(str(pf))
    for base in ((source, project) if source != project else (source,)):
        if not base.is_dir():
            continue
        for sub in sorted(x for x in base.iterdir() if x.is_dir() and not x.name.startswith(("_", "."))
                          and x.name not in ("A-Roll", "B-Roll", "Delete", "graphics", "graphics-src")
                          and not re.fullmatch(r"version \d+", x.name, re.I)):
            for p in sorted(sub.glob("*.md")):
                if str(p) not in seen:
                    files.append(p); seen.add(str(p))
    for p in files:
        t = p.read_text(encoding="utf-8", errors="replace")
        asin = product_asin(p, t)
        if asin:
            if asin in asins:
                continue          # same product file found twice (folder and _ai/products)
            name = re.sub(r"^B0[A-Z0-9]{8}\s*-\s*", "", p.stem).rsplit(" - ", 1)[0][:90] if ASIN_RE.search(p.name) else \
                (re.search(r"^#\s*(.+)$", t, re.M).group(1)[:90] if re.search(r"^#\s*(.+)$", t, re.M) else p.stem)
            asins[asin] = name
            info.append(f"### {p.name}\n{compact(t, 3500)}")
        elif "outline" in p.name.lower():
            outline_files.append(p.name); notes.append(f"### {p.name} (his outline)\n{compact(t, 4000)}")
        elif p.parent in (project, source) or p.parent.parent in (project, source):
            notes.append(f"### {p.name}\n{compact(t, 2500)}")
    for p in (ai / "mckay-notes.md", ai / "project-context.json", ai / "product.md"):
        if p.is_file():
            notes.append(f"### {p.name}\n{compact(p.read_text(encoding='utf-8', errors='replace'), 2500)}")
    return info, notes, outline_files, asins


def fmt(t):
    t = int(t); return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def aroll_script(project, block=25.0, cap=14000):
    """(blocks [(time, text)], source) on the final timeline if a cut list exists, else raw transcript times."""
    ai = project / "_ai"; blocks = []
    if (ai / "cut-list.json").is_file():
        try:
            import assembly
            cut = json.loads((ai / "cut-list.json").read_text(encoding="utf-8"))
            pieces = assembly.build(project, cut)
            words_by = {}
            for f in {pc["file"] for pc in pieces}:
                c = next(iter((ai / "aligned").rglob(Path(f).stem + ".json")), None) or next(iter((ai / "transcripts").rglob(Path(f).stem + ".json")), None)
                words_by[f] = json.loads(c.read_text(encoding="utf-8"))["words"] if c else []
            cur_t, cur = None, []
            for pc in pieces:
                if pc["kind"] == "hold":
                    continue
                for w in words_by[pc["file"]]:
                    m = (w["start"] + w["end"]) / 2
                    if pc["start"] <= m <= pc["end"]:
                        t = pc["tl_start"] + (w["start"] - pc["start"])
                        if cur_t is None: cur_t = t
                        cur.append(w["word"].strip())
                        if t - cur_t >= block and re.search(r"[.!?]$", w["word"].strip()):
                            blocks.append((cur_t, " ".join(cur))); cur_t, cur = None, []
            if cur: blocks.append((cur_t or 0.0, " ".join(cur)))
            src = "edited timeline (cut list)"
        except Exception as e:
            print(f"cut list not usable for timing ({e}); using the raw transcript"); blocks = []
    if not blocks:
        tdir = ai / "transcripts"; t0 = 0.0
        files = sorted(tdir.rglob("*.json")) if tdir.is_dir() else []
        for f in files:
            d = json.loads(f.read_text(encoding="utf-8")); cur_t, cur = None, []
            for w in d.get("words", []):
                if cur_t is None: cur_t = t0 + w["start"]
                cur.append(w["word"].strip())
                if t0 + w["end"] - cur_t >= block and re.search(r"[.!?]$", w["word"].strip()):
                    blocks.append((cur_t, " ".join(cur))); cur_t, cur = None, []
            if cur: blocks.append((cur_t, " ".join(cur)))
            t0 += d.get("duration_seconds", 0)
        src = "raw A-roll transcript (times are before editing)"
    total = sum(len(b[1]) for b in blocks)
    if total > cap:   # keep every block, shorten each so the prompt fits Qwen's context
        keep = max(80, int(len(blocks) and cap / len(blocks)))
        blocks = [(t, x if len(x) <= keep else x[:keep] + " ...") for t, x in blocks]
    return blocks, (src if blocks else None)


def llm(system, user, base, model):
    payload = {"model": model, "temperature": 0.4, "max_tokens": 3500, "chat_template_kwargs": {"enable_thinking": False},
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        text = _u(json.loads(r.read()))["choices"][0]["message"]["content"]
    return json.loads(re.search(r"\{.*\}", text, re.S).group(0))


PRICE = re.compile(r"\$\s?\d|\bprices?\b|\bpriced\b|\bdiscount|\b\d+\s?% off|\bon sale\b|\bdeal\b|\bcoupon", re.I)


def clean(s, drop_prices=True):
    """No em dashes, and (GoTechGeek) no prices: a sentence that mentions a price is dropped whole."""
    s = re.sub(r"\s*,\s*", ", ", str(s or "").replace("\u2014", ", ").replace("\u2013", "-")).strip()
    if drop_prices and PRICE.search(s):
        parts = re.split(r"(?<=[.!?])\s+", s)
        s = " ".join(x for x in parts if not PRICE.search(x)).strip()
    return s


def items(lst, drop_prices=True):
    return [x for x in (clean(v, drop_prices) for v in (lst or [])) if x]


def sections(md):
    """{heading: body} for '## ' sections of an existing file."""
    out, cur = {}, None
    for line in md.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip(); out[cur] = []
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def exported_video(project):
    """Final render in the project root as "Video Title - Rendered.mp4".
    Older timestamped renders in Exports still count for compatibility."""
    sys.path.insert(0, str(AI_OPS / "scripts"))
    import render_name
    return render_name.find_final_render(project)


def final_blocks(project, video, block=25.0):
    """Timed blocks of what is said in the exported video. Transcript cached per file size+time."""
    cache = project / "_ai" / "publishing" / "final-transcript.json"
    key = f"{video.name}|{video.stat().st_size}|{int(video.stat().st_mtime)}"
    words = None
    try:
        d = json.loads(cache.read_text(encoding="utf-8"))
        if d.get("key") == key:
            words = d["words"]; print(f"Using the saved transcript of {video.name}")
    except (OSError, ValueError, KeyError):
        pass
    if words is None:
        print(f"Transcribing the exported video {video.name} (faster-whisper on the GPU)...", flush=True)
        t0 = time.time()
        sys.path.insert(0, str(AI_OPS / "scripts"))
        from whisper_cuda import transcribe_audio
        local = Path(r"D:\AI\LLMs\whisper") / "faster-whisper-large-v3-turbo"
        model_ref = str(local) if (local / "model.bin").is_file() else "large-v3-turbo"
        sys.path.insert(0, str(AI_OPS / "playbooks" / "aroll-transcript" / "scripts"))
        from transcribe_aroll import decode_audio      # same decoder as Transcribe (works with this PyAV)
        audio, _info = decode_audio(video)
        segs, _ = transcribe_audio(model_ref, audio, language="en", beam_size=5, temperature=0,
                                   word_timestamps=True, vad_filter=True,
                                   condition_on_previous_text=False)
        words = [{"word": w.word.strip(), "start": round(w.start, 2), "end": round(w.end, 2)}
                 for sg in segs for w in (sg.words or []) if w.word.strip()]
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"key": key, "words": words}), encoding="utf-8")
        print(f"Transcribed {len(words)} words in {time.time() - t0:.0f} s", flush=True)
    blocks, cur_t, cur = [], None, []
    for w in words:
        if cur_t is None: cur_t = w["start"]
        cur.append(w["word"])
        if w["end"] - cur_t >= block and re.search(r"[.!?]$", w["word"]):
            blocks.append((cur_t, " ".join(cur))); cur_t, cur = None, []
    if cur: blocks.append((cur_t or 0.0, " ".join(cur)))
    total = sum(len(b[1]) for b in blocks)
    if total > 14000:
        keep = max(80, int(14000 / len(blocks)))
        blocks = [(t, x if len(x) <= keep else x[:keep] + " ...") for t, x in blocks]
    length = words[-1]["end"] if words else 0
    return blocks, length


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("project"); ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--final", action="store_true", help="chapters from the exported video (Deliver stage)")
    args = ap.parse_args(); project = Path(args.project).resolve(); ai = project / "_ai"
    title = re.sub(r"^\d{4}-\d{2}-\d{2} - ", "", source_root(project).name)
    NL = chr(10)
    out = project / OUT_NAME
    info, notes, outline_files, asins = gather(project)
    # Rule-based requirements per destination (2026-12-21): the visible
    # publish-info default rule in destinations/<dest>/default-rules.json
    # carries requires_product_file and output_sections. GoTechGeek requires
    # an Amazon product .md; McKay C, Podcast and TutorialGeek do not and
    # get the simple scope: chapters, titles, thumbnail.
    try:
        import destinations as _dest
        destination = _dest.destination_for(project)
        req = _dest.publish_requirements(destination)
    except Exception:
        destination, req = "GoTechGeek", {"requires_product_file": True,
            "output_sections": ["chapters", "titles", "thumbnail_text",
                                "keywords", "fact_checks", "outline"]}
    requires_product = bool(req.get("requires_product_file"))
    sections_wanted = req.get("output_sections") or []
    simple = not requires_product
    if requires_product and not info:
        print("No product file found. Put the Amazon product .md in the project folder (name it with the ASIN, "
              "like 'B0D4DLXNR1 - Product name.md', or include its amazon.com/dp/ link), then press play again.")
        return 3
    video, length = None, 0
    if args.final:
        video = exported_video(project)
        if not video:
            print("No exported video (.mp4 or .mov) in the project folder yet. Run Export video first, then press play here again.")
            return 3
        blocks, length = final_blocks(project, video)
        src = f"finished video ({video.name})"
        has_aroll = True
    else:
        blocks, src = aroll_script(project)
        src_aroll = source_root(project) / "A-Roll"
        has_aroll = bool(blocks) or (any(src_aroll.glob("*.*")) if src_aroll.is_dir() else False)
    stage = "final" if args.final else "plan"
    print(f"Stage: {stage}. Destination: {destination}. {len(info)} product file(s), {len(notes)} note file(s), words: {src or 'none yet'}")
    data = {}
    if not args.no_llm:
        base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1"); model = os.environ.get("AIOPS_LLM_MODEL", "qwen4")
        started = False
        try:
            urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5)
        except Exception:
            subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "start"]); started = True
        if args.final:
            words_part = ("FINAL VIDEO TRANSCRIPT (" + src + f", {fmt(length)} long), block start time | what he says:\n" +
                          "\n".join(f"{fmt(t)} | {x}" for t, x in blocks))
        elif blocks and simple:
            words_part = ("A-ROLL WORDS (" + src + ", in timed blocks; chapter times from these block "
                          "times are provisional until the final render):\n" +
                          "\n".join(f"{fmt(t)} | {x}" for t, x in blocks))
        elif blocks:
            words_part = ("A-ROLL WORDS (" + src + "; still being edited, so NO chapters):\n" + "\n".join(x for _, x in blocks))
        else:
            words_part = "NO A-ROLL YET"
        context_part = (f"PRODUCT INFO:\n{NL.join(info) or '(none yet)'}" if requires_product or info else
                        "PROJECT CONTEXT AND NOTES are below. No product file is required for this destination. "
                        "Do not write a description intro, disclosure or link block; McKay adds those himself.")
        user = (f"STAGE: {stage}\nDESTINATION: {destination}\nPROJECT: {title}\n\n"
                f"{context_part}\n\nHIS NOTES:\n{NL.join(notes) or '(none)'}\n\n" + words_part)
        try:
            data = llm(_with_rules(PROMPT_FILE.read_text(encoding="utf-8")), user, base, model)
        except Exception as e:
            print(f"Local AI failed: {e}. Writing what can be done without it.")
        if started:
            subprocess.call([sys.executable, str(AI_OPS / "scripts" / "llm_server.py"), "stop"])
    # chapters: final stage only, only block times we gave, first one 0:00, at least 10 s apart (YouTube rule)
    chapters = []
    if blocks and (args.final or simple):
        allowed = {fmt(t): t for t, _ in blocks}
        last = -99
        for c in data.get("chapters") or []:
            if isinstance(c, dict) and c.get("time") in allowed and allowed[c["time"]] - last >= 10:
                chapters.append(c); last = allowed[c["time"]]
        if chapters:
            chapters[0]["time"] = "0:00"
        if len(chapters) < 3:
            chapters = []          # YouTube needs 3+ chapters starting at 0:00
    stamp = time.strftime("%Y-%m-%d %H:%M")
    if args.final:
        made = f"**Final** ({stamp}): from the finished video {video.name}. Chapters match its real times."
    elif simple and blocks:
        made = (f"**Plan** ({stamp}): for {destination}, from the notes and the A-roll words. "
                "Chapter times are provisional until the final render; Finish updates them.")
    elif simple:
        made = (f"**Plan** ({stamp}): for {destination}, from the project title and notes. "
                "Chapters are added once a timed transcript or the final render exists.")
    elif blocks:
        made = (f"**Plan** ({stamp}): from the product info, notes and the A-roll words. No chapters yet: they are written by "
                "**Publishing info: final** after Export video, from the finished video.")
    else:
        made = (f"**Plan** ({stamp}): written before recording, from the product info and notes. Run it again any time; "
                "**Publishing info: final** adds chapters after Export video.")
    if simple:
        md = [f"# Publishing info: {title}", "", made, "",
              f"Local AI (Qwen) used the project title, {len(notes)} note file(s) and the transcript when available. "
              "This file is rewritten every run (older versions: _ai/publishing). "
              "Put notes and any links you want used in _ai/mckay-notes.md.", ""]
    else:
        md = [f"# Publishing info: {title}", "", made, "",
              f"Local AI (Qwen) used {len(info)} product file(s) and {len(notes)} note file(s). This file is rewritten every run "
              "(older versions: _ai/publishing). Put notes you want used in _ai/mckay-notes.md.",
              "Check every fact against the listing before publishing. No prices on purpose.", ""]
    # No generated description intro, disclosure or products-in-video link
    # block, for any destination (McKay adds those himself). Even if the AI
    # returns description or hashtags anyway, they are dropped here. The
    # generated description part is chapters only.
    md += ["## YouTube description", "",
           "*(McKay adds the intro, disclosure and product links himself. "
           "Only the chapters below are generated.)*", ""]
    if "chapters" in sections_wanted:
        if chapters:
            md += ["Chapters:"] + [f"{c['time']} {clean(c.get('title'), not simple)}" for c in chapters] + [""]
            if simple and not args.final:
                md += ["*(Provisional times from the A-roll transcript. Finish updates chapters from the final render.)*", ""]
        elif simple:
            md += ["*(Chapters are added after the final render, when real times exist. No timestamps are invented here.)*", ""]
        elif args.final:
            md += ["*(No chapters: the video has fewer than 3 clear topic changes.)*", ""]
        else:
            md += ["*(No chapters yet: Publishing info: final adds them after Export video, "
                   "from the finished video.)*", ""]
    md += [("## Title suggestions" if simple else "## Title ideas"), ""] + [f"{i}. {t}" for i, t in enumerate(items(data.get("titles"), not simple), 1)] + [""]
    md += [("## Thumbnail suggestions" if simple else "## Thumbnail text"), ""] + [f"- {t}" for t in items(data.get("thumbnail_text"), not simple)] + [""]
    if data.get("keywords") and "keywords" in sections_wanted:
        md += ["## Search keywords", "", ", ".join(clean(k) for k in data["keywords"]), ""]
    if data.get("fact_checks") and "fact_checks" in sections_wanted:
        md += ["## Check before publishing", ""] + [f"- {x}" for x in items(data["fact_checks"])] + [""]
    if not has_aroll and "outline" in sections_wanted:
        o = data.get("outline") or {}
        md += ["## Outline", "", "Hook ideas:"] + [f"- {h}" for h in items(o.get("hooks"))] + [""]
        for sec in o.get("sections") or []:
            md += [f"**{clean(sec.get('title'))}**"] + [f"- {q}" for q in items(sec.get("points"))] + [""]
    if out.is_file():
        (ai / "publishing").mkdir(parents=True, exist_ok=True)
        (ai / "publishing" / f"Publishing Info {time.strftime('%Y%m%d-%H%M%S')}.md").write_text(out.read_text(encoding="utf-8"), encoding="utf-8")
    out.write_text("\n".join(md).replace("\u2014", ", ") + "\n", encoding="utf-8")
    print(f"Wrote {OUT_NAME} ({stage}): {len(data.get('titles') or [])} titles, {len(data.get('thumbnail_text') or [])} thumbnail texts, "
          f"{len(chapters)} chapters" + (", outline with hooks" if not has_aroll else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
