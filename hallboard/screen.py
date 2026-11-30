"""128x128 TFT screen of the TK75 V5: image and animation upload, erase.

Follows rea/specs/screen_sync.md section 1. The conversion reproduces the vendor app:

* letterbox (aspect fit, centered) onto a black 128x128 canvas, alpha composited onto black
* bounding box of all non-black pixels, right and bottom exclusive
* only that rectangle is sent, column major (x outer, y inner), RGB565 big endian
* animation: one handshake for all frames, the bounding box is the union over all frames

Packets go through `kb.t.send` / `kb.t.query`, so a fake transport works for tests.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

import numpy as np
from PIL import Image, ImageSequence

from .protocol import checksum

SCREEN_W = SCREEN_H = 128
CHUNK = 56
LAYERS = 5                       # still image slots 0..4
MEMORY_BYTES = 7 * 1024 * 1024   # default memorySize 7 MiB
USED_MEMORY = 4096
FRAME_MEMORY = (SCREEN_W * SCREEN_H * 2 // 4096 + 1) * 4096                          # 36864
MAX_GIF_FRAMES = min(255, (MEMORY_BYTES - USED_MEMORY) // FRAME_MEMORY - LAYERS)    # 194
MIN_GIF_FRAMES = 2
MAX_FRAME_DELAY = 255            # one byte on the wire, unit inferred ms
DEFAULT_FRAME_DELAY = 50
ZERO_DELAY_FALLBACK = 60         # import dialog value when the GIF average is 0

CMD_HANDSHAKE = 165   # GET_TFT_DATA, mode "16"
CMD_DATA = 37         # SET_TFT_DATA, mode "16"
CMD_ERASE = 172       # SET_FLASH_ERASE
ERASE_OK = [CMD_ERASE, 0xAA, 0xAA, 0x55, 0x55]
ERASE_DONE = [44, 0, 0]
HANDSHAKE_RETRIES = 10

Progress = Callable[[float], None]
InputReader = Callable[[float], "list[int] | None"]


def js_round(x: float) -> int:
    """Math.round: halves go up."""
    return math.floor(x + 0.5)


@dataclass(frozen=True)
class BBox:
    left: int = 0
    top: int = 0
    right: int = 0    # exclusive
    bottom: int = 0   # exclusive

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)

    @property
    def empty(self) -> bool:
        return self.width == 0 or self.height == 0


FULL = BBox(0, 0, SCREEN_W, SCREEN_H)


@dataclass
class ScreenFrame:
    """One frame as it goes on the wire."""
    data: bytes          # RGB565 big endian, column major inside bbox
    bbox: BBox
    current: int         # byte 1: layer for a still image, frame index for an animation
    count: int = 1       # byte 2: frameNum
    delay: int = 0       # byte 3: frameDelay


# ---------- pixel conversion ----------

def auto_size(w: int, h: int, box_w: int = SCREEN_W, box_h: int = SCREEN_H) -> tuple[int, int, int, int]:
    """calculateAutoSize: aspect fit, Math.ceil on the scaled side, Math.round on the offset."""
    if box_w / box_h < w / h:
        fw, fh = box_w, math.ceil(box_w * (h / w))
    else:
        fw, fh = math.ceil(box_h * (w / h)), box_h
    return js_round((box_w - fw) / 2), js_round((box_h - fh) / 2), fw, fh


def _open(src) -> Image.Image:
    if isinstance(src, Image.Image):
        return src
    return Image.open(Path(src))


def _on_black(img: Image.Image) -> Image.Image:
    rgba = img.convert("RGBA")
    out = Image.new("RGB", rgba.size, (0, 0, 0))
    out.paste(rgba, (0, 0), rgba)
    return out


def fit_to_screen(img: Image.Image, w: int = SCREEN_W, h: int = SCREEN_H) -> Image.Image:
    """Letterbox `img` onto a black w x h RGB canvas like imageToKBCanvas / base64ToCImageData."""
    x, y, fw, fh = auto_size(img.width, img.height, w, h)
    src = _on_black(img)
    if src.size != (fw, fh):
        src = src.resize((fw, fh), Image.BILINEAR)
    canvas = Image.new("RGB", (w, h), (0, 0, 0))
    canvas.paste(src, (x, y))
    return canvas


def _pixels(img: Image.Image | np.ndarray) -> np.ndarray:
    a = np.asarray(img.convert("RGB") if isinstance(img, Image.Image) else img)
    if a.ndim != 3 or a.shape[2] < 3:
        raise ValueError("expected an RGB image")
    return a[:, :, :3].astype(np.uint8)


def bounding_box(img: Image.Image | np.ndarray) -> BBox:
    """calculateDataPos: box of pixels whose 24 bit colour is not 0, exclusive right/bottom; empty is 0,0,0,0."""
    a = _pixels(img)
    mask = a.any(axis=2)
    if not mask.any():
        return BBox()
    ys = np.flatnonzero(mask.any(axis=1))
    xs = np.flatnonzero(mask.any(axis=0))
    return BBox(int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1)


def union_bbox(boxes: Iterable[BBox]) -> BBox:
    """Union exactly as ___gifToDevice: min of left/top, max of right/bottom (empty frames count as 0,0,0,0)."""
    boxes = list(boxes)
    if not boxes:
        return BBox()
    return BBox(min(b.left for b in boxes), min(b.top for b in boxes),
                max(b.right for b in boxes), max(b.bottom for b in boxes))


def rgb565(r: int, g: int, b: int) -> int:
    return (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)


def encode_rgb565(img: Image.Image | np.ndarray, bbox: BBox) -> bytes:
    """cImageDataToScreenData(..., "16", "col"): the bbox region, column major, RGB565 big endian."""
    if bbox.empty:
        return b""
    a = _pixels(img)[bbox.top:bbox.bottom, bbox.left:bbox.right].astype(np.uint16)
    v = (a[:, :, 0] >> 3) << 11 | (a[:, :, 1] >> 2) << 5 | (a[:, :, 2] >> 3)
    return v.T.astype(">u2").tobytes()   # transpose: x outer, y inner


def decode_rgb565(data: bytes, bbox: BBox, w: int = SCREEN_W, h: int = SCREEN_H) -> Image.Image:
    """Inverse of encode_rgb565 onto a black canvas (what the panel shows, quantised)."""
    out = np.zeros((h, w, 3), np.uint8)
    if not bbox.empty and data:
        v = np.frombuffer(data, ">u2").reshape(bbox.width, bbox.height).T.astype(np.uint16)
        r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31
        rgb = np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], axis=2)
        out[bbox.top:bbox.bottom, bbox.left:bbox.right] = rgb.astype(np.uint8)
    return Image.fromarray(out, "RGB")


# ---------- frame preparation ----------

def prepare_image(src, layer: int = 0) -> ScreenFrame:
    """A still image for layer 0..4 (___pngToDevice). An all black image is sent as 32768 zero bytes."""
    if not 0 <= layer < LAYERS:
        raise ValueError(f"layer must be 0..{LAYERS - 1}")
    img = _open(src)
    if getattr(img, "is_animated", False):
        img.seek(0)
    canvas = fit_to_screen(img)
    bbox = bounding_box(canvas)
    data = encode_rgb565(canvas, bbox)
    if not data:
        data = bytes(SCREEN_W * SCREEN_H * 2)
    return ScreenFrame(data, bbox, current=layer, count=1, delay=0)


def gif_frames(src, max_frames: int = MAX_GIF_FRAMES) -> tuple[list[Image.Image], list[int]]:
    """Composited RGB frames (Pillow applies disposal) and per frame delays min(ms, 255)."""
    img = _open(src)
    frames, delays = [], []
    for fr in ImageSequence.Iterator(img):
        if len(frames) >= max_frames:
            break
        frames.append(_on_black(fr.copy()))
        delays.append(min(int(fr.info.get("duration", 0) or 0), MAX_FRAME_DELAY))
    return frames, delays


def average_delay(delays: list[int]) -> int:
    """drawingBoard.frameDelay: rounded average, 60 when the average is 0, 50 with no frames."""
    if not delays:
        return DEFAULT_FRAME_DELAY
    d = js_round(sum(delays) / len(delays))
    return d if d > 0 else ZERO_DELAY_FALLBACK


def prepare_frames(images: list[Image.Image], delay: int) -> list[ScreenFrame]:
    """Frames for an animation from already loaded images (letterboxed here)."""
    if len(images) < MIN_GIF_FRAMES:
        raise ValueError(f"an animation needs at least {MIN_GIF_FRAMES} frames (use upload_image for one)")
    if len(images) > MAX_GIF_FRAMES:
        raise ValueError(f"at most {MAX_GIF_FRAMES} frames fit in the screen flash")
    delay = int(max(0, min(delay, MAX_FRAME_DELAY)))
    canvases = [fit_to_screen(im) for im in images]
    bbox = union_bbox(bounding_box(c) for c in canvases)
    if bbox.empty:
        bbox = FULL   # deviation: the app would announce length 0; send black full frames instead
    n = len(canvases)
    return [ScreenFrame(encode_rgb565(c, bbox), bbox, current=i, count=n, delay=delay)
            for i, c in enumerate(canvases)]


def prepare_gif(src, delay: int | None = None, max_frames: int = MAX_GIF_FRAMES) -> list[ScreenFrame]:
    """An animated GIF (or APNG/WebP) truncated to max_frames like the import. delay None = GIF average."""
    images, delays = gif_frames(src, min(max_frames, MAX_GIF_FRAMES))
    return prepare_frames(images, average_delay(delays) if delay is None else delay)


def preview(frames: ScreenFrame | list[ScreenFrame]) -> list[Image.Image]:
    """128x128 RGB images of what will be shown (RGB565 quantised; outside the box drawn black)."""
    if isinstance(frames, ScreenFrame):
        frames = [frames]
    return [decode_rgb565(f.data, f.bbox) for f in frames]


# ---------- packets ----------

def handshake_packet(frame: ScreenFrame, extra: int = 0) -> list[int]:
    """getTFTLCDDataRGBImg, cmd 165, 64 bytes with the Bit7 checksum."""
    n = len(frame.data)
    b = frame.bbox
    p = [0] * 64
    p[0], p[1], p[2], p[3] = CMD_HANDSHAKE, frame.current & 255, frame.count & 255, frame.delay & 255
    p[4], p[5], p[6] = n & 255, (n >> 8) & 255, 0
    p[8], p[9], p[10], p[11] = b.left & 255, b.top & 255, b.right & 255, b.bottom & 255
    p[12], p[13], p[14], p[15] = (b.left >> 8) & 255, (b.top >> 8) & 255, (b.right >> 8) & 255, (b.bottom >> 8) & 255
    p[16], p[17], p[18] = (n >> 16) & 255, (n >> 24) & 255, extra & 255
    return checksum(p)


def data_packets(frame: ScreenFrame) -> list[list[int]]:
    """setTFTLCDDataRGBImg, cmd 37: 8 byte header plus 56 data bytes, chunk index restarts per frame."""
    out = []
    count = math.ceil(len(frame.data) / CHUNK)
    for i in range(count):
        part = list(frame.data[i * CHUNK:(i + 1) * CHUNK])
        head = [CMD_DATA, frame.current & 255, frame.count & 255, frame.delay & 255, i & 255, (i >> 8) & 255,
                len(part), 0]
        out.append(checksum(head + part + [0] * (CHUNK - len(part))))
    return out


def erase_packet() -> list[int]:
    return checksum([CMD_ERASE] + [0] * 63)


# ---------- transport ----------

def _common_msg(t, pkt: list[int], send_delay: float = 0.01, read_delay: float = 0.1) -> list[int] | None:
    """commonMsg with the vendor's read delay. Real Transport: send, wait, GET_FEATURE. Fakes: t.query."""
    dev, lock = getattr(t, "dev", None), getattr(t, "lock", None)
    if dev is None or lock is None:
        return t.query(pkt)
    with lock:
        if not t.send(pkt, pause=send_delay):
            return None
        time.sleep(read_delay)
        r = dev.get_feature_report(0, 65)
    if not r:
        return None
    return list(r[1:65]) if len(r) == 65 else list(r[:64])


