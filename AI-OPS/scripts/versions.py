"""Edit versions for one project (2026-12-19).

Layout contract:
  Default version: work root is the project root, label "Default", number 1,
  no folder. Its layout is untouched; only derived state under _ai may appear
  (for example _ai/version.json when a model is pinned to it).
  Version N (N >= 2): work root is project / "version N", label "Version N".
  The version folder holds its own _ai, Assets and Edit Log.md, plus links
  (junctions on Windows, symlinks elsewhere) to the shared source folders
  A-Roll, B-Roll and Product Info, so pipeline scripts can be pointed at the
  work root and still read the same footage. Source footage is never copied,
  moved or reorganized for a version.

aiops.py passes the WORK ROOT as the project argument to pipeline scripts and
sets AIOPS_VERSION, AIOPS_SOURCE_ROOT, AIOPS_WORK_ROOT and AIOPS_PROJECT
(the source root, so per-video directions rules keep matching the video).

API:
  parse_version(value) -> int >= 1
  work_root(project, version) -> Path
  label(version), folder_name(version)
  list_versions(project) -> [{version, label, folder, exists, seed, model,
                              created, parent}, ...] including Default
  create_version(project, version=None, seed=None, model=None, engines=None)
      -> snapshot dict; creates folder, _ai, Assets, source links and
         _ai/version.json {version, label, seed, model, engines,
         directions_hash, created, parent_version, source_project}
  read_version_json(work) -> dict ({} when missing or unreadable)
  update_snapshot(work, **fields) -> dict (merge into _ai/version.json)
  delete_version(project, version) -> dict; refuses anything unsafe
"""
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

AI_OPS = Path(__file__).resolve().parents[1]
SOURCE_FOLDERS = ("A-Roll", "B-Roll", "Product Info")
_FOLDER_RE = re.compile(r"^version (\d+)$")


def parse_version(value):
    """Version number from None, an int, or text like "2", "v2", "version 2",
    "default". Always an int >= 1; anything else raises ValueError."""
    if value is None or value == "":
        return 1
    if isinstance(value, bool):
        raise ValueError(f"not a version number: {value!r}")
    if isinstance(value, int):
        number = value
    else:
        text = str(value).strip().lower()
        if text in ("default", "1"):
            return 1
        match = re.fullmatch(r"(?:version\s*|v)?(\d+)", text)
        if not match:
            raise ValueError(f"not a version number: {value!r}")
        number = int(match.group(1))
    if number < 1:
        raise ValueError(f"version must be 1 or more, got {number}")
    return number


def label(version):
    number = parse_version(version)
    return "Default" if number == 1 else f"Version {number}"


def folder_name(version):
    number = parse_version(version)
    return "" if number == 1 else f"version {number}"


def work_root(project, version=1):
    """Where a version's _ai, Assets and Edit Log.md live."""
    project = Path(project)
    number = parse_version(version)
    return project if number == 1 else project / folder_name(number)


def version_of_work(work):
    """Version number implied by a work root path (1 unless the folder is
    exactly "version N"). The _ai/version.json snapshot wins when present."""
    work = Path(work)
    snapshot = read_version_json(work)
    if snapshot.get("version"):
        try:
            return parse_version(snapshot["version"])
        except ValueError:
            pass
    match = _FOLDER_RE.match(work.name)
    return int(match.group(1)) if match else 1


def source_root_of(work):
    """Project root for a work root: the parent of a "version N" folder,
    else the path itself."""
    work = Path(work)
    return work.parent if _FOLDER_RE.match(work.name) else work


def is_link(path):
    """True for a symlink or a Windows junction (reparse point). Never
    follows the link."""
    path = Path(path)
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if is_junction is not None:
        try:
            if is_junction():
                return True
        except OSError:
            pass
    try:
        attrs = os.lstat(path).st_file_attributes  # Windows only
    except (OSError, AttributeError):
        return False
    return bool(attrs & 0x400)  # FILE_ATTRIBUTE_REPARSE_POINT


def _lexists(path):
    return os.path.lexists(path)


