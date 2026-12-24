#!/usr/bin/env python3
"""Build a cut list and Claude handoff package from a-roll transcripts.

Layers (2026-12-23, audio-level base cut):
  1. ffmpeg silencedetect at the destination threshold and minimum silence
     defines whole clips, padded into the silence on each side. Banana
     sections are HELD full length as muted placeholders.
  2. Whole-clip keep/remove classification only: transcript words map to each
     clip, deterministic rules plus the local LLM (earlier attempts, false
     starts) remove whole clips, boundaries never split or move, uncertain
     clips are kept.
  3. The old layered intent path remains only as a logged fallback when audio
     detection itself fails.
  3. Output: _ai/cut-list.json (keep ranges), _ai/cut-list.md (review),
     _ai/handoff-to-claude.md (execution instructions for Resolve MCP).

Usage: aiops.py cutlist <project> [--file STEM] [--profile desk|lav] [--no-llm]
"""
import argparse, json, os, re, subprocess, sys, time, urllib.request
from datetime import datetime
from pathlib import Path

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


PROMPT_VERSION = "cutlist-v8"   # v8 (2026-12-19): restore clamped to sound, post-cut silence audit
PAD = 0.15          # seconds kept around LLM word cuts before snapping
HEAD_PAD = 0.12     # before speech (from Claude talking-head-edit skill)
TAIL_PAD = 0.14     # after speech
MERGE_GAP = 0.30    # raw silences shorter than this stay; longer ones are cut
FLAG_ONLY = {"redundancy"}  # decided 2026-12-14: flag, never auto-cut
CONF_MIN = 0.7      # below this, flag instead of cut
CHUNK_WORDS = 220   # core words per LLM chunk; CONTEXT_WORDS of non-cuttable context ride on each side
CONTEXT_WORDS = 40  # audit: 30-50 words of context overlap per chunk, never cuttable
MAX_PAUSE = 0.45
SILENCE_AUDIT = 0.6
DESTINATION = "GoTechGeek"    # longest pause left between two kept words (McKay's edits: p90 0.24 s, max 0.42 s)
AUTO_REPEATS = True # cut the first take of a phrase he says again right away (deterministic, no AI)
FILLER_WORDS = {"um", "uh", "uhm", "umm", "erm", "er", "ah", "hmm", "mm", "mhm"}
INTENT_PASSES = 1   # 2026-12-16: one AI pass (was 2 that had to agree). Style key cut.intent_passes
try:  # McKay's style profile (Cutroom Lessons) overrides the defaults above
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
    import style as _style
    HEAD_PAD = float(_style.get("cut.head_pad", HEAD_PAD)); TAIL_PAD = float(_style.get("cut.tail_pad", TAIL_PAD))
    MERGE_GAP = float(_style.get("cut.merge_gap", MERGE_GAP)); CONF_MIN = float(_style.get("cut.conf_min", CONF_MIN))
    FLAG_ONLY = set(_style.get("cut.flag_only", list(FLAG_ONLY)))
    MAX_PAUSE = float(_style.get("cut.max_pause", 0.45)); AUTO_REPEATS = bool(_style.get("cut.auto_repeats", True))
    INTENT_PASSES = int(_style.get("cut.intent_passes", 1))
except Exception:
    pass
# McKay 2026-12-18: "remove scripts that are dictating things". In intent mode the AI alone decides which words
# go. Scripts still measure (silence, word times, buffers) and check the AI's answer, but a check only leaves a
# note in Cut Review; it never cuts or un-cuts. Style key cut.ai_owns (false = the old layered rules).
AI_OWNS = True
try:
    AI_OWNS = bool(_style.get("cut.ai_owns", True))
except Exception:
    pass

RULES, _PV = _local_prompt("cutlist", RULES_DEFAULT := """You prepare a cut list for a product-review talking-head video by McKay.
You receive numbered words from one transcript chunk. Return ONLY JSON:
{"cuts":[{"first_word":int,"last_word":int,"reason":"restart|false-start|discourse-marker|redundancy|filler","confidence":0.0,"note":"short"}],
 "flags":[{"first_word":int,"last_word":int,"note":"what is ambiguous","confidence":0.0}]}

Rules, in priority order:
- Restart: sentence started, messed up, said again. Cut the earlier attempt, keep the LAST take.
- Keep natural self-corrections bridged by "well", "I mean", "actually". Keep emphatic repeats.
- Cut sentence-initial discourse markers ("So", "Honestly", "Obviously") when they add nothing.
  Keep causal "So" that means "therefore".
- Redundancy: vague statement later restated specifically, cut the vague one.
- Filler: only clear stumbles and doubled words ("the the", "and I've been, and I've been").
- The word "banana" is a b-roll marker, never propose cutting it.
- When in doubt, do not cut. Put it in flags. McKay can cut faster than he can restore.
- Word indices are global for the file. Only use indices present in this chunk.
- Lines like "-- pause 0.8s --" are real pauses in the audio. McKay usually pauses before he
  restarts, so a restart is normally a whole take from one pause to the next: cut that take.
- You only choose which words to remove. Timing, buffers and pauses are handled by the audio
  pass, so never cut a word just to tighten pacing.""")
PROMPT_VERSION += _PV
try:  # rules McKay approved in Cutroom Lessons
    _extra = _style.get("cut.extra_rules", []) or []
    if _extra:
        RULES += "\nMcKay's own rules (from comparing his edits, highest priority):\n" + "\n".join(f"- {r}" for r in _extra)
except Exception:
    pass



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

def fmt(s):
    m, sec = divmod(max(0.0, s), 60)
    return f"{int(m):02d}:{sec:05.2f}"


LLM_CACHE_DIR = None


def _valid_span(a, b, s, e):
    """Audit: AI indices are validated once, exactly. A span outside the core chunk, reversed,
    or not plain ints is invalid and dropped whole. It is never clamped into a different span."""
    return (isinstance(a, int) and not isinstance(a, bool)
            and isinstance(b, int) and not isinstance(b, bool)
            and s <= a <= b < e)


def _chunk_listing(words, s, e, isl_of=None, islands=None):
    """Numbered words for core chunk [s, e) plus CONTEXT_WORDS of context on each side.
    Context words are labelled non-cuttable in the listing itself, and callers validate
    every returned span against the core [s, e), so context can never be cut."""
    cs, ce = max(0, s - CONTEXT_WORDS), min(len(words), e + CONTEXT_WORDS)
    lines = []
    if cs < s:
        lines.append(f"-- context only, do not cut or flag words {cs} to {s - 1} --")
    for g in range(cs, ce):
        if g == s and cs < s:
            lines.append(f"-- decide only words {s} to {e - 1} --")
        if g == e:
            lines.append(f"-- context only, do not cut or flag words {e} to {ce - 1} --")
        if isl_of and g > cs and isl_of[g] is not None and isl_of[g - 1] is not None and isl_of[g] != isl_of[g - 1]:
            gap = islands[isl_of[g]][0] - islands[isl_of[g - 1]][1]
            if gap >= 0.3:
                lines.append(f"-- pause {gap:.1f}s --")
        lines.append(f"{g} {words[g]['word'].strip()}")
    return "\n".join(lines)


def _note_class(note):
    """Coarse class of a flag note, for dedupe: same span plus same class prints once."""
    n = (note or "").strip().lower()
    if n.startswith("cut, check"):
        return "cut-check"
    if n.startswith("tight join"):
        return "tight-join"
    if "said again" in n or n.startswith("possible restart") or "sound effect" in n:
        return "repeat-hint"
    if n.startswith("ai unsure") or "only one of two passes" in n:
        return "ai-unsure"
    if "single word" in n:
        return "single-word"
    if "sponsor" in n or "paid promotion" in n or "disclosure" in n:
        return "disclosure"
    if "both copies" in n or "outside the keep ranges" in n:
        return "invariant"
    return " ".join(n.split()[:4])


def llm_cuts(words, base, model, seed=1, temperature=0.0, isl_of=None, islands=None):
    """Cached wrapper: same words, prompt, model, seed and temperature give the same answer."""
    import hashlib
    # Audit: the cache key hashes the actual prompt text sent (system rules plus every chunk
    # listing, context and pause lines included), not a proxy for it.
    prompts = [[RULES, _chunk_listing(words, st, min(len(words), st + CHUNK_WORDS), isl_of, islands)]
               for st in range(0, len(words), CHUNK_WORDS)]
    key = hashlib.sha1(json.dumps(["audit2", prompts, model, seed, temperature]).encode()).hexdigest()[:16]
    f = (LLM_CACHE_DIR / f"cutlist-llm-{key}.json") if LLM_CACHE_DIR else None
    if f and f.is_file():
        d = json.loads(f.read_text(encoding="utf-8"))
        print(f"LLM pass seed {seed}: reused cached answer ({f.name})")
        return d["cuts"], d["flags"]
    cuts, flags = _llm_cuts(words, base, model, seed, temperature, isl_of, islands)
    failed = any(k in (fl.get("note") or "") for fl in flags
                 for k in ("no JSON", "unparseable", "looked wrong", "invalid word indices"))
    if f and not failed:   # audit: a failed or implausible section is asked again next run, never cached
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"cuts": cuts, "flags": flags}), encoding="utf-8")
    return cuts, flags


def _llm_cuts(words, base, model, seed=1, temperature=0.0, isl_of=None, islands=None):
    """Ask local LLM for cuts, chunked by words. Returns (cuts, flags)."""
    cuts, flags = [], []
    for start in range(0, len(words), CHUNK_WORDS):
        chunk = words[start:start + CHUNK_WORDS]
        listing = _chunk_listing(words, start, start + len(chunk), isl_of, islands)
        payload = {
            "model": model, "temperature": temperature, "seed": seed, "max_tokens": 2500,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "system", "content": RULES},
                         {"role": "user", "content": listing}],
        }
        req = urllib.request.Request(base.rstrip("/") + "/chat/completions",
                                     data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as resp:
            text = _u(json.loads(resp.read()))["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            flags.append({"first_word": start, "last_word": start + len(chunk) - 1,
                          "note": f"LLM returned no JSON for chunk at word {start}",
                          "confidence": 0.0})
            continue
        try:
            data = json.loads(m.group(0))
        except json.JSONDecodeError:
            flags.append({"first_word": start, "last_word": start + len(chunk) - 1,
                          "note": f"LLM JSON unparseable for chunk at word {start}",
                          "confidence": 0.0})
            continue
        chunk_cuts, invalid = [], 0
        for c in data.get("cuts", []) if isinstance(data.get("cuts"), list) else []:
            if not isinstance(c, dict) or not _valid_span(c.get("first_word"), c.get("last_word"),
                                                          start, start + len(chunk)):
                invalid += 1
                continue  # invalid or context indices dropped whole, never clamped or guessed
            try:
                conf = float(c.get("confidence", 0))
            except (TypeError, ValueError):
                conf = 0.0
            if conf >= CONF_MIN:
                chunk_cuts.append(c)
            else:
                flags.append({**c, "note": c.get("note", "") + " (low confidence, kept)"})
        cut_words = {i for c in chunk_cuts for i in range(c["first_word"], c["last_word"] + 1)}
        if len(cut_words) > 0.7 * len(chunk):   # implausible: keep the chunk, flag it, never cache it
            flags.append({"first_word": start, "last_word": start + len(chunk) - 1, "confidence": 0.0,
                          "note": f"LLM answer for chunk at word {start} looked wrong; nothing cut here"})
        else:
            cuts.extend(chunk_cuts)
        for fl in data.get("flags", []) if isinstance(data.get("flags"), list) else []:
            if isinstance(fl, dict) and _valid_span(fl.get("first_word"), fl.get("last_word"),
                                                    start, start + len(chunk)):
                flags.append(fl)
            else:
                invalid += 1
        if invalid:
            flags.append({"first_word": start, "last_word": start + len(chunk) - 1, "confidence": 0.0,
                          "note": f"LLM gave {invalid} invalid word indices for chunk at word {start}; those spans were dropped"})
    return cuts, flags


def subtract(ranges, cut_start, cut_end):
    out = []
    for a, b in ranges:
        if cut_end <= a or cut_start >= b:
            out.append((a, b))
            continue
        if cut_start > a:
            out.append((a, cut_start))
        if cut_end < b:
            out.append((cut_end, b))
    return [(a, b) for a, b in out if b - a > 0.05]


