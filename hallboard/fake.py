"""A simulated TK75 V5 for development and tests: nothing here opens a USB or HID device.

FakeTransport answers every query the backend makes from an in-memory state that starts from the
read-only backup in backup/ (when the checkout has one) or from the factory defaults, and applies
every write to that state, so a write followed by a read gives the new value back. It also mimics the
firmware limitation found on the real keyboard: macro data written to slots 1..49 is not kept.

    kb, t = fake_keyboard()          # a protocol.Keyboard on a FakeTransport
    src = FakeEventSource(t)         # input reports for magnet.LiveTravel
    reader = fake_input_reader(t)    # input reports for screen.clear_screen
"""
from __future__ import annotations

import copy
import json
import math
import threading
import time
from pathlib import Path

from .keydata import DEFAULT_FN_MAC, DEFAULT_FN_WIN, DEFAULT_MATRIX
from .protocol import Keyboard, checksum

BACKUP_DIR = Path(__file__).resolve().parent.parent / "backup"
PROFILES = 3
MACRO_BYTES = 256
PERSISTENT_MACRO_SLOTS = (0,)   # what the real firmware keeps

_SIMPLE = {143: "usb_version", 128: "rf_version", 174: "mled_version", 173: "oled_version", 131: "report",
           132: "profile", 133: "ledonoff", 134: "debounce", 135: "ledparam", 136: "sledparam",
           137: "kboption", 145: "sleeptime", 151: "autoosen"}
_TWO_BYTE = {0, 1, 2, 3, 4, 6, 254}
_KEY_SLOTS = [p for p in range(128) if any(DEFAULT_MATRIX[4 * p:4 * p + 4])
              and p not in (90, 91, 92, 96, 97, 98)]


SAMPLE = Path(__file__).resolve().parent / "sample_tk75.json"  # a real TK75 V5 dump, shipped for --fake


def find_backup() -> Path | None:
    files = sorted(BACKUP_DIR.glob("tk75-backup-*.json")) if BACKUP_DIR.is_dir() else []
    if files:
        return files[-1]
    return SAMPLE if SAMPLE.exists() else None


def _row(cmd: int, data: dict[int, int] | None = None) -> list[int]:
    r = [0] * 64
    r[0] = cmd
    for i, v in (data or {}).items():
        r[i] = v
    r[7] = 255 - (sum(r[:7]) & 255)
    return r


def default_magnetism() -> dict[int, list[int]]:
    """Raw tables after a factory reset (step 200): normal, 2.0 / 2.8 / 0.3 mm, RT off."""
    t: dict[int, list[int]] = {}

    def le(vals):
        out = []
        for v in vals:
            out += [v & 255, v >> 8]
        return out

    keyed = lambda v: [v if p in _KEY_SLOTS else 0 for p in range(128)]
    t[7] = [0] * 128
    t[0], t[1] = le(keyed(400)), le(keyed(560))
    t[2], t[3] = le(keyed(40)), le(keyed(40))
    t[6] = le(keyed(60))
    t[4] = le([0] * 128)
    t[10] = [0] * 512
    t[5], t[9] = [0] * 128, [0] * 128
    t[252] = keyed(56)
    t[251] = [0] * 128
    return t


def default_state() -> dict:
    """A plausible state without any backup file (firmware 0x0505, profile 0)."""
    sleep = {8: 120, 9: 0, 10: 176, 11: 4, 12: 144, 13: 6, 14: 144, 15: 6}
    return {
        "usb_version": _row(143, {1: 66, 2: 12, 7: 5, 8: 5}),
        "rf_version": _row(128),
        "mled_version": _row(174),
        "oled_version": _row(173, {1: 3, 2: 1}),
        "report": _row(131),
        "profile": _row(132),
        "ledonoff": _row(133),
        "debounce": _row(134),
        "ledparam": [135, 1, 2, 4, 7, 250, 255, 250] + [0] * 56,
        "sledparam": [136, 1, 2, 4, 7, 250, 255, 250] + [0] * 56,
        "kboption": _row(137),
        "sleeptime": [145, 0, 0, 0, 0, 0, 0, 0] + [sleep.get(i, 0) for i in range(8, 64)],
        "autoosen": _row(151),
        "keymatrix": {str(p): list(DEFAULT_MATRIX) for p in range(PROFILES)},
        "fn": {"0-0": list(DEFAULT_FN_WIN), "1-0": list(DEFAULT_FN_MAC)},
        "macros": {},
        "userpic": {},
        "magnetism": {str(k): v for k, v in default_magnetism().items()},
    }


def load_state(path: str | Path | None = None) -> dict:
    p = Path(path) if path else find_backup()
    if p and p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return default_state()