def handshake(kb, frame: ScreenFrame, sleep=time.sleep) -> bool:
    """Send cmd 165 until resp[1] == 1, at most 1 + 10 tries, 100 ms apart, then wait 100 ms."""
    pkt = handshake_packet(frame)
    r = _common_msg(kb.t, pkt)
    tries = 0
    while (r is None or len(r) < 2 or r[1] == 0) and tries < HANDSHAKE_RETRIES:
        sleep(0.1)
        tries += 1
        r = _common_msg(kb.t, pkt)
    sleep(0.1)
    return r is not None and len(r) > 1 and r[1] == 1


def _send_frames(kb, frames: list[ScreenFrame], progress: Progress | None, pause: float) -> None:
    total = len(frames)
    for fi, f in enumerate(frames):
        pkts = data_packets(f)
        for ci, p in enumerate(pkts):
            if not kb.t.send(p, pause=pause):
                raise IOError(f"data packet {ci} of frame {fi} not accepted")
            if progress:
                progress((fi + ci / len(pkts)) / total)
    if progress:
        progress(1.0)


def upload_frames(kb, frames: list[ScreenFrame], progress: Progress | None = None, pause: float = 0.001,
                  sleep=time.sleep) -> None:
    """One handshake (for the first frame), then every frame's data packets back to back."""
    if not frames:
        raise ValueError("no frames")
    if not handshake(kb, frames[0], sleep=sleep):
        raise IOError("screen handshake (cmd 165) refused; the flash may still be erasing")
    _send_frames(kb, frames, progress, pause)


