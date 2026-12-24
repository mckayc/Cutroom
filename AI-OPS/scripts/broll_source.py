"""Project-specific b-roll source filter (McKay 2026-12-23).

A project may restrict b-roll to specific camera models, for example
Pixel 7 Pro only. Config: _ai/broll-source-filter.json
{"allowed_models": ["Pixel 7 Pro"]} or project notes saying
"b-roll only from Pixel 7 Pro". Model is read from the file's
com.android.model metadata via ffprobe, never from the filename.
Files with no matching model metadata are excluded when a filter is set.
"""
import json, re, shutil, subprocess
from pathlib import Path

_cache = {}

def allowed_models(project):
    if not project:
        return []
    ai = Path(project) / "_ai"
    try:
        data = json.loads((ai / "broll-source-filter.json").read_text(encoding="utf-8-sig"))
        models = data.get("allowed_models") or data.get("models") or []
        if isinstance(models, str):
            models = [models]
        models = [str(m).strip() for m in models if str(m).strip()]
        if models:
            return models
    except (OSError, ValueError, AttributeError):
        pass
    try:
        notes = (ai / "mckay-notes.md").read_text(encoding="utf-8-sig")
    except OSError:
        return []
    m = re.search(r"b-?roll[^.\n]{0,40}\bonly\b[^.\n]{0,40}\b(Pixel\s*\d+\s*(?:Pro|a)?)\b", notes, re.I)
    if m:
        return [re.sub(r"\s+", " ", m.group(1)).title().replace("Pixel", "Pixel")]
    return []

def file_model(path):
    p = str(path)
    if p in _cache:
        return _cache[p]
    model = None
    probe = r"D:\AI\ffmpeg\ffprobe.exe" if Path(r"D:\AI\ffmpeg\ffprobe.exe").is_file() else shutil.which("ffprobe")
    if probe and Path(p).is_file():
        try:
            out = subprocess.check_output(
                [probe, "-v", "quiet", "-print_format", "json", "-show_format", p],
                text=True, timeout=30)
            tags = (json.loads(out).get("format") or {}).get("tags") or {}
            model = tags.get("com.android.model")
        except Exception:
            model = None
    _cache[p] = model
    return model

def allowed(project, path):
    models = allowed_models(project)
    if not models:
        return True
    model = file_model(path)
    return bool(model) and model.strip().lower() in {m.lower() for m in models}

def filter_files(project, files, label="B-roll source filter"):
    models = allowed_models(project)
    if not models:
        return list(files)
    kept, excluded = [], []
    for f in files:
        (kept if allowed(project, f) else excluded).append(f)
    print(f"{label}: only {', '.join(models)} by com.android.model metadata. "
          f"Kept {len(kept)} file(s), excluded {len(excluded)}: "
          f"{[Path(f).name + ' (' + str(file_model(f) or 'no model') + ')' for f in excluded]}")
    return kept