class FakeTransport:
    """Drop-in replacement for protocol.Transport."""

    def __init__(self, state: dict | None = None, backup: str | Path | None = None):
        s = copy.deepcopy(state) if state is not None else load_state(backup)
        self.lock = threading.RLock()
        self.simple = {c: list(s[k][:64]) + [0] * (64 - len(s[k][:64])) for c, k in _SIMPLE.items() if k in s}
        for c, k in _SIMPLE.items():
            self.simple.setdefault(c, _row(c))
        self.profile = self.simple[132][1] if self.simple[132][1] < PROFILES else 0
        self.keymatrix: dict[tuple[int, int], list[int]] = {}
        for p in range(PROFILES):
            m = s.get("keymatrix", {}).get(str(p)) or list(DEFAULT_MATRIX)
            self.keymatrix[(p, 0)] = list(m[:512])
            for sub in (1, 2, 3):
                self.keymatrix[(p, sub)] = [0] * 512
        self.fn = {(0, 0): list(DEFAULT_FN_WIN), (1, 0): list(DEFAULT_FN_MAC)}
        for k, v in s.get("fn", {}).items():
            sys_, layer = (int(x) for x in k.split("-"))
            self.fn[(sys_, layer)] = list(v[:512])
        self.macros: dict[int, list[int]] = {}
        for k, v in s.get("macros", {}).items():
            buf = list(v[:MACRO_BYTES])
            self.macros[int(k)] = buf + [0] * (MACRO_BYTES - len(buf))
        self.userpic = {int(k): list(v[:384]) + [0] * (384 - len(v[:384])) for k, v in s.get("userpic", {}).items()}
        mag = {int(k): list(v) for k, v in s.get("magnetism", {}).items()} or default_magnetism()
        self.mag = {p: copy.deepcopy(mag) for p in range(PROFILES)}
        self.sent: list[list[int]] = []
        self.queries: list[list[int]] = []
        self.mag_report = False
        self.cal_max = False
        self.cal_started = 0.0
        self.erase_started: float | None = None
        self.sync_frames = 0
        self.screen_bytes = 0
        self.clock_set = None
        self.sysinfo = None
        self.screen_language = 0
        self.gif_frames = 0
        self.closed = False
        self.t0 = time.monotonic()

    # ---- Transport API ----
    def close(self):
        self.closed = True

    def send(self, cmd, bit=7, pause=0.0):
        pkt = self._wire(cmd, bit)
        with self.lock:
            self.sent.append(pkt)
            if len(self.sent) > 20000:
                del self.sent[:10000]
            self._apply(pkt, bit)
        return True

    def query(self, cmd, bit=7, pause=0.0):
        pkt = self._wire(cmd, bit)
        with self.lock:
            self.queries.append(pkt)
            if len(self.queries) > 20000:
                del self.queries[:10000]
            return self._answer(pkt)

    def clear(self):
        self.sent.clear()
        self.queries.clear()

    # ---- helpers ----
    @staticmethod
    def _wire(cmd, bit):
        pkt = checksum(list(cmd), bit)
        return pkt + [0] * (64 - len(pkt))

    def _table(self, op, profile=None):
        mag = self.mag[self.profile if profile is None else profile]
        if op not in mag:
            mag[op] = [0] * (512 if op == 10 else 256 if op in _TWO_BYTE else 128)
        return mag[op]

    def _travel(self) -> list[int]:
        """Synthetic op 254 values: a slow wave over the board, or a calibration sweep."""
        now = time.monotonic()
        vals = [0] * 128
        if self.cal_max:
            el = now - self.cal_started
            for i, p in enumerate(_KEY_SLOTS):
                vals[p] = int(max(0, min(420, (el - i * 0.04) * 900)))
        else:
            el = now - self.t0
            for i, p in enumerate(_KEY_SLOTS):
                v = math.sin(el * 2.0 - i * 0.35)
                vals[p] = int(max(0.0, v) ** 3 * 660)
        return vals

    def _answer(self, p):
        c = p[0]
        if c in _SIMPLE:
            if c == 132:
                self.simple[132][1] = self.profile
            return list(self.simple[c])
        if c == 229:
            op, page = p[1], p[3]
            if op == 254:
                data = []
                for v in self._travel():
                    data += [v & 255, v >> 8]
            else:
                data = self._table(op)
            part = data[page * 64:(page + 1) * 64]
            return part + [0] * (64 - len(part))
        if c == 138:
            m = self.keymatrix.get((p[1], p[4]), [0] * 512)
            part = m[p[3] * 64:(p[3] + 1) * 64]
            return part + [0] * (64 - len(part))
        if c == 144:
            m = self.fn.get((p[1], p[2]), [0] * 512)
            part = m[p[4] * 64:(p[4] + 1) * 64]
            return part + [0] * (64 - len(part))
        if c == 139:
            buf = self.macros.get(p[1], [255] * MACRO_BYTES)
            part = buf[p[2] * 64:(p[2] + 1) * 64]
            return part + [0] * (64 - len(part))
        if c == 140:
            buf = self.userpic.get(p[1], [0] * 384)
            part = buf[p[3] * 64:(p[3] + 1) * 64]
            return part + [0] * (64 - len(part))
        if c == 165:   # screen handshake: ready unless an erase is running
            ready = self.erase_started is None or time.monotonic() - self.erase_started > 1.5
            return [165, 1 if ready else 0] + [0] * 62
        if c == 172:
            self.erase_started = time.monotonic()
            return [172, 0xAA, 0xAA, 0x55, 0x55] + [0] * 59
        if c == 169:
            return [169] + [0] * 63
        return None

    def _apply(self, p, bit):
        c = p[0]
        s = self.simple
        if c == 9:
            s[137][1:6] = p[1:6]
        elif c == 3:
            s[131][2] = p[2]
        elif c == 6:
            s[134][1] = p[1]
        elif c == 17:
            s[145][8:16] = p[8:16]
        elif c == 23:
            s[151][1] = p[1]
        elif c == 4:
            if p[1] < PROFILES:
                self.profile = p[1]
        elif c == 7:
            s[135][1:8] = p[1:8]
        elif c == 8:
            s[136][1:8] = p[1:8]
        elif c == 1:
            self._factory_reset()
        elif c == 10:
            profile, pos, sub = p[1], p[2], p[6]
            m = self.keymatrix.setdefault((profile, sub), [0] * 512)
            if pos == 255:
                idx, n = p[3], p[4]
                m[idx * 56:idx * 56 + n] = p[8:8 + n]
                del m[512:]
            elif pos < 128:
                m[4 * pos:4 * pos + 4] = p[8:12]
        elif c == 16:
            sys_, layer, pos = p[1], p[2], p[3]
            m = self.fn.setdefault((sys_, layer), [0] * 512)
            if pos == 255:
                idx = p[4]
                n = 56 if idx < 9 else 0
                m[idx * 56:idx * 56 + n] = p[8:8 + n]
                del m[512:]
            elif pos < 128:
                m[4 * pos:4 * pos + 4] = p[8:12]
        elif c == 11:
            idx, chunk, last = p[1], p[2], p[4]
            buf = self.macros.setdefault(idx, [0] * MACRO_BYTES)
            if chunk == 0:
                buf[:] = [0] * MACRO_BYTES
            buf[chunk * 56:chunk * 56 + 56] = p[8:64]
            del buf[MACRO_BYTES:]
            buf += [0] * (MACRO_BYTES - len(buf))
            if last and idx not in PERSISTENT_MACRO_SLOTS:
                self.macros[idx] = [0] * MACRO_BYTES   # the firmware does not keep it
        elif c == 12:
            slot, idx, n = p[1], p[3], p[4]
            buf = self.userpic.setdefault(slot, [0] * 384)
            buf[idx * 56:idx * 56 + n] = p[8:8 + n]
            del buf[384:]
        elif c == 18:
            if p[3] == 1:
                self.gif_frames = max(self.gif_frames, p[1] + 1)
            else:
                self.gif_frames = 0
        elif c == 15:
            if p[4]:
                self.sync_frames += 1
        elif c == 27:
            self.mag_report = bool(p[1])
        elif c == 28:
            pass
        elif c == 30:
            self.cal_max = bool(p[1])
            if self.cal_max:
                self.cal_started = time.monotonic()
        elif c == 37:
            self.screen_bytes += p[6]
        elif c == 40:
            self.clock_set = (p[8] << 8 | p[9], p[10], p[11], p[12], p[13], p[14])
        elif c == 34:
            self.sysinfo = list(p[8:22])
        elif c == 39:
            self.screen_language = p[1]
        elif c == 101:
            op, bulk, idx = p[1], p[2], p[3]
            if bulk:
                t = self._table(op)
                n = len(t) - idx * 56
                if n > 0:
                    t[idx * 56:idx * 56 + min(56, n)] = p[8:8 + min(56, n)]
            elif op == 8:
                t = self._table(10)
                for r in range(4):
                    t[r * 128 + idx] = p[8 + r]
            elif op in _TWO_BYTE:
                self._table(op)[2 * idx:2 * idx + 2] = p[8:10]
            else:
                self._table(op)[idx] = p[8]

    def _factory_reset(self):
        for p in range(PROFILES):
            self.keymatrix[(p, 0)] = list(DEFAULT_MATRIX)
            for sub in (1, 2, 3):
                self.keymatrix[(p, sub)] = [0] * 512
            self.mag[p] = default_magnetism()
        self.fn = {(0, 0): list(DEFAULT_FN_WIN), (1, 0): list(DEFAULT_FN_MAC)}
        self.simple[135][1:8] = [1, 2, 4, 7, 250, 255, 250]
        self.simple[136][1:8] = [1, 2, 4, 7, 250, 255, 250]
        self.simple[137][1:6] = [0, 0, 0, 0, 0]
        self.simple[131][2] = 0
        self.simple[151][1] = 0
        self.profile = 0


