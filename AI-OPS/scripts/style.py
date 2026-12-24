"""McKay's style profile (config/style-profile.json): numbers learned from his edits via Cutroom Lessons."""
import json
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "config" / "style-profile.json"


def load():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"cut": {}, "broll": {}, "graphics": {}, "history": []}


def get(path, default=None):
    d = load()
    for k in path.split("."):
        if not isinstance(d, dict) or k not in d:
            return default
        d = d[k]
    return d


def set_many(changes, why, by="McKay"):
    """changes: {"cut.head_pad": 0.2, ...}. Logged in history."""
    import time
    d = load()
    for path, val in changes.items():
        cur = d
        keys = path.split(".")
        for k in keys[:-1]:
            cur = cur.setdefault(k, {})
        old = cur.get(keys[-1])
        cur[keys[-1]] = val
        d.setdefault("history", []).append({"time": time.strftime("%Y-%m-%d %H:%M"), "by": by, "key": path,
                                            "old": old, "new": val, "why": why})
    FILE.write_text(json.dumps(d, indent=2), encoding="utf-8")
    return d