def load_energy(project, source_file):
    """10 ms dB envelope of the source audio, or None if ffmpeg fails."""
    import numpy as np
    ff = r"D:\AI\ffmpeg\ffmpeg.exe"
    if not Path(ff).is_file():
        ff = "ffmpeg"
    try:
        raw = subprocess.run([ff, "-v", "error", "-i", str(resolve_source(project, source_file)), "-vn",
                              "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                             capture_output=True, timeout=900).stdout
    except Exception:
        return None
    if not raw:
        return None
    a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    n = len(a) // 160
    db = 20 * np.log10(np.sqrt((a[:n * 160].reshape(n, 160) ** 2).mean(1)) + 1e-9)
    return np.convolve(db, np.ones(3) / 3, "same")


_VAD = {}


def load_vad(project, source_file):
    """Silero VAD speech probability on a 10 ms grid (its native step is 32 ms).
    Cut edges must sit where Silero says nobody is talking, not just where it is quiet."""
    import numpy as np
    key = (str(project), source_file)
    if key in _VAD:
        return _VAD[key]
    ff = r"D:\AI\ffmpeg\ffmpeg.exe"
    if not Path(ff).is_file():
        ff = "ffmpeg"
    try:
        import torch
        from silero_vad import load_silero_vad
        model = load_silero_vad(onnx=True)
        raw = subprocess.run([ff, "-v", "error", "-i", str(resolve_source(project, source_file)), "-vn", "-ac", "1",
                              "-ar", "16000", "-f", "f32le", "-"], capture_output=True, timeout=900).stdout
        a = torch.from_numpy(np.frombuffer(raw, np.float32).copy())
        probs = []
        for i in range(0, len(a) - 511, 512):
            probs.append(float(model(a[i:i + 512], 16000)))
        model.reset_states()
        pr = np.array(probs)
        t = np.arange(len(a) // 160) * 0.01
        out = pr[np.minimum((t / 0.032).astype(int), len(pr) - 1)]
    except Exception as e:
        print(f"Silero VAD unavailable for edges ({e}); using audio level only")
        out = None
    _VAD[key] = out
    return out


def snap(db, t, kind):
    """Move a cut boundary to the nearest silent 10 ms frame, else the quietest one.
    Starts search -0.22/+0.08 s, ends -0.08/+0.22 s (Claude refine_keep rule)."""
    if db is None:
        return t
    i = int(round(t * 100))
    lo, hi = (i - 22, i + 8) if kind == "start" else (i - 8, i + 22)
    lo, hi = max(0, lo), min(len(db) - 1, hi)
    if hi <= lo:
        return t
    quiet = [j for j in range(lo, hi) if db[j] < -45]
    if quiet:
        return min(quiet, key=lambda j: abs(j - i)) / 100
    return (lo + int(db[lo:hi].argmin())) / 100


def recover_hidden(words, project, source_file, db, log=print):
    """Whisper sometimes swallows a repeated phrase and stretches one word over it
    ("this battery is[2.4 s] designed"). Those repeats never reach the cut rules. Find
    long words that are mostly speech, re-transcribe a short window around them (CPU,
    so the GPU stays with the LLM) and splice the words back in."""
    import numpy as np
    if db is None:
        return words
    sus = []
    for i, w in enumerate(words):
        d = w["end"] - w["start"]
        if d < 1.0:
            continue
        seg = db[int(w["start"] * 100):int(w["end"] * 100)]
        if len(seg) and (seg > -40).mean() > 0.4:
            sus.append(i)
    if not sus:
        return words
    try:
        import os
        os.environ.setdefault("HF_HOME", r"D:\AI\LLMs")
        from faster_whisper import WhisperModel
        model = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
    except Exception as e:
        log(f"recover: whisper not available ({e}); {len(sus)} stretched word(s) left as is")
        return words
    ff = r"D:\AI\ffmpeg\ffmpeg.exe"
    if not Path(ff).is_file():
        ff = "ffmpeg"
    out = list(words)
    for i in reversed(sus):
        lo, hi = max(0, i - 4), min(len(out) - 1, i + 2)
        a, b = max(0.0, out[lo]["start"] - 0.1), out[hi]["end"] + 0.1
        raw = subprocess.run([ff, "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i",
                              str(resolve_source(project, source_file)), "-vn", "-ac", "1", "-ar", "16000",
                              "-f", "f32le", "-"], capture_output=True).stdout
        if not raw:
            continue
        segs, _ = model.transcribe(np.frombuffer(raw, np.float32), language="en", word_timestamps=True,
                                   condition_on_previous_text=False, vad_filter=False, beam_size=5)
        new = [{"word": " " + x.word.strip(), "start": round(a + x.start, 3), "end": round(a + x.end, 3),
                "probability": x.probability, "recovered": True}
               for sg in segs for x in (sg.words or [])]
        if len(new) > hi - lo + 1:
            log(f"recover {out[i]['start']:.1f}s: '{' '.join(w['word'].strip() for w in out[lo:hi + 1])}'"
                f" -> '{' '.join(w['word'].strip() for w in new)}'")
            out[lo:hi + 1] = new
    return out


def _tok(w):
    return re.sub(r"[^a-z0-9']", "", w["word"].lower())


def find_repeats(words):
    """First takes of phrases McKay says again right away: "which which", "it is the it is the larger",
    "when I'm blowing myself off. And when I'm dusting". Returns [(first_word, last_word, text)] to cut."""
    out, i, n, floor = [], 0, len(words), 0
    toks = [_tok(w) for w in words]
    while i < n - 1:
        hit = None
        for k in (4, 3, 2, 1):
            if i + k > n or not all(toks[i:i + k]) or "banana" in toks[i:i + k]:
                continue
            gap_max = 0 if k == 1 else (4 if k == 2 else 6)
            for j in range(i + k, min(n - k + 1, i + k + gap_max + 1)):
                if toks[j:j + k] == toks[i:i + k] and words[j]["start"] - words[i]["start"] < 6.0:
                    if k == 1 and toks[i] in {"very", "no", "bye", "so", "really"}:
                        continue
                    gap = j - (i + k)
                    # Measured on McKay's Air Dusters edit: he cut 33 of 36 of these kinds ...
                    sure = (k >= 4) or (gap == 0 and k != 2) or (gap > 0 and k >= 3 and toks[j - 1] not in ("or", "and"))
                    # ... but only 4 of 13 two-word repeats with words between, or "X or X" / "X and X"
                    # (often parallel phrasing like "I will dust myself off, or I will dust off my clothes").
                    # Both takes may start with the same word the match missed ("up | until not too long
                    # ago up | until..."): slide the match left so the kept take keeps its first word.
                    ii, jj, n_sh = i, j, 0
                    while ii > floor and jj - 1 > ii and n_sh < 3 and toks[ii - 1] and toks[ii - 1] == toks[jj - 1]:
                        ii, jj, n_sh = ii - 1, jj - 1, n_sh + 1
                    hit = (ii, jj - 1, sure, k + n_sh); break
            if hit:
                break
        if hit:
            out.append((hit[0], hit[1], " ".join(w["word"].strip() for w in words[hit[0]:hit[1] + 1]), hit[2], hit[3]))
            i = floor = max(i + 1, hit[1] + 1)   # never step back: sliding the match left made "you can use you can use
                                          # you can use" find the same repeat forever (Fitpolo, 47 min, MemoryError)
        else:
            i += 1
    return out


def refine_edges(ranges, db, holds=(), vad=None, words=None):
    """Move every keep edge onto real silence in the audio. Whisper word times drift
    0.1-0.5 s, so edges placed from them land mid-word. Prefer keeping a little more
    sound over clipping: starts move earlier, ends move later, at most 0.3 s."""
    if db is None:
        return ranges
    n = len(db)
    if vad is not None:
        # Silero says no speech here, and the level is low. A one-frame dip inside
        # a word is quiet but Silero still calls it speech, so it never qualifies.
        sil = lambda j: 0 <= j < n and j < len(vad) and vad[j] < 0.35 and db[j] < -40
    else:
        sil = lambda j: 0 <= j < n and db[j] < -45
    q = lambda j: sil(j) and any(all(sil(j + o + t) for t in range(4)) for o in range(-3, 1))
    out = []
    for k, (a, b) in enumerate(ranges):
        if any(h0 - 0.05 <= a and b <= h1 + 0.05 for h0, h1 in holds):
            out.append((a, b)); continue
        ia, ib = int(round(a * 100)), int(round(b * 100))
        if not q(ia):
            back = [j for j in range(ia, ia - 31, -1) if q(j)]
            fwd = [j for j in range(ia, ia + 11) if q(j)]
            if back:
                ia = back[0]
            elif fwd:
                ia = fwd[0]
            else:
                lo = max(0, ia - 15); ia = lo + int(db[lo:ia + 6].argmin())
        if not q(ib):
            fwd = [j for j in range(ib, ib + 31) if q(j)]
            back = [j for j in range(ib, ib - 11, -1) if q(j)]
            if fwd:
                ib = fwd[0]
            elif back:
                ib = back[0]
            else:
                lo = max(0, ib - 5); ib = lo + int(db[lo:ib + 16].argmin())
        if words:
            # Aligned word times are exact: never move an edge into a neighbouring word
            # (a cut word's sound leaking in), and never into the kept word itself.
            prev = [w for w in words if w["end"] <= a + 0.02]
            nxt = [w for w in words if w["start"] >= b - 0.02]
            inside = [w for w in words if a - 0.02 < w["start"] and w["end"] < b + 0.02]
            if prev:
                ia = max(ia, int(round((prev[-1]["end"] + 0.02) * 100)))
            if inside:
                ia = min(ia, int(round((inside[0]["start"] - 0.02) * 100)))
                ib = max(ib, int(round((inside[-1]["end"] + 0.02) * 100)))
            if nxt:
                ib = min(ib, int(round((nxt[0]["start"] - 0.02) * 100)))
        na, nb = ia / 100, ib / 100
        if out and na <= out[-1][1] + 0.03:
            na = max(a, out[-1][1] + 0.03)
        if k + 1 < len(ranges) and nb >= ranges[k + 1][0] - 0.03:
            nb = b
        out.append((na, max(nb, na + 0.1)))
    return out


def finalize(ranges, words, holds, duration):
    """McKay's padding: HEAD_PAD before the first word and TAIL_PAD after the last word of every kept
    piece (never reaching into a neighbouring cut word), and no pause longer than MAX_PAUSE inside a
    piece. Banana holds are left exactly as they are."""
    inhold = lambda a, b: any(h0 - 0.05 <= a and b <= h1 + 0.05 for h0, h1 in holds)
    index = {id(w): i for i, w in enumerate(words)}
    out = []
    for a, b in sorted(ranges):
        if inhold(a, b):
            out.append((a, b)); continue
        ws = [w for w in words if a <= (w["start"] + w["end"]) / 2 <= b]
        if not ws:
            continue  # no words in it: only breath or noise
        parts, cur = [], [ws[0]]
        for x, y in zip(ws, ws[1:]):
            if y["start"] - x["end"] > MAX_PAUSE:
                parts.append(cur); cur = [y]
            else:
                cur.append(y)
        parts.append(cur)
        for p in parts:
            i0, i1 = index[id(p[0])], index[id(p[-1])]
            s0 = p[0]["start"] - HEAD_PAD
            if i0 > 0:
                s0 = max(s0, words[i0 - 1]["end"] + 0.02)
            e0 = p[-1]["end"] + TAIL_PAD
            if i1 + 1 < len(words):
                e0 = min(e0, words[i1 + 1]["start"] - 0.02)
            e0 = max(e0, p[-1]["end"] + 0.03)
            out.append((max(0.0, s0), min(duration, e0)))
    merged = []
    for a, b in sorted(out):
        if merged and a <= merged[-1][1] + 0.02:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


# ===================== Intent mode (McKay 2026-12-15: "have AI be smart about what I'm trying to say") ==========
CUT_MODE = "intent"
try:
    CUT_MODE = str(_style.get("cut.mode", "intent"))
except Exception:
    pass
INTENT_RULES, _PVI = _local_prompt("cutlist-intent", "")
if CUT_MODE == "intent":
    PROMPT_VERSION += "+intent" + (_PVI or "")
REPEATS, FULL_SENT, BOLD = "retakes", "cut", True
try:  # McKay's settings from Cutroom "Direct the AI" (2026-12-17)
    import directions as _dir, hashlib as _hl
    REPEATS = str(_dir.setting("cutlist", "repeats"))
    BOLD = str(_dir.setting("cutlist", "when_unsure")) != "keep"   # McKay 2026-12-17: cut it and leave a marker
    FULL_SENT = "cut" if BOLD else "flag"
    MAX_PAUSE = float(_dir.setting("cutlist", "max_pause"))
    PROMPT_VERSION += "+s" + _hl.sha1(f"{REPEATS}|{BOLD}|{MAX_PAUSE}".encode()).hexdigest()[:4]
except Exception as _e:  # noqa: BLE001
    print(f"Cut settings not read ({_e}); using defaults")
MIC_WORDS = {"testing", "test", "hello", "check", "mic", "microphone", "recording", "low", "loud", "level", "levels"}


def _section_chunks(words, isl_of, islands, size=200):
    """Sections of about `size` words, split at the longest real pause near the limit (retakes stay together)."""
    out, s, n = [], 0, len(words)
    while s < n:
        e = min(n, s + size)
        if e < n:
            best, gap = e, -1.0
            for j in range(max(s + size // 2, s + 1), min(n, s + size + 40)):
                if isl_of and isl_of[j] is not None and isl_of[j - 1] is not None and isl_of[j] != isl_of[j - 1]:
                    g = islands[isl_of[j]][0] - islands[isl_of[j - 1]][1]
                    if g > gap:
                        best, gap = j, g
            e = best
        out.append((s, e)); s = e
    return out


def _examples(area, context):
    """McKay's approved examples for this area (AI-OPS/learning, Review page in Cutroom), most relevant first."""
    try:
        import learning
        return learning.examples_block(area, context)
    except Exception:
        return ""


def _group_runs(ix):
    g = []
    for i in sorted(ix):
        if g and i == g[-1][-1] + 1: g[-1].append(i)
        else: g.append([i])
    return g


def _intent_pass(words, base, model, seed, temperature, isl_of, islands):
    """One pass. Returns (removed: {word_index: why}, unsure: [(a, b, note)])."""
    import hashlib
    # Audit: build every section prompt first (core words plus CONTEXT_WORDS of non-cuttable
    # context on each side, examples included), then hash the actual prompt text for the cache
    # key. Any change to rules, examples, context, pause lines or wording is a new answer.
    prompts = []
    for s, e in _section_chunks(words, isl_of, islands):
        system = (INTENT_RULES + _examples("cuts", " ".join(words[g]["word"] for g in range(s, e)))
                  + f"\nContext words outside {s} to {e - 1} are context only: never cut or flag them. "
                    f"Only decide words {s} to {e - 1}.")
        prompts.append((s, e, system, _chunk_listing(words, s, e, isl_of, islands)))
    key = hashlib.sha1(json.dumps(["audit2", [[sys_t, usr_t] for _, _, sys_t, usr_t in prompts],
                                   model, seed, temperature]).encode()).hexdigest()[:16]
    f = (LLM_CACHE_DIR / f"cutlist-intent-{key}.json") if LLM_CACHE_DIR else None
    if f and f.is_file():
        d = json.loads(f.read_text(encoding="utf-8")); print(f"intent pass seed {seed}: reused cached answer")
        return {int(k): v for k, v in d["removed"].items()}, d["unsure"]
    removed, unsure, cacheable = {}, [], True
    for s, e, system, listing in prompts:
        lines = listing.splitlines()
        payload = {"model": model, "temperature": temperature, "seed": seed, "max_tokens": 6000,
                   "chat_template_kwargs": {"enable_thinking": False},
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": listing}]}
        data, err = None, None
        for attempt in range(2):   # 2026-12-17: a broken answer is asked again once (other seed) before giving up
            try:
                payload["seed"] = seed + attempt * 101
                req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode(),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=900) as resp:
                    text = _u(json.loads(resp.read()))["choices"][0]["message"]["content"]
                data = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]; break   # first JSON object only
            except Exception as ex:
                err = ex
                try:   # keep the broken answer so the reason can be seen (2026-12-17)
                    if LLM_CACHE_DIR:
                        (LLM_CACHE_DIR.parent / "logs").mkdir(parents=True, exist_ok=True)
                        (LLM_CACHE_DIR.parent / "logs" / f"cutlist-bad-answer-{s}-{attempt}.txt").write_text(
                            "\n".join(lines) + "\n\n===== ANSWER =====\n" + (locals().get("text") or repr(ex)), encoding="utf-8")
                except Exception:
                    pass
        if data is None:
            cacheable = False
            unsure.append((s, e - 1, f"AI could not read this section ({type(err).__name__}, twice); nothing cut here")); continue
        if not isinstance(data, dict):
            cacheable = False
            unsure.append((s, e - 1, "AI answer for this section looked wrong; nothing cut here")); continue
        # Audit: validate every AI span once, against the core chunk only. Context, clamped or
        # hallucinated spans are dropped whole and counted; they never become cuts, and their
        # presence suppresses silent-drop handling below (an unlisted word is then just kept,
        # never bold-cut on the strength of a broken answer).
        invalid = 0
        def checked(entries, why_default=None):
            nonlocal invalid
            out = []
            for r in entries if isinstance(entries, list) else []:
                if isinstance(r, dict) and _valid_span(r.get("first_word"), r.get("last_word"), s, e):
                    out.append(dict(r, why=r.get("why") or why_default or "intent"))
                else:
                    invalid += 1
            return out
        if isinstance(data.get("cut"), list):   # 2026-12-18 prompt: the AI lists only what to cut
            cut_entries = checked(data["cut"])
            unsure_entries = checked(data.get("unsure", []), "unsure")
            cut_ix = {i for r in cut_entries for i in range(r["first_word"], r["last_word"] + 1)}
            keep = set(range(s, e)) - cut_ix
            removed_entries = cut_entries + unsure_entries
        else:
            keep, removed_entries = set(), checked(data.get("removed", []))
            for r in data.get("keep", []) if isinstance(data.get("keep"), list) else []:
                if isinstance(r, (list, tuple)) and len(r) == 2 and _valid_span(r[0], r[1], s, e):
                    keep.update(range(r[0], r[1] + 1))
                else:
                    invalid += 1
        if invalid:
            cacheable = False
            unsure.append((s, e - 1, f"AI gave {invalid} invalid word indices in this section; "
                                     "those spans were dropped and unlisted words were kept"))
        if len(keep) < 0.3 * (e - s):          # implausible answer: keep the section, flag it, never cache it
            cacheable = False
            unsure.append((s, e - 1, "AI answer for this section looked wrong; nothing cut here")); continue
        why = {}
        for r in removed_entries:   # already validated above; no second, looser check
            a, b = r["first_word"], r["last_word"]
            if r.get("why") == "unsure":
                unsure.append((a, b, "AI unsure: " + (r.get("note") or ""))); continue
            for i in range(a, b + 1):
                why[i] = (r.get("why") or "intent") + (": " + r["note"] if r.get("note") else "")
        silent = []
        for i in range(s, e):
            if i not in keep:
                if i in why:
                    removed[i] = why[i]
                elif not invalid:   # broken indices: no silent-drop bold cut, the word is just kept
                    silent.append(i)
        # 2026-12-16: a word the AI left out WITHOUT a removed entry and reason is kept, not cut ("Unlike",
        # "24" in "24 seven" on Fitpolo were silent drops). McKay sees it as an AI note in Cut Review.md.
        for g in _group_runs(silent):
            unsure.append((g[0], g[-1], "left out of the clean version without a reason, so kept"))
    if f and cacheable:   # audit: failed, implausible or invalid-index sections are asked again, never cached
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"removed": removed, "unsure": unsure}), encoding="utf-8")
    return removed, unsure


def intent_cuts(words, base, model, isl_of, islands):
    """Two passes must agree on every removed word. Guardrails turn risky cuts into flags.
    Returns (todo: [(i0, i1, reason, conf, note)], flags)."""
    r1, u1 = _intent_pass(words, base, model, 1, 0.0, isl_of, islands)
    if INTENT_PASSES >= 2:   # old consensus mode: a second pass must agree on every removed word
        r2, u2 = _intent_pass(words, base, model, 7, 0.4, isl_of, islands)
    else:                    # McKay 2026-12-16: one pass, the AI's first answer stands (no verify passes)
        r2, u2 = r1, []
    toks = [_tok(w) for w in words]
    flags = []
    bold_cuts = []
    for a, b, n in u1 + u2:
        if not _valid_span(a, b, 0, len(words)):
            continue   # audit: a hallucinated span never reaches a bold cut or a flag
        if BOLD and (n.startswith("AI unsure") or n.startswith("left out")) and b - a < 40 \
                and "banana" not in toks[a:b + 1]:
            bold_cuts.append((a, b, "unsure", 0.6, "Cut, check: " + n.replace("left out of the clean version without a reason, so kept",
                                                                                  "the AI left it out without a reason")))
            flags.append({"first_word": a, "last_word": b, "confidence": 0.5, "note": bold_cuts[-1][4]})
        else:
            flags.append({"first_word": a, "last_word": b, "confidence": 0.5, "note": n})
    both = sorted(i for i in r1 if i in r2 and toks[i] != "banana")
    only = sorted(set(r1) ^ set(r2))
    def groups(ix):
        g = []
        for i in ix:
            if g and i == g[-1][1] + 1: g[-1][1] = i
            else: g.append([i, i])
        return g
    for a, b in groups(only):
        flags.append({"first_word": a, "last_word": b, "confidence": 0.5,
                      "note": "AI unsure: only one of two passes cut it, kept (" + (r1.get(a) or r2.get(a) or "") + ")"})
    first_real = next((i for i, w in enumerate(words) if i not in r1 and i not in r2), 0)
    todo = []
    stop = {"the", "a", "an", "and", "to", "of", "it", "is", "i", "so", "that", "this", "in", "on", "my", "you", "we"}
    for a, b in groups(both):
        why = r1.get(a) or "intent"
        span_s = words[b]["end"] - words[a]["start"]
        content = [t for t in toks[a:b + 1] if t and t not in stop]
        later = set(toks[b + 1:b + 60])
        repeated = (not content) or sum(t in later for t in content) >= 0.5 * len(content)
        sentence = (b - a + 1) >= 6 and re.search(r"[.!?]$", words[b]["word"].strip() or "") is not None
        mic = any(t in MIC_WORDS for t in toks[a:b + 1]) and a <= first_real
        # Guardrails: never auto-cut a complete sentence he does not say again (unless it is a mic check
        # before the real start), and never more than 20 s of speech in one decision.
        if span_s > 20.0 or (sentence and not repeated and not mic and FULL_SENT != "cut" and not AI_OWNS):
            flags.append({"first_word": a, "last_word": b, "confidence": 0.6,
                          "note": f"AI would cut this ({why}) but it is a full sentence not said again: kept, check"})
            continue
        if sentence and not repeated and not mic:   # bold mode: cut, but mark it
            flags.append({"first_word": a, "last_word": b, "confidence": 0.5,
                          "note": f"Cut, check: a full sentence you don't say again ({why[:60]})"})
        todo.append((a, b, why.split(":")[0], 0.85, "intent: " + why))
    todo += [t for t in bold_cuts if toks[t[0]] != "banana" and "banana" not in toks[t[0]:t[1] + 1]]
    return todo, flags


def audio_islands(vad, db, duration, min_gap=0.10):
    """Pass 1 (audio only): stretches of sound. Silero says where speech is; the level finds
    exactly where the sound starts and stops (Silero's 32 ms steps are too coarse for that)."""
    n = min(len(vad), len(db))
    core = [(vad[i] >= 0.5) for i in range(n)]
    runs, i = [], 0
    while i < n:
        if core[i]:
            j = i
            while j < n and core[j]:
                j += 1
            a, b = i, j
            k = 0
            while a > 0 and db[a - 1] > -45 and k < 30:
                a -= 1; k += 1
            k = 0
            while b < n and db[b] > -45 and k < 30:
                b += 1; k += 1
            # Silero holds "speech" ~0.1 s after the voice stops (and can start early): trim to the sound.
            k = 0
            while b > a + 1 and db[b - 1] <= -45 and k < 30:
                b -= 1; k += 1
            k = 0
            while a < b - 1 and db[a] <= -45 and k < 30:
                a += 1; k += 1
            runs.append([a, b]); i = j
        else:
            i += 1
    out = []
    for a, b in runs:
        if out and a - out[-1][1] <= int(min_gap * 100):
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a / 100, min(duration, b / 100)) for a, b in out if b - a >= 8 or max(db[a:b]) > -30]


