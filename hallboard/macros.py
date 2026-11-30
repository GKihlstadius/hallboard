"""Macro buffers (keys.md section 2).

A macro slot holds up to 256 bytes: a little endian u16 repeat count, then one record per action, each
carrying the delay that follows the action. Zero filled after the last record.

    key or mouse button, delay <= 127 ms   [code, down<<7 | delay]
    key or mouse button, delay > 127 ms    [code, down<<7, delay lo, delay hi]
    mouse move, delay <= 127 ms            [249, delay, dx, dy]
    mouse move, delay > 127 ms             [249, 0, dx, dy, delay lo, delay hi]

`code` is a HID keyboard usage (4..239) or a mouse button (240 left, 241 right, 242 middle, 243 back,
244 forward). This follows the vendor app's encoder (macroEventToByte). Its decoder (buffToMacroEvents)
reads the 4-byte mouse move delay as `b1 >> 1`, which contradicts the encoder; which side the firmware
follows is unknown. `decode` follows the encoder by default; pass `mouse_delay_shift=True` for the
decoder's reading.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Union

__all__ = ["MAX_SLOTS", "MAX_BYTES", "MAX_DELAY", "MAX_REPEAT", "MIN_DELAY", "VENDOR_UI_LIMIT",
           "MOUSE_BUTTONS", "KeyEvent", "MouseButton", "MouseMove", "Delay", "Event", "Macro",
           "encode", "decode", "is_blank", "record_size"]

MAX_SLOTS = 50          # macro slots 0..49, shared by all profiles and Fn layers
MAX_BYTES = 256         # whole buffer including the 2-byte repeat count
MAX_DELAY = 65535       # ms
MAX_REPEAT = 65535
MIN_DELAY = 1           # a written delay of 0 is ambiguous for the decoder, so 0 is raised to 1
VENDOR_UI_LIMIT = 248   # record bytes the vendor UI accepts (checkUiMacroListIsFull)

MOUSE_BUTTONS = {"left": 240, "right": 241, "middle": 242, "back": 243, "forward": 244}
_BUTTON_BY_CODE = {v: k for k, v in MOUSE_BUTTONS.items()}
_MOVE = 249


@dataclass(frozen=True)
class KeyEvent:
    usage: int              # HID keyboard usage 4..239
    down: bool = True

    def __post_init__(self):
        if not isinstance(self.usage, int) or not 4 <= self.usage <= 239:
            raise ValueError(f"keyboard usage must be 4..239, got {self.usage!r}")


@dataclass(frozen=True)
class MouseButton:
    button: str             # left, right, middle, back, forward
    down: bool = True

    def __post_init__(self):
        if self.button not in MOUSE_BUTTONS:
            raise ValueError(f"unknown mouse button {self.button!r}")


@dataclass(frozen=True)
class MouseMove:
    dx: int
    dy: int

    def __post_init__(self):
        for n in ("dx", "dy"):
            v = getattr(self, n)
            if not isinstance(v, int) or not -128 <= v <= 127:
                raise ValueError(f"{n} must be -128..127, got {v!r}")


@dataclass(frozen=True)
class Delay:
    ms: int

    def __post_init__(self):
        if not isinstance(self.ms, int) or self.ms < 0:
            raise ValueError(f"delay must be a non-negative int, got {self.ms!r}")


Event = Union[KeyEvent, MouseButton, MouseMove, Delay]
_Action = Union[KeyEvent, MouseButton, MouseMove]


@dataclass
class Macro:
    """A list of events and a repeat count. Actions are normally each followed by a Delay (as `decode`
    returns them); on encode consecutive delays are added up and an action without one gets 1 ms."""
    events: list[Event] = field(default_factory=list)
    repeat: int = 1

    def actions(self) -> list[tuple[_Action, int]]:
        """(action, delay in ms) pairs as they will be written."""
        out: list[list] = []
        for e in self.events:
            if isinstance(e, Delay):
                if not out:
                    raise ValueError("a macro cannot start with a delay")
                out[-1][1] += e.ms
            else:
                out.append([e, 0])
        pairs = []
        for a, d in out:
            if d > MAX_DELAY:
                raise ValueError(f"delay after {a} is {d} ms, the maximum is {MAX_DELAY}")
            pairs.append((a, max(MIN_DELAY, d)))
        return pairs

    @property
    def size(self) -> int:
        """Encoded size in bytes, including the repeat count."""
        return 2 + sum(record_size(a, d) for a, d in self.actions())


def record_size(action: _Action, delay: int) -> int:
    if isinstance(action, MouseMove):
        return 4 if delay <= 127 else 6
    return 2 if delay <= 127 else 4


def _record(action: _Action, a: int) -> list[int]:
    if isinstance(action, MouseMove):
        r = [_MOVE, a if a <= 127 else 0, action.dx & 255, action.dy & 255]
        return r + [a & 255, a >> 8] if a > 127 else r
    code = action.usage if isinstance(action, KeyEvent) else MOUSE_BUTTONS[action.button]
    down = 0x80 if action.down else 0
    if a <= 127:
        return [code, down | a]
    return [code, down, a & 255, a >> 8]


def encode(macro: Macro, pad: bool = False, strict: bool = False) -> bytes:
    """Macro to the slot buffer. Raises ValueError when it does not fit in 256 bytes (with `strict`, when
    it exceeds the vendor UI limit of 248 record bytes). `pad` zero fills to 256 bytes."""
    if not isinstance(macro.repeat, int) or not 0 <= macro.repeat <= MAX_REPEAT:
        raise ValueError(f"repeat must be 0..{MAX_REPEAT}, got {macro.repeat!r}")
    out = [macro.repeat & 255, macro.repeat >> 8]
    for action, delay in macro.actions():
        out += _record(action, delay)
    if len(out) > MAX_BYTES:
        raise ValueError(f"macro is {len(out)} bytes, the maximum is {MAX_BYTES}")
    if strict and len(out) - 2 > VENDOR_UI_LIMIT:
        raise ValueError(f"macro has {len(out) - 2} record bytes, the vendor UI allows {VENDOR_UI_LIMIT}")
    if pad:
        out += [0] * (MAX_BYTES - len(out))
    return bytes(out)


def is_blank(raw: Iterable[int]) -> bool:
    """True for a never written slot (all 0xFF, erased flash) or an all-zero buffer."""
    b = bytes(raw)
    return not b or all(x == 0xFF for x in b) or not any(b)


def _s8(v: int) -> int:
    return v - 256 if v > 127 else v


def decode(raw: Iterable[int], mouse_delay_shift: bool = False) -> Macro:
    """Slot buffer to Macro, like buffToMacroEvents: stops at 4 zero bytes, drops zero delays and skips
    records whose code is neither a key (4..239) nor a mouse button (240..244). A blank slot gives an
    empty macro with repeat 0."""
    t = bytes(raw)
    if is_blank(t) or len(t) < 2:
        return Macro([], 0)
    repeat = t[0] | t[1] << 8
    events: list[Event] = []
    i = 2
    while i < len(t):
        s = (t[i:i + 4] + b"\0\0\0\0")[:4]
        if s == b"\0\0\0\0":
            break
        b0, b1 = s[0], s[1]
        if b0 == _MOVE:
            events.append(MouseMove(_s8(s[2]), _s8(s[3])))
            if b1:
                delay = b1 >> 1 if mouse_delay_shift else b1
                i += 4
            else:
                tail = (t[i + 4:i + 6] + b"\0\0")[:2]
                delay = tail[0] | tail[1] << 8
                i += 6
        else:
            down = b1 > 127
            if 4 <= b0 <= 239:
                events.append(KeyEvent(b0, down))
            elif b0 in _BUTTON_BY_CODE:
                events.append(MouseButton(_BUTTON_BY_CODE[b0], down))
            if b1 & 0x7F:
                delay = b1 & 0x7F
                i += 2
            else:
                delay = s[2] | s[3] << 8
                i += 4
        if delay:
            events.append(Delay(delay))
    return Macro(events, repeat)
