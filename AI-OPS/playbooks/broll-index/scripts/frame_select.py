"""Which frames the vision AI sees (McKay 2026-12-16), shared by the b-roll index and A-roll framing.

1. Free duplicate check, no AI: each keyframe gets a tiny 64x36 color signature. A segment whose keyframe matches
   one the AI already described (whole-frame difference under DUP_MEAN and no 1/16th of the picture over
   DUP_BLOCK, 0-255 scale) reuses that answer. Thresholds come from Fitpolo: at these values every reused answer
   matched what the AI said about the frame itself on the fields that matter (product, shot type, showing product).
   Measured: the scene detection already avoids most repeats, so this skips about 5% of calls; it also makes
   answers consistent (the AI gave different face positions for frames 1.6 apart).
2. One full-size keyframe per segment, so product names, colors and labels stay readable.
3. Busy segments (motion over the step's threshold) also get a 2x2 strip of 4 moments in time order, so the AI
   can see the action (a hand demo, a product lifted to the camera) instead of guessing it from one frame.
"""
import os, subprocess
from io import BytesIO
from pathlib import Path

DUP_MEAN, DUP_BLOCK = 8.0, 16.0
FFMPEG = os.environ.get("AIOPS_FFMPEG", r"D:\AI\ffmpeg\ffmpeg.exe")
NOSHOW = 0x08000000 if os.name == "nt" else 0


def _ff():
    return FFMPEG if Path(FFMPEG).is_file() else "ffmpeg"


def signature(img_path):
    import numpy as np
    from PIL import Image
    return np.asarray(Image.open(img_path).convert("RGB").resize((64, 36), Image.BILINEAR), dtype=np.float32)


def same_picture(a, b):
    import numpy as np
    if a is None or b is None or a.shape != b.shape:
        return False
    x = np.abs(a - b).mean(axis=2)
    return float(x.mean()) < DUP_MEAN and float(x.reshape(4, 9, 4, 16).mean(axis=(1, 3)).max()) < DUP_BLOCK


class Seen:
    """Answers already given in this run, by keyframe signature."""
    def __init__(self):
        self.items = []   # (signature, answer, label)

    def find(self, sig):
        for s, ans, label in self.items:
            if same_picture(sig, s):
                return ans, label
        return None, None

    def add(self, sig, ans, label):
        if sig is not None and ans:
            self.items.append((sig, ans, label))


def make_strip(video, start, end, out_path, tile=384):
    """2x2 strip of 4 moments of the segment, left to right, top to bottom. Returns the path or None."""
    from PIL import Image
    imgs = []
    for k in range(4):
        t = start + (k + 0.5) * (end - start) / 4
        png = subprocess.run([_ff(), "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                              "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, creationflags=NOSHOW).stdout
        try:
            imgs.append(Image.open(BytesIO(png)).convert("RGB"))
        except Exception:
            return None
    w, h = imgs[0].size
    tw, th = (tile, round(tile * h / w)) if w >= h else (round(tile * w / h), tile)
    sheet = Image.new("RGB", (tw * 2 + 6, th * 2 + 6), (0, 0, 0))
    for k, im in enumerate(imgs):
        sheet.paste(im.resize((tw, th), Image.BILINEAR), ((k % 2) * (tw + 6), (k // 2) * (th + 6)))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=80)
    return out_path


STRIP_NOTE = ("\n\nYou also get a SECOND image: 4 moments of this same segment in time order (top-left, top-right, "
              "bottom-left, bottom-right). Use it only for action and activity, and for whether a product is lifted "
              "toward the camera at some point. Name products from the FIRST image.")


AROLL_STRIP_NOTE = ("\n\nYou also get a SECOND image: 4 moments of this same segment in time order (top-left, top-right, "
                    "bottom-left, bottom-right). showing_product is true only if the product is held up big and clear "
                    "in at least 3 of the 4 moments. Judge everything else from the FIRST image.")


def images_payload(text, keyframe, strip=None, note=STRIP_NOTE):
    import base64
    parts = [{"type": "text", "text": text + (note if strip else "")}]
    for p in [keyframe] + ([strip] if strip else []):
        parts.append({"type": "image_url",
                      "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(Path(p).read_bytes()).decode()}})
    return parts
