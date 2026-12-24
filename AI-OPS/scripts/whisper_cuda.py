"""Shared faster-whisper CUDA setup for Cutroom and AI-OPS.

On Windows, ctranslate2 needs the nvidia wheel DLL folders (cublas, cudnn)
registered before WhisperModel loads on CUDA, otherwise it fails with
"Library cublas64_12.dll is not found or cannot be loaded". Every
transcription path must call register_cuda_dlls() first, or use
load_whisper() / transcribe_audio() which do it here, so the paths cannot
diverge again (staging was fixed 2026-12-21, Finish was not).
"""
import glob
import os
import sys
from pathlib import Path

_HANDLES = []  # keep add_dll_directory handles alive; closing removes the dir


def register_cuda_dlls():
    roots = [Path(sys.prefix) / "Lib" / "site-packages" / "nvidia",
             Path(r"C:\claude-gpu\venv\Lib\site-packages\nvidia")]
    seen = set()
    for root in roots:
        for d in sorted(glob.glob(str(root / "*" / "bin"))):
            if d in seen or not Path(d).is_dir():
                continue
            seen.add(d)
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
            if hasattr(os, "add_dll_directory"):
                try:
                    _HANDLES.append(os.add_dll_directory(d))
                except OSError:
                    pass
    return sorted(seen)


def load_whisper(model_ref, device="cuda", compute_type="float16"):
    """Load WhisperModel, registering CUDA DLLs first. Raises on failure."""
    register_cuda_dlls()
    from faster_whisper import WhisperModel
    return WhisperModel(model_ref, device=device, compute_type=compute_type)


def transcribe_audio(model_ref, audio, **kwargs):
    """Transcribe a numpy audio array, CUDA first, CPU int8 fallback.

    The cublas failure can surface at encode time, not load time, so the
    fallback wraps the whole transcription. Returns (segments_list, info).
    """
    try:
        wm = load_whisper(model_ref, device="cuda", compute_type="float16")
        segs, info = wm.transcribe(audio, **kwargs)
        return list(segs), info
    except Exception as e:
        print(f"CUDA transcription failed ({e}); falling back to CPU.", flush=True)
        wm = load_whisper(model_ref, device="cpu", compute_type="int8")
        segs, info = wm.transcribe(audio, **kwargs)
        return list(segs), info