def island_index(islands, t):
    for k, (a, b) in enumerate(islands):
        if a - 0.05 <= t <= b + 0.05:
            return k
    return None


# ===================== Audio-level base cut (McKay 2026-12-23) =====================
# ffmpeg silencedetect defines whole clips per A-roll file. Transcript words are
# mapped to each clip, then clips are kept or removed whole. Boundaries are
# never split or moved after detection, and an uncertain clip is kept. This
# replaces the old intent-removal timing: the local AI still decides what an
# earlier attempt or false start is, but its word spans only remove a clip when
# they cover every word in that clip. The old layered path below stays as a
# fallback for when audio detection itself fails, and that is logged.
AUDIO_CUT_SETTINGS = {"threshold_db": -25, "min_silence_s": 0.35,
                      "pad_before_s": 0.12, "pad_after_s": 0.20}
AUDIO_CUT_SOURCE = "destination"
AUDIO_CUT_RANGES = {"threshold_db": (-60, -10), "min_silence_s": (0.1, 2),
                    "pad_before_s": (0, 1), "pad_after_s": (0, 1)}


def validate_audio_cut_settings(settings, base=None):
    """Clean audio cut settings or raise ValueError naming the bad field."""
    if not isinstance(settings, dict):
        raise ValueError("settings must be an object")
    out = {}
    for key, (lo, hi) in AUDIO_CUT_RANGES.items():
        value = settings.get(key, (base or {}).get(key))
        if value is None:
            raise ValueError(f"{key} is missing")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{key} must be a number")
        value = float(value)
        if value != value or value in (float("inf"), float("-inf")) or not lo <= value <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}")
        out[key] = int(value) if key == "threshold_db" and value == int(value) else round(value, 3)
    return out


def parse_silencedetect(text, duration):
    """Silence ranges from ffmpeg silencedetect stderr."""
    silences, start = [], None
    for line in (text or "").splitlines():
        m = re.search(r"silence_start:\s*([0-9.]+)", line)
        if m:
            start = float(m.group(1))
        m = re.search(r"silence_end:\s*([0-9.]+)", line)
        if m and start is not None:
            silences.append((start, float(m.group(1))))
            start = None
    if start is not None:
        silences.append((start, float(duration)))
    return [(max(0.0, a), min(float(duration), b)) for a, b in silences if b > a]


def ranges_from_silences(silences, duration, pad_before, pad_after):
    """Keep clips are the complement of the silences, padded into the silence
    on each side (pad_before before the sound, pad_after after it), merging
    clips whose pads meet. Same method as McKay's ACEMAGIC test ranges."""
    duration = float(duration)
    raw, pos = [], 0.0
    for a, b in sorted(silences):
        if a > pos:
            raw.append([pos, a])
        pos = max(pos, b)
    if pos < duration:
        raw.append([pos, duration])
    clips = []
    for a, b in raw:
        a2 = max(0.0, a - pad_before) if a > 0 else a
        b2 = min(duration, b + pad_after) if b < duration else b
        if clips and a2 <= clips[-1][1]:
            clips[-1][1] = max(clips[-1][1], b2)
        else:
            clips.append([a2, b2])
    return [(round(a, 3), round(b, 3)) for a, b in clips if b - a > 0.01]


def audio_clip_ranges(project, source_file, duration, settings):
    """Whole clips for one A-roll file from ffmpeg silencedetect.

    Raises RuntimeError when detection fails, so the caller can log it and
    fall back. A file with no silence long enough is one whole clip.
    """
    settings = validate_audio_cut_settings(settings, AUDIO_CUT_SETTINGS)
    src = resolve_source(project, source_file)
    if not Path(src).is_file():
        raise RuntimeError(f"source file not found: {src}")
    ff = r"D:\AI\ffmpeg\ffmpeg.exe"
    if not Path(ff).is_file():
        ff = "ffmpeg"
    af = f"silencedetect=noise={settings['threshold_db']}dB:d={settings['min_silence_s']}"
    try:
        p = subprocess.run([ff, "-hide_banner", "-i", str(src), "-af", af, "-f", "null", "-"],
                           capture_output=True, text=True, timeout=1800)
    except Exception as e:
        raise RuntimeError(f"ffmpeg silencedetect could not run: {e}") from e
    if p.returncode != 0:
        tail = " ".join((p.stderr or "").splitlines()[-3:])
        raise RuntimeError(f"ffmpeg silencedetect failed (exit {p.returncode}): {tail[:300]}")
    silences = parse_silencedetect(p.stderr, duration)
    clips = ranges_from_silences(silences, duration,
                                 settings["pad_before_s"], settings["pad_after_s"])
    if not clips:
        raise RuntimeError("ffmpeg silencedetect found no sound above the threshold")
    return clips, {"silence_ranges": len(silences), "settings": settings}


def banana_holds(words, duration, pad_before):
    """Banana sections exactly as the existing pipeline expects them: from the
    first banana word to the next real word, held full length, audio muted,
    blue marker in assembly. Returns (inserts, hold ranges)."""
    banana = [i for i, w in enumerate(words)
              if re.sub(r"[^a-z]", "", w["word"].lower()) == "banana"]
    inserts, holds = [], []
    if not banana:
        return inserts, holds
    groups = [[banana[0]]]
    for i in banana[1:]:
        if i - groups[-1][-1] <= 3:
            groups[-1].append(i)
        else:
            groups.append([i])
    for g in groups:
        a = max(0.0, words[g[0]]["start"] - pad_before)
        nxt = g[-1] + 1
        b = min(duration, (words[nxt]["start"] - pad_before) if nxt < len(words)
                else words[g[-1]]["end"] + TAIL_PAD)
        holds.append((round(a, 3), round(b, 3)))
        inserts.append({"source_time": round(a, 2), "source_end": round(b, 2),
                        "hold_seconds": round(b - a, 2), "mute_audio": True,
                        "words": " ".join(words[i]["word"] for i in g),
                        "note": "banana section held full length, audio muted, blue marker"})
    return inserts, holds


_SMALL_WORDS = {"this", "that", "these", "those", "it", "it's", "its", "i", "i'm", "i've",
                "i'll", "you", "you're", "you've", "we", "we're", "we've", "they", "they're",
                "there", "there's", "here", "the", "a", "an", "so", "and", "but", "or",
                "one", "is", "was", "are", "my", "your", "our", "he", "she", "if", "when",
                "what", "how", "to", "of", "in", "on", "with", "for", "can", "will",
                "just", "now", "let's", "then", "do", "does", "have", "has", "be", "been",
                "at", "as", "don't", "also"}


def _clip_tokens(text):
    return [t for t in (re.sub(r"[^a-z0-9']", "", w.lower()) for w in text.split()) if t]