class FakeEventSource:
    """Input reports `1B lo hi` of the travel stream while cmd 27 is on (for magnet.LiveTravel)."""

    def __init__(self, t: FakeTransport, step: int = 200):
        self.t, self.step = t, step
        self.t0 = time.monotonic()

    def read(self, size: int, timeout_ms: int = 0):
        time.sleep(min(timeout_ms, 30) / 1000)
        if not self.t.mag_report:
            return []
        el = time.monotonic() - self.t0
        mm = max(0.0, math.sin(el * 2.2)) * 3.3
        raw = int(mm * self.step)
        return [27, raw & 255, raw >> 8] + [0] * (size - 3)

    def close(self):
        pass


def fake_input_reader(t: FakeTransport, erase_seconds: float = 1.5):
    """A screen.InputReader that reports `2C 00 00` once the erase has run for `erase_seconds`."""
    def read(timeout: float):
        time.sleep(min(timeout, 0.1))
        if t.erase_started is not None and time.monotonic() - t.erase_started >= erase_seconds:
            return [44, 0, 0] + [0] * 61
        return None
    return read


def fake_keyboard(state: dict | None = None, backup: str | Path | None = None) -> tuple[Keyboard, FakeTransport]:
    t = FakeTransport(state, backup)
    kb = Keyboard(t)
    kb.identify()
    t.clear()
    return kb, t


