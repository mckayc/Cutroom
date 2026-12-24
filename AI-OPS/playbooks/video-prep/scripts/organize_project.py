#!/usr/bin/env python3
"""Organize a video project folder into A-Roll, B-Roll, Assets, and _ai.

Dry-run by default. Pass --apply to move files.
Only files in the project root are classified. Existing subfolders are left alone.
Nothing is overwritten. Collisions and unknowns are flagged in the manifest.

Rules (decided with McKay, 2026-12-14):
  PXL_*                          -> B-Roll/Pixel   (Pixel camera)
  YYYY-MM-DD HH-MM-SS.mkv        -> B-Roll/OBS     (OBS timestamp name)
  B0XXXXXXXX ... .md             -> Product Info   (Amazon product info, ASIN in name; was _ai/products before 2026-12-16)
  other camera/app default names -> B-Roll/<source> (Samsung, GoPro, DJI, phone, screen recordings)
  any video McKay named himself  -> A-Roll, high confidence (2026-12-14: a name means he is talking,
                                    numbers like 1.mkv count as names)
  image                          -> Assets
  audio                          -> A-Roll/Audio
  Resolve project / timeline     -> stays in root
  anything else                  -> stays in root, flagged

Usage:
  python organize_project.py "D:\\path\\to\\project" [--apply]
"""
import json
import os
import re
import shutil
import sys
from datetime import datetime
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


VIDEO = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".mts", ".m2ts"}
IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
AUDIO = {".wav", ".mp3", ".m4a", ".flac", ".aac", ".ogg"}
OBS_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2}$")
DEFAULT_NAMES = [  # (regex on the file stem, B-Roll subfolder): camera or app names nobody typed
    (re.compile(r"^\d{8}_\d{6}(\(\d+\))?$"), "Samsung"),
    (re.compile(r"^(GX|GH|GOPR|GP)\d{4,}", re.I), "GoPro"),
    (re.compile(r"^DJI_", re.I), "DJI"),
    (re.compile(r"^(IMG|VID|MVI|DSC|MOV|C)\d{3,}|^(IMG|VID)_\d", re.I), "Camera"),
    (re.compile(r"^(screen[-_ ]|Screen Recording|Screenrecorder|Screenshot)", re.I), "Screencast"),
    (re.compile(r"^Insta360|^VID_\d{8}_\d{6}_\d", re.I), "Insta360"),
]
ASIN_MD_RE = re.compile(r"^(B0[A-Z0-9]{8})\b.*\.md$", re.IGNORECASE)


def classify(path):
    """Return (destination folder relative to project, rule, confidence, note).
    Destination None means leave in root."""
    name = path.name
    ext = path.suffix.lower()
    stem = path.stem
    if name.startswith("PXL_") and ext in VIDEO | IMAGE:
        return "B-Roll/Pixel", "pixel-prefix", "high", ""
    if OBS_RE.match(stem) and ext in VIDEO:
        return "B-Roll/OBS", "obs-timestamp", "high", ""
    m = ASIN_MD_RE.match(name)
    if m:
        return "Product Info", "amazon-product-md", "high", f"ASIN {m.group(1).upper()}"
    if ext in VIDEO:
        for rx, sub in DEFAULT_NAMES:
            if rx.search(stem):
                return f"B-Roll/{sub}", "default-camera-name", "high", ""
        return "A-Roll", "named-by-mckay", "high", "a name McKay typed means he is talking"
    if ext in IMAGE:
        return "Assets", "image", "medium", ""
    if ext in AUDIO:
        return "A-Roll/Audio", "audio", "medium", ""
    if ext in {".drp", ".fcpxml", ".xml", ".prproj"}:
        return None, "resolve-or-timeline", "medium", "left in project root"
    if name == "Edit Log.md":
        return None, "edit-log", "high", "AI-OPS edit log, stays in root"
    if ext in {".md", ".txt", ".docx", ".pdf"} and re.search(r"outline|description|titles?|thumbnails?|script|notes|sponsor|brief", stem, re.I):
        return None, "notes", "high", "McKay's notes for this video, stay in the root"
    if ext == ".md":
        return None, "markdown-unknown", "low", "not an ASIN product file, left in root for McKay to place"
    return None, "unknown", "low", "no rule matched, left in root"