def classify_audio_clips(ranges, words, auto_repeats=True, holds=()):
    """Deterministic whole-clip keep/remove classification.

    Words map to a clip by word start (a word starting up to 0.05 s before the
    clip counts as in it, matching McKay's test). A clip with no word start
    but a word interval overlapping it is uncertain and kept. Content rules
    (false start, earlier attempt) only remove when auto_repeats is on for the
    destination; otherwise they are flagged and kept, so podcast and other
    light-cut destinations stay light. Explicit markers (scratch that, cut
    that, forgotten press play) and no-speech clips remove everywhere.
    Banana holds and sponsor disclosure clips are never removed here.
    Returns (clips, flags) with flags in the result flag shape.
    """
    import bisect
    starts = [w["start"] for w in words]
    clips, flags = [], []
    for index, (a, b) in enumerate(ranges):
        lo = bisect.bisect_left(starts, a - 0.05)
        hi = bisect.bisect_left(starts, b)
        word_ix = list(range(lo, hi))
        text = " ".join(words[i]["word"].strip() for i in word_ix).strip()
        overlap = any(w["start"] < b and w["end"] > a for w in words[max(0, lo - 2):hi + 2])
        clips.append({"index": index, "start": round(a, 3), "end": round(b, 3),
                      "duration": round(b - a, 3), "word_indices": word_ix,
                      "text": text, "tokens": _clip_tokens(text),
                      "decision": "keep", "rule": "", "note": "",
                      "confidence": None, "source": "",
                      "protected": any(a < h1 and b > h0 for h0, h1 in holds)
                      or "banana" in _clip_tokens(text),
                      "overlap_word": overlap})

    def flag(clip, note):
        flags.append({"words": clip["text"][:120], "start": clip["start"],
                      "note": note, "confidence": 0.5, "clip_index": clip["index"]})

    def remove(clip, rule, note, confidence=0.9):
        if clip["protected"] or clip["decision"] == "remove":
            return False
        clip.update(decision="remove", rule=rule, note=note,
                    confidence=confidence, source="deterministic")
        return True

    def content_remove(clip, rule, note, confidence=0.85):
        # Light-cut destinations (auto_repeats off): flag and keep instead.
        if auto_repeats:
            return remove(clip, rule, note, confidence)
        if clip["decision"] == "keep" and not clip["protected"]:
            flag(clip, f"kept (light cuts for this destination): {rule}: {note}")
        return False

    speech = [c for c in clips if c["word_indices"]]
    for clip in clips:
        if clip["protected"]:
            continue
        if not clip["word_indices"]:
            if clip["overlap_word"]:
                flag(clip, "no word starts in this clip but a word interval overlaps it, "
                           "so it is kept as uncertain")
            else:
                remove(clip, "no speech", "No transcript word starts in this clip.")
            continue
        toks = clip["tokens"]
        text_l = " " + " ".join(toks) + " "
        if re.search(r"\bforgot(ten)?\b[^.]*\bpress play\b", text_l) or \
                re.search(r"\bpress play again\b", text_l):
            remove(clip, "forgotten press play",
                   "Self-talk about forgetting to press play.")
        elif toks and all(t in FILLER_WORDS for t in toks):
            content_remove(clip, "false start", "Filler only, no sentence content.")

    # Scratch that / cut that: the marker cancels the attempt before it.
    for pos, clip in enumerate(speech):
        toks = clip["tokens"]
        marker_at = next((i for i in range(len(toks) - 1)
                          if toks[i] in ("scratch", "cut") and toks[i + 1] == "that"), None)
        if marker_at is None or clip["protected"]:
            continue
        rest = toks[:marker_at] + toks[marker_at + 2:]
        rest = [t for t in rest if t not in FILLER_WORDS and t not in ("okay", "ok", "sorry")]
        if marker_at == 0 and not rest:
            # Marker alone in its clip: it cancels the previous speech clip.
            prev = next((c for c in reversed(speech[:pos])
                         if c["decision"] == "keep" and not c["protected"]), None)
            if prev is not None and remove(prev, "scratch that",
                                           f"Cancelled by the marker in clip {clip['index']}."):
                remove(clip, "scratch that marker", "Marker clip, removed with the attempt it cancels.")
            else:
                flag(clip, "scratch that marker with no clear attempt before it, kept")
        elif not toks[marker_at + 2:]:
            # Attempt and marker in one clip, nothing after the marker.
            remove(clip, "scratch that", "Attempt and its scratch that marker in one clip.")
        else:
            flag(clip, "scratch that with new speech after it in the same clip, kept whole")

    # Earlier attempts, judged against the next speech clip. The last attempt
    # is the one kept; only the earlier whole clip goes.
    for pos, clip in enumerate(speech[:-1]):
        if clip["decision"] == "remove" or clip["protected"]:
            continue
        toks, nxt = clip["tokens"], speech[pos + 1]
        ntoks = nxt["tokens"]
        if not toks or not ntoks or nxt["protected"]:
            continue
        if any(t.startswith("sponsor") for t in toks) or \
                any(toks[i] == "paid" and toks[i + 1] in ("promotion", "partnership")
                    for i in range(len(toks) - 1)):
            continue  # sponsor disclosure is guarded again after the AI pass
        ends_sentence = bool(re.search(r"[.!?][\"')]*$", clip["text"].strip()))
        run = 1
        while pos + run < len(speech) and speech[pos + run]["tokens"] == toks:
            run += 1
        if toks == ntoks and run < 3:
            content_remove(clip, "earlier attempt",
                           f"Same words said again in clip {nxt['index']}; last attempt kept.")
        elif len(toks) <= 10 and len(ntoks) > len(toks) and ntoks[:len(toks)] == toks \
                and not ends_sentence:
            content_remove(clip, "earlier attempt",
                           f"Starts again in fuller form in clip {nxt['index']}; last attempt kept.")
        elif len(toks) <= 3 and all(t in _SMALL_WORDS for t in toks) \
                and ntoks[0] == toks[0] and ntoks != toks:
            content_remove(clip, "false start",
                           f"Abandoned start; starts again in clip {nxt['index']}.")
        elif len(toks) >= 3 and toks[0] == ntoks[0] and abs(len(toks) - len(ntoks)) <= 2:
            import difflib
            ratio = difflib.SequenceMatcher(None, " ".join(toks), " ".join(ntoks)).ratio()
            if ratio >= 0.78 and not ends_sentence:
                content_remove(clip, "earlier attempt",
                               f"Near duplicate of clip {nxt['index']}; last attempt kept.")
    return clips, flags


def apply_llm_whole_clip(clips, todo, flags_in):
    """Map local AI word spans onto whole clips.

    A clip is removed only when AI cut spans cover every word in it.
    Partial coverage keeps the clip whole and flags it. Unsure spans never
    remove (uncertain keeps), whatever the destination bold setting says.
    Returns extra flags in the result flag shape.
    """
    flags = []
    cut_words, why = set(), {}
    for i0, i1, reason, conf, note in todo:
        if reason == "unsure":
            continue
        for i in range(i0, i1 + 1):
            cut_words.add(i)
            why.setdefault(i, (reason, conf, note))
    for clip in clips:
        if clip["decision"] == "remove" or clip["protected"] or not clip["word_indices"]:
            continue
        covered = [i for i in clip["word_indices"] if i in cut_words]
        if not covered:
            continue
        if len(covered) == len(clip["word_indices"]):
            reason, conf, note = why[covered[0]]
            clip.update(decision="remove",
                        rule=reason or "earlier attempt",
                        note=re.sub(r"^intent:\s*", "", note or ""),
                        confidence=conf if isinstance(conf, (int, float)) else 0.85,
                        source="local AI, whole clip")
        else:
            flags.append({"words": clip["text"][:120], "start": clip["start"],
                          "note": "AI would cut part of this clip; kept whole "
                                  "(clips are never split)",
                          "confidence": 0.5, "clip_index": clip["index"]})
    # Sponsor disclosure safeguard: one kept clip carrying the disclosure
    # must survive, even if every rule above removed them all.
    def has_disclosure(clip):
        toks = clip["tokens"]
        return any(t.startswith("sponsor") for t in toks) or any(
            toks[i] == "paid" and toks[i + 1] in ("promotion", "partnership", "advertisement")
            for i in range(len(toks) - 1))
    disclosure = [c for c in clips if has_disclosure(c)]
    if disclosure and all(c["decision"] == "remove" for c in disclosure):
        keep = disclosure[-1]
        keep.update(decision="keep", rule="", source="",
                    note="Kept: sponsor disclosure must survive in one complete copy.")
        flags.append({"words": keep["text"][:120], "start": keep["start"],
                      "note": "Kept the sponsor disclosure clip: no complete disclosure "
                              "clip survived. Listen and keep one clean copy.",
                      "confidence": 0.5, "clip_index": keep["index"]})
    return flags


def process_audio(transcript, profile, use_llm, base, model, project, settings):
    """Audio-level cut for one file. Same result shape as process(), plus
    audio_clips evidence and the settings used."""
    words = transcript["words"]
    duration = transcript["duration_seconds"]
    ranges, info = audio_clip_ranges(project, transcript["source_file"], duration, settings)
    inserts, holds = banana_holds(words, duration, settings["pad_before_s"])
    clips, flags = classify_audio_clips(ranges, words, auto_repeats=AUTO_REPEATS, holds=holds)

    if use_llm and words and CUT_MODE == "intent" and INTENT_RULES.strip():
        isl_of = [None] * len(words)
        for clip in clips:
            for i in clip["word_indices"]:
                isl_of[i] = clip["index"]
        try:
            todo, ai_flags = intent_cuts(words, base, model, isl_of, ranges)
        except Exception as e:
            # A failed AI pass never sends the file to the old splitting
            # logic: deterministic whole-clip classification stands alone.
            print(f"Audio cut: local AI pass failed ({e}); deterministic "
                  "whole-clip classification only.")
            todo, ai_flags = [], []
        flags += apply_llm_whole_clip(clips, todo, ai_flags)
        for f in ai_flags:
            a = f.get("first_word")
            if isinstance(a, int) and 0 <= a < len(words):
                note = re.sub(r"^intent:\s*", "", f.get("note", ""))
                note = note.replace("Cut, check: ", "AI unsure, kept whole clip: ")
                flags.append({"words": " ".join(words[i]["word"] for i in
                                                range(a, min(f.get("last_word", a),
                                                             len(words) - 1) + 1)),
                              "start": round(words[a]["start"], 2), "note": note,
                              "confidence": f.get("confidence")})
    elif use_llm:
        print("Audio cut: local AI intent rules unavailable; deterministic "
              "whole-clip classification only.")

    kept_ranges = [(c["start"], c["end"]) for c in clips if c["decision"] == "keep"]
    merged = []
    for a, b in sorted(kept_ranges + list(holds)):
        if merged and a <= merged[-1][1] + 0.001:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    keep = [{"start": round(a, 3), "end": round(b, 3), "duration": round(b - a, 3)}
            for a, b in merged]
    for ins in inserts:
        ins["timeline_time"] = round(sum(max(0.0, min(k["end"], ins["source_time"]) - k["start"])
                                         for k in keep), 2)
    kept = round(sum(k["duration"] for k in keep), 3)
    removals = []
    for c in clips:
        if c["decision"] != "remove":
            continue
        removals.append({"start": c["start"], "end": c["end"], "reason": c["rule"],
                         "rule": c["rule"], "confidence": c["confidence"],
                         "words": c["text"], "text": c["text"], "note": c["note"],
                         "clip_index": c["index"], "source": c["source"],
                         "first_word": c["word_indices"][0] if c["word_indices"] else None,
                         "last_word": c["word_indices"][-1] if c["word_indices"] else None})
    rev_removed = {}
    for c in clips:
        if c["decision"] == "remove":
            for i in c["word_indices"]:
                rev_removed[i] = c["rule"] + (": " + c["note"] if c["note"] else "")
    rev_notes = {}
    for f in flags:
        ci = f.get("clip_index")
        if isinstance(ci, int) and clips[ci]["word_indices"]:
            rev_notes.setdefault(clips[ci]["word_indices"][0], []).append(
                (clips[ci]["word_indices"][-1], f["note"]))
    base_seconds = round(sum(c["duration"] for c in clips), 3)
    print(f"Audio cut: {len(clips)} base clips ({fmt(base_seconds)}), "
          f"{len(removals)} whole clips removed, {len(clips) - len(removals)} kept, "
          f"threshold {settings['threshold_db']}dB, min silence {settings['min_silence_s']}s, "
          f"pads {settings['pad_before_s']}/{settings['pad_after_s']}s ({AUDIO_CUT_SOURCE})")
    return {"_review": {"words": [w["word"].strip() for w in words],
                        "starts": [round(w["start"], 2) for w in words],
                        "ends": [round(w["end"], 2) for w in words],
                        "removed": rev_removed, "notes": rev_notes},
            "source_file": transcript["source_file"], "duration_seconds": duration,
            "kept_seconds": kept, "removed_seconds": round(duration - kept, 3),
            "profile": profile, "keep_ranges": keep, "removals": removals,
            "broll_inserts": inserts, "flags": flags,
            "cut_mode": "audio-level", "cut_settings": settings,
            "audio_clips": [dict({k: c[k] for k in ("index", "start", "end", "duration", "text",
                                                    "decision", "rule", "note", "confidence",
                                                    "source")},
                                 first_word=c["word_indices"][0] if c["word_indices"] else None,
                                 last_word=c["word_indices"][-1] if c["word_indices"] else None)
                            for c in clips],
            "audio_base": {"clips": len(clips), "seconds": base_seconds,
                           "silence_ranges": info["silence_ranges"]}}


def cut_span(words, islands, isl_of, db, i0, i1, duration):
    """Pass 3: cut times for removing words i0..i1. Where a pause borders the removed words, the cut
    sits in the pause and the kept sound keeps its full buffer (TAIL_PAD after, HEAD_PAD before).
    Where there is no pause (restart mid-flow) it cuts on the exact (aligned) word boundary at the
    quietest point there, and says so (tight=True) so a green marker goes on it."""
    n = len(words)
    ka, kb = isl_of[i0], isl_of[i1]
    # left side
    if i0 == 0:
        a, tl = 0.0, False
    elif isl_of[i0 - 1] is not None and ka is not None and isl_of[i0 - 1] != ka:
        prev_end = islands[isl_of[i0 - 1]][1]
        a, tl = min(prev_end + TAIL_PAD, islands[ka][0]), False
    else:
        lo, hi = words[i0 - 1]["end"] - 0.02, words[i0]["start"] + 0.02
        a, tl = _quietest(db, lo, hi), True
    # right side
    if i1 == n - 1:
        b, tr = duration, False
    elif isl_of[i1 + 1] is not None and kb is not None and isl_of[i1 + 1] != kb:
        next_start = islands[isl_of[i1 + 1]][0]
        b, tr = max(next_start - HEAD_PAD, islands[kb][1]), False
    else:
        lo, hi = words[i1]["end"] - 0.02, words[i1 + 1]["start"] + 0.02
        b, tr = _quietest(db, lo, hi), True
    return a, max(b, a), tl, tr


