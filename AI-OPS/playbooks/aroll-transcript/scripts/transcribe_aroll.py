#!/usr/bin/env python3
r"""Transcribe all A-Roll in a project folder with Silero VAD + faster-whisper.

Per-file MD and JSON in _ai/transcripts/ mirroring subfolders.
Combined _ai/aroll-transcript.md and manifest JSON regenerated each run.
Unchanged files (same hash, same model) are skipped. --force redoes everything.

Usage (shared GPU venv):
  C:\claude-gpu\venv\Scripts\python.exe transcribe_aroll.py "<project>" [--model large-v3] [--force] [--dry-run]
"""
import hashlib
import json
import os
import re
import sys
import time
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


# Shared model cache and CUDA libraries, so every AI runs this the same way.
if Path(r"D:\AI\LLMs").is_dir():
    os.environ.setdefault("HF_HOME", r"D:\AI\LLMs")
try:
    from whisper_cuda import register_cuda_dlls
    register_cuda_dlls()
except Exception:
    pass

MEDIA = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".mts", ".m2ts",
         ".wav", ".mp3", ".m4a", ".flac", ".aac", ".ogg"}
VAD_PARAMS = {"threshold": 0.5, "min_speech_duration_ms": 100,
              "min_silence_duration_ms": 300, "speech_pad_ms": 100}
# 2026-12-17 (McKay: "Whisper didn't catch all the words"): large-v3 with a word-for-word prompt and gentler voice
# detection. Tested on Fitpolo (asr_compare.py): it hears the repeats turbo smoothed over ("I have already downloaded
# I have already downloaded", "was was", "and this and this") and "can't" where turbo wrote "can". Twice as slow
# (41 s for 20 minutes). Words where Silero hears no speech are dropped (Whisper invented "We'll be right back.").
DEFAULT_MODEL = "large-v3"
SETTINGS = "verbatim-v1"
VERBATIM = ("Umm, so, uh, I- I was, like, gonna show you the the, um, the setup. Okay, uh, let's see, hmm, "
            "you can, you can see it. Oh, nice. ")
WHISPER_VAD = {"threshold": 0.35, "min_speech_duration_ms": 60, "min_silence_duration_ms": 700, "speech_pad_ms": 400}


def natural_key(path):
    return [int(t) if t.isdigit() else t.lower()
            for t in re.split(r"(\d+)", str(path))]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt_ts(seconds):
    seconds = max(0.0, float(seconds))
    m, s = divmod(seconds, 60)
    h, m = divmod(int(m), 60)
    return f"{h:02d}:{m:02d}:{s:05.2f}"


def decode_audio(path):
    """Decode first audio stream to 16 kHz mono float32. Returns (array, info)."""
    import av
    import numpy as np
    container = av.open(str(path))
    audio_streams = [s for s in container.streams if s.type == "audio"]
    if not audio_streams:
        raise ValueError("no audio stream")
    stream = audio_streams[0]
    info = {
        "audio_streams": len(audio_streams),
        "audio_codec": stream.codec_context.name,
        "audio_title": stream.metadata.get("title"),
        "duration_seconds": round(container.duration / 1e6, 3) if container.duration else None,
    }
    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
    chunks = []
    for frame in container.decode(stream):
        for out in resampler.resample(frame):
            chunks.append(out.to_ndarray().reshape(-1))
    for out in resampler.resample(None):
        chunks.append(out.to_ndarray().reshape(-1))
    container.close()
    audio = np.concatenate(chunks).astype("float32") if chunks else np.zeros(0, dtype="float32")
    return audio, info


def product_prompt(project):
    terms = []
    if True:
        for md in product_files(source_root(project)):
            first = md.read_text(encoding="utf-8", errors="ignore").splitlines()
            title = first[0].lstrip("# ").strip() if first else ""
            if title:
                terms.append(title[:120])
            for line in first[:15]:
                if "Brand:" in line:
                    terms.append(line.split("Brand:")[-1].strip("* "))
    if not terms:
        return None
    prompt = "Product review video. Product names and terms: " + "; ".join(terms)
    return prompt[:800]


