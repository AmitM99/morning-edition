"""Photos for E Ink: download, crop, grayscale, contrast, light grain -> data URI.

Kindle Paperwhite 12th gen shows 16 gray levels, so we hand it a clean grayscale image
with a bit of punch, which also gives the 'printed newspaper photo' feel from the reference.
"""
import base64
import io
import urllib.request
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

UA = {"User-Agent": "Mozilla/5.0 (morning-edition personal reader)"}


def load(src: str) -> Image.Image | None:
    try:
        if src.startswith("http"):
            req = urllib.request.Request(src, headers=UA)
            with urllib.request.urlopen(req, timeout=15) as r:
                return Image.open(io.BytesIO(r.read()))
        return Image.open(Path(src))
    except Exception as exc:
        print(f"[images] could not load {src[:80]}: {exc}")
        return None


def newsprint(img: Image.Image, width_px: int = 1100, ratio: float = 0.62, grain: bool = True) -> Image.Image:
    img = ImageOps.exif_transpose(img).convert("L")
    img = ImageOps.fit(img, (width_px, int(width_px * ratio)), Image.LANCZOS, centering=(0.5, 0.4))
    img = ImageOps.autocontrast(img, cutoff=1)
    img = ImageEnhance.Contrast(img).enhance(1.15)
    img = img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=60, threshold=2))
    if grain:
        noise = Image.effect_noise(img.size, 10).convert("L")
        img = Image.blend(img, noise, 0.06)
    return img


def to_data_uri(src: str, **kw) -> str:
    img = load(src)
    if img is None:
        return ""
    out = io.BytesIO()
    newsprint(img, **kw).save(out, format="JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
