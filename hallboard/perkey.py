"""Per-key colours (cmd 12, LightUserPicture) and per-key animations (cmd 18, LightUserColor).

Follows rea/specs/screen_sync.md section 3. Colours are given as {matrix_pos: 0xRRGGBB}; the matrix
position is the index in the TK75 defaultMatrix (column major, col * 6 + row, rea/specs/keys.md).
"""
from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Callable, Mapping, Sequence

import numpy as np
from PIL import Image, ImageSequence

from .protocol import Light, checksum

CMD_USERPIC = 12
CMD_USERGIF = 18
MATRIX_POSITIONS = 128                       # defaultMatrix entries (512 bytes / 4)
BUFFER_LEN = math.ceil(512 / 4) * 3          # 384
CHUNK = 56
PIC_CHUNKS = 7
PIC_LAST_LEN = 378 - 336                     # 42, hardcoded by the app
SLOTS = 5                                    # LightUserPicture slots 0..4
MAX_FRAMES = 255
MAX_DELAY_CS = 255                           # editor clamp, unit "cs" (10 ms, inferred)

GRID_COLS, GRID_ROWS = 21, 6
CANVAS_W, CANVAS_H = 773, 299                # KeyMappings SVG
ROW_CENTERS = (31, 86, 132, 178, 224, 270)

# matrix pos: (label, x, y, w, h) in SVG px (rea/specs/keys.md section 5)
KEYS: dict[int, tuple[str, int, int, int, int]] = {
    0: ("Esc", 1, 11, 40, 40), 6: ("F1", 60, 11, 40, 40), 12: ("F2", 106, 11, 40, 40),
    18: ("F3", 152, 11, 40, 40), 24: ("F4", 198, 11, 40, 40), 30: ("F5", 258, 11, 40, 40),
    36: ("F6", 304, 11, 40, 40), 42: ("F7", 350, 11, 40, 40), 48: ("F8", 396, 11, 40, 40),
    54: ("F9", 456, 11, 40, 40), 60: ("F10", 502, 11, 41, 40), 66: ("F11", 548, 11, 41, 40),
    72: ("F12", 594, 11, 40, 40), 78: ("Delete", 653, 11, 40, 40),
    90: ("VolDown", 721, 0, 17, 52), 92: ("PlayPause", 738, 0, 18, 52), 91: ("VolUp", 756, 0, 17, 52),
    1: ("`", 1, 66, 40, 40), 7: ("1", 47, 66, 40, 40), 13: ("2", 93, 66, 40, 40), 19: ("3", 139, 66, 40, 40),
    25: ("4", 185, 66, 40, 40), 31: ("5", 231, 66, 40, 40), 37: ("6", 277, 66, 40, 40),
    43: ("7", 323, 66, 40, 40), 49: ("8", 369, 66, 40, 40), 55: ("9", 415, 66, 40, 40),
    61: ("0", 461, 66, 40, 40), 67: ("-", 507, 66, 40, 40), 73: ("=", 553, 66, 40, 40),
    79: ("Backspace", 599, 66, 94, 40), 85: ("Home", 727, 66, 40, 40),
    2: ("Tab", 1, 112, 66, 40), 8: ("Q", 73, 112, 40, 40), 14: ("W", 119, 112, 40, 40),
    20: ("E", 165, 112, 40, 40), 26: ("R", 211, 112, 40, 40), 32: ("T", 257, 112, 40, 40),
    38: ("Y", 303, 112, 40, 40), 44: ("U", 349, 112, 40, 40), 50: ("I", 395, 112, 40, 40),
    56: ("O", 441, 112, 40, 40), 62: ("P", 487, 112, 40, 40), 68: ("[", 533, 112, 40, 40),
    74: ("]", 579, 112, 40, 40), 81: ("Enter", 631, 112, 62, 86), 86: ("PgUp", 727, 112, 40, 40),
    80: ("\\ (ANSI, not drawn)", 631, 112, 62, 40),
    3: ("Caps", 1, 158, 72, 40), 9: ("A", 79, 158, 40, 40), 15: ("S", 125, 158, 40, 40),
    21: ("D", 171, 158, 40, 40), 27: ("F", 217, 158, 40, 40), 33: ("G", 263, 158, 40, 40),
    39: ("H", 309, 158, 40, 40), 45: ("J", 355, 158, 40, 40), 51: ("K", 401, 158, 40, 40),
    57: ("L", 447, 158, 40, 40), 63: (";", 493, 158, 40, 40), 69: ("'", 539, 158, 40, 40),
    75: ("ISO #", 585, 158, 40, 40), 87: ("PgDn", 727, 158, 40, 40),
    4: ("LShift", 1, 204, 48, 40), 10: ("ISO \\", 55, 204, 40, 40), 16: ("Z", 101, 204, 40, 40),
    22: ("X", 147, 204, 40, 40), 28: ("C", 193, 204, 40, 40), 34: ("V", 239, 204, 40, 40),
    40: ("B", 285, 204, 40, 40), 46: ("N", 331, 204, 40, 40), 52: ("M", 377, 204, 40, 40),
    58: (",", 423, 204, 40, 40), 64: (".", 469, 204, 40, 40), 70: ("/", 515, 204, 40, 40),
    76: ("RShift", 561, 204, 98, 40), 82: ("Up", 673, 212, 40, 40),
    5: ("LCtrl", 1, 250, 48, 40), 11: ("LWin", 55, 250, 48, 40), 17: ("LAlt", 109, 250, 48, 40),
    41: ("Space", 163, 250, 312, 40), 59: ("RAlt", 481, 250, 40, 40), 65: ("Fn", 527, 250, 40, 40),
    71: ("RCtrl", 573, 250, 40, 40), 77: ("Left", 627, 258, 40, 40), 83: ("Down", 673, 258, 40, 40),
    89: ("Right", 719, 258, 40, 40),
}