def _quietest(db, lo, hi):
    if db is None or hi <= lo:
        return (lo + hi) / 2
    i, j = int(round(lo * 100)), max(int(round(hi * 100)), int(round(lo * 100)) + 1)
    return (i + int(db[i:j + 1].argmin())) / 100


def process(transcript, profile, use_llm, base, model, project=None):
    global LLM_CACHE_DIR
    LLM_CACHE_DIR = (project / "_ai" / "cache") if project else None
    words = transcript["words"]
    duration = transcript["duration_seconds"]
    db = load_energy(project, transcript["source_file"]) if project else None
    if project:
        words = recover_hidden(words, project, transcript["source_file"], db)
        try:
            import align_words
            words = align_words.align(words, align_words.load_audio(resolve_source(project, transcript["source_file"])))
            ap = project / "_ai" / "aligned" / (Path(transcript["source_file"]).stem + ".json")
            ap.parent.mkdir(exist_ok=True)
            ap.write_text(json.dumps({"source_file": transcript["source_file"], "words": words}), encoding="utf-8")
        except Exception as e:
            print(f"forced alignment unavailable ({e}); using Whisper word times")
        transcript = {**transcript, "words": words}
        # Audio-level base cut is the default (2026-12-23). The old layered
        # intent path below is only a fallback when detection itself fails.
        try:
            return process_audio(transcript, profile, use_llm, base, model, project,
                                 validate_audio_cut_settings(AUDIO_CUT_SETTINGS))
        except Exception as e:
            print(f"Audio-level cut failed for {transcript['source_file']} ({e}); "
                  "falling back to the old intent-removal logic for this file.")
    # ===== Pass 1: AUDIO ONLY. Where is sound? (Silero VAD + level, no transcript, no AI) =====
    vad = load_vad(project, transcript["source_file"]) if project else None
    islands = audio_islands(vad, db, duration) if (vad is not None and db is not None) else \
        [(s["start"], s["end"]) for s in transcript["speech_segments"]]
    # Every stretch of sound gets the same buffer (HEAD_PAD before, TAIL_PAD after).
    # A pause up to MAX_PAUSE (McKay leaves these: p90 0.40 s on Jump Starters) stays whole. A longer
    # pause is cut, leaving exactly TAIL_PAD after the sound and HEAD_PAD before the next.
    ranges, prev_end = [], None
    for a, b in islands:
        if ranges and prev_end is not None and a - prev_end <= max(MAX_PAUSE, HEAD_PAD + TAIL_PAD):
            ranges[-1] = (ranges[-1][0], min(duration, b + TAIL_PAD))
        else:
            ranges.append((max(0.0, a - HEAD_PAD), min(duration, b + TAIL_PAD)))
        prev_end = b
    isl_of = [island_index(islands, (w["start"] + w["end"]) / 2) for w in words]
    removals, joins = [], []

    def remove_words(i0, i1, reason, conf, note):
        """Pass 3: the ONE place a text decision becomes cut times."""
        # Safety limit on how much SPEECH one text decision may remove (the cut itself can be longer,
        # because it also takes the pause in front of the removed take).
        if words[i1]["end"] - words[i0]["start"] > 20.0:
            return False
        a, b, tl, tr = cut_span(words, islands, isl_of, db, i0, i1, duration)
        nonlocal ranges
        ranges = subtract(ranges, a, b)
        removals.append({"start": round(a, 2), "end": round(b, 2), "reason": reason, "confidence": conf,
                         "words": " ".join(words[i]["word"].strip() for i in range(i0, i1 + 1)), "note": note,
                         "first_word": i0, "last_word": i1})
        for side, tight in (("before", tl), ("after", tr)):
            if tight:
                t = a if side == "before" else b
                joins.append({"start": round(t, 2), "kind": "tight-join", "confidence": None,
                              "first_word": i0, "last_word": i1,
                              "words": " ".join(w["word"].strip() for w in words[max(0, i0 - 3):min(len(words), i1 + 4)]),
                              "note": f"Tight join: no pause {side} the cut '{removals[-1]['words'][:40]}', cut on the word boundary. Listen."})
        return True

    # Banana markers: hold the whole section (first banana to the next real word) at full length.
    banana = [i for i, w in enumerate(words) if re.sub(r"[^a-z]", "", w["word"].lower()) == "banana"]
    inserts = []
    if banana:
        groups = [[banana[0]]]
        for i in banana[1:]:
            if i - groups[-1][-1] <= 3:
                groups[-1].append(i)
            else:
                groups.append([i])
        for g in groups:
            a = max(0.0, words[g[0]]["start"] - HEAD_PAD)
            nxt = g[-1] + 1
            b = min(duration, (words[nxt]["start"] - HEAD_PAD) if nxt < len(words) else words[g[-1]]["end"] + TAIL_PAD)
            ranges = sorted(subtract(ranges, a, b) + [(a, b)])
            inserts.append({"source_time": round(a, 2), "source_end": round(b, 2),
                            "hold_seconds": round(b - a, 2), "mute_audio": True,
                            "words": " ".join(words[i]["word"] for i in g),
                            "note": "banana section held full length, audio muted, blue marker"})

    # ===== Pass 2: TEXT ONLY decides WHAT to remove (word ranges). It never sets times. =====
    rep_flags, protect, todo = [], set(), []
    intent = use_llm and words and CUT_MODE == "intent" and INTENT_RULES.strip()
    toks_all = [_tok(w) for w in words]

    def stutter(i0, i1):
        """A sure retake: the same words said again immediately, nothing in between and no comma or period after the
        first take ("I I", "on on", "I can use this to control I can use this to control music"). Not when said a
        third time or more (a sound effect, "pew, pew, pew"; "you can use you can use you can use" still cuts the
        first takes because each is followed by the next). Lists ("you want to track that data, you want to track
        steps") and "or" options have words in between, so the AI decides those (McKay's Fitpolo review 2026-12-17)."""
        L = i1 - i0 + 1
        if L > 8 or i1 + L >= len(words) or toks_all[i1 + 1:i1 + 1 + L] != toks_all[i0:i1 + 1]:
            return False
        if L > 2:          # 3+ words repeated exactly and at once: a retake, whatever the punctuation (large-v3
            return True    # writes "I can use this to control. I can use this to control music.")
        if re.search(r"[,.!?]$", words[i1]["word"].strip()):
            return False
        third = toks_all[i1 + 1 + L:i1 + 1 + 2 * L] == toks_all[i0:i1 + 1]
        before = i0 - L >= 0 and toks_all[i0 - L:i0] == toks_all[i0:i1 + 1]
        return not (third or before)

    def sound_effect(i0, i1):   # "pew, pew, pew": a short phrase said 3+ times in a row is never a retake
        L = i1 - i0 + 1
        return L <= 2 and toks_all[i1 + 1 + L:i1 + 1 + 2 * L] == toks_all[i0:i1 + 1]

    if AUTO_REPEATS:
        for i0, i1, txt, sure, kk in find_repeats(words):
            if intent and AI_OWNS and stutter(i0, i1) and not sound_effect(i0, i1):
                # 2026-12-18: the one measured repeat rule kept: a phrase said again IMMEDIATELY (nothing between)
                # loses its first copy. McKay cut 33 of 36 of these on Air Dusters. Repeats with words between
                # (lists, "you want to track that data, you want to track steps") stay with the AI.
                todo.append((i0, i1, "repeat", 0.9, "said again right away (measured: McKay cuts these)"))
                continue
            if intent and AI_OWNS:   # 2026-12-18: a hint for McKay, the AI decides
                rep_flags.append({"first_word": i0, "last_word": i1, "confidence": 0.5,
                                  "note": "said again right after; the AI decided whether it is a retake"})
                continue
            if REPEATS == "flag" or sound_effect(i0, i1):
                rep_flags.append({"first_word": i0, "last_word": i1, "confidence": 0.5,
                                  "note": "said again right after; kept (your setting: only flag repeats)" if REPEATS == "flag"
                                  else "short phrase said 3+ times (a sound effect?): kept"})
                continue
            if REPEATS == "retakes":   # Cutroom setting (2026-12-17, default): the first take goes, the last stays
                if sure or stutter(i0, i1):
                    todo.append((i0, i1, "repeat", 0.9, "first take of a phrase said again right away"))
                elif BOLD:
                    todo.append((i0, i1, "repeat", 0.6, "first take of a phrase said again with words between"))
                    rep_flags.append({"first_word": i0, "last_word": i1, "confidence": 0.5,
                                      "note": "Cut, check: said again with other words between; cut the first take (was it a list?)"})
                else:
                    rep_flags.append({"first_word": i0, "last_word": i1, "confidence": 0.5,
                                      "note": "said again with other words between (a list?); the AI decides"})
                continue
            if intent and not stutter(i0, i1):
                # McKay's Fitpolo review 2026-12-17: the rule cut lists ("you want to track that data, you want to
                # track steps"), sound effects ("pew, pew, pew"), live moments and new sentences that start the same
                # way. Now only a hint: the AI decides; it shows in Cut Review as a note.
                rep_flags.append({"first_word": i0, "last_word": i1, "confidence": 0.5,
                                  "note": "said again right after; the AI decides whether it is a retake"})
                continue
            if not sure:
                rep_flags.append({"first_word": i0, "last_word": i1, "confidence": 0.5,
                                  "note": "possible restart (phrase said again), kept: McKay often keeps this kind"})
                continue
            if not intent:   # in intent mode the AI decides which take stays; no protecting
                protect.update(range(i1 + 1, min(len(words), i1 + 1 + kk)))  # the take that stays
            todo.append((i0, i1, "repeat", 0.9, "first take of a phrase said again right away"))
    # McKay 2026-12-18 (Fitpolo opening, "This one, this smartwatch is actually comfortable"): a short restart where
    # he says one to three small words, stops, and starts again with the same first word but a different ending.
    # Not an exact repeat, so find_repeats misses it, and the local AI kept it. Deterministic: the first take goes.
    # Only small words (no content word), so "That's great, that's really great" stays. Style key cut.short_restarts.
    _RESTART_SMALL = {"this", "that", "these", "those", "it", "it's", "its", "i", "i'm", "i've", "i'll", "you",
                      "you're", "you've", "we", "we're", "we've", "they", "they're", "there", "there's", "here",
                      "the", "a", "an", "so", "and", "but", "or", "one", "is", "was", "are", "my", "your", "our",
                      "he", "she", "if", "when", "what", "how", "to", "of", "in", "on", "with", "for", "can", "will",
                      "just", "now", "let's", "then", "do", "does", "have", "has", "be", "been", "at", "as"}
    try:
        _short_on = bool(_style.get("cut.short_restarts", True))
    except Exception:
        _short_on = True
    if _short_on and REPEATS != "flag" and not (intent and AI_OWNS):
        _taken = set()
        for i0, i1, *_ in todo:
            _taken.update(range(i0, i1 + 1))
        for i in range(len(words) - 2):
            for k in (3, 2):
                j = i + k
                if j + k > len(words) or any(x in _taken for x in range(i, j)):
                    continue
                span = toks_all[i:j]
                if not all(span) or "banana" in span or any(t not in _RESTART_SMALL for t in span):
                    continue
                if toks_all[j] != toks_all[i] or toks_all[j:j + k] == span:
                    continue      # needs the same first word and a different ending (exact repeats are handled above)
                if words[j]["start"] - words[i]["start"] > 3.0:
                    continue
                if i > 0 and not (re.search(r"[,.!?;:]$", words[i - 1]["word"].strip())
                                  or words[i]["start"] - words[i - 1]["end"] >= 0.25):
                    continue      # the first take must start fresh (sentence start or after a pause), not mid-phrase
                if i > 0 and toks_all[i - 1] == toks_all[j - 1]:
                    continue      # an exact repeat seen one word late ("this is, this is"): the repeat rules handle it
                stop = re.search(r"[,.!?;:-]$", words[j - 1]["word"].strip()) or words[j]["start"] - words[j - 1]["end"] >= 0.25
                if not stop:
                    continue      # no comma or pause after the first take: probably one flowing sentence
                txt = " ".join(w["word"].strip() for w in words[i:j])
                todo.append((i, j - 1, "abandoned start", 0.85,
                             f"short restart: '{txt}' then starts again with '{words[j]['word'].strip()}'"))
                _taken.update(range(i, j))
                break
    flags = []
    if intent:
        t2, flags = intent_cuts(words, base, model, isl_of, islands)
        for t in t2:
            a, b = t[0], t[1]
            dup = (a + 1 < len(words) and toks_all[a] == toks_all[a + 1]) or (a > 0 and toks_all[a] == toks_all[a - 1])
            if a == b and toks_all[a] not in FILLER_WORDS and not dup:
                # 2026-12-17: single words the AI called abandoned starts were real words ("Come to settings",
                # "Oh, nice", "the calories"), often because Whisper dropped the word next to them.
                if BOLD or AI_OWNS:
                    flags.append({"first_word": a, "last_word": b, "confidence": 0.5,
                                  "note": f"Cut, check: a single word ({t[4][:80]})"})
                else:
                    flags.append({"first_word": a, "last_word": b, "confidence": 0.5,
                                  "note": f"single word, kept (the AI would cut it: {t[4][:80]})"})
                    continue
            todo.append(t)
    elif use_llm and words:
        # Two passes, cut only what both agree on (fixed seeds: same result every run).
        c1, flags = llm_cuts(words, base, model, seed=1, temperature=0.0, isl_of=isl_of, islands=islands)
        c2, f2 = llm_cuts(words, base, model, seed=7, temperature=0.4, isl_of=isl_of, islands=islands)
        ov = lambda x, y: min(x["last_word"], y["last_word"]) - max(x["first_word"], y["first_word"]) + 1
        size = lambda x: x["last_word"] - x["first_word"] + 1
        cuts = []
        for c in c1:
            if any(ov(c, d) >= 0.5 * max(size(c), size(d)) for d in c2):
                cuts.append(c)
            else:
                flags.append({**c, "confidence": 0.5, "note": c.get("note", "") + " (AI unsure: only one of two passes cut it, kept)"})
        for d in c2:
            if not any(ov(c, d) >= 0.5 * max(size(c), size(d)) for c in c1):
                flags.append({**d, "confidence": 0.5, "note": d.get("note", "") + " (AI unsure: only one of two passes cut it, kept)"})
        toks = [_tok(w) for w in words]
        for c in cuts:
            a0, b0 = c["first_word"], c["last_word"]
            # Keep the LAST take: a cut covering a phrase and its repeat ends before the repeat ...
            for k in (4, 3, 2):
                g = toks[a0:a0 + k]
                js = [j for j in range(a0 + k, b0 + 1) if toks[j:j + k] == g and all(g)]
                if js:
                    b0 = js[-1] - 1; c["note"] = c.get("note", "") + " (trimmed to keep the last take)"; break
            # ... and a cut of the later copy moves to the earlier copy.
            L = b0 - a0 + 1
            if c.get("reason") in ("restart", "repeat", "false-start") and L >= 2 and a0 - L >= 0:
                if sum(x == y for x, y in zip(toks[a0 - L:a0], toks[a0:b0 + 1])) >= 0.8 * L:
                    a0, b0 = a0 - L, a0 - 1; c["note"] = c.get("note", "") + " (moved to the earlier take)"
            c["first_word"], c["last_word"] = a0, b0
            if any(i in protect for i in range(a0, b0 + 1)):
                flags.append({**c, "note": c.get("note", "") + " (would remove the take a repeat keeps, kept)"}); continue
            if c.get("reason") in FLAG_ONLY:
                flags.append({**c, "note": c.get("note", "") + " (redundancy: flagged, kept)"}); continue
            todo.append((a0, b0, c.get("reason", "llm-cut"), c.get("confidence"), c.get("note", "")))
    # Merge overlapping/adjacent word ranges so each removal gets one clean pair of cut points.
    todo.sort()
    merged = []
    for t in todo:
        if merged and t[0] <= merged[-1][1] + 1:
            m = merged[-1]
            merged[-1] = (m[0], max(m[1], t[1]), m[2] if m[2] == t[2] else m[2] + "+" + t[2], m[3], (m[4] + "; " + t[4]).strip("; "))
        else:
            merged.append(t)
    # ===== Post-merge invariants (audit 2026-12-18). The stutter rule cuts the first copy of an
    # immediate repeat and the AI may cut the second; merged ranges must never remove both.
    # Same for a sound effect ("pew pew"): exactly one copy survives. And a merged cut that
    # lands on a single content word is kept and flagged, unless it is doubled or filler.
    def _uncut(ranges_in, a, b):
        out = []
        for m in ranges_in:
            if m[1] < a or m[0] > b:
                out.append(m); continue
            if m[0] < a: out.append((m[0], a - 1) + tuple(m[2:]))
            if m[1] > b: out.append((b + 1, m[1]) + tuple(m[2:]))
        return out

    _SINGLE_OK = FILLER_WORDS | {"the", "a", "an", "and", "but", "or", "so", "well", "like", "yeah",
                                 "yes", "no", "oh", "okay", "ok", "right", "actually", "honestly",
                                 "basically", "literally", "just", "now", "then", "banana"}

    def _merged_invariants(ranges_in):
        ranges_in = list(ranges_in)
        while True:
            cut_set = {i for m in ranges_in for i in range(m[0], m[1] + 1)}
            restored = None
            for i in range(len(words)):
                for L in range(8, 0, -1):
                    j = i + L
                    if j + L > len(words):
                        continue
                    block = toks_all[i:j]
                    if not all(block) or block != toks_all[j:j + L]:
                        continue
                    if all(x in cut_set for x in range(i, j + L)):
                        restored = (j, j + L - 1)   # keep the last copy, exactly one survives
                        break
                if restored:
                    break
            if not restored:
                break
            a, b = restored
            ranges_in = _uncut(ranges_in, a, b)
            flags.append({"first_word": a, "last_word": b, "confidence": 0.5,
                          "note": "Cut, check: both copies of an immediate repeat were cut, so the last copy was restored"})
        kept_ranges = []
        for m in ranges_in:
            if m[0] == m[1]:
                t = toks_all[m[0]]
                doubled = (m[0] > 0 and toks_all[m[0] - 1] == t) or \
                          (m[0] + 1 < len(words) and toks_all[m[0] + 1] == t)
                if t and t not in _SINGLE_OK and not doubled:
                    flags.append({"first_word": m[0], "last_word": m[1], "confidence": 0.5,
                                  "note": f"single word, kept (merged cut would remove one content word: {m[4][:80]})"})
                    continue
            kept_ranges.append(m)
        return kept_ranges

    merged = _merged_invariants(merged)
    # Sponsor disclosure (legal, not taste): trigger on sponsor words and on "paid promotion"
    # or "paid partnership". One surviving token is not enough: a complete disclosure sentence
    # must survive whole, or the last disclosure sentence is restored whole.
    _triggers = [(i, i) for i, t in enumerate(toks_all) if t and t.startswith("sponsor")]
    _triggers += [(i, i + 1) for i in range(len(words) - 1)
                  if toks_all[i] == "paid" and toks_all[i + 1] in ("promotion", "partnership", "advertisement")]
    def _sentence_span(a, b):
        a0, b0 = a, b   # cap each side so missing punctuation cannot restore minutes of speech
        while a > 0 and a0 - a < 40 and not re.search(r"[.!?][\"')]*$", words[a - 1]["word"].strip()):
            a -= 1
        while b < len(words) - 1 and b - b0 < 40 and not re.search(r"[.!?][\"')]*$", words[b]["word"].strip()):
            b += 1
        return a, b
    _disclosures = sorted({_sentence_span(a, b) for a, b in _triggers})
    if _disclosures:
        _cut_set = {i for m in merged for i in range(m[0], m[1] + 1)}
        if not any(all(i not in _cut_set for i in range(a, b + 1)) for a, b in _disclosures):
            a, b = _disclosures[-1]
            merged = _uncut(merged, a, b)
            flags.append({"first_word": a, "last_word": b, "confidence": 0.5,
                          "note": "Kept the sponsor disclosure: no complete disclosure sentence survived "
                                  "(sponsor or paid promotion). Listen and keep one clean copy."})
    merged = _merged_invariants(merged)   # sponsor splits cannot re-create a both-copies or single-word cut
    for i0, i1, reason, conf, note in merged:
        if not remove_words(i0, i1, reason, conf, note):
            flags.append({"first_word": i0, "last_word": i1, "confidence": conf,
                          "note": f"{note} (cut too long to auto-apply, kept)"})
    removals.sort(key=lambda r: r["start"])
    _cut_spans = [(r["first_word"], r["last_word"]) for r in removals]
    _flag_spans = [(f["first_word"], f.get("last_word", f["first_word"])) for f in flags
                   if isinstance(f.get("first_word"), int)]
    def _overlaps(a, b, spans):
        return any(a <= y and x <= b for x, y in spans)
    # Audit: a repeat hint is noise where the AI already cut or flagged that span. Cut-check
    # repeat notes stay, because those explain a cut that actually happened.
    rep_flags = [f for f in rep_flags
                 if (f.get("note") or "").startswith("Cut, check")
                 or not _overlaps(f["first_word"], f.get("last_word", f["first_word"]),
                                  _cut_spans + _flag_spans)]
    flags = flags + rep_flags + joins   # tight joins join the flags once, keyed by first_word
    _seen, _deduped = set(), []
    for f in flags:
        if not isinstance(f.get("first_word"), int):
            continue
        f.setdefault("last_word", f["first_word"])
        key = (f["first_word"], f["last_word"], _note_class(f.get("note")))
        if key in _seen:
            continue
        _seen.add(key); _deduped.append(f)
    flags = _deduped
    # Drop slivers: pieces shorter than 0.12 s, or with no sound in them (left between two cuts).
    holds_set = [(i["source_time"], i["source_end"]) for i in inserts]
    ranges = [(a, b) for a, b in ranges if b - a >= 0.12 and
              (any(x < b and y > a for x, y in islands) or any(abs(a - h0) < 0.05 for h0, _ in holds_set))]
    # Audit invariant: every kept word midpoint must land inside a keep range. A kept word
    # stranded outside one (cut edge drift, sliver drop) is restored when real sound backs it,
    # and flagged either way. Words with no sound island are flagged, not restored as noise.
    _removed_ix = {i for r in removals for i in range(r["first_word"], r["last_word"] + 1)}
    def _in_keep(t):
        return any(a - 0.02 <= t <= b + 0.02 for a, b in ranges)
    _stranded = [i for i, w in enumerate(words)
                 if i not in _removed_ix and not _in_keep((w["start"] + w["end"]) / 2)]
    for grp in _group_runs(_stranded):
        a, b = grp[0], grp[-1]
        # 2026-12-19: the aligner stretches the last word before a long pause across the
        # whole pause ("the" aligned over 4.67 s on Fitpolo), so its midpoint sits in
        # silence. Restore ONLY the sound islands backing the word, clamped to island
        # edges plus pads, never to the aligner word end. Silence is never restored.
        backing = [(x, y) for x, y in islands if x < words[b]["end"] and y > words[a]["start"]]
        txt = " ".join(words[i]["word"].strip() for i in grp)[:80]
        if backing:
            for x, y in backing:
                ra = max(0.0, x - HEAD_PAD)
                rb = min(duration, y + TAIL_PAD)
                if a > 0 and (a - 1) in _removed_ix:
                    ra = max(ra, min((words[a - 1]["end"] + words[a]["start"]) / 2, y))
                ranges.append((ra, max(rb, ra + 0.05)))
            ranges.sort()
            flags.append({"first_word": a, "last_word": b, "confidence": 0.5,
                          "note": f"kept word(s) '{txt}' fell outside the keep ranges and were restored "
                                  "to the sound island only (aligner time stretched across a pause; "
                                  "the silence stays cut)"})
        else:
            flags.append({"first_word": a, "last_word": b, "confidence": 0.5,
                          "note": f"kept word(s) '{txt}' fell outside the keep ranges with no sound behind them; flagged, not restored"})
    _merged_ranges = []
    for a, b in sorted(ranges):
        if _merged_ranges and a <= _merged_ranges[-1][1] + 0.02:
            _merged_ranges[-1] = (_merged_ranges[-1][0], max(_merged_ranges[-1][1], b))
        else:
            _merged_ranges.append((a, b))
    ranges = _merged_ranges
    # Post-cut silence audit: no silence over SILENCE_AUDIT (destination-scoped) inside a keep
    # range, whatever path put it there. Banana holds are exempt (held full length,
    # audio muted, filled in assembly). Trim to island edges plus pads and flag it.
    _silences = []
    if islands:
        if islands[0][0] > SILENCE_AUDIT:
            _silences.append((0.0, islands[0][0]))
        for (x0, y0), (x1, y1) in zip(islands, islands[1:]):
            if x1 - y0 > SILENCE_AUDIT:
                _silences.append((y0, x1))
        if duration - islands[-1][1] > SILENCE_AUDIT:
            _silences.append((islands[-1][1], duration))
    def _is_hold(a, b):
        return any(a < h1 and b > h0 for h0, h1 in holds_set)
    _audited = []
    for a, b in ranges:
        pieces = [(a, b)]
        if not _is_hold(a, b):
            for s0, s1 in _silences:
                nxt = []
                for p0, p1 in pieces:
                    if s1 <= p0 or s0 >= p1:
                        nxt.append((p0, p1)); continue
                    left = (p0, min(p1, s0 + TAIL_PAD))
                    right = (max(p0, s1 - HEAD_PAD), p1)
                    kept_pieces = [q for q in (left, right) if q[1] - q[0] >= 0.12]
                    if kept_pieces:
                        nxt += kept_pieces
                        wi = min(range(len(words)), key=lambda i: abs(words[i]["end"] - s0)) if words else 0
                        flags.append({"first_word": wi, "last_word": wi, "confidence": 0.5,
                                      "note": f"silence audit: {s1 - s0:.1f}s of silence inside a keep range "
                                              f"at source {fmt(s0)} was trimmed to the sound edges"})
                    else:
                        nxt.append((p0, p1))
                pieces = nxt
        _audited += pieces
    ranges = sorted(_audited)
    # Wordless keep ranges (demo noise, handling sounds) are flagged, not silently kept.
    _kept_mids = [((w["start"] + w["end"]) / 2) for i, w in enumerate(words) if i not in _removed_ix]
    for a, b in ranges:
        if _is_hold(a, b) or any(a <= m <= b for m in _kept_mids):
            continue
        wi = min(range(len(words)), key=lambda i: abs(words[i]["start"] - a)) if words else 0
        flags.append({"first_word": wi, "last_word": wi, "confidence": 0.5,
                      "note": f"wordless keep range at source {fmt(a)}-{fmt(b)} ({b - a:.1f}s, no speech; "
                              "demo sound or dead air, check it)"})
    _seen, _deduped = set(), []
    for f in flags:
        key = (f["first_word"], f["last_word"], _note_class(f.get("note")))
        if key not in _seen:
            _seen.add(key); _deduped.append(f)
    flags = _deduped
    keep = [{"start": round(a, 2), "end": round(b, 2), "duration": round(b - a, 2)}
            for a, b in ranges]
    # Timeline position of each insert point.
    for ins in inserts:
        ins["timeline_time"] = round(sum(k["duration"] for k in keep
                                         if k["end"] <= ins["source_time"] + 0.01), 2)
    kept = round(sum(k["duration"] for k in keep), 2)
    rev_removed = {}
    for rm in removals:
        label = re.sub(r"^intent:\s*", "", rm.get("note") or rm.get("reason") or "").strip()
        for i in range(rm["first_word"], rm["last_word"] + 1):
            rev_removed[i] = label or rm.get("reason", "")
    rev_notes = {}
    for f in flags:
        if 0 <= f.get("first_word", -1) < len(words):
            rev_notes.setdefault(f["first_word"], []).append(
                (f.get("last_word", f["first_word"]), re.sub(r"^intent:\s*", "", f.get("note", ""))))
    return {"_review": {"words": [w["word"].strip() for w in words], "starts": [round(w["start"], 2) for w in words],
                        "ends": [round(w["end"], 2) for w in words],
                        "removed": rev_removed, "notes": rev_notes},
            "source_file": transcript["source_file"], "duration_seconds": duration,
            "kept_seconds": kept, "removed_seconds": round(duration - kept, 2),
            "profile": profile, "keep_ranges": keep, "removals": removals,
            "broll_inserts": inserts,
            "flags": [{"words": " ".join(words[i]["word"] for i in
                                         range(f["first_word"],
                                               min(f.get("last_word", f["first_word"]),
                                                   len(words) - 1) + 1)),
                       "start": round(words[f["first_word"]]["start"], 2),
                       "note": f.get("note", ""), "confidence": f.get("confidence")}
                      for f in flags if 0 <= f["first_word"] < len(words)]}