def upload_image(kb, path_or_pil, layer: int = 0, progress: Progress | None = None) -> ScreenFrame:
    """Write a still image to layer 0..4. Returns the frame that was sent."""
    frame = prepare_image(path_or_pil, layer)
    upload_frames(kb, [frame], progress)
    return frame


def upload_gif(kb, path, progress: Progress | None = None, delay: int | None = None,
               max_frames: int = MAX_GIF_FRAMES) -> list[ScreenFrame]:
    """Write an animation (2..194 frames, delay 0..255, inferred ms). Returns the frames that were sent."""
    frames = prepare_gif(path, delay, max_frames)
    upload_frames(kb, frames, progress)
    return frames


# ---------- erase ----------

def hid_input_reader(kb) -> InputReader:
    """Reads vendor input reports from the hidapi device behind kb.t (report id 0, so no id byte)."""
    def read(timeout: float) -> list[int] | None:
        r = kb.t.dev.read(64, max(1, int(timeout * 1000)))
        return list(r) if r else None
    return read


def is_erase_done(report: list[int] | None) -> bool:
    if not report:
        return False
    if list(report[:3]) == ERASE_DONE:
        return True
    return report[0] == 0 and list(report[1:4]) == ERASE_DONE   # tolerate a leading report id


def clear_screen(kb, read_input: InputReader | None = None, timeout: float = 90.0,
                 progress: Progress | None = None, clock=time.monotonic) -> bool:
    """Erase the whole screen flash (cmd 172) and wait for the 2C 00 00 input report.

    Returns True when the done report arrived, False on timeout (the erase may still be running;
    a later handshake then answers "not ready"). Raises IOError if the erase is not acknowledged.
    """
    r = kb.t.query(erase_packet())
    if not r or list(r[:5]) != ERASE_OK:
        raise IOError(f"erase not acknowledged: {r[:5] if r else r}")
    read_input = read_input or hid_input_reader(kb)
    start = clock()
    while (left := timeout - (clock() - start)) > 0:
        if progress:
            progress(min(0.99, (timeout - left) / 55.0))
        if is_erase_done(read_input(min(0.5, left))):
            if progress:
                progress(1.0)
            return True
    return False