def key_cell(pos: int, cols: int = GRID_COLS, rows: int = GRID_ROWS) -> tuple[int, int]:
    """(col, row) of the grid cell under the key's centre."""
    _, x, y, w, h = KEYS[pos]
    cx, cy = x + w / 2, y + h / 2
    col = min(cols - 1, int(cx / CANVAS_W * cols))
    if rows == GRID_ROWS:
        row = min(range(rows), key=lambda r: abs(ROW_CENTERS[r] - cy))
    else:
        row = min(rows - 1, int(cy / CANVAS_H * rows))
    return col, row


KEY_CELLS: dict[int, tuple[int, int]] = {p: key_cell(p) for p in KEYS}


# ---------- colour buffers ----------

def _rgb_tuple(c) -> tuple[int, int, int]:
    if isinstance(c, int):
        return (c >> 16) & 255, (c >> 8) & 255, c & 255
    r, g, b = c[:3]
    return int(r) & 255, int(g) & 255, int(b) & 255


def colors_to_buffer(colors: Mapping[int, int], size: int = BUFFER_LEN) -> list[int]:
    """{matrix_pos: 0xRRGGBB} to the matrix indexed RGB buffer (pos*3 = R, G, B)."""
    buf = [0] * size
    for pos, c in colors.items():
        if not 0 <= pos < size // 3:
            raise ValueError(f"matrix position {pos} out of range")
        buf[pos * 3:pos * 3 + 3] = _rgb_tuple(c)
    return buf


def buffer_to_colors(buf: Sequence[int], positions: Sequence[int] | None = None) -> dict[int, int]:
    positions = KEYS.keys() if positions is None else positions
    return {p: buf[p * 3] << 16 | buf[p * 3 + 1] << 8 | buf[p * 3 + 2] for p in positions if p * 3 + 2 < len(buf)}


# ---------- packets ----------

def user_picture_packets(colors: Mapping[int, int], slot: int = 0) -> list[list[int]]:
    """setLightPic: 7 packets [12, slot, 255, i, 56|42, last, 0, chk] + 56 bytes."""
    if not 0 <= slot < SLOTS:
        raise ValueError(f"slot must be 0..{SLOTS - 1}")
    buf = colors_to_buffer(colors)
    out = []
    for i in range(PIC_CHUNKS):
        part = buf[i * CHUNK:(i + 1) * CHUNK]
        head = [CMD_USERPIC, slot, 255, i, PIC_LAST_LEN if i == PIC_CHUNKS - 1 else CHUNK,
                int(i == PIC_CHUNKS - 1), 0, 0]
        out.append(checksum(head + part + [0] * (CHUNK - len(part))))
    return out


def user_gif_start_packet() -> list[int]:
    return checksum([CMD_USERGIF, 0, 0, 0, 0, 0, 0, 0])


def user_gif_frame_packets(colors: Mapping[int, int], frame: int, count: int, delay_cs: int) -> list[list[int]]:
    """setUserGif: 7 packets [18, frame, chunk, 1, count, delay lo, delay hi, chk] + 56 bytes."""
    buf = colors_to_buffer(colors)
    d = int(delay_cs) & 0xFFFF
    out = []
    for s in range(PIC_CHUNKS):
        part = buf[s * CHUNK:(s + 1) * CHUNK]
        head = [CMD_USERGIF, frame & 255, s, 1, count & 255, d & 255, (d >> 8) & 255, 0]
        out.append(checksum(head + part + [0] * (CHUNK - len(part))))
    return out


# ---------- sending ----------

def set_user_picture(kb, colors: Mapping[int, int], slot: int = 0, show: bool = False, bright: int = 4,
                     sleep=time.sleep) -> None:
    """Store a static per-key picture in slot 0..4; show=True also switches to LightUserPicture."""
    for p in user_picture_packets(colors, slot):
        if not kb.t.send(p):
            raise IOError("per-key picture packet not accepted")
    sleep(0.1)
    if show:
        kb.set_light(Light(mode="LightUserPicture", bright=bright, option=slot))


