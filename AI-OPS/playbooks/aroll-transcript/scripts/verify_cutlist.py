#!/usr/bin/env python3
"""Cut-list self-check. Report only by default; it does not move cuts.

Wiring (audit 2026-12-18, chosen option: leave unwired): this is NOT part of the normal edit
run and does not run automatically at the end of cutlist.py. cutlist.py runs it only when
--verify is passed explicitly, and aiops.py verify-cutlist runs it standalone. Nothing here
claims a self-check happened unless this script actually ran on that project.

For each source file: stitch the keep ranges, transcribe the result with faster-whisper,
and compare it with the words the cut list meant to keep.
  - Report only (default, or --report-only): possible leaked words and possibly clipped
    words become yellow "Self-check" flags in _ai/cut-list.json, with a Self-check section
    appended to _ai/cut-list.md. No keep range changes, and Cut Review.md and
    handoff-to-claude.md are not touched (write_outputs is not called, because it would
    regenerate Cut Review.md without the review data and overwrite McKay's copy).
  - --apply-cuts (explicit only): leaked fragments are removed and clipped words restored,
    snapped to the quietest 10 ms frame, then outputs are regenerated with
    cutlist.write_outputs, which does rewrite Cut Review.md and handoff-to-claude.md.
Then counts leftover pauses of 0.4 s or more (banana holds excluded).
Port of Claude's fix_leaks.py (2026-12-13 cut-point fix).

Usage: aiops.py verify-cutlist <project> [--rounds N] [--report-only | --apply-cuts]
"""
import argparse, difflib, json, os, re, subprocess, sys, time
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[3] / 'scripts'))
from whisper_cuda import register_cuda_dlls; register_cuda_dlls()
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import cutlist  # noqa: E402

SR = 16000
FF = r"D:\AI\ffmpeg\ffmpeg.exe" if Path(r"D:\AI\ffmpeg\ffmpeg.exe").is_file() else "ffmpeg"
tok = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())


def load_audio(path):
    raw = subprocess.run([FF, "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR),
                          "-f", "s16le", "-"], capture_output=True, timeout=1800).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def envelope(a):
    n = len(a) // 160
    db = 20 * np.log10(np.sqrt((a[:n * 160].reshape(n, 160) ** 2).mean(1)) + 1e-9)
    return np.convolve(db, np.ones(3) / 3, "same")


def dip(db, t, w=0.10):
    i = int(t * 100); lo, hi = max(0, i - int(w * 100)), min(len(db) - 1, i + int(w * 100))
    return (lo + int(db[lo:hi].argmin())) / 100 if hi > lo else t


def stitch(audio, keep):
    return np.concatenate([audio[int(k["start"] * SR):int(k["end"] * SR)] for k in keep]) if keep else audio[:0]


def to_source(keep, t):
    acc = 0.0
    for k in keep:
        d = k["end"] - k["start"]
        if acc - 0.02 <= t <= acc + d + 0.02:
            return k["start"] + min(max(t - acc, 0), d)
        acc += d
    return None


def subtract(keep, a, b):
    out = []
    for k in keep:
        s, e = k["start"], k["end"]
        if b <= s or a >= e:
            out.append((s, e)); continue
        if a > s + 0.05: out.append((s, a))
        if b < e - 0.05: out.append((b, e))
    return out


def rebuild(pairs):
    pairs = sorted(pairs); merged = []
    for s, e in pairs:
        if merged and s <= merged[-1][1] + 0.02:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        elif e - s > 0.12:
            merged.append((s, e))
    return [{"start": round(s, 2), "end": round(e, 2), "duration": round(e - s, 2)} for s, e in merged]


def transcribe(model, audio, prompt):
    segs, _ = model.transcribe(audio, language="en", word_timestamps=True, vad_filter=False,
                               condition_on_previous_text=False, initial_prompt=prompt)
    return [(w.word.strip(), w.start, w.end) for s in segs for w in (s.words or []) if tok(w.word)]