def transcribe_file(path, rel, vad_model, whisper_model, model_name, prompt):
    import torch
    from silero_vad import get_speech_timestamps
    started = time.time()
    audio, info = decode_audio(path)
    speech = get_speech_timestamps(
        torch.from_numpy(audio), vad_model, sampling_rate=16000,
        return_seconds=True, **VAD_PARAMS)
    speech = [{"start": round(s["start"], 3), "end": round(s["end"], 3)} for s in speech]
    segments_iter, winfo = whisper_model.transcribe(
        audio, language="en", beam_size=5, temperature=0,
        word_timestamps=True, vad_filter=True, vad_parameters=WHISPER_VAD,
        condition_on_previous_text=False, initial_prompt=VERBATIM + (prompt or ""))
    segments, words = [], []
    for seg in segments_iter:
        seg_words = [{"word": w.word.strip(), "start": round(w.start, 3),
                      "end": round(w.end, 3), "confidence": round(w.probability, 3)}
                     for w in (seg.words or []) if w.word.strip()]
        words.extend(seg_words)
        segments.append({"start": round(seg.start, 3), "end": round(seg.end, 3),
                         "text": seg.text.strip(),
                         "no_speech_prob": round(seg.no_speech_prob, 3)})
    # Hallucination guard: drop words where the voice detector heard no speech at all.
    heard = lambda w: any(sp["start"] - 0.35 <= (w["start"] + w["end"]) / 2 <= sp["end"] + 0.35 for sp in speech)
    dropped = [w for w in words if not heard(w)]
    if speech and dropped:
        words = [w for w in words if heard(w)]
    duration = info["duration_seconds"] or (len(audio) / 16000)
    silences, cursor = [], 0.0
    for s in speech:
        if s["start"] - cursor > 0.05:
            silences.append({"start": round(cursor, 3), "end": s["start"]})
        cursor = max(cursor, s["end"])
    if duration - cursor > 0.05:
        silences.append({"start": round(cursor, 3), "end": round(duration, 3)})
    bananas = [w for w in words if w["word"].lower().strip(".,!?") == "banana"]
    return {
        "source_file": str(rel).replace("\\", "/"),
        "sha256": sha256(path),
        "duration_seconds": round(duration, 3),
        "audio": info,
        "models": {"vad": "silero-vad onnx", "vad_params": VAD_PARAMS,
                   "whisper": model_name, "language": winfo.language, "settings": SETTINGS},
        "dropped_no_speech": [w["word"] for w in dropped] if speech else [],
        "transcribed_at": datetime.now().isoformat(timespec="seconds"),
        "processing_seconds": round(time.time() - started, 1),
        "speech_segments": speech,
        "silences": silences,
        "segments": segments,
        "words": words,
        "stats": {"words": len(words), "speech_seconds": round(sum(s["end"]-s["start"] for s in speech), 1),
                  "banana_markers": len(bananas)},
    }