def clean(text):
    return text.replace("\u2014", ",").replace("\u2013", "-")


REVIEW_NAME = "Cut Review.md"


def _sentences(words, starts=None, ends=None):
    """Sentences by punctuation. Whisper sometimes drops punctuation for minutes, so also break at a pause
    (0.6 s or more after 8+ words) and never let a block run past 30 words (at a comma when possible)."""
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(i)
        nxt_gap = (starts[i + 1] - ends[i]) if (starts and ends and i + 1 < len(words)) else 0
        if (re.search(r"[.!?][\"')]*$", w) or (len(cur) >= 8 and nxt_gap >= 0.6)
                or (len(cur) >= 22 and w.endswith(",")) or len(cur) >= 30):
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return out


def _runs(ix):
    g = []
    for i in ix:
        if g and i == g[-1][-1] + 1: g[-1].append(i)
        else: g.append([i])
    return g


def _plain(t):
    return " ".join(re.sub(r"~~", "", t).split()[:12]).lower()


def _old_feedback(path):
    """McKay's lines from the previous review, so a re-run keeps them. Keys: a paragraph's first 12 words (script
    format, 2026-12-17) or a whole sentence (older sentence-by-sentence format)."""
    fb, key = {}, None
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return fb
    for i, line in enumerate(lines):
        if line.startswith("Original: "):
            key = line[10:].strip()
        elif re.match(r"^`\d", line) and i + 1 < len(lines):
            key = _plain(lines[i + 1])
        elif line.startswith("McKay:") and key is not None:
            t = line[6:].strip()
            if t:
                fb[key] = t
            key = None
    return fb


