#!/usr/bin/env python3
"""Render approved graphics from _ai/graphics-plan.json with HyperFrames.

Outputs Assets/graphics/<anchor>s_<card>_<slug>.mov (PNG-in-MOV, transparent),
_ai/graphics-contact-sheet.html, and appends a graphics section to
_ai/handoff-to-claude.md. Skips graphics already rendered.
Card mapping: V1/V2/V3/V4 -> v1 template, B1/B2 -> b2, E1/E3/E4 -> e3
(end-card specs from facts marked end-card candidate, max 4).

Graphics with no anchor quote (the product is never discussed on camera) are rendered
but marked UNPLACED (file prefix "unplaced_") instead of defaulting to 0s.
If no fact is marked end-card candidate, the first 4 facts with a graphic feed the
end card so it always renders.
--format mov (default: PNG-in-MOV with alpha, chosen by McKay 2026-12-14 after the format
test) or webm.

Usage: aiops.py render-graphics <project> [--dry-run] [--format webm|mov]
"""
import argparse, html, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(AI_OPS / "scripts"))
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

TEMPLATES = {"V1": "v1-floating-type", "V2": "v1-floating-type",
             "V3": "v1-floating-type", "V4": "v1-floating-type",
             "B1": "b2-callout", "B2": "b2-callout", "A1": "b2-callout",
             "E1": "e3-ruler-band", "E3": "e3-ruler-band", "E4": "e3-ruler-band"}
# Brand fonts. Moved from docs/guides/_claude-toolkit/gtg-style-2026 (gone); until 2026-12-16 nothing was
# copied and every graphic silently rendered in a serif fallback font.
FONTS_DIRS = [AI_OPS / "toolkit" / "graphics-gotechgeek" / "assets",
              Path(r"D:\AI\AI-OPS\docs\guides\_claude-toolkit\gtg-style-2026")]
RENDER_VERSION = "fonts-v2"   # bump to re-render existing graphics after a template or font fix
HYPERFRAMES = r"D:\AI\hyperframes\hyperframes.cmd"


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]


def collect(plan):
    graphics, end_specs = [], []
    for product in plan.get("products", []):
        for fact in product.get("facts", []):
            g = fact.get("graphic")
            if g and g.get("approved") is False:
                continue  # McKay unticked it in Cutroom
            if g:
                graphics.append({**g, "product": product.get("product", "")})
            elif fact.get("end_card_candidate"):
                end_specs.append(fact["fact"])
    if not end_specs:
        end_specs = [g.get("headline", "") for g in graphics if g.get("headline")]
    return graphics, end_specs[:4]


def stamp_ok(out_file, template, fields):
    """True when out_file exists and was rendered by this RENDER_VERSION with the same text and template."""
    st = out_file.with_suffix(out_file.suffix + ".json")
    want = {"v": RENDER_VERSION, "template": template, "fields": {k: str(v) for k, v in fields.items()}}
    try:
        return out_file.is_file() and json.loads(st.read_text(encoding="utf-8")) == want
    except Exception:
        return False


def write_stamp(out_file, template, fields):
    out_file.with_suffix(out_file.suffix + ".json").write_text(json.dumps(
        {"v": RENDER_VERSION, "template": template, "fields": {k: str(v) for k, v in fields.items()}}), encoding="utf-8")