def render_md(data):
    lines = [f"# Transcript: {data['source_file']}", "",
             f"Duration {fmt_ts(data['duration_seconds'])}. "
             f"{data['stats']['words']} words. "
             f"Speech {data['stats']['speech_seconds']}s. "
             f"Banana markers: {data['stats']['banana_markers']}. "
             f"Model: {data['models']['whisper']} plus Silero VAD.", ""]
    prev_end = 0.0
    for seg in data["segments"]:
        gap = seg["start"] - prev_end
        if gap >= 1.0:
            lines.append(f"[{fmt_ts(prev_end)} silence {gap:.1f}s]")
            lines.append("")
        text = seg["text"]
        if "banana" in text.lower():
            text += "  <-- banana marker"
        lines.append(f"[{fmt_ts(seg['start'])}] {text}")
        lines.append("")
        prev_end = seg["end"]
    return "\n".join(lines)


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    model_name = DEFAULT_MODEL
    if "--model" in argv:
        model_name = argv[argv.index("--model") + 1]
        args = [a for a in args if a != model_name]
    force = "--force" in argv
    dry_run = "--dry-run" in argv
    if len(args) != 1:
        print(__doc__)
        return 1
    project = Path(args[0])   # work root; A-Roll source footage is at the source root
    source = source_root(project)
    aroll = source / "A-Roll"
    if not aroll.is_dir():
        print(f"No A-Roll folder: {aroll}")
        return 1
    files = sorted((p for p in aroll.rglob("*") if p.is_file() and p.suffix.lower() in MEDIA),
                   key=lambda p: natural_key(p.relative_to(aroll)))
    print(f"Project (work root): {project}; source root: {source}; version {version_number(project)}")
    print(f"A-Roll files: {len(files)}. Model: {model_name}. Mode: {'DRY-RUN' if dry_run else 'RUN'}")
    transcripts_dir = project / "_ai" / "transcripts"
    todo, skipped = [], []
    for path in files:
        rel = path.relative_to(source)
        out_json = transcripts_dir / rel.relative_to("A-Roll").with_suffix(".json")
        if out_json.is_file() and not force:
            try:
                existing = json.loads(out_json.read_text(encoding="utf-8"))
                m = existing.get("models", {})
                if existing.get("sha256") == sha256(path) and m.get("whisper") == model_name and m.get("settings") == SETTINGS:
                    skipped.append(rel)
                    print(f"Skip, already transcribed: {rel}")
                    continue
            except Exception:
                pass
        todo.append((path, rel, out_json))
        print(f"Queue: {rel}")
    if dry_run:
        print(f"Dry-run: {len(todo)} to transcribe, {len(skipped)} skipped.")
        return 0

    results, failures = [], []
    if todo:
        print("Loading Silero VAD and Whisper model...")
        load_started = time.time()
        from silero_vad import load_silero_vad
        from faster_whisper import WhisperModel
        vad_model = load_silero_vad(onnx=True)
        local_model = Path(r"D:\AI\LLMs\whisper") / f"faster-whisper-{model_name}"
        model_ref = str(local_model) if (local_model / "model.bin").is_file() else model_name
        print(f"Whisper model source: {model_ref}")
        whisper_model = WhisperModel(model_ref, device="cuda", compute_type="float16")
        print(f"Models loaded in {time.time() - load_started:.1f}s.")
        prompt = product_prompt(project)
        if prompt:
            print(f"Initial prompt: {prompt[:160]}")
        for i, (path, rel, out_json) in enumerate(todo, 1):
            print(f"[{i}/{len(todo)}] Transcribing {rel} ...", flush=True)
            try:
                data = transcribe_file(path, rel, vad_model, whisper_model, model_name, prompt)
            except Exception as exc:
                failures.append({"file": str(rel), "error": str(exc)})
                print(f"  FAILED: {exc}")
                continue
            out_json.parent.mkdir(parents=True, exist_ok=True)
            out_json.write_text(json.dumps(data, indent=2), encoding="utf-8")
            out_json.with_suffix(".md").write_text(render_md(data), encoding="utf-8")
            results.append(data)
            print(f"  Done in {data['processing_seconds']}s: {data['stats']['words']} words, "
                  f"speech {data['stats']['speech_seconds']}s of {data['duration_seconds']}s, "
                  f"banana markers {data['stats']['banana_markers']}")

    # Regenerate combined transcript from every per-file JSON present.
    all_data = []
    for path in files:
        rel = path.relative_to(source)
        out_json = transcripts_dir / rel.relative_to("A-Roll").with_suffix(".json")
        if out_json.is_file():
            all_data.append(json.loads(out_json.read_text(encoding="utf-8")))
    ai_dir = project / "_ai"
    ai_dir.mkdir(exist_ok=True)
    combined = ["# A-roll transcript (combined)", "",
                f"Generated {datetime.now().isoformat(timespec='seconds')}. "
                f"{len(all_data)} file(s). Per-file detail in `transcripts/`.", ""]
    for data in all_data:
        combined.append(render_md(data))
        combined.append("---")
        combined.append("")
    (ai_dir / "aroll-transcript.md").write_text("\n".join(combined), encoding="utf-8")
    manifest = {"project": str(project), "source_root": str(source), "version": version_number(project), "model": model_name,
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "files": [{"source_file": d["source_file"], "duration_seconds": d["duration_seconds"],
                           "words": d["stats"]["words"], "banana_markers": d["stats"]["banana_markers"]}
                          for d in all_data],
                "failures": failures}
    (ai_dir / "aroll-transcript.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Combined transcript: {ai_dir / 'aroll-transcript.md'} ({len(all_data)} files)")
    print(f"Transcribed {len(results)}, skipped {len(skipped)}, failed {len(failures)}.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