def check_file(entry, words, audio, model, prompt, rounds, report_only=False):
    removals = entry.get("removals", [])
    db = envelope(audio)
    keep = entry["keep_ranges"]
    holds = [(i["source_time"], i.get("source_end", i["source_time"])) for i in entry.get("broll_inserts", [])]
    inhold = lambda t: any(a - 0.05 <= t <= b + 0.05 for a, b in holds)
    log = {"removed": [], "restored": [], "rounds": 0,
           "mode": "report-only" if report_only else "apply-cuts"}
    for r in range(rounds):
        intended = [w for w in words if any(k["start"] <= (w["start"] + w["end"]) / 2 <= k["end"] for k in keep)]
        A = [(w["word"], w["start"], w["end"]) for w in intended]
        B = transcribe(model, stitch(audio, keep), prompt)
        ta, tb = [tok(x[0]) for x in A], [tok(x[0]) for x in B]
        cuts, adds = [], []
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
            if op == "insert" and 0 < j2 - j1 <= 14:
                a0 = to_source(keep, B[j1][1] - 0.03)
                b0 = to_source(keep, B[j2][1] if j2 < len(B) else B[j2 - 1][2])
                if a0 is None or b0 is None or b0 <= a0 or inhold(a0):
                    continue
                heard = {tok(x[0]) for x in B[j1:j2]}
                near = [w for w in words if a0 - 0.35 <= (w["start"] + w["end"]) / 2 <= b0 + 0.35 and tok(w["word"]) in heard]
                cut_on_purpose = lambda w: any(r["start"] - 0.05 <= (w["start"] + w["end"]) / 2 <= r["end"] + 0.05 for r in removals)
                if near and not all(cut_on_purpose(w) for w in near):
                    # A real word the edit never meant to drop (its timing put it just outside a keep range):
                    # put it back instead of cutting it.
                    ws = [w for w in near if not cut_on_purpose(w)]
                    adds.append((dip(db, ws[0]["start"] - 0.08), dip(db, ws[-1]["end"] + 0.12), " ".join(w["word"] for w in ws)))
                else:
                    cuts.append((dip(db, a0), dip(db, b0), " ".join(x[0] for x in B[j1:j2])))
            elif op == "delete" and i2 - i1 <= 4:
                # Never "restore" into something cut on purpose (that undid retake cuts).
                if any(r["start"] - 0.05 <= A[i1][1] <= r["end"] + 0.05 or r["start"] - 0.05 <= A[i2 - 1][2] <= r["end"] + 0.05
                       for r in removals):
                    continue
                adds.append((dip(db, A[i1][1] - 0.05), dip(db, A[i2 - 1][2] + 0.12), " ".join(x[0] for x in A[i1:i2])))
        if not cuts and not adds:
            break
        if report_only:
            # Never move a cut: every doubt becomes a yellow "Self-check" marker for McKay.
            def flag(a, txt, note):
                flags = entry.setdefault("flags", [])
                if not any(f.get("start") == round(a, 2) and f.get("words") == txt
                           and f.get("note") == note for f in flags):
                    flags.append({"start": round(a, 2), "words": txt, "confidence": None, "note": note})
            for a, b, txt in cuts:
                flag(a, txt, "Self-check heard words here the cut list did not mean to keep (possible leak). Listen.")
                log["removed"].append({"source": round(a, 2), "text": txt, "applied": False})
            for a, b, txt in adds:
                flag(a, txt, "Self-check could not hear these kept words (possibly clipped). Listen.")
                log["restored"].append({"source": round(a, 2), "text": txt, "applied": False})
            log["rounds"] = 1
            break
        pairs = [(k["start"], k["end"]) for k in keep]
        for a, b, txt in cuts:
            pairs = subtract([{"start": s, "end": e} for s, e in pairs], a, b)
            log["removed"].append({"source": round(a, 2), "text": txt, "applied": True})
        for a, b, txt in adds:
            pairs.append((a, b)); log["restored"].append({"source": round(a, 2), "text": txt, "applied": True})
        keep = rebuild(pairs)
        log["rounds"] = r + 1
    st = stitch(audio, keep); n = len(st) // 160
    sil = 20 * np.log10(np.sqrt((st[:n * 160].reshape(n, 160) ** 2).mean(1)) + 1e-9) < -45 if n else np.array([])
    pauses, run, t = 0, 0, 0
    # count silences >= 0.4 s outside banana holds
    for i, v in enumerate(sil):
        if v: run += 1
        else:
            if run >= 40:
                src = to_source(keep, (i - run) / 100)
                if src is None or not inhold(src): pauses += 1
            run = 0
    log["pauses_over_0_4s"] = pauses
    if report_only:
        entry["self_check"] = log
        return entry
    # same padding and pause rules as the cut list, after any words were put back
    fin = cutlist.finalize([(k["start"], k["end"]) for k in keep], words, holds, entry["duration_seconds"])
    keep = [{"start": round(x, 2), "end": round(y, 2), "duration": round(y - x, 2)} for x, y in fin]
    entry["keep_ranges"] = keep
    entry["kept_seconds"] = round(sum(k["duration"] for k in keep), 2)
    entry["removed_seconds"] = round(entry["duration_seconds"] - entry["kept_seconds"], 2)
    for ins in entry.get("broll_inserts", []):
        ins["timeline_time"] = round(sum(k["duration"] for k in keep if k["end"] <= ins["source_time"] + 0.01), 2)
    entry["self_check"] = log
    return entry


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project"); ap.add_argument("--rounds", type=int, default=2)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--report-only", action="store_true",
                      help="default: flag possible leaks/clips, move no cuts, touch no Cut Review.md")
    mode.add_argument("--apply-cuts", action="store_true",
                      help="explicit only: remove/restore words and regenerate outputs, including Cut Review.md")
    args = ap.parse_args(); project = Path(args.project); ai = project / "_ai"
    report_only = not args.apply_cuts
    try:
        doc = json.loads((ai / "cut-list.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"WARNING: self-check did not run: {ai / 'cut-list.json'} could not be read ({e}). "
              f"Run the cutlist step first. Nothing was checked.", flush=True)
        return 2
    if not doc.get("files"):
        print("WARNING: self-check did not run: cut-list.json has no files. Nothing was checked.", flush=True)
        return 2
    from faster_whisper import WhisperModel
    local = Path(r"D:\AI\LLMs\whisper\faster-whisper-large-v3-turbo")
    model = WhisperModel(str(local) if (local / "model.bin").is_file() else "large-v3-turbo",
                         device="cuda", compute_type="float16")
    try:
        from transcribe_aroll import product_prompt
        prompt = product_prompt(project)
    except Exception as e:  # noqa: BLE001
        print(f"WARNING: product prompt could not be read ({e}); self-check continues without it.", flush=True)
        prompt = None
    tdir = ai / "transcripts"
    checked, skipped = 0, []
    for entry in doc["files"]:
        t0 = time.time()
        rel = Path(entry["source_file"])
        tj = tdir / rel.relative_to("A-Roll").with_suffix(".json") if rel.parts[0] == "A-Roll" else None
        if not tj or not tj.is_file():
            cands = [p for p in tdir.rglob(rel.stem + ".json")]
            tj = cands[0] if cands else None
        if not tj:
            print(f"WARNING: self-check skipped {rel}: no transcript. That file was not checked.", flush=True)
            skipped.append(str(rel)); continue
        words = json.loads(tj.read_text(encoding="utf-8"))["words"]
        aj = project / "_ai" / "aligned" / (rel.stem + ".json")
        if aj.is_file():  # same word list and exact times the cut list used
            words = json.loads(aj.read_text(encoding="utf-8"))["words"]
        audio = load_audio(cutlist.resolve_source(project, rel))
        check_file(entry, words, audio, model, prompt, args.rounds, report_only)
        checked += 1
        sc = entry["self_check"]
        if report_only:
            print(f"{rel}: report only, no cuts moved. {sc['rounds']} round(s), "
                  f"{len(sc['removed'])} possible leak(s) flagged, "
                  f"{len(sc['restored'])} possibly clipped group(s) flagged, "
                  f"pauses>=0.4s {sc['pauses_over_0_4s']}, kept {cutlist.fmt(entry['kept_seconds'])} "
                  f"({time.time()-t0:.0f}s)")
        else:
            print(f"{rel}: {sc['rounds']} round(s), removed {len(sc['removed'])}, restored {len(sc['restored'])}, "
                  f"pauses>=0.4s {sc['pauses_over_0_4s']}, now {cutlist.fmt(entry['kept_seconds'])} ({time.time()-t0:.0f}s)")
    doc["total_kept_seconds"] = round(sum(f["kept_seconds"] for f in doc["files"]), 2)
    if report_only:
        # Only the flags/self_check in cut-list.json change. write_outputs would regenerate
        # Cut Review.md from review data this script does not have, overwriting McKay's copy.
        (ai / "cut-list.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    else:
        cutlist.write_outputs(project, doc["files"], doc.get("model", "none"))
    md = ["", "## Self-check " + ("report only (stitched audio re-transcribed and compared, no cuts moved)"
                                  if report_only else "(stitched audio re-transcribed and compared)"), ""]
    for f in doc["files"]:
        sc = f.get("self_check")
        if not sc:
            md.append(f"- {f['source_file']}: NOT checked by the self-check (see the warning in the step log).")
            continue
        if report_only:
            md.append(f"- {f['source_file']}: report only, nothing changed. {len(sc['removed'])} possible leak(s), "
                      f"{len(sc['restored'])} possibly clipped word group(s), all on yellow markers.")
        else:
            md.append(f"- {f['source_file']}: removed {len(sc['removed'])} leaked fragment(s), restored "
                      f"{len(sc['restored'])} clipped word group(s), {sc['pauses_over_0_4s']} pause(s) of 0.4 s or more left.")
        leak = "possible leak at" if report_only else "removed at"
        clip = "possibly clipped at" if report_only else "restored at"
        for x in sc["removed"][:12]: md.append(f"  - {leak} {cutlist.fmt(x['source'])}: \"{x['text'][:80]}\"")
        for x in sc["restored"][:12]: md.append(f"  - {clip} {cutlist.fmt(x['source'])}: \"{x['text'][:80]}\"")
    with open(ai / "cut-list.md", "a", encoding="utf-8") as fh:
        fh.write(cutlist.clean("\n".join(md)) + "\n")
    if report_only:
        print("Self-check report written: flags and self_check updated in _ai/cut-list.json, "
              "Self-check section appended to _ai/cut-list.md. No cuts were moved, and "
              "Cut Review.md and handoff-to-claude.md were not touched.")
    else:
        print("Self-check with --apply-cuts done. Updated cut-list.json, cut-list.md, "
              "handoff-to-claude.md and Cut Review.md.")
    if skipped:
        print(f"WARNING: self-check checked {checked} file(s) and skipped {len(skipped)} "
              f"({', '.join(skipped)}). The skipped file(s) were not checked.", flush=True)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