def organize(project, apply=False):
    project = Path(project)
    if version_number(project) >= 2:
        # A version work root shares the source footage in the project root: never move or
        # rename anything there. Only the version's own derived folders are created.
        (project / "_ai").mkdir(parents=True, exist_ok=True)
        (project / "Assets").mkdir(parents=True, exist_ok=True)
        print(f"Version {version_number(project)} work root: {project}")
        print(f"Source footage stays in {source_root(project)} (not moved or renamed).")
        print("Created _ai and Assets in the work root. Organize is a no-op for version 2 and up.")
        return 0
    if not project.is_dir():
        print(f"Project folder not found: {project}")
        return 1
    files = sorted(p for p in project.iterdir() if p.is_file())
    print(f"Project: {project}")
    print(f"Mode: {'APPLY' if apply else 'DRY-RUN (nothing will move)'}")
    print(f"Root files found: {len(files)}")
    plan = []
    for i, path in enumerate(files, 1):
        dest_dir, rule, confidence, note = classify(path)
        dest = (project / dest_dir / path.name) if dest_dir else None
        action = "stay"
        if dest is not None:
            action = "move" if not dest.exists() else "collision-skip"
        plan.append({
            "file": path.name,
            "destination": str(Path(dest_dir) / path.name) if dest_dir else None,
            "rule": rule,
            "confidence": confidence,
            "note": note,
            "action": action,
        })
        target = plan[-1]["destination"] or "(root)"
        flag = "  <-- CHECK" if confidence == "low" or action == "collision-skip" else ""
        print(f"[{i}/{len(files)}] {path.name} -> {target} [{rule}, {confidence}]{flag}")

    moves = [p for p in plan if p["action"] == "move"]
    stays = [p for p in plan if p["action"] == "stay"]
    collisions = [p for p in plan if p["action"] == "collision-skip"]
    print(f"Plan: {len(moves)} move, {len(stays)} stay, {len(collisions)} collision skip.")

    if not apply:
        print("Dry-run only. Re-run with --apply to move files and write the manifest.")
        return 0

    for item in moves:
        dest = project / item["destination"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(project / item["file"]), str(dest))
        print(f"Moved: {item['file']} -> {item['destination']}")

    ai_dir = project / "_ai"
    ai_dir.mkdir(exist_ok=True)
    manifest = {
        "project": str(project),
        "organized_at": datetime.now().isoformat(timespec="seconds"),
        "plan": plan,
    }
    (ai_dir / "organize-manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8")
    lines = ["# Organize manifest", "",
             f"Organized: {manifest['organized_at']}", ""]
    for item in plan:
        target = item["destination"] or "(root)"
        note = f" Note: {item['note']}." if item["note"] else ""
        lines.append(f"- `{item['file']}` -> `{target}` "
                     f"({item['rule']}, {item['confidence']}, {item['action']}).{note}")
    (ai_dir / "organize-manifest.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print(f"Manifest written: {ai_dir / 'organize-manifest.md'}")

    products = [p for p in plan if p["rule"] == "amazon-product-md" and p["action"] == "move"]
    index = ai_dir / "product.md"
    if products and not index.exists():
        lines = ["# Products in this project", "",
                 "Full Amazon product files live in the project's `Product Info` folder.", ""]
        for p in products:
            lines.append(f"- {p['note']}: `../Product Info/{p['file']}`")
        lines += ["", "Add verified facts, claims to check, and link status here as the project develops.", ""]
        index.write_text("\n".join(lines), encoding="utf-8")
        print(f"Product index written: {index}")
    elif products:
        print(f"Product index already exists, left unchanged: {index}")
    return 0


def main(argv):
    args = [a for a in argv if a != "--apply"]
    if len(args) != 1:
        print(__doc__)
        return 1
    return organize(args[0], apply="--apply" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