def read_version_json(work):
    """The _ai/version.json snapshot under a work root, or {}."""
    try:
        data = json.loads((Path(work) / "_ai" / "version.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_version_json(work, snapshot):
    ai = Path(work) / "_ai"
    ai.mkdir(parents=True, exist_ok=True)
    target = ai / "version.json"
    tmp = ai / f"version.json.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    return snapshot


def update_snapshot(work, **fields):
    """Merge fields into _ai/version.json, creating a minimal snapshot when
    none exists yet. Returns the snapshot."""
    work = Path(work)
    snapshot = read_version_json(work)
    if not snapshot:
        number = version_of_work(work)
        snapshot = {"version": number, "label": label(number),
                    "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "parent_version": None if number == 1 else 1,
                    "source_project": str(source_root_of(work))}
    snapshot.update({k: v for k, v in fields.items() if v is not None})
    return _write_version_json(work, snapshot)


def _directions_hash():
    for candidate in (AI_OPS / "config" / "directions.json", AI_OPS / "directions.json"):
        if candidate.is_file():
            return hashlib.sha1(candidate.read_bytes()).hexdigest()
    return None


def _default_model():
    if os.environ.get("AIOPS_LLM_GGUF"):
        return os.environ["AIOPS_LLM_GGUF"]
    try:
        config = json.loads((AI_OPS / "config" / "ai-ops.json").read_text(encoding="utf-8"))
        return (config.get("local_llm") or {}).get("model_gguf")
    except (OSError, ValueError, AttributeError):
        return None


def _default_engines():
    """Effective engine per step right now (McKay's saved picks over the
    recommended defaults), or {} when the engine config cannot be read."""
    try:
        sys.path.insert(0, str(AI_OPS / "scripts"))
        import engines as _engines
        return {step: info["actual"] for step, info in _engines.table().items()}
    except Exception:  # noqa: BLE001 - a snapshot must never block creating a version
        return {}


def _stored_seed(work):
    """Variety seed already recorded for a work root, or None."""
    try:
        data = json.loads((Path(work) / "_ai" / "progress.json").read_text(encoding="utf-8"))
        seed = (data.get("variety") or {}).get("seed")
        return int(seed) if isinstance(seed, int) else None
    except (OSError, ValueError, AttributeError):
        return None


def _new_seed():
    return secrets.randbelow(900000) + 100000  # six digits, same shape as variety.py


def _check_seed(seed):
    seed = int(seed)
    if not 100000 <= seed <= 999999:
        raise ValueError("seed must be six digits")
    return seed


def _existing_numbers(project):
    numbers = []
    try:
        children = list(Path(project).iterdir())
    except OSError:
        return numbers
    for child in children:
        match = _FOLDER_RE.match(child.name)
        if match and (child.is_dir() or is_link(child)):
            numbers.append(int(match.group(1)))
    return numbers


def _make_source_links(project, work):
    """Link the shared source folders into the version folder. Returns
    {name: "linked" | "already there" | "missing in source" | error text}.
    An existing real folder is left alone, never replaced."""
    result = {}
    for name in SOURCE_FOLDERS:
        source = Path(project) / name
        link = Path(work) / name
        if _lexists(link):
            result[name] = "already there"
            continue
        if not source.is_dir():
            result[name] = "missing in source"
            continue
        try:
            os.symlink(source, link, target_is_directory=True)
            result[name] = "linked"
            continue
        except OSError:
            pass
        if os.name == "nt":  # junction: no admin rights needed, unlike symlinks
            try:
                done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(source)],
                                      capture_output=True, text=True, timeout=30)
                result[name] = "linked" if done.returncode == 0 and _lexists(link) \
                    else f"could not link: {(done.stderr or done.stdout).strip()[:200]}"
                continue
            except (OSError, subprocess.TimeoutExpired) as error:
                result[name] = f"could not link: {error}"
                continue
        result[name] = "could not link: symlink failed"
    return result


def create_version(project, version=None, seed=None, model=None, engines=None,
                   parent_version=None):
    """Create (or complete) a version and return its snapshot dict, with
    folder, work_root and exists added for the caller.

    version None picks the next free number (max existing + 1, at least 2).
    seed None generates a fresh six digit seed, except for Default where the
    current variety record is kept. model and engines None snapshot the
    current defaults. Creating an existing version is a no-op that returns
    its snapshot, applying any seed, model or engines passed in."""
    project = Path(project)
    if version is None:
        number = max([1] + _existing_numbers(project)) + 1
        number = max(number, 2)
    else:
        number = parse_version(version)
    work = work_root(project, number)
    existing = read_version_json(work)
    if existing and existing.get("version") not in (None, number):
        raise ValueError(f"{work} already holds version {existing.get('version')}, "
                         f"not version {number}; refusing to overwrite its snapshot")
    if number >= 2:
        work.mkdir(parents=True, exist_ok=True)
        (work / "Assets").mkdir(parents=True, exist_ok=True)
    (work / "_ai").mkdir(parents=True, exist_ok=True)
    links = _make_source_links(project, work) if number >= 2 else {}
    if seed is not None:
        seed = _check_seed(seed)
    elif existing.get("seed"):
        seed = int(existing["seed"])
    elif number == 1:
        seed = _stored_seed(work) or _new_seed()
    else:
        seed = _new_seed()
    if parent_version is None:
        parent_version = existing.get("parent_version")
    if parent_version is None and number >= 2:
        try:
            parent_version = parse_version(os.environ.get("AIOPS_VERSION"))
        except ValueError:
            parent_version = 1
    snapshot = {
        "version": number,
        "label": label(number),
        "seed": seed,
        "model": model if model is not None else existing.get("model") or _default_model(),
        "engines": engines if engines is not None else existing.get("engines") or _default_engines(),
        "directions_hash": existing.get("directions_hash") or _directions_hash(),
        "created": existing.get("created") or time.strftime("%Y-%m-%d %H:%M:%S"),
        "parent_version": parent_version,
        "source_project": str(project),
    }
    if links:
        snapshot["links"] = links
    _write_version_json(work, snapshot)
    # Per-version engine picks: engines.py honors this file when present, so
    # the version keeps the engines it was created with. Only written when
    # there is a real snapshot, never as an empty override of global picks.
    if snapshot["engines"]:
        choices_file = work / "_ai" / "engine-choices.json"
        if engines is not None or not choices_file.is_file():
            choices_file.write_text(json.dumps(snapshot["engines"], indent=2) + "\n",
                                    encoding="utf-8")
    # The variety record is the seed source of truth for the planners; keep
    # it in step with the snapshot (per version, in the work root).
    try:
        sys.path.insert(0, str(AI_OPS / "scripts"))
        import variety as _variety
        if _stored_seed(work) != seed:
            _variety.set_seed(work, seed, source="version created")
    except Exception:  # noqa: BLE001 - aiops ensure_seed resolves it at run time
        pass
    return {**snapshot, "folder": folder_name(number), "work_root": str(work),
            "exists": True}


