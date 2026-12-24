"""Where a project's Amazon product files live (McKay 2026-12-16).

Organize puts them in "<project>/Product Info" (his input, like the footage: never deleted by Start over).
Older projects have them in "_ai/products"; those are still read. Same file name in both: Product Info wins."""
from pathlib import Path

FOLDER = "Product Info"


def product_dir(project):
    return Path(project) / FOLDER


def product_files(project):
    seen, out = set(), []
    for d in (Path(project) / FOLDER, Path(project) / "_ai" / "products"):
        for f in sorted(d.glob("*.md")) if d.is_dir() else []:
            if f.name.lower() not in seen:
                seen.add(f.name.lower()); out.append(f)
    return sorted(out, key=lambda f: f.name.lower())
