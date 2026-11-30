"""Crop helpers for the screen upload (the screen itself letterboxes whatever it gets)."""
from __future__ import annotations

from PIL import Image, ImageSequence


def crop_box(w: int, h: int, zoom: float = 1.0, ox: float = 0.0, oy: float = 0.0) -> tuple[int, int, int, int]:
    """Square crop of a w x h image: side = min(w, h) / zoom, centre moved by ox, oy in -1..1."""
    zoom = max(1.0, float(zoom))
    side = max(1, round(min(w, h) / zoom))
    ox, oy = max(-1.0, min(1.0, ox)), max(-1.0, min(1.0, oy))
    left = round((w - side) / 2 * (1 + ox))
    top = round((h - side) / 2 * (1 + oy))
    return left, top, left + side, top + side


def crop_image(img: Image.Image, mode: str = "fit", zoom: float = 1.0, ox: float = 0.0,
               oy: float = 0.0) -> Image.Image:
    """mode 'fit' keeps the whole image (letterboxed by the screen), 'fill' crops a square."""
    if mode == "fit":
        return img
    if mode != "fill":
        raise ValueError("mode must be fit or fill")
    return img.crop(crop_box(img.width, img.height, zoom, ox, oy))


def load_frames(path, max_frames: int = 255) -> tuple[list[Image.Image], list[int]]:
    """RGBA frames and per frame durations in ms of an image or animation (Pillow composites GIF frames)."""
    img = Image.open(path)
    frames, delays = [], []
    for fr in ImageSequence.Iterator(img):
        if len(frames) >= max_frames:
            break
        frames.append(fr.convert("RGBA"))
        delays.append(int(fr.info.get("duration", 0) or 0))
    return frames, delays