def render_one(project, name, template, fields, out_file):
    work = project / "_ai" / "_temp" / "graphics" / name
    (work / "assets").mkdir(parents=True, exist_ok=True)
    fonts = next((list(d.glob("*.woff2")) for d in FONTS_DIRS if d.is_dir() and list(d.glob("*.woff2"))), [])
    if not fonts:
        raise SystemExit("Brand fonts not found (looked in " + ", ".join(str(d) for d in FONTS_DIRS) +
                         "). Not rendering: the graphics would come out in a fallback font.")
    for f in fonts:
        shutil.copy(f, work / "assets" / f.name)
    tpl = (AI_OPS / "style" / "templates" / f"{template}.html").read_text(encoding="utf-8")
    for key, value in fields.items():
        tpl = tpl.replace("{{" + key + "}}", html.escape(str(value))
                          if key != "SPECS_HTML" else str(value))
    (work / "index.html").write_text(tpl, encoding="utf-8")
    env = dict(os.environ)
    env["PATH"] = r"D:\AI\ffmpeg;" + env.get("PATH", "")
    t0 = time.time()
    if out_file.suffix.lower() == ".mov":
        prores = out_file.with_name(out_file.stem + "_prores.mov")
        r = subprocess.run([HYPERFRAMES, "render", str(work), "--format", "mov",
                            "-o", str(prores), "--fps", "30"],
                           capture_output=True, text=True, env=env, timeout=900)
        if r.returncode == 0 and prores.is_file():
            subprocess.run([r"D:\AI\ffmpeg\ffmpeg.exe", "-v", "error", "-y", "-i", str(prores),
                            "-c:v", "png", "-pix_fmt", "rgba", str(out_file)], capture_output=True)
            prores.unlink(missing_ok=True)
    else:
        r = subprocess.run([HYPERFRAMES, "render", str(work), "--format", "webm",
                            "-o", str(out_file), "--fps", "30"],
                           capture_output=True, text=True, env=env, timeout=900)
    ok = r.returncode == 0 and out_file.is_file()
    if ok:
        write_stamp(out_file, template, fields)
    return ok, round(time.time() - t0, 1), (r.stdout + r.stderr)[-800:]


def end_cells(plan):
    """End card: one cell per product, short name + weight and size found in its facts."""
    cells = []
    for p in plan.get("products", [])[:4]:
        name = (p.get("product") or "").split(",")[0].split(" Fidget")[0].split(" for ")[0].strip()
        name = " ".join(name.split()[:2]) or "Product"
        text = " ".join(f.get("fact", "") for f in p.get("facts", []))
        oz = re.search(r"(\d+(?:\.\d+)?)\s*oz", text, re.I)
        dims = re.search(r"(\d+(?:\.\d+)?\s*[x×]\s*\d+(?:\.\d+)?(?:\s*[x×]\s*\d+(?:\.\d+)?)?)\s*in", text)
        bits = [f"{oz.group(1)} oz" if oz else "", f"{dims.group(1).replace('x', '×')} in" if dims else ""]
        cells.append([name.title() if name.isupper() else name, " · ".join(b for b in bits if b) or "See description"])
    return cells