def cut_paragraphs(items):
    """Same rule as Cutroom's Review page: new paragraph at a new file, after a 0.9 s pause once it has 25+ words,
    or at 70 words."""
    para, n, words, prev = [], -1, 0, None
    for it in items:
        w = len(it["original"].split())
        gap = it["start"] - prev["end"] if prev and prev["file"] == it["file"] else 99
        if prev is None or prev["file"] != it["file"] or (gap >= 0.9 and words >= 25) or words + w > 70:
            n += 1; words = 0
        para.append(n); words += w; prev = it
    return para


def write_review(project, results, model):
    """Cut Review.md in the project folder: the A-roll as a script, paragraph by paragraph (McKay 2026-12-17: "like
    reading a book"), cut words ~~struck through~~, each cut's reason under the paragraph, and a McKay: line."""
    out = project / REVIEW_NAME
    fb = _old_feedback(out) if out.is_file() else {}
    if out.is_file():
        hist = project / "_ai" / "cut-review-history"; hist.mkdir(parents=True, exist_ok=True)
        (hist / f"Cut Review {time.strftime('%Y%m%d-%H%M%S')}.md").write_text(out.read_text(encoding="utf-8"), encoding="utf-8")
    items, heads = [], {}
    for r in results:
        rv = r.get("_review")
        if not rv:
            continue
        words, starts, removed, notes = rv["words"], rv["starts"], rv["removed"], rv["notes"]
        ends = rv.get("ends") or starts
        heads[r["source_file"]] = (f"{len(words)} words, {sum(1 for i in range(len(words)) if i in removed)} cut. "
                                   f"{fmt(r['duration_seconds'])} becomes {fmt(r['kept_seconds'])}.")
        for sent in _sentences(words, starts, rv.get("ends")):
            kept = [i for i in sent if i not in removed]
            struck, run = [], []
            for i in sent + [None]:
                if i is not None and i in removed:
                    run.append(words[i]); continue
                if run:
                    struck.append("~~" + " ".join(run) + "~~"); run = []
                if i is not None:
                    struck.append(words[i])
            items.append({"key": f"{r['source_file']}@{starts[sent[0]]:.2f}", "file": r["source_file"],
                          "start": starts[sent[0]], "end": ends[sent[-1]], "original": " ".join(words[i] for i in sent),
                          "edited": " ".join(words[i] for i in kept), "struck": " ".join(struck),
                          "removed": [{"words": " ".join(words[i] for i in run), "start": starts[run[0]], "end": ends[run[-1]],
                                       "reason": removed.get(run[0]) or ""} for run in _runs([i for i in sent if i in removed])],
                          # Audit: Cut check (already cut, verify it) is labelled separately from
                          # hints (kept), and a note on cut words is never labelled kept.
                          "notes": [("Cut check: " if note.startswith("Cut, check") else
                                     "AI note (cut): " if any(x in removed for x in range(i, last + 1)) else
                                     "Hint (kept): " if _note_class(note) == "repeat-hint" else
                                     "AI note (kept): ")
                                    + f"\"{' '.join(words[i:last + 1])[:80]}\" "
                                    + re.sub(r"^Cut, check:\s*", "", note)
                                    for i in sent for last, note in notes.get(i, []) if note],
                          "words": [[starts[i], ends[i], i not in removed] for i in sent]})
    paras = cut_paragraphs(items)
    for it, n in zip(items, paras):
        it["para"] = n
    md = ["# Cut review", "",
          f"Made {time.strftime('%Y-%m-%d %H:%M')} by the local AI ({model}), one pass, no self-check.",
          "Your A-roll as a script. Words the AI cut are ~~struck through~~; under each paragraph is the AI's reason for",
          "each cut. Write your correction on the **McKay:** line (\"keep 'Pico'\", \"cut the first 'you can use'\").",
          "Your lines are kept when the cut list runs again. Pauses and breaths are cut by rule and not shown.",
          "Cut check lines are already cut, verify them. Hint lines are kept, cut them yourself if you agree.",
          "Easier: Cutroom > Review & learn > A-roll cuts shows the same script with play buttons.", ""]
    cur_file = None
    for n in sorted(set(paras)):
        group = [it for it in items if it["para"] == n]
        if group[0]["file"] != cur_file:
            cur_file = group[0]["file"]
            md += [f"## {cur_file}", "", heads.get(cur_file, ""), ""]
        text = " ".join(it["struck"] for it in group)
        md += [f"`{fmt(group[0]['start'])}`  ", text + "  "]
        for it in group:
            md += [f"- ~~{p['words']}~~: {p['reason'] or 'no reason given'}  " for p in it["removed"]]
            md += [f"- {x}  " for x in it["notes"]]   # each note carries its own label (Cut check, Hint, kept or cut)
        old = fb.get(_plain(text)) or " / ".join(fb[it["original"]] for it in group if it["original"] in fb)
        md += [f"McKay: {old}", ""]
    out.write_text(clean("\n".join(md)) + "\n", encoding="utf-8")
    (project / "_ai").mkdir(exist_ok=True)   # the same review as data, for Cutroom's Review page and learn tests
    (project / "_ai" / "cut-review.json").write_text(json.dumps({"made": time.strftime("%Y-%m-%d %H:%M:%S"), "model": model,
                                                                 "items": items}, indent=1), encoding="utf-8")
    return out


