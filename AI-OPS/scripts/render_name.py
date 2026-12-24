"""Shared Finish render naming and lookup.

Rule (McKay, 2026-12-22): renders go in the project root with the file
name "Video Title - Rendered.mp4". Video Title is the chosen or first
title suggestion in Publishing Info.md when present. Otherwise it is the
project folder name without the YYYY-MM-DD prefix and trailing ASIN.
"""
import re
import time
from pathlib import Path

VIDEO_SUFFIXES = (".mp4", ".mov", ".m4v")
RENDER_RULE = (
    "Rule: renders go in the project root as \"Video Title - Rendered.mp4\". "
    "Video Title is the chosen or first title suggestion in Publishing Info.md, "
    "otherwise the project folder name without its date prefix and trailing ASIN. "
    "If that file already exists, keep it and add a timestamp to the new render."
)
_TITLE_HEADING = re.compile(
    r"^#{1,6}\s*(?:title\s+(?:ideas|suggestions|options)|titles?)\s*:?\s*$",
    re.IGNORECASE,
)
_EXPLICIT_TITLE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?(?:chosen|selected|final)\s+title(?:\*\*)?\s*:\s*(.+?)\s*$",
    re.IGNORECASE,
)
_LIST_ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*])\s+(.+?)\s*$")


def sanitize_filename_component(value, max_length=180):
    """Make a title safe as one Windows filename component."""
    text = str(value or "")
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = text.replace("**", "").replace("__", "").replace("`", "")
    text = text.replace("\u2014", "-").replace("\u2013", "-")
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", text)
    text = re.sub(r"\s+", " ", text).strip(" .-")
    if len(text) > max_length:
        text = text[:max_length].rstrip(" .-")
    return text


def _clean_title(value):
    text = sanitize_filename_component(value)
    # Drop common selection markers without changing the title itself.
    text = re.sub(r"\s*\((?:chosen|selected|final)\)\s*$", "", text, flags=re.I)
    text = re.sub(r"\s*[\u2713\u2714]\s*$", "", text)
    return text.strip(" .-")


def title_from_publishing_info(path):
    """Chosen title, else first title suggestion, from one Publishing Info file."""
    path = Path(path)
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    for line in lines:
        match = _EXPLICIT_TITLE.match(line)
        if match:
            title = _clean_title(match.group(1))
            if title:
                return title
    in_titles = False
    for line in lines:
        if _TITLE_HEADING.match(line.strip()):
            in_titles = True
            continue
        if in_titles and re.match(r"^#{1,6}\s+", line.strip()):
            break
        if in_titles:
            match = _LIST_ITEM.match(line)
            if match:
                title = _clean_title(match.group(1))
                if title:
                    return title
    return ""


def _source_folder(work, source=None):
    work = Path(work)
    if source:
        return Path(source)
    if re.fullmatch(r"version \d+", work.name, flags=re.I):
        return work.parent
    return work


def fallback_title(work, source=None):
    folder = _source_folder(work, source).name
    title = re.sub(r"^\d{4}-\d{2}-\d{2}\s*-\s*", "", folder)
    title = re.sub(r"\s+-\s+[A-Z0-9]{10}$", "", title)
    title = re.sub(r"\s+-\s+version\s+\d+$", "", title, flags=re.I)
    return _clean_title(title) or "Video"


def video_title(work, source=None):
    work = Path(work)
    source = _source_folder(work, source)
    seen = set()
    for folder in (work, source):
        key = str(folder).lower()
        if key in seen:
            continue
        seen.add(key)
        title = title_from_publishing_info(folder / "Publishing Info.md")
        if title:
            return title
    return fallback_title(work, source)


def exact_render_path(work, source=None, suffix=".mp4"):
    return Path(work) / f"{video_title(work, source)} - Rendered{suffix}"


def render_target(work, source=None, suffix=".mp4"):
    """Return (target, exact_target, collided).

    An existing exact render is never overwritten. A re-render gets a
    timestamp suffix, and callers log that collision.
    """
    exact = exact_render_path(work, source, suffix)
    if not exact.exists():
        return exact, exact, False
    stamp = time.strftime("%Y-%m-%d %H%M%S")
    target = exact.with_name(f"{exact.stem} {stamp}{exact.suffix}")
    counter = 2
    while target.exists():
        target = exact.with_name(f"{exact.stem} {stamp} {counter}{exact.suffix}")
        counter += 1
    return target, exact, True


def _videos(folder):
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return [f for f in folder.iterdir()
            if f.is_file() and f.suffix.lower() in VIDEO_SUFFIXES]


def _is_render_name(path):
    stem = Path(path).stem
    return bool(re.search(r"\s-\sRendered(?:\s+\d{4}-\d{2}-\d{2}\s+\d{4,6})?$", stem))


def find_final_render(work, recorded=None):
    """Find the final render, preferring recorded and root renders.

    Backward compatible with older timestamped renders in Exports and
    older finished videos in the work root.
    """
    work = Path(work)
    if recorded and Path(recorded).is_file():
        return Path(recorded)
    rendered = [f for f in _videos(work) + _videos(work / "Exports")
                if _is_render_name(f)]
    if rendered:
        # Newest wins when both layouts exist. Root wins an exact tie.
        return max(rendered, key=lambda f: (f.stat().st_mtime,
                                            f.parent == work))
    exports = _videos(work / "Exports")
    if exports:
        return max(exports, key=lambda f: f.stat().st_mtime)
    root = _videos(work)
    return max(root, key=lambda f: f.stat().st_mtime) if root else None