def styled(project, plan, dry_run=False):
    """Render every graphic as a 1 s master in the project's style (scripts/gfx.py). Writes
    _ai/graphics-rendered.json, which resolve_build.py places (any length, top-left
    by default, clear indexed corner otherwise, bottom-right never auto-chosen).
    Returns False when the style system is not available, so the old renderer runs."""
    sys.path.insert(0, str(AI_OPS / "scripts"))
    try:
        import gfx
        style, orient = gfx.look(project)
        if not (gfx.STYLES_ROOT / style / "style.css").is_file():
            return False
    except Exception as e:
        print(f"Style system not available ({e}); using the old templates.")
        return False
    graphics, _ = collect(plan)
    jobs = []
    for g in graphics:
        anchored = bool((g.get("anchor_quote") or "").strip())
        name = f"{int(g.get('anchor_time_seconds') or 0):04d}s_{slug(g.get('headline', 'graphic'))}" if anchored else f"unplaced_{slug(g.get('headline', 'graphic'))}"
        spec = g.get("element") == "spec_list" and len(g.get("rows") or []) >= 2
        title = g.get("element") == "title_card" and bool(g.get("title"))
        # g["image"] is the product cutout, a derived file stored relative to the work root
        img_path = project / g["image"] if g.get("image") else None
        if img_path is not None and not img_path.is_file():
            img_path = resolve_source(project, g["image"])   # older plans may point at a source image
        img = {"image": str(img_path)} if spec and img_path is not None and img_path.is_file() else {}
        jobs.append({"kind": "quote" if anchored else "unplaced", "name": name,
                     "element": "title_card" if title else ("spec_list" if spec else "fact_card"),
                     "fields": ({"title": g["title"], "sub": g.get("sub", ""), "width": g.get("width", 900)} if title else
                                ({"kicker": g.get("kicker", "") or g.get("headline", ""), "rows": g["rows"],
                                  "width": g.get("width", 640), **img} if spec else
                                 {"kicker": g.get("kicker", ""), "headline": g.get("headline", ""), "detail": g.get("detail", "")})),
                     "slug": slug(g.get("headline", "graphic")), "headline": g.get("headline", ""),
                     "anchor_quote": g.get("anchor_quote", ""), "anchor_time_seconds": g.get("anchor_time_seconds"),
                     "hold_seconds": g.get("hold_seconds", 6), "product": g.get("product", ""),
                     "zone": graphics_placement.normalize_zone(g.get("zone")), "placement": "aroll"})
    for sct in plan.get("sections") or []:    # section titles at the big topic changes (graphics_plan.py)
        if sct.get("approved") is False:
            continue
        jobs.append({"kind": "quote", "name": f"{int(sct.get('anchor_time_seconds') or 0):04d}s_section_{slug(sct['name'])}_v{sct.get('variant', 0)}",
                     "element": "section_title", "fields": {"num": sct.get("num", ""), "name": sct["name"],
                     "sub": sct.get("sub", ""), "features": sct.get("features") or [], "variant": sct.get("variant", 0)},
                     "slug": "section-" + slug(sct["name"]), "headline": sct["name"], "anchor_quote": sct["anchor_quote"],
                     "anchor_time_seconds": sct.get("anchor_time_seconds"), "hold_seconds": 3.5, "product": "",
                     "zone": graphics_placement.normalize_zone(sct.get("zone")), "placement": "aroll"})
    for i, ov in enumerate(plan.get("overlays") or []):   # callouts / product labels / dimension lines (topdown_graphics.py)
        if ov.get("approved") is False or gfx.look(project)[1] != "landscape":
            continue
        labs = "-".join(slug(x["label"]) for x in ov["fields"].get("items", [])[:2]) or "size"
        jobs.append({"kind": "overlay", "name": f"{int(ov.get('timeline_seconds') or 0):04d}s_{ov['element']}_{labs}"[:80],
                     "element": ov["element"], "fields": ov["fields"], "slug": labs, "headline": ov["element"],
                     "source_file": ov["source_file"], "src_start": ov["src_start"], "hold_seconds": ov["hold_seconds"], "product": ""})
    for cor in plan.get("corrections") or []:   # fact-conflict correction cards (2026-12-23)
        if cor.get("approved") is False:
            continue
        jobs.append({"kind": "quote", "name": f"{int(cor.get('anchor_time_seconds') or 0):04d}s_correction_{slug(cor.get('headline', 'correction'))}",
                     "element": "correction_card",
                     "fields": {"headline": cor.get("headline", ""), "detail": cor.get("detail", "")},
                     "slug": "correction-" + slug(cor.get("headline", "")), "headline": "Correction: " + cor.get("headline", ""),
                     "anchor_quote": cor.get("anchor_quote", ""), "anchor_time_seconds": cor.get("anchor_time_seconds"),
                     "hold_seconds": cor.get("hold_seconds", 6), "product": cor.get("product", ""), "zone": graphics_placement.normalize_zone(cor.get("zone")), "placement": "aroll"})
    for dm in plan.get("demos") or []:   # long face-stretch demonstrative graphics (2026-12-23)
        if dm.get("approved") is False:
            continue
        img_path = project / dm["image"] if dm.get("image") else None
        img = {"image": str(img_path)} if img_path is not None and img_path.is_file() else {}
        jobs.append({"kind": "quote", "name": f"{int(dm.get('anchor_time_seconds') or 0):04d}s_demo_{slug(dm.get('headline', 'demo'))}",
                     "element": dm.get("element", "diagram_card"),
                     "fields": {"kind": dm.get("kind", "generic"), "kicker": dm.get("kicker", "How it works"),
                                "headline": dm.get("headline", ""), "items": dm.get("items") or [],
                                "features": dm.get("features") or []},
                     "slug": "demo-" + slug(dm.get("headline", "")), "headline": dm.get("headline", ""),
                     "anchor_quote": dm.get("anchor_quote", ""), "anchor_time_seconds": dm.get("anchor_time_seconds"),
                     "hold_seconds": dm.get("hold_seconds", 5), "product": dm.get("product", ""),
                     "zone": graphics_placement.normalize_zone(dm.get("zone")), "placement": "aroll"})
    pn = plan.get("product_name")
    if pn and pn.get("approved") is not False:
        jobs.append({"kind": "quote", "name": "product-name", "element": "product_name",
                     "fields": {"headline": pn.get("headline", ""), "detail": pn.get("detail", "")},
                     "slug": "product-name", "headline": pn.get("headline", ""),
                     "anchor_quote": pn.get("anchor_quote", ""), "anchor_time_seconds": pn.get("anchor_time_seconds"),
                     "hold_seconds": pn.get("hold_seconds", 5), "product": "", "zone": graphics_placement.normalize_zone(pn.get("zone")),
                     "placement": "aroll"})
    vd = plan.get("verdict")
    if vd and vd.get("approved") is not False:
        jobs.append({"kind": "quote", "name": "verdict", "element": "verdict_card",
                     "fields": {"rows": vd.get("rows") or []},
                     "slug": "verdict", "headline": "Verdict",
                     "anchor_quote": vd.get("anchor_quote", ""), "anchor_time_seconds": vd.get("anchor_time_seconds"),
                     "hold_seconds": vd.get("hold_seconds", 6), "product": "", "zone": graphics_placement.normalize_zone(vd.get("zone")),
                     "placement": "aroll"})
    else:
        jobs.append({"kind": "end", "name": "end_spec-summary", "element": "end_card", "fields": {"cells": end_cells(plan)},
                     "slug": "spec-summary", "headline": "Spec summary", "hold_seconds": 8})
    print(f"{len(jobs)} graphics in style {style} ({orient}): " + ", ".join(j["name"] for j in jobs))
    if dry_run:
        return True
    out_dir = project / "Assets" / "graphics" / "masters"
    failed = 0
    for j in jobs:
        m = out_dir / f"{j['name']}.master.mov"
        try:
            meta, secs = gfx.render_master(project, j["element"], j["fields"], m, style, orient)
            j["master"] = str(m.relative_to(project)).replace("\\", "/")
            print(f"{'Rendered' if secs else 'Unchanged'} {m.name}" + (f" in {secs}s" if secs else ""))
        except Exception as e:
            failed += 1; print(f"FAILED {m.name}: {e}")
    doc = {"style": style, "orientation": orient, "source_root": str(source_root(project)), "version": version_number(project), "graphics": [j for j in jobs if j.get("master")]}
    (project / "_ai" / "graphics-rendered.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"Done: {len(doc['graphics'])} graphics, {failed} failed. Wrote _ai/graphics-rendered.json")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--format", choices=["webm", "mov"], default="mov")
    ap.add_argument("--legacy", action="store_true", help="old full-length templates instead of the project's style")
    args = ap.parse_args()
    project = Path(args.project)
    plan_file = project / "_ai" / "graphics-plan.json"
    if not plan_file.is_file():
        print("No _ai/graphics-plan.json. Run graphics-plan first.")
        return 1
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    if not args.legacy and styled(project, plan, args.dry_run):
        return 0
    graphics, end_specs = collect(plan)
    jobs = []
    for g in graphics:
        card = g.get("card_type", "V1")
        anchored = bool((g.get("anchor_quote") or "").strip())
        anchor = int(g.get("anchor_time_seconds") or 0)
        g["_unplaced"] = not anchored
        prefix = f"{anchor:04d}s" if anchored else "unplaced"
        name = f"{prefix}_{card.lower()}_{slug(g.get('headline', 'graphic'))}"
        jobs.append((name, TEMPLATES.get(card, "v1-floating-type"), {
            "KICKER": g.get("kicker", ""), "HEADLINE": g.get("headline", ""),
            "DETAIL": g.get("detail", ""), "DURATION": g.get("hold_seconds", 6),
            "ZONE_CLASS": "zone-" + graphics_placement.normalize_zone(g.get("zone")),
            "SPECS_HTML": ""}, g))
    if end_specs:
        specs_html = "".join(
            f'<div class="spec"><div class="value">{html.escape(s[:28])}</div>'
            f'<div class="label">spec</div></div>' for s in end_specs)
        jobs.append(("end_e3_spec-summary", "e3-ruler-band", {
            "KICKER": "Spec summary", "HEADLINE": "", "DETAIL": "",
            "DURATION": 8, "ZONE_CLASS": "zone-top-left",
            "SPECS_HTML": specs_html}, {"headline": "Spec summary",
                                         "anchor_time_seconds": "end"}))
    print(f"{len(jobs)} graphics to render")
    for name, template, fields, g in jobs:
        print(f"  {name} ({template})")
    if args.dry_run:
        return 0
    out_dir = project / "Assets" / "graphics"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for name, template, fields, g in jobs:
        out_file = out_dir / f"{name}.{args.format}"
        if stamp_ok(out_file, template, fields):
            print(f"Skip, exists: {out_file.name}")
            results.append((name, g, "skipped", 0))
            continue
        ok, secs, tail = render_one(project, name, template, fields, out_file)
        print(f"{'Rendered' if ok else 'FAILED'} {out_file.name} in {secs}s")
        if not ok:
            print(tail)
        results.append((name, g, "rendered" if ok else "failed", secs))
    rows = "".join(
        f'<tr><td>{html.escape(n)}</td><td>{html.escape(str(g.get("headline","")))}</td>'
        f'<td>{g.get("anchor_time_seconds","")}</td><td>{s}</td></tr>'
        for n, g, s, _ in results)
    (project / "_ai" / "graphics-contact-sheet.html").write_text(
        f"<html><body><h1>Graphics</h1><table border=1>{rows}</table></body></html>",
        encoding="utf-8")
    handoff = project / "_ai" / "handoff-to-claude.md"
    if handoff.is_file():
        section = ["", f"## Graphics (pre-rendered, transparent {args.format.upper()})", "",
                   "Place each on a video track above a-roll at its anchor. "
                   "Keep face and product clear. Files in Assets/graphics/.", ""]
        for name, g, status, _ in results:
            where = ("UNPLACED: not discussed on camera, McKay decides"
                     if g.get("_unplaced") else f"anchor {g.get('anchor_time_seconds','?')}s")
            section.append(f"- {name}.{args.format}: \"{g.get('headline','')}\" {where}, hold "
                           f"{g.get('hold_seconds', 6)}s, zone "
                           f"{graphics_placement.normalize_zone(g.get('zone'))} ({status})")
        text = handoff.read_text(encoding="utf-8")
        marker = "\n## Graphics (pre-rendered"
        if marker in text:
            text = text[:text.index(marker)]
        handoff.write_text(text + "\n".join(section) + "\n", encoding="utf-8")
        print("Updated _ai/handoff-to-claude.md graphics section")
    failed = sum(1 for _, _, s, _ in results if s == "failed")
    print(f"Done: {len(results)} graphics, {failed} failed. "
          "Contact sheet in _ai/graphics-contact-sheet.html")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