class FakeCollector:
    """Plausible system metrics for SysInfoPusher without /proc (simulation on any OS)."""

    def __init__(self):
        self.t0 = time.monotonic()

    def prime(self) -> None:
        pass

    def collect(self):
        from .sysinfo import GIB, SysInfo
        el = time.monotonic() - self.t0
        return SysInfo(disk_free=812 * GIB, disk_total=1863 * GIB, mem_used=int((11.5 + math.sin(el / 9)) * GIB),
                       mem_total=31 * GIB, cpu_pct=18 + 12 * abs(math.sin(el / 4)), cpu_temp=52 + 6 * math.sin(el / 7),
                       net_rx_rate=350_000 * (1 + math.sin(el)), net_tx_rate=40_000)


FAKE_PAREC = ("import math, struct, sys, time\n"
              "t = 0\n"
              "while True:\n"
              "    buf = b''.join(struct.pack('<f', 0.4 * math.sin(t * (0.03 + 0.02 * math.sin(t / 40000))) "
              "* (0.5 + 0.5 * math.sin(t / 9000))) for t in range(t, t + 441))\n"
              "    t += 441\n"
              "    try:\n"
              "        sys.stdout.buffer.write(buf); sys.stdout.flush()\n"
              "    except (BrokenPipeError, OSError):\n"
              "        break\n"
              "    time.sleep(0.01)\n")


def fake_parec_cmd() -> list[str]:
    """A stand-in for parec that writes a synthetic float32 signal (for MusicSync in simulation)."""
    import sys
    return [sys.executable, "-c", FAKE_PAREC]


class FakeCapture:
    """A moving colour gradient instead of a screen capture (for ScreenSync in simulation)."""
    name = "simulated"

    def __init__(self, output=None):
        self.t0 = time.monotonic()

    def grab(self):
        import numpy as np
        time.sleep(0.03)
        el = time.monotonic() - self.t0
        h, w = 90, 240
        x = np.linspace(0, 1, w)[None, :]
        y = np.linspace(0, 1, h)[:, None]
        r = 127 + 127 * np.sin(6.28 * (x + el * 0.2))
        g = 127 + 127 * np.sin(6.28 * (y + x * 0.5 + el * 0.13) + 2)
        b = 127 + 127 * np.sin(6.28 * (x * 0.7 - el * 0.17) + 4) + 0 * y
        return np.dstack([r + 0 * y, g, b]).astype(np.uint8)

    def close(self):
        pass
