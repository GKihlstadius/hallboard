"""Light sync: host rendered 21x6 colour stream with cmd 15 (mechanism A, rea/specs/screen_sync.md 4.1).

MusicSync captures the default output's monitor through PipeWire (parec), turns it into 32 bands and
draws spectrum bars like the vendor page. ScreenSync averages a centered 2.35:1 crop of the screen down
to 21x6. Both send row major RGB (offset (row * 21 + col) * 3) via kb.send_sync_colors.

Only the vendor app's support check (GET 0x8F byte 11 == 1) says the firmware accepts cmd 15; on other
firmware the stream can still be tried as an experiment.

Screen capture backends, in order:
1. KWin D-Bus `org.kde.KWin.ScreenShot2` (Plasma 6 Wayland). KWin only answers clients whose installed
   .desktop file declares the interface, for example ~/.local/share/applications/hallboard.desktop:

       [Desktop Entry]
       Type=Application
       Name=hallboard
       Exec=/usr/bin/hallboard
       X-KDE-DBUS-Restricted-Interfaces=org.kde.KWin.ScreenShot2

   KWin matches the calling process's executable (/proc/<pid>/exe) against the desktop file's Exec, so
   a Python program must be launched through an executable that the desktop entry names (for a
   development checkout, KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 in KWin's environment disables the
   check). Needs the `jeepney` package (python-jeepney) for the file descriptor passing.
2. `grim` (wlroots compositors).
3. `spectacle -b -n -f -o <file>` (slow, about one frame per second, but works everywhere in Plasma).
"""
from __future__ import annotations

import collections
import io
import math
import os
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Callable, Sequence

import numpy as np

from .perkey import GRID_COLS, GRID_ROWS, KEY_CELLS

COLS, ROWS = GRID_COLS, GRID_ROWS
PAYLOAD_LEN = COLS * ROWS * 3        # 378
GET_USB_VERSION = 0x8F
CANVAS_SCALE = 15                    # the app's default selection is 21*15 x 6*15 px
RATIOS = {"original": -1.0, "16:9": 16 / 9, "16:10": 16 / 10, "4:3": 4 / 3, "1:1": 1.0,
          "1.37:1": 1.37, "1.85:1": 1.85, "2.35:1": 2.35}

PAREC_CMD = ["parec", "--raw", "--format=float32le", "--channels=1", "--rate=44100",
             "--latency-msec=20", "-d", "@DEFAULT_MONITOR@"]
SAMPLE_RATE = 44100


def js_round(x: float) -> int:
    return math.floor(x + 0.5)


# ---------- grid math (pure) ----------

def centered_crop(w: int, h: int, ratio: float = 2.35) -> tuple[int, int, int, int]:
    """di(): the largest centered rectangle of `ratio` (x, y, w, h); ratio -1 means the whole screen."""
    if ratio == -1:
        return 0, 0, w, h
    if ratio > w / h:
        cw, ch = w, js_round(w / ratio)
    else:
        cw, ch = js_round(h * ratio), h
    return js_round((w - cw) / 2), js_round((h - ch) / 2), cw, ch


def area_average(rgb: np.ndarray, cols: int = COLS, rows: int = ROWS) -> np.ndarray:
    """Mean colour of each of rows x cols blocks (block edges floor(i * size / n)). Returns uint8 rows x cols x 3."""
    a = np.asarray(rgb)
    h, w = a.shape[:2]
    if h < rows or w < cols:
        raise ValueError(f"image {w}x{h} smaller than the {cols}x{rows} grid")
    ys = (np.arange(rows) * h) // rows
    xs = (np.arange(cols) * w) // cols
    sums = np.add.reduceat(np.add.reduceat(a[:, :, :3], ys, axis=0, dtype=np.uint64), xs, axis=1, dtype=np.uint64)
    hy = np.diff(np.append(ys, h))
    wx = np.diff(np.append(xs, w))
    counts = (hy[:, None] * wx[None, :])[:, :, None]
    return np.floor(sums / counts + 0.5).astype(np.uint8)


def premultiply(rgba: np.ndarray) -> np.ndarray:
    """round(c * a / 255) per channel, as the app does with the thumbnail."""
    a = np.asarray(rgba).astype(np.float64)
    if a.shape[-1] == 3:
        return a.astype(np.uint8)
    return np.floor(a[..., :3] * a[..., 3:4] / 255 + 0.5).astype(np.uint8)