def write_outputs(project, results, model):
    ai = project / "_ai"
    ai.mkdir(exist_ok=True)
    try:
        print(f"Wrote {write_review(project, results, model).name} (the A-roll as a script, cuts struck through, with the AI's reasons)")
    except Exception as e:
        print(f"Cut review not written: {e!r}")
    results = [{k: v for k, v in r.items() if k != "_review"} for r in results]
    total_src = sum(r["duration_seconds"] for r in results)
    total_kept = sum(r["kept_seconds"] for r in results)
    doc = {"project": str(project), "source_root": str(source_root(project)), "version": version_number(project),
           "generated_at": datetime.now().isoformat(timespec="seconds"),
           "model": model, "prompt_version": PROMPT_VERSION,
           "total_source_seconds": round(total_src, 2),
           "total_kept_seconds": round(total_kept, 2),
           "files": results}
    if any(r.get("cut_mode") == "audio-level" for r in results):
        doc["cut_mode"] = "audio-level"
        doc["cut_settings"] = next(r["cut_settings"] for r in results
                                   if r.get("cut_mode") == "audio-level")
        doc["cut_settings_source"] = AUDIO_CUT_SOURCE
    (ai / "cut-list.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    # Removal report: every removed whole clip with its evidence, one file.
    try:
        lines = ["# Cut removals", "",
                 "Whole audio-level clips removed, with the rule and evidence for each. "
                 "Boundaries were never split or moved; uncertain clips were kept.", ""]
        for r in results:
            lines += [f"## {r['source_file']}", ""]
            if r.get("audio_base"):
                lines += [f"Base: {r['audio_base']['clips']} clips, "
                          f"{fmt(r['audio_base']['seconds'])}. "
                          f"Settings: {json.dumps(r.get('cut_settings') or {})} "
                          f"({AUDIO_CUT_SOURCE}).", ""]
            lines += ["| Clip | Source start | Source end | Seconds | Rule | Source | Text |",
                      "| --- | --- | --- | --- | --- | --- | --- |"]
            for rem in r["removals"]:
                txt = (rem.get("text") or rem.get("words") or "").replace("|", "/") or "(no speech)"
                lines.append(f"| {rem.get('clip_index', '')} | {rem['start']:.3f} | {rem['end']:.3f} "
                             f"| {rem['end'] - rem['start']:.3f} | {rem.get('rule') or rem['reason']} "
                             f"| {rem.get('source', '')} | {txt} |")
            lines.append("")
        (ai / "cut-removals.md").write_text(clean("\n".join(lines)), encoding="utf-8")
    except Exception as e:
        print(f"Removal report not written: {e!r}")

    md = ["# Cut list", "",
          f"Source {fmt(total_src)}, kept {fmt(total_kept)}, "
          f"removed {fmt(total_src - total_kept)} "
          f"({(total_src - total_kept) / total_src * 100:.0f} percent).", ""]
    for r in results:
        md += [f"## {r['source_file']}", "",
               f"{fmt(r['duration_seconds'])} to {fmt(r['kept_seconds'])}, "
               f"{len(r['keep_ranges'])} keep ranges, {len(r['removals'])} removals.", "",
               "### Removals", ""]
        for rem in r["removals"]:
            md.append(f"- {fmt(rem['start'])}-{fmt(rem['end'])} "
                      f"[{rem['reason']}, conf {rem['confidence']}] "
                      f"\"{rem['words'][:120]}\" {rem.get('note', '')}")
        _cut_check = [f for f in r["flags"] if (f.get("note") or "").startswith(("Cut, check", "Tight join"))]
        _kept_flags = [f for f in r["flags"] if f not in _cut_check]
        if _cut_check:
            md += ["", "### Cut check, already cut, verify", ""]
            for f in _cut_check:
                md.append(f"- {fmt(f['start'])} \"{f['words'][:120]}\" {f['note']}")
        if _kept_flags:
            md += ["", "### Flags and hints, kept, needs a human eye", ""]
            for f in _kept_flags:
                md.append(f"- {fmt(f['start'])} \"{f['words'][:120]}\" {f['note']}")
        md.append("")
    (ai / "cut-list.md").write_text(clean("\n".join(md)), encoding="utf-8")

    h = ["# Handoff to Claude: edit this project in DaVinci Resolve", "",
         "The local AI made the obvious cuts (restarts, doubled words, stumbles, pauses). No",
         "stitched-audio self-check ran: verify_cutlist.py does not run in the default pipeline,",
         "so nothing here is verified against the audio. Your job: review, then build.",
         "Read only `cut-list.md`: the removals, the Cut check section (already cut, verify each",
         "one), and the kept flags and hints. Decide every",
         "flag (cut it, or leave it in with a yellow marker), and fix any removal that is wrong",
         "(emphasis repeats, a later sentence that corrects an earlier claim, McKay's habits from",
         "`AI-OPS/reference/claude-skills/talking-head-edit.md`). Log every change in claude-report.md.",
         "Do not re-transcribe or re-cut from scratch.", "",
         "## Inputs", "",
         "- `_ai/cut-list.json`: keep ranges per source file, in order. This is the edit.",
         "- `_ai/broll-index.json`: b-roll segments with descriptions and timestamps.",
         "- `_ai/aroll-transcript.md`: wording reference.",
         "- `_ai/product.md`: product facts you may state. Do not invent specs.", "",
         "## Execution order", "",
         "1. Create a new timeline. Do not modify any existing timeline.",
         "2. For each file below, append its keep ranges in order, contiguous, no gaps.",
         "3. Banana sections are KEPT at full length in the keep ranges. Mute their audio "
         "(disable the A1 item), add a blue duration marker named \"Insert video\", and "
         "leave them for McKay. Then place b-roll from broll-index.json over the rest, "
         "following `AI-OPS/playbooks/resolve-execution/PLAYBOOK.md` (track standard, "
         "name tags, coverage, verification).",
         "4. Titles and pacing polish last.", "",
         "## Files and expected totals", ""]
    for r in results:
        h.append(f"- {r['source_file']}: append {len(r['keep_ranges'])} ranges, "
                 f"expected {fmt(r['kept_seconds'])} from {fmt(r['duration_seconds'])} source.")
        for ins in r["broll_inserts"]:
            h.append(f"  - Banana hold at timeline {fmt(ins['timeline_time'])}, "
                     f"{ins['hold_seconds']}s (source {fmt(ins['source_time'])}): mute, blue marker.")
    h += ["", f"Expected total runtime: about {fmt(total_kept)}.", "",
          "## Rules that override your defaults", "",
          "- Pauses of 0.30 s or more are already removed; cut boundaries are snapped to "
          "the audio. Do not add pauses back. Do not duck breaths.",
          "- No gaps in the timeline, ever.",
          "- Changes to the cut list come from the review above, and every one is logged.",
          "- Flags left in get a yellow marker with the reason.", "",
          "## Verify before reporting done", "",
          "- Timeline is contiguous, clip count matches keep range count.",
          f"- Runtime is within 5 seconds of {fmt(total_kept)}.",
          "- Every banana hold is muted with a blue marker.",
          "- Render the timeline audio and count pauses of 0.4 s or more (target 0).",
          "- Audio levels consistent, no clipped word starts or ends.", "",
          "## Stop conditions", "",
          "- A source file is missing, or a keep range falls outside the file: stop and report.",
          "- Anything contradicts product.md: stop and report.", "",
          "## Report back", "",
          "Write `_ai/claude-report.md`: clips placed, b-roll chosen per insert point, "
          "any pacing trims with timestamps, anything that needs McKay's eye.", ""]
    (ai / "handoff-to-claude.md").write_text(clean("\n".join(h)), encoding="utf-8")
    return doc


def _ranges_union(keep, a, b):
    rs = sorted([(k["start"], k["end"]) for k in keep] + [(a, b)])
    out = []
    for x, y in rs:
        if out and x <= out[-1][1] + 0.01:
            out[-1] = (out[-1][0], max(out[-1][1], y))
        else:
            out.append((x, y))
    return out


def final_edges(project):
    """Last step: put every keep edge on real silence. (No self-check is implied or run here.)
    Audio-level cut lists are left alone: their clip boundaries never move."""
    p = project / "_ai" / "cut-list.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    if doc.get("cut_mode") == "audio-level":
        print("final_edges: audio-level cut list, boundaries left exactly as detected.")
        return 0
    moved = 0
    for entry in doc["files"]:
        db = load_energy(project, entry["source_file"])
        if db is None:
            continue
        old = [(k["start"], k["end"]) for k in entry["keep_ranges"]]
        holds = [(i["source_time"], i["source_end"]) for i in entry.get("broll_inserts", [])]
        entry["keep_ranges_before_edges"] = entry["keep_ranges"]
        ap = project / "_ai" / "aligned" / (Path(entry["source_file"]).stem + ".json")
        aw = json.loads(ap.read_text(encoding="utf-8"))["words"] if ap.is_file() else None
        new = refine_edges(old, db, holds, load_vad(project, entry["source_file"]), aw)
        moved += sum((abs(a - c) > 0.005) + (abs(b - d) > 0.005) for (a, b), (c, d) in zip(old, new))
        entry["keep_ranges"] = [{"start": round(x, 2), "end": round(y, 2), "duration": round(y - x, 2)} for x, y in new]
        entry["kept_seconds"] = round(sum(k["duration"] for k in entry["keep_ranges"]), 2)
    p.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return moved


def edit_keep(project, source_file, a, b, mode, why, by="McKay"):
    """Add (mode='keep') or remove (mode='cut') a source range in cut-list.json without re-cutting.
    Logged in the entry's mckay_edits and appended to cut-list.md. Returns a short summary."""
    project = Path(project)
    p = project / "_ai" / "cut-list.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    entry = next((f for f in doc["files"] if f["source_file"] == source_file or Path(f["source_file"]).name == Path(source_file).name), None)
    if not entry:
        return f"no such file in the cut list: {source_file}"
    if mode == "keep":
        rs = _ranges_union(entry["keep_ranges"], a, b)
    else:
        rs = sorted(subtract([(k["start"], k["end"]) for k in entry["keep_ranges"]], a, b))
    entry["keep_ranges"] = [{"start": round(x, 2), "end": round(y, 2), "duration": round(y - x, 2)} for x, y in rs if y - x > 0.05]
    entry["kept_seconds"] = round(sum(k["duration"] for k in entry["keep_ranges"]), 2)
    entry["removed_seconds"] = round(entry["duration_seconds"] - entry["kept_seconds"], 2)
    entry.setdefault("mckay_edits", []).append({"mode": mode, "start": round(a, 2), "end": round(b, 2), "why": why, "by": by,
                                                 "time": datetime.now().isoformat(timespec="seconds")})
    doc["total_kept_seconds"] = round(sum(f["kept_seconds"] for f in doc["files"]), 2)
    p.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    with open(project / "_ai" / "cut-list.md", "a", encoding="utf-8") as fh:
        fh.write(f"\n- {by}: {mode} {entry['source_file']} {fmt(a)}-{fmt(b)} ({why})\n")
    return f"{mode} {Path(entry['source_file']).name} {fmt(a)}-{fmt(b)}"


def apply_plan_rules(project):
    """Apply never_cut / always_cut quotes from _ai/project-plan.json to the cut list."""
    project = Path(project)
    pp = project / "_ai" / "project-plan.json"
    if not pp.is_file():
        return "no project plan"
    plan = json.loads(pp.read_text(encoding="utf-8"))
    norm = lambda t: re.sub(r"[^a-z0-9 ]", "", t.lower()).split()
    done = []
    for key, mode in (("never_cut", "keep"), ("always_cut", "cut")):
        for r in plan.get(key, []):
            tj = next(iter((project / "_ai" / "transcripts").rglob(Path(r["file"]).stem + ".json")), None)
            if not tj:
                continue
            w = json.loads(tj.read_text(encoding="utf-8"))["words"]
            toks = [(norm(x["word"]) or [""])[0] for x in w]
            q = norm(r["quote"])
            hit = next((i for i in range(len(toks) - len(q) + 1) if q and toks[i:i + len(q)] == q), None)
            if hit is None:
                done.append(f"quote not found in {r['file']}: {r['quote'][:50]}")
                continue
            a, b = w[hit]["start"], w[hit + len(q) - 1]["end"]
            # Audio-level lists: plan quotes act on whole clips only, never
            # split one. never_cut restores every clip the quote touches;
            # always_cut removes clips the quote fully covers, and a quote
            # covering only part of a clip is reported, not split.
            entry = None
            try:
                doc = json.loads((project / "_ai" / "cut-list.json").read_text(encoding="utf-8"))
                entry = next((f for f in doc.get("files", [])
                              if Path(f["source_file"]).name == Path(r["file"]).name), None)
            except Exception:
                entry = None
            if entry is not None and entry.get("audio_clips"):
                q0, q1 = hit, hit + len(q) - 1
                touched = [c for c in entry["audio_clips"]
                           if c.get("first_word") is not None
                           and c["first_word"] <= q1 and c["last_word"] >= q0]
                if mode == "keep":
                    for c in touched:
                        done.append(edit_keep(project, entry["source_file"], c["start"], c["end"],
                                              "keep", f"instruction: {key} (whole clip {c['index']})", "plan"))
                else:
                    full = [c for c in touched if q0 <= c["first_word"] and c["last_word"] <= q1]
                    if full and len(full) == len(touched):
                        for c in full:
                            done.append(edit_keep(project, entry["source_file"], c["start"], c["end"],
                                                  "cut", f"instruction: {key} (whole clip {c['index']})", "plan"))
                    else:
                        done.append(f"always_cut quote covers only part of a clip in {r['file']}, "
                                    f"kept whole: {r['quote'][:50]}")
                continue
            a, b = (max(0, a - HEAD_PAD), b + TAIL_PAD) if mode == "keep" else (a - 0.03, b + 0.03)
            done.append(edit_keep(project, "A-Roll/" + r["file"], a, b, mode, f"instruction: {key}", "plan"))
    return "; ".join(done) or "no plan rules"


def apply_destination_settings(project):
    """Destination-scoped deterministic cut settings (2026-12-22).

    The podcast video was tightened by global GoTechGeek values even though
    its prompt rules said light cuts. Settings now come from the destination.
    """
    global MAX_PAUSE, SILENCE_AUDIT, BOLD, FULL_SENT, AUTO_REPEATS, DESTINATION
    global AUDIO_CUT_SETTINGS, AUDIO_CUT_SOURCE
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
        import destinations as _dest
        DESTINATION = _dest.destination_for(project)
        s = _dest.cut_settings(DESTINATION)
        if s.get("max_pause") is not None:
            MAX_PAUSE = float(s["max_pause"])
        SILENCE_AUDIT = float(s.get("silence_audit") or 0.6)
        if s.get("when_unsure"):
            BOLD = str(s["when_unsure"]) != "keep"
            FULL_SENT = "cut" if BOLD else "flag"
        AUTO_REPEATS = bool(s.get("auto_repeats", True))
        # Effective audio-level settings: project _ai/cut-settings.json
        # override when present and valid, else the destination default.
        AUDIO_CUT_SETTINGS, _defaults, _dest_name, AUDIO_CUT_SOURCE = \
            _dest.effective_audio_cut_settings(project, DESTINATION)
        if AUDIO_CUT_SOURCE != "project" and (Path(project) / "_ai" / "cut-settings.json").is_file():
            print("Project cut-settings.json was not usable; destination defaults apply.")
    except Exception as e:  # noqa: BLE001
        print(f"Destination cut settings not read ({e}); using defaults")
    print(f"Destination: {DESTINATION}. Cut settings: max_pause={MAX_PAUSE}s, "
          f"silence_audit={SILENCE_AUDIT}s, when_unsure={'cut' if BOLD else 'keep'}, "
          f"auto_repeats={AUTO_REPEATS}")
    print(f"Audio cut settings ({AUDIO_CUT_SOURCE}): "
          f"threshold_db={AUDIO_CUT_SETTINGS['threshold_db']}, "
          f"min_silence_s={AUDIO_CUT_SETTINGS['min_silence_s']}, "
          f"pad_before_s={AUDIO_CUT_SETTINGS['pad_before_s']}, "
          f"pad_after_s={AUDIO_CUT_SETTINGS['pad_after_s']}")

def section_guard(project, doc):
    """Flag major sections mostly cut (2026-12-22).

    Sections come from project-plan.json when it has timed sections, else
    Publishing Info chapters. A section under 50 percent kept is flagged in
    cut-list.json and _ai/section-guard.json. Flag only, never restores.
    """
    sections = []
    try:
        plan = json.loads((project / "_ai" / "project-plan.json").read_text(encoding="utf-8-sig"))
        for key in ("sections", "chapters", "outline_sections"):
            for s in plan.get(key) or []:
                if isinstance(s, dict) and s.get("start") is not None:
                    sections.append({"title": str(s.get("title") or s.get("name") or "Section"),
                                     "start": float(s["start"]),
                                     "end": float(s["end"]) if s.get("end") is not None else None})
    except Exception:
        pass
    if not sections:
        try:
            text = (project / "Publishing Info.md").read_text(encoding="utf-8-sig")
            marks = []
            for line in text.splitlines():
                m = re.match(r"\s*(?:[-*]\s*)?(\d+):(\d{2})(?::(\d{2}))?\s+(.+)", line)
                if m:
                    t = int(m.group(1)) * 60 + int(m.group(2)) if m.group(3) is None else int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
                    marks.append((t, m.group(4).strip()))
            marks = sorted(set(marks))
            for i, (t, title) in enumerate(marks):
                sections.append({"title": title, "start": float(t),
                                 "end": float(marks[i + 1][0]) if i + 1 < len(marks) else None})
        except Exception:
            pass
    if not sections:
        return {"sections": [], "flagged": [], "note": "no timed sections found"}
    total = max([r.get("duration_seconds") or 0 for r in doc.get("files", [])] or [0])
    # keep ranges are per file; use the longest file (the main recording)
    main = max(doc.get("files", []), key=lambda r: r.get("duration_seconds") or 0, default={})
    keeps = []
    for k in main.get("keep_ranges", []):
        if isinstance(k, dict):
            keeps.append((float(k["start"]), float(k["end"])))
        else:
            keeps.append((float(k[0]), float(k[1])))
    out, flagged = [], []
    for s in sections:
        a, b = s["start"], s["end"] if s["end"] is not None else total
        if b <= a:
            continue
        kept = sum(max(0.0, min(b, y) - max(a, x)) for x, y in keeps)
        share = kept / (b - a)
        row = {"title": s["title"], "start": a, "end": b, "kept_share": round(share, 3)}
        out.append(row)
        if share < 0.5:
            flagged.append(row)
    guard = {"sections": out, "flagged": flagged,
             "note": "sections under 50 percent kept are flagged; nothing was restored"}
    try:
        (project / "_ai" / "section-guard.json").write_text(json.dumps(guard, indent=2), encoding="utf-8")
    except OSError:
        pass
    if flagged:
        print("SECTION GUARD: major section(s) mostly cut: " +
              "; ".join(f"{f['title']} {f['kept_share']:.0%} kept" for f in flagged))
    else:
        print(f"Section guard: {len(out)} section(s) checked, none mostly cut.")
    return guard

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--file", help="only this transcript stem, e.g. Review")
    ap.add_argument("--profile", choices=["desk", "lav"], default="desk")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--no-verify", action="store_true", help="(default now) skip the stitched-audio self-check")
    ap.add_argument("--verify", action="store_true", help="run the stitched-audio self-check (off since 2026-12-16)")
    args = ap.parse_args()
    project = Path(args.project)
    apply_destination_settings(project)
    tdir = project / "_ai" / "transcripts"
    files = sorted(tdir.rglob("*.json"), key=lambda q: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(q.relative_to(tdir)))])
    if args.file:
        files = [f for f in files if f.stem == args.file]
    if not files:
        print(f"No transcripts found in {tdir}. Run transcribe first.")
        return 1
    base = os.environ.get("AIOPS_LLM_BASE", "http://127.0.0.1:8080/v1")
    model = os.environ.get("AIOPS_LLM_MODEL", "qwen4")
    if not args.no_llm:
        try:
            urllib.request.urlopen(base.rstrip("/") + "/models", timeout=5)
        except Exception:
            manager = Path(__file__).resolve().parents[3] / "scripts" / "llm_server.py"
            print("Endpoint down, starting AI-OPS llama-server...")
            if subprocess.call([sys.executable, str(manager), "start"]) != 0:
                print("llama-server failed to start. Use --no-llm for deterministic only.")
                return 1
    results = []
    for f in files:
        started = time.time()
        transcript = json.loads(f.read_text(encoding="utf-8"))
        r = process(transcript, args.profile, not args.no_llm, base, model, project)
        results.append(r)
        print(f"{r['source_file']}: {fmt(r['duration_seconds'])} -> {fmt(r['kept_seconds'])}, "
              f"{len(r['keep_ranges'])} keep ranges, {len(r['removals'])} removals, "
              f"{len(r['flags'])} flags ({time.time() - started:.1f}s)")
    doc = write_outputs(project, results, model if not args.no_llm else "none")
    doc["destination"] = DESTINATION
    doc["section_guard"] = section_guard(project, doc)
    (project / "_ai" / "cut-list.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    print(f"Total: {fmt(doc['total_source_seconds'])} -> {fmt(doc['total_kept_seconds'])}")
    print(f"Wrote _ai/cut-list.json, _ai/cut-list.md, _ai/handoff-to-claude.md")
    if args.verify and not args.no_verify:
        if not args.no_llm:
            subprocess.call([sys.executable, str(Path(__file__).resolve().parents[3] / "scripts" / "llm_server.py"), "stop"])
        print("Running self-check (frees the LLM first so Whisper has the GPU)...")
        # Report only: the self-check never moves a cut. What it hears goes on yellow markers.
        rc = subprocess.call([sys.executable, str(Path(__file__).with_name("verify_cutlist.py")), str(project), "--report-only"])
        if rc == 0:
            print("Plan rules:", apply_plan_rules(project))
        return rc
    print("Plan rules:", apply_plan_rules(project))
    return 0


if __name__ == "__main__":
    sys.exit(main())
