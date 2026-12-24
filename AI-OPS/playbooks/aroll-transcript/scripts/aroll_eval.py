#!/usr/bin/env python3
"""Evaluate A-Roll segments for graphics placement.

Same deterministic scene detection as b-roll. Vision model reports shot
type, face and product position, free zones for graphics, steadiness.
Outputs _ai/aroll-index.json, _ai/aroll-index.md, keyframes in
_ai/aroll-frames/, per-clip cache in _ai/aroll-cache/.

Usage: aiops.py aroll-eval <project> [--force] [--dry-run]
"""
import argparse, base64, json, os, re, subprocess, sys, time, urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "broll-index" / "scripts"))
from evaluate_broll import analyze_clip, natural_key, sha256, fmt_ts, MEDIA  # noqa: E402
import frame_select  # noqa: E402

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


STRIP_MOTION = 12.0   # A-roll segments moving this much (top ~quarter) also get the 4-moment strip
AI_FIELDS = ("shot_type", "description", "showing_product", "product_shown",
             "face", "product", "free_zones", "steady", "graphics_suitability", "notes")
             # 2026-12-24: face/product/free-zone fields ride along when the model
             # returns them, so graphics placement can use them. The slim prompt
             # does not ask for them today; empty_zones and zone_texture_motion
             # are measured in code either way.
PROMPT_VERSION = "aroll-v5"  # v5: only shot type, description, showing_product, product_shown  # v4 (2026-12-16): short answers, strip for moving segments, repeated pictures reuse answers
_OLD_PV = "aroll-v3"  # v3: 3-8 s segments + showing_product (McKay 2026-12-16: less b-roll while he demonstrates)
PROMPT, _PV = _local_prompt("aroll-eval", PROMPT_DEFAULT := """You are evaluating a-roll footage for graphics placement in a product review.
Look at the keyframe and reply with JSON only:
{"shot_type": "talking-head, top-down, screencast, narrated-setup, or other",
 "description": "one sentence, what is shown",
 "face": {"present": true or false, "position": "left, center, right, or none",
          "size": "small, medium, large, or none"},
 "product": {"present": true or false, "position": "left, center, right, full-frame, or none"},
 "free_zones": ["top-left", "top-right", "bottom-left", "bottom-right", "left-third", "right-third"],
 "steady": true or false,
 "graphics_suitability": "none, info-card, callout, dimension-lines, title",
 "showing_product": true or false,
 "product_shown": "exact name from PRODUCTS, or several, or none",
 "notes": "anything that affects graphic placement, or empty string"}
showing_product is true ONLY when a product is held up toward the camera and is big and clear enough
to see its details (it fills a good part of the frame, often in front of his face or body), so the a-roll
itself already shows the thing he talks about. A product small in his hand or fist while he talks, a
gesture, or a box he waves is false. When unsure: false.
free_zones are screen areas where a graphic can sit without covering the
person's face or the product. Be conservative: if unsure, leave a zone out.
steady is false if the camera is moving or handheld with visible shake.""")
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

PRODUCTS_KEY = ""


def vision(frame_path, base, model, strip=None):
    """One framing answer. The local AI sometimes sends broken JSON (a missing comma or quote): retry once,
    a little warmer, before giving up on the segment."""
    last = None
    for temp in (0.1, 0.3):
        try:
            return _vision_once(frame_path, base, model, temp, strip)
        except ValueError as exc:   # json errors are ValueErrors
            last = exc
    raise last