def screen_grid(rgb: np.ndarray, ratio: float = 2.35, cols: int = COLS, rows: int = ROWS) -> np.ndarray:
    """Screen image (H x W x 3 or 4) to the rows x cols colour grid of a centered crop."""
    a = np.asarray(rgb)
    x, y, w, h = centered_crop(a.shape[1], a.shape[0], ratio)
    crop = a[y:y + h, x:x + w]
    if crop.shape[2] == 4:
        crop = premultiply(crop)
    return area_average(crop, cols, rows)


def grid_to_payload(grid: np.ndarray, layout: str = "row") -> list[int]:
    """rows x cols x 3 grid to the 378 byte cmd 15 payload.

    layout "row": canvas order, offset (row * 21 + col) * 3 (what the app sends).
    layout "matrix": experiment for firmware that reads matrix positions (pos * 3), each key gets the
    colour of the cell under it (rea/specs/keys.md positions).
    """
    g = np.asarray(grid, dtype=np.uint8)
    if g.shape[:2] != (ROWS, COLS):
        raise ValueError(f"grid must be {ROWS}x{COLS}")
    if layout == "row":
        return g[:, :, :3].reshape(-1).tolist()
    if layout == "matrix":
        out = [0] * PAYLOAD_LEN
        for pos, (c, r) in KEY_CELLS.items():
            if pos * 3 + 2 < PAYLOAD_LEN:
                out[pos * 3:pos * 3 + 3] = g[r, c, :3].tolist()
        return out
    raise ValueError("layout must be row or matrix")


# ---------- music (pure) ----------

def band_edges(n_bands: int = 32, fft_size: int = 512, rate: int = SAMPLE_RATE,
               f_min: float = 40.0, f_max: float = 16000.0) -> list[tuple[int, int]]:
    """Log spaced bands as FFT bin ranges [lo, hi), each at least one bin wide."""
    nbins = fft_size // 2 + 1
    hz = rate / fft_size
    f = np.geomspace(f_min, min(f_max, rate / 2), n_bands + 1)
    out = []
    for i in range(n_bands):
        lo = max(1, int(math.floor(f[i] / hz)))
        hi = max(lo + 1, int(math.ceil(f[i + 1] / hz)))
        out.append((min(lo, nbins - 1), min(hi, nbins)))
    return out


class BandAnalyzer:
    """Approximation of rhythm_service (the real DSP is compiled code; parameters and defaults are the app's).

    level_db (full scale sine = 0 dB) -> (db - min_db) / (max_db - min_db) -> * gain / 10 ->
    * (1 + tilt * i / (n - 1)) -> ** contrast -> clamp 0..1 -> rise over attack_frames, fall by release.
    """

    def __init__(self, num_bands: int = 32, fft_size: int = 512, rate: int = SAMPLE_RATE, gain: float = 10,
                 tilt_factor: float = 0.5, contrast_factor: float = 2, release_factor: float = 0.85,
                 min_db: float = -60, max_db: float = 0, attack_frames: int = 5):
        self.n, self.fft_size, self.rate = num_bands, fft_size, rate
        self.gain, self.tilt, self.contrast = gain, tilt_factor, contrast_factor
        self.release, self.min_db, self.max_db = release_factor, min_db, max_db
        self.attack = max(1, int(attack_frames))
        self.edges = band_edges(num_bands, fft_size, rate)
        self.window = np.hanning(fft_size)
        self.state = np.zeros(num_bands)

    def levels(self, samples: np.ndarray) -> np.ndarray:
        """Instantaneous 0..1 band levels of the last fft_size samples (no smoothing)."""
        x = np.zeros(self.fft_size)
        s = np.asarray(samples, dtype=np.float64)[-self.fft_size:]
        x[self.fft_size - len(s):] = s
        mag = np.abs(np.fft.rfft(x * self.window)) * 2 / (self.window.sum())
        band = np.array([mag[lo:hi].max() for lo, hi in self.edges])
        db = 20 * np.log10(np.maximum(band, 1e-10))
        v = (db - self.min_db) / (self.max_db - self.min_db)
        v = np.clip(v, 0, None) * (self.gain / 10)
        v *= 1 + self.tilt * np.arange(self.n) / max(1, self.n - 1)
        return np.clip(np.clip(v, 0, 1) ** self.contrast, 0, 1)

    def __call__(self, samples: np.ndarray) -> np.ndarray:
        target = self.levels(samples)
        up = target > self.state
        self.state = np.where(up, self.state + (target - self.state) / self.attack,
                              np.maximum(target, self.state * self.release))
        return self.state.copy()


def reorder_bands(t: Sequence[float]) -> list[float]:
    """drawSpectrum: t[29:33] reversed, t[0:29], t[37:], t[33:37] reversed."""
    t = list(t)
    return t[29:33][::-1] + t[0:29] + t[37:] + t[33:37][::-1]