def clamp_delay(delay_cs: int) -> int:
    return int(max(0, min(int(delay_cs), MAX_DELAY_CS)))


def upload_animation(kb, frames: Sequence[Mapping[int, int]], delays_cs: int | Sequence[int] = 10,
                     progress: Callable[[float], None] | None = None, activate: bool = True,
                     bright: int = 4, sleep=time.sleep) -> None:
    """Per-key animation: 1..255 frames, delay per frame 0..255 centiseconds (inferred 10 ms units).

    activate=True first switches the lighting to LightUserColor like the editor does.
    """
    n = len(frames)
    if not 1 <= n <= MAX_FRAMES:
        raise ValueError(f"1..{MAX_FRAMES} frames")
    delays = [delays_cs] * n if isinstance(delays_cs, int) else list(delays_cs)
    if len(delays) != n:
        raise ValueError("one delay per frame")
    delays = [clamp_delay(d) for d in delays]
    if activate:
        kb.set_light(Light(mode="LightUserColor", bright=bright))
    if not kb.t.send(user_gif_start_packet()):
        raise IOError("setUserGifStart not accepted")
    sleep(0.3)
    sleep(0.5)
    for f, (colors, d) in enumerate(zip(frames, delays)):
        for p in user_gif_frame_packets(colors, f, n, d):
            if not kb.t.send(p, pause=0):
                raise IOError(f"animation frame {f} not accepted")
            sleep(0.005)
        if progress:
            progress((f + 1) / n)


# ---------- images onto the keyboard ----------

def image_to_grid(img: Image.Image, cols: int = GRID_COLS, rows: int = GRID_ROWS, fit: str = "stretch") -> np.ndarray:
    """Area average an image down to rows x cols x 3 (uint8). fit: stretch | cover | contain."""
    rgba = img.convert("RGBA")
    src = Image.new("RGB", rgba.size, (0, 0, 0))
    src.paste(rgba, (0, 0), rgba)
    if fit == "cover":
        target = cols / rows
        w, h = src.size
        if w / h > target:
            nw = round(h * target)
            src = src.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        else:
            nh = round(w / target)
            src = src.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    elif fit == "contain":
        w, h = src.size
        scale = min(cols * 16 / w, rows * 16 / h)
        fw, fh = max(1, round(w * scale)), max(1, round(h * scale))
        canvas = Image.new("RGB", (cols * 16, rows * 16))
        canvas.paste(src.resize((fw, fh), Image.BOX), ((cols * 16 - fw) // 2, (rows * 16 - fh) // 2))
        src = canvas
    elif fit != "stretch":
        raise ValueError("fit must be stretch, cover or contain")
    return np.asarray(src.resize((cols, rows), Image.BOX), dtype=np.uint8)


def grid_to_colors(grid: np.ndarray, positions: Sequence[int] | None = None) -> dict[int, int]:
    """Each key takes the colour of the grid cell under its centre."""
    grid = np.asarray(grid)
    rows, cols = grid.shape[:2]
    out = {}
    for p in (KEYS if positions is None else positions):
        c, r = KEY_CELLS[p] if (cols, rows) == (GRID_COLS, GRID_ROWS) else key_cell(p, cols, rows)
        R, G, B = (int(v) for v in grid[r, c, :3])
        out[p] = R << 16 | G << 8 | B
    return out


def image_to_colors(src, fit: str = "stretch") -> dict[int, int]:
    img = src if isinstance(src, Image.Image) else Image.open(Path(src))
    return grid_to_colors(image_to_grid(img, fit=fit))


def gif_to_animation(src, fit: str = "stretch", max_frames: int = MAX_FRAMES) -> tuple[list[dict[int, int]], list[int]]:
    """Frames as {pos: rgb} and per frame delays in centiseconds (GIF ms / 10, clamped 0..255)."""
    img = src if isinstance(src, Image.Image) else Image.open(Path(src))
    frames, delays = [], []
    for fr in ImageSequence.Iterator(img):
        if len(frames) >= max_frames:
            break
        frames.append(grid_to_colors(image_to_grid(fr.copy(), fit=fit)))
        delays.append(clamp_delay(round((fr.info.get("duration", 0) or 0) / 10)))
    return frames, delays


def preview_grid(colors: Mapping[int, int], scale: float = 1.0) -> Image.Image:
    """The colours drawn on the key layout (773 x 299 px at scale 1)."""
    from PIL import ImageDraw
    img = Image.new("RGB", (round(CANVAS_W * scale), round(CANVAS_H * scale)), (24, 24, 24))
    d = ImageDraw.Draw(img)
    for p, (_, x, y, w, h) in KEYS.items():
        if p == 80:
            continue
        d.rectangle([x * scale, y * scale, (x + w) * scale - 1, (y + h) * scale - 1],
                    fill=_rgb_tuple(colors.get(p, 0)))
    return img