def list_versions(project):
    """Every version of a project, Default first, then Version 2, 3, ...
    Folders named "version N" are listed even without a snapshot."""
    project = Path(project)
    numbers = [1] + sorted(n for n in _existing_numbers(project) if n >= 2)
    out = []
    for number in numbers:
        work = work_root(project, number)
        snapshot = read_version_json(work)
        out.append({
            "version": number,
            "label": label(number),
            "folder": folder_name(number),
            "exists": work.is_dir(),
            "seed": snapshot.get("seed") or _stored_seed(work),
            "model": snapshot.get("model"),
            "created": snapshot.get("created"),
            "parent": snapshot.get("parent_version"),
        })
    return out


def _unlink_link(path):
    """Remove a symlink or junction itself, never its target."""
    try:
        os.unlink(path)
    except (OSError, IsADirectoryError):
        os.rmdir(path)  # Windows junctions unlink through rmdir


def delete_version(project, version):
    """Delete one version folder, with hard safety checks. Raises ValueError
    and deletes nothing when: the version is Default (1), the folder name is
    not exactly "version N", the folder is itself a link, _ai/version.json
    is missing or names a different version, or a source folder (A-Roll,
    B-Roll, Product Info) inside is a real directory rather than a link.
    Links anywhere inside are unlinked first and never followed, so shared
    footage cannot be deleted through them."""
    project = Path(project)
    number = parse_version(version)
    if number == 1:
        raise ValueError("refusing to delete the Default version: it is the project itself")
    target = project / folder_name(number)
    if target.name != folder_name(number) or target.parent != project:
        raise ValueError(f"refusing to delete {target}: not a version folder inside {project}")
    if is_link(target):
        raise ValueError(f"refusing to delete {target}: the version folder itself is a link")
    if not target.is_dir():
        raise ValueError(f"refusing to delete {target}: no such folder")
    snapshot = read_version_json(target)
    if not snapshot:
        raise ValueError(f"refusing to delete {target}: _ai/version.json is missing or "
                         "unreadable, so this cannot be confirmed as a version folder")
    if snapshot.get("version") != number:
        raise ValueError(f"refusing to delete {target}: version.json says version "
                         f"{snapshot.get('version')!r}, not {number}")
    for name in SOURCE_FOLDERS:
        inside = target / name
        if _lexists(inside) and not is_link(inside):
            raise ValueError(f"refusing to delete {target}: {name} inside it is a real "
                             "folder, not a link to the shared source, so deleting could "
                             "destroy footage")
    # Unlink every link inside first (deepest paths included), without ever
    # descending into one, so rmtree only ever sees real version files.
    for root, dirs, files in os.walk(target, topdown=True, followlinks=False):
        for name in list(dirs):
            path = Path(root) / name
            if is_link(path):
                _unlink_link(path)
                dirs.remove(name)
        for name in files:
            path = Path(root) / name
            if path.is_symlink():
                _unlink_link(path)

    def _on_exc(func, path, _exc):
        os.chmod(path, 0o700)
        func(path)

    try:
        shutil.rmtree(target, onexc=_on_exc)
    except TypeError:  # Python before 3.12
        shutil.rmtree(target, onerror=lambda f, p, _e: _on_exc(f, p, None))
    if _lexists(target):
        raise OSError(f"delete did not finish: {target} still exists")
    return {"version": number, "label": label(number), "folder": folder_name(number),
            "deleted": str(target)}