class ColorCycle:
    """updateColorCycle: (c1, c2, c3) walks red -> green -> blue by `speed` per redraw."""

    def __init__(self, speed: int = 1):
        self.speed = max(1, min(10, speed))
        self.phase, self.c1, self.c2, self.c3 = 0, 255, 0, 0

    def step(self) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
        s = self.speed
        if self.phase == 0:
            self.c1, self.c2 = max(0, self.c1 - s), min(255, self.c2 + s)
            if self.c2 >= 255:
                self.phase = 1
        elif self.phase == 1:
            self.c2, self.c3 = max(0, self.c2 - s), min(255, self.c3 + s)
            if self.c3 >= 255:
                self.phase = 2
        else:
            self.c3, self.c1 = max(0, self.c3 - s), min(255, self.c1 + s)
            if self.c1 >= 255:
                self.phase = 0
        c1, c2, c3 = self.c1, self.c2, self.c3
        return (c1, c2, c3), (c2, c3, c1), (c3, c1, c2)


def gradient_columns(stops, width: int) -> np.ndarray:
    """Horizontal 3 stop gradient (0, 0.5, 1) sampled at pixel centres: width x 3 float."""
    t = (np.arange(width) + 0.5) / width
    s = np.asarray(stops, dtype=np.float64)
    out = np.empty((width, 3))
    for ch in range(3):
        out[:, ch] = np.interp(t, [0, 0.5, 1], s[:, ch])
    return out


def _overlap(a0: np.ndarray, a1: np.ndarray, b0: float, b1: float) -> np.ndarray:
    return np.clip(np.minimum(a1, b1) - np.maximum(a0, b0), 0, None)


def spectrum_coverage(bands: Sequence[float], width: int, height: int) -> np.ndarray:
    """Antialiased coverage (height x width, 0..1) of bars drawn like drawSpectrum on a width x height canvas."""
    c = reorder_bands(bands)
    n = len(bands)
    bw = width / n
    px0 = np.arange(width, dtype=np.float64)
    py0 = np.arange(height, dtype=np.float64)
    cov = np.zeros((height, width))
    for i, v in enumerate(c):
        v = float(min(1.0, max(0.0, v)))
        if v <= 0:
            continue
        hx = _overlap(px0, px0 + 1, i * bw, (i + 1) * bw)
        vy = _overlap(py0, py0 + 1, height - v * height, height)
        cov += vy[:, None] * hx[None, :]
    return np.clip(cov, 0, 1)


def render_music(bands: Sequence[float], stops, style: str = "spectrum",
                 cols: int = COLS, rows: int = ROWS, scale: int = CANVAS_SCALE) -> np.ndarray:
    """Draw like the app's preview canvas (default 315 x 90 selection) and downscale to rows x cols x 3."""
    w, h = cols * scale, rows * scale
    b = np.clip(np.asarray(bands, dtype=np.float64), 0, 1)
    if style == "spectrum":
        cov = spectrum_coverage(b, w, h)
    elif style == "matrix":
        nz = b[b > 0]
        frac = min(1.0, (nz.mean() if len(nz) else 0.0) * 2.5)
        cov = np.zeros((h, w))
        cov[:, :] = _overlap(np.arange(w, dtype=np.float64), np.arange(w) + 1.0, 0, frac * w)[None, :]
    elif style == "circle":
        nz = b[b > 0]
        r = (nz.mean() if len(nz) else 0.0) * w
        yy, xx = np.mgrid[0:h, 0:w] + 0.5
        cov = ((xx - w / 2) ** 2 + (yy - h / 2) ** 2 <= r * r).astype(np.float64)
    else:
        raise ValueError("style must be spectrum, matrix or circle")
    if isinstance(stops, int):
        stops = [((stops >> 16) & 255, (stops >> 8) & 255, stops & 255)] * 3
    img = cov[:, :, None] * gradient_columns(stops, w)[None, :, :]
    return area_average(np.floor(img + 0.5).astype(np.uint8), cols, rows)


# ---------- capture ----------

class CaptureError(RuntimeError):
    pass


QIMAGE_BGRA = {4, 5, 6}        # Format_RGB32, ARGB32, ARGB32_Premultiplied (little endian BGRA)
QIMAGE_RGBA = {16, 17, 18}     # RGBX8888, RGBA8888, RGBA8888_Premultiplied


