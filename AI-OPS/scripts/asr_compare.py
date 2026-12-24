"""Compare transcription setups on one project's A-roll (McKay 2026-12-16: "Whisper didn't catch all the words").

Usage: python asr_compare.py <project> [--files Setup,Mic Test]
A = the project's current transcript (_ai/transcripts, large-v3-turbo, normal prompt, VAD on).
B = large-v3, word-for-word prompt, gentler voice detection.
C = large-v3-turbo, word-for-word prompt, gentler voice detection (to see what the prompt alone does).
Writes _ai/asr-compare/<file>.json and asr-compare.md (word counts, time, and every stretch one version heard that
another missed, with context). Changes nothing else.
"""
import difflib, json, os, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# NVIDIA libraries from the GPU venv (cublas, cudnn), the same way aiops.py sets them up for Transcribe
_venv_nv = Path(sys.executable).resolve().parents[1] / "Lib" / "site-packages" / "nvidia"
_DLL = []
if _venv_nv.is_dir():
    for _b in _venv_nv.glob("*/bin"):
        os.environ["PATH"] = str(_b) + os.pathsep + os.environ.get("PATH", "")
        try:
            _DLL.append(os.add_dll_directory(str(_b)))   # keep the handles: closing one removes the directory
        except (OSError, AttributeError):
            pass
sys.path.insert(0, str(HERE.parent / "playbooks" / "aroll-transcript" / "scripts"))
from transcribe_aroll import decode_audio, product_prompt  # noqa: E402

VERBATIM = ("Umm, so, uh, I- I was, like, gonna show you the the, um, the setup. Okay, uh, let's see, hmm, "
            "you can, you can see it. Oh, nice. ")
VAD_GENTLE = {"threshold": 0.35, "min_speech_duration_ms": 60, "min_silence_duration_ms": 700, "speech_pad_ms": 400}


def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower())


def transcribe(model, audio, prompt):
    t0 = time.time()
    segs, _ = model.transcribe(audio, language="en", beam_size=5, temperature=0, word_timestamps=True,
                               vad_filter=True, vad_parameters=VAD_GENTLE, condition_on_previous_text=False,
                               initial_prompt=prompt)
    words = [{"word": w.word.strip(), "start": round(w.start, 2), "end": round(w.end, 2)}
             for s in segs for w in (s.words or []) if w.word.strip()]
    return words, round(time.time() - t0, 1)


def diff(a, b):
    """Stretches of words in b that a does not have: [(time, text, context in b)]."""
    ta, tb = [norm(w["word"]) for w in a], [norm(w["word"]) for w in b]
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        if op in ("insert", "replace") and j2 > j1:
            ctx = " ".join(w["word"] for w in b[max(0, j1 - 6):j2 + 6])
            had = " ".join(w["word"] for w in a[i1:i2]) if op == "replace" else ""
            out.append({"t": b[j1]["start"], "heard": " ".join(w["word"] for w in b[j1:j2]), "instead_of": had, "context": ctx})
    return out


def fmt(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def main():
    project = Path(sys.argv[1])
    files = sys.argv[sys.argv.index("--files") + 1].split(",") if "--files" in sys.argv else ["Setup", "Mic Test"]
    out_dir = project / "_ai" / "asr-compare"; out_dir.mkdir(parents=True, exist_ok=True)
    from faster_whisper import WhisperModel
    base_prompt = product_prompt(project) or ""
    prompt = VERBATIM + base_prompt
    models = {}

    def model(name):
        if name not in models:
            local = Path(r"D:\AI\LLMs\whisper") / f"faster-whisper-{name}"
            print(f"Loading {name} ({'local copy' if (local / 'model.bin').is_file() else 'downloading from Hugging Face the first time'})...", flush=True)
            models[name] = WhisperModel(str(local) if (local / "model.bin").is_file() else name, device="cuda", compute_type="float16")
        return models[name]

    md = ["# Transcription comparison", "",
          "A = current (large-v3-turbo). B = large-v3, word-for-word prompt, gentler voice detection. "
          "C = turbo with the same prompt and voice detection.", ""]
    for stem in files:
        src = next((p for p in (project / "A-Roll").glob(stem + ".*")), None)
        cur = next((project / "_ai" / "transcripts").rglob(stem + ".json"), None)
        if not src or not cur:
            print(f"skip {stem}: no file or no transcript"); continue
        a = json.loads(cur.read_text(encoding="utf-8"))["words"]
        audio, _ = decode_audio(src)
        print(f"{stem}: transcribing with large-v3...", flush=True)
        b, tb = transcribe(model("large-v3"), audio, prompt)
        print(f"{stem}: transcribing with turbo + word-for-word prompt...", flush=True)
        c, tc = transcribe(model("large-v3-turbo"), audio, prompt)
        res = {"file": stem, "words": {"A": len(a), "B": len(b), "C": len(c)}, "seconds": {"B": tb, "C": tc},
               "B_not_A": diff(a, b), "A_not_B": diff(b, a), "C_not_A": diff(a, c), "B": b, "C": c}
        (out_dir / f"{stem}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        md += [f"## {stem}", "", f"Words: A {len(a)}, B {len(b)}, C {len(c)}. Time: B {tb} s, C {tc} s.", "",
               f"### Heard by B, missed by A ({len(res['B_not_A'])})", ""]
        md += [f"- `{fmt(d['t'])}` **{d['heard']}**" + (f" (A had: {d['instead_of']})" if d["instead_of"] else "") + f" … {d['context']}"
               for d in res["B_not_A"]]
        md += ["", f"### Heard by A, missed by B ({len(res['A_not_B'])})", ""]
        md += [f"- `{fmt(d['t'])}` **{d['heard']}** … {d['context']}" for d in res["A_not_B"]]
        md += ["", f"### Heard by C (turbo + prompt), missed by A ({len(res['C_not_A'])})", ""]
        md += [f"- `{fmt(d['t'])}` **{d['heard']}** … {d['context']}" for d in res["C_not_A"][:60]]
        md.append("")
        print(f"{stem}: A {len(a)} words, B {len(b)} ({tb} s), C {len(c)} ({tc} s)", flush=True)
    (out_dir / "asr-compare.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("Wrote _ai/asr-compare/asr-compare.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