def _vision_once(frame_path, base, model, temperature, strip=None):
    payload = {"model": model, "temperature": temperature, "max_tokens": 500,
               "chat_template_kwargs": {"enable_thinking": False},
               "messages": [{"role": "user", "content": frame_select.images_payload(
                   PROMPT + (f"\n\nPRODUCTS:\n{PRODUCTS_KEY}" if PRODUCTS_KEY else ""), frame_path, strip,
                   frame_select.AROLL_STRIP_NOTE)}]}
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        text = _u(json.loads(resp.read()))["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError(f"no JSON in model reply: {text[:200]}")
    raw = m.group(0)
    try:
        return json.loads(raw)
    except ValueError:
        return json.loads(re.sub(r",\s*([}\]])", r"\1", raw))   # trailing commas; anything else raises


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    project = Path(args.project)   # work root; A-Roll source footage is at the source root
    source = source_root(project)
    aroll = source / "A-Roll"
    files = sorted((p for p in aroll.rglob("*") if p.suffix.lower() in MEDIA),
                   key=natural_key) if aroll.is_dir() else []
    if not files:
        print(f"No A-Roll media in {aroll}")
        return 1
    base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1")
    model = os.environ.get("AIOPS_LLM_MODEL", "qwen4")
    if not args.dry_run:
        try:
            urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5)
        except Exception:
            manager = Path(__file__).resolve().parents[3] / "scripts" / "llm_server.py"
            if subprocess.call([sys.executable, str(manager), "start"]) != 0:
                print("llama-server failed to start.")
                return 1
    ai = project / "_ai"
    global PRODUCTS_KEY
    try:
        from evaluate_broll import product_key
        PRODUCTS_KEY = product_key(source)
    except Exception:
        PRODUCTS_KEY = ""
    cache_dir, frames_root = ai / "aroll-cache", ai / "aroll-frames"
    clips, failures = [], []
    seen = frame_select.Seen()
    reused = stripped = 0
    for path in files:
        rel, rel_a = path.relative_to(source), path.relative_to(aroll)
        cache_file = cache_dir / rel_a.with_suffix(".json")
        digest = sha256(path)
        if cache_file.is_file() and not args.force and not args.dry_run:
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if cached.get("sha256") == digest and cached.get("prompt_version") == PROMPT_VERSION:
                    bad = [s for s in cached.get("segments", []) if s.get("error")]
                    if bad and not args.dry_run:   # Try again: redo only the failed segments, not the whole file
                        print(f"Retry {len(bad)} failed segments: {rel}")
                        for seg in bad:
                            try:
                                st = frames_root / rel_a.with_suffix("") / "strips" / seg["keyframe"]
                                seg.pop("error", None); seg.update(vision(frames_root / rel_a.with_suffix("") / seg["keyframe"], base, model,
                                                                          st if st.is_file() else None))
                            except Exception as exc:
                                seg["error"] = str(exc)
                                failures.append({"file": str(rel), "segment": seg["start"], "error": str(exc)})
                            print(f"  {fmt_ts(seg['start'])}-{fmt_ts(seg['end'])} {seg.get('shot_type', 'ERROR')}")
                        cache_file.write_text(json.dumps(cached, indent=2), encoding="utf-8")
                    else:
                        print(f"Skip, already evaluated: {rel}")
                    clips.append(cached)
                    continue
            except Exception:
                pass
        started = time.time()
        frames_dir = frames_root / rel_a.with_suffix("")
        try:
            duration, segments = analyze_clip(path, frames_dir, max_segment=12.0, min_segment=4.0, max_count=40)
        except Exception as exc:
            failures.append({"file": str(rel), "error": str(exc)})
            print(f"FAILED analyze {rel}: {exc}")
            continue
        print(f"{rel}: {duration}s, {len(segments)} segments")
        if not args.dry_run:
            for seg in segments:
                t0 = time.time()
                try:
                    kf = frames_dir / seg["keyframe"]
                    busy = seg.get("motion", 0) >= STRIP_MOTION
                    sig = None if busy else frame_select.signature(kf)
                    prev, label = (None, None) if busy else seen.find(sig)
                    if prev:
                        seg.update(prev); seg["reused_from"] = label; reused += 1
                    else:
                        strip = frame_select.make_strip(path, seg["start"], seg["end"], frames_dir / "strips" / seg["keyframe"]) if busy else None
                        stripped += bool(strip)
                        seg.update(vision(kf, base, model, strip))
                        if strip:
                            seg["strip"] = f"strips/{seg['keyframe']}"
                        else:
                            seen.add(sig, {k: seg[k] for k in AI_FIELDS if k in seg}, f"{rel_a.with_suffix('')}/{seg['keyframe']}")
                except Exception as exc:
                    seg["error"] = str(exc)
                    failures.append({"file": str(rel), "segment": seg["start"],
                                     "error": str(exc)})
                seg["processing_seconds"] = round(time.time() - t0, 1)
                print(f"  {fmt_ts(seg['start'])}-{fmt_ts(seg['end'])} "
                      f"{seg.get('shot_type', 'ERROR')} "
                      f"{'SHOWING ' + str(seg.get('product_shown')) + ' ' if seg.get('showing_product') else ''}"
                      f"({seg['processing_seconds']}s"
                      + (", same picture as an earlier one: answer reused" if seg.get("reused_from") else "")
                      + (", with 4-moment strip" if seg.get("strip") else "") + ")")
        clip = {"source_file": str(rel).replace("\\", "/"), "sha256": digest,
                "duration_seconds": duration, "model": model,
                "prompt_version": PROMPT_VERSION,
                "evaluated_at": datetime.now().isoformat(timespec="seconds"),
                "processing_seconds": round(time.time() - started, 1),
                "segments": segments}
        clips.append(clip)
        if not args.dry_run:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(clip, indent=2), encoding="utf-8")
    if args.dry_run:
        print(f"Dry-run: {len(clips)} clips, "
              f"{sum(len(c['segments']) for c in clips)} segments")
        return 0
    ai.mkdir(exist_ok=True)
    index = {"project": str(project), "source_root": str(source), "version": version_number(project),
             "generated_at": datetime.now().isoformat(timespec="seconds"),
             "model": model, "prompt_version": PROMPT_VERSION,
             "clips": clips, "failures": failures}
    (ai / "aroll-index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    md = ["# A-roll index", ""]
    for c in clips:
        md += [f"## {c['source_file']}", ""]
        for s in c["segments"]:
            md.append(f"- {fmt_ts(s['start'])}-{fmt_ts(s['end'])} "
                      f"{s.get('shot_type', 'ERROR')}, "
                      f"{'showing ' + str(s.get('product_shown')) + ', ' if s.get('showing_product') else ''}"
                      f"{s.get('description', s.get('error', ''))}")
        md.append("")
    (ai / "aroll-index.md").write_text("\n".join(md), encoding="utf-8")
    total = sum(len(c["segments"]) for c in clips)
    print(f"Clips {len(clips)}, segments {total}, failures {len(failures)}. "
          f"This run: {reused} answers reused for repeated pictures, {stripped} moving segments sent with a 4-moment strip.")
    print("Wrote _ai/aroll-index.json and _ai/aroll-index.md")
    allowed = max(2, round(0.05 * total))
    if failures and len(failures) <= allowed:
        print(f"Note: {len(failures)} of {total} segments have no framing answer (local AI glitch). "
              f"They count as unknown; the rest is fine, so the step is done.")
        return 0
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