def raw_to_rgb(data: bytes, width: int, height: int, stride: int, fmt: int) -> np.ndarray:
    """KWin ScreenShot2 raw image to H x W x 3 uint8."""
    a = np.frombuffer(data, np.uint8)[:stride * height].reshape(height, stride)[:, :width * 4].reshape(height, width, 4)
    if fmt in QIMAGE_BGRA:
        return a[:, :, [2, 1, 0]]
    if fmt in QIMAGE_RGBA:
        return a[:, :, :3]
    raise CaptureError(f"unsupported QImage format {fmt}")


class KWinCapture:
    """org.kde.KWin.ScreenShot2 over the session bus (needs jeepney and the .desktop permission)."""
    name = "kwin"

    def __init__(self, screen: str | None = None):
        try:
            from jeepney import DBusAddress, new_method_call  # noqa: F401
            from jeepney.io.blocking import open_dbus_connection
        except ImportError as e:
            raise CaptureError("jeepney not installed") from e
        if not os.environ.get("DBUS_SESSION_BUS_ADDRESS") and not os.environ.get("XDG_RUNTIME_DIR"):
            raise CaptureError("no session bus")
        self.screen = screen
        try:
            self.conn = open_dbus_connection(bus="SESSION", enable_fds=True)
        except Exception as e:
            raise CaptureError(f"session bus: {e}") from e
        self.grab()   # fails early when KWin refuses

    def grab(self) -> np.ndarray:
        from jeepney import DBusAddress, new_method_call, MessageType
        addr = DBusAddress("/org/kde/KWin/ScreenShot2", bus_name="org.kde.KWin", interface="org.kde.KWin.ScreenShot2")
        opts = {"native-resolution": ("b", False), "include-cursor": ("b", False)}
        r, w = os.pipe()
        chunks: list[bytes] = []

        def reader():
            with os.fdopen(r, "rb") as f:
                while b := f.read(1 << 20):
                    chunks.append(b)

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        try:
            if self.screen:
                msg = new_method_call(addr, "CaptureScreen", "sa{sv}h", (self.screen, opts, w))
            else:
                msg = new_method_call(addr, "CaptureActiveScreen", "a{sv}h", (opts, w))
            reply = self.conn.send_and_get_reply(msg, timeout=5)
        finally:
            os.close(w)
        t.join(5)
        if reply.header.message_type == MessageType.error:
            raise CaptureError(f"KWin refused: {reply.body}")
        res = {k: v[1] for k, v in reply.body[0].items()}
        if res.get("type", "raw") != "raw":
            raise CaptureError(f"unexpected result type {res.get('type')}")
        return raw_to_rgb(b"".join(chunks), int(res["width"]), int(res["height"]), int(res["stride"]),
                          int(res["format"]))

    def close(self):
        self.conn.close()


class GrimCapture:
    name = "grim"

    def __init__(self, output: str | None = None):
        if not shutil.which("grim"):
            raise CaptureError("grim not found")
        self.cmd = ["grim", "-t", "ppm"] + (["-o", output] if output else []) + ["-"]
        self.grab()

    def grab(self) -> np.ndarray:
        from PIL import Image
        p = subprocess.run(self.cmd, capture_output=True, timeout=5)
        if p.returncode != 0 or not p.stdout:
            raise CaptureError(f"grim failed: {p.stderr.decode(errors='replace').strip()}")
        return np.asarray(Image.open(io.BytesIO(p.stdout)).convert("RGB"))

    def close(self):
        pass


class SpectacleCapture:
    name = "spectacle"

    def __init__(self, output: str | None = None):
        if not shutil.which("spectacle"):
            raise CaptureError("spectacle not found")
        self.dir = tempfile.mkdtemp(prefix="hallboard-")
        self.path = os.path.join(self.dir, "screen.png")
        self.grab()

    def grab(self) -> np.ndarray:
        from PIL import Image
        if os.path.exists(self.path):
            os.remove(self.path)
        p = subprocess.run(["spectacle", "-b", "-n", "-f", "-o", self.path], capture_output=True, timeout=15)
        if p.returncode != 0 or not os.path.exists(self.path):
            raise CaptureError(f"spectacle failed: {p.stderr.decode(errors='replace').strip()}")
        with Image.open(self.path) as im:
            return np.asarray(im.convert("RGB"))

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


BACKENDS = (KWinCapture, GrimCapture, SpectacleCapture)


def open_capture(output: str | None = None, backends=BACKENDS):
    """First backend that works. Raises CaptureError listing why each one failed."""
    errors = []
    for cls in backends:
        try:
            return cls(output)
        except Exception as e:
            errors.append(f"{cls.name}: {e}")
    raise CaptureError("no screen capture backend: " + "; ".join(errors))


# ---------- device helpers ----------

def supports_light_sync(kb) -> bool:
    """supportsLightSync: GET 0x8F answer byte 11 == 1 (USB only)."""
    r = kb.t.query([GET_USB_VERSION])
    return bool(r and r[0] == GET_USB_VERSION and len(r) > 11 and r[11] == 1)


# ---------- threads ----------

class _SyncThread(threading.Thread):
    def __init__(self, kb, layout: str = "row", restore=None,
                 on_frame: Callable[[np.ndarray], None] | None = None,
                 on_error: Callable[[Exception], None] | None = None):
        super().__init__(daemon=True)
        self.kb, self.layout, self.restore = kb, layout, restore
        self.on_frame, self.on_error = on_frame, on_error
        self._halt = threading.Event()
        self.error: Exception | None = None
        self.frames_sent = 0

    def stop(self, join: bool = True, timeout: float = 2.0) -> None:
        self._halt.set()
        if join and self.is_alive() and threading.current_thread() is not self:
            self.join(timeout)

    @property
    def stopped(self) -> bool:
        return self._halt.is_set()

    def send_grid(self, grid: np.ndarray) -> None:
        self.kb.send_sync_colors(grid_to_payload(grid, self.layout))
        self.frames_sent += 1
        if self.on_frame:
            self.on_frame(grid)

    def run(self):
        try:
            self.loop()
        except Exception as e:
            self.error = e
            if self.on_error:
                self.on_error(e)
        finally:
            self.cleanup()
            if self.restore is not None:
                try:
                    self.kb.set_light(self.restore)
                except Exception:
                    pass

    def loop(self):
        raise NotImplementedError

    def cleanup(self):
        pass


class MusicSync(_SyncThread):
    """Spectrum of the default output, ~30 ms per frame."""

    def __init__(self, kb, period: float = 0.03, style: str = "spectrum", color: int | None = None,
                 color_speed: int = 1, analyzer: BandAnalyzer | None = None, cmd: Sequence[str] = PAREC_CMD,
                 **kw):
        super().__init__(kb, **kw)
        self.period, self.style, self.color = period, style, color
        self.cycle = ColorCycle(color_speed)
        self.analyzer = analyzer or BandAnalyzer()
        self.cmd = list(cmd)
        self.samples = collections.deque(maxlen=self.analyzer.fft_size)
        self.proc: subprocess.Popen | None = None

    def _reader(self):
        buf = b""
        while not self.stopped:
            data = self.proc.stdout.read(1024)
            if not data:
                break
            buf += data
            n = len(buf) // 4 * 4
            self.samples.extend(np.frombuffer(buf[:n], "<f4").tolist())
            buf = buf[n:]

    def loop(self):
        try:
            self.proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except FileNotFoundError as e:
            raise RuntimeError("parec not found (pipewire-pulse / libpulse)") from e
        threading.Thread(target=self._reader, daemon=True).start()
        nxt = time.monotonic()
        while not self.stopped:
            if self.proc.poll() is not None:
                raise RuntimeError(f"parec exited with {self.proc.returncode}")
            bands = self.analyzer(np.array(self.samples, dtype=np.float64))
            stops = self.color if self.color is not None else self.cycle.step()
            self.send_grid(render_music(bands, stops, self.style))
            nxt += self.period
            delay = nxt - time.monotonic()
            if delay > 0:
                self._halt.wait(delay)
            else:
                nxt = time.monotonic()

    def cleanup(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(1)
            except subprocess.TimeoutExpired:
                self.proc.kill()


class ScreenSync(_SyncThread):
    """Average colours of a centered crop (default 2.35:1); the latest frame is resent every period."""

    def __init__(self, kb, ratio: float | str = 2.35, period: float = 0.03, output: str | None = None,
                 capture=None, **kw):
        super().__init__(kb, **kw)
        self.ratio = RATIOS[ratio] if isinstance(ratio, str) else float(ratio)
        self.period, self.output = period, output
        self.capture = capture
        self.latest: np.ndarray | None = None
        self.backend: str | None = None

    def _grabber(self):
        try:
            while not self.stopped:
                self.latest = screen_grid(self.capture.grab(), self.ratio)
        except Exception as e:
            self.error = e
            self._halt.set()

    def loop(self):
        if self.capture is None:
            self.capture = open_capture(self.output)
        self.backend = getattr(self.capture, "name", type(self.capture).__name__)
        threading.Thread(target=self._grabber, daemon=True).start()
        while not self.stopped:
            if self.latest is not None:
                self.send_grid(self.latest)
            self._halt.wait(self.period)
        if self.error:
            raise self.error

    def cleanup(self):
        close = getattr(self.capture, "close", None)
        if close:
            close()
