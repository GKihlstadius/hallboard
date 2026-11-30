"""Key codes, the 4-byte key matrix encoding and the TK75 V5 layout.

Every matrix position (normal layer, Fn layer, DKS/MT sub-profiles) holds 4 bytes; byte 0 is the type.
`decode` and `encode` convert between those bytes and `KeyAction` objects. The classification follows the
vendor app's matrixToConfigs match order (rea/index.js 82689), and every action stores enough to give back
the exact bytes, so decode then encode is byte identical for any input, including codes the app does not
know. `app_config` replicates the vendor classification itself (type and name) for comparison and for the
"system key" rule on the Fn layer.

Source: rea/specs/keys.md. Raw tables are in hallboard/keydata.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Iterable, Mapping, Sequence

from .keydata import (BASE_CLASS_MATRIX, BR, DEFAULT_FN_MAC, DEFAULT_FN_WIN, DEFAULT_MATRIX, LAYOUT_RAW, PA,
                      SWITCH_TYPES, UM)

__all__ = [
    "BR", "PA", "UM", "SWITCH_TYPES", "DEFAULT_MATRIX", "DEFAULT_FN_WIN", "DEFAULT_FN_MAC", "BASE_CLASS_MATRIX",
    "POSITIONS", "HID_NAMES", "CONSUMER_NAMES", "SYSTEM_NAMES", "FUNCTIONS", "MOUSE_NAMES", "PROFILE_OPS",
    "CODE_NAMES", "USAGE_BY_CODE", "KNOB_POSITIONS", "UNDRAWN_POSITIONS", "LAYOUT", "KNOB", "PICKER",
    "MacroMode", "KeyAction", "Disabled", "Key", "Combo", "Consumer", "System", "Mouse", "Macro", "Internal",
    "Lighting", "Profile", "ModTap", "Gamepad", "Unknown", "LayoutKey", "PickerEntry", "PickerCategory",
    "encode", "decode", "app_config", "hid_to_matrix", "matrix_to_hid", "pos_of_hid", "pos_of_code",
    "hid_at_pos", "code_at", "name_of", "matrix_to_actions", "actions_to_matrix", "function_action",
]

Code = tuple[int, int, int, int]
POSITIONS = len(DEFAULT_MATRIX) // 4  # 128

# ---------------------------------------------------------------------------------------------------------
# Name tables (English display names; a GUI can translate them)
# ---------------------------------------------------------------------------------------------------------

HID_NAMES: dict[int, str] = {
    0x01: "ErrorRollOver", 0x02: "POSTFail", 0x03: "ErrorUndefined",
    **{0x04 + i: chr(ord("A") + i) for i in range(26)},
    **{0x1E + i: str((i + 1) % 10) for i in range(10)},
    0x28: "Enter", 0x29: "Esc", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Space", 0x2D: "-", 0x2E: "=",
    0x2F: "[", 0x30: "]", 0x31: "\\", 0x32: "ISO #", 0x33: ";", 0x34: "'", 0x35: "`", 0x36: ",", 0x37: ".",
    0x38: "/", 0x39: "Caps Lock",
    **{0x3A + i: f"F{i + 1}" for i in range(12)},
    0x46: "Print Screen", 0x47: "Scroll Lock", 0x48: "Pause", 0x49: "Insert", 0x4A: "Home", 0x4B: "Page Up",
    0x4C: "Delete", 0x4D: "End", 0x4E: "Page Down", 0x4F: "Right", 0x50: "Left", 0x51: "Down", 0x52: "Up",
    0x53: "Num Lock", 0x54: "Num /", 0x55: "Num *", 0x56: "Num -", 0x57: "Num +", 0x58: "Num Enter",
    **{0x59 + i: f"Num {i + 1}" for i in range(9)},
    0x62: "Num 0", 0x63: "Num .", 0x64: "ISO \\", 0x65: "Menu", 0x66: "Power", 0x67: "Num =",
    **{0x68 + i: f"F{13 + i}" for i in range(12)},
    0x74: "Execute", 0x75: "Help", 0x76: "Props", 0x77: "Select", 0x78: "Stop", 0x79: "Again", 0x7A: "Undo",
    0x7B: "Cut", 0x7C: "Copy", 0x7D: "Paste", 0x7E: "Find", 0x7F: "Mute", 0x80: "Volume Up",
    0x81: "Volume Down", 0x82: "Locking Caps Lock", 0x83: "Locking Num Lock", 0x84: "Locking Scroll Lock",
    0x85: "Num ,", 0x86: "Num = (AS/400)", 0x87: "Ro", 0x88: "Kana", 0x89: "Yen", 0x8A: "Henkan",
    0x8B: "Muhenkan", 0x8C: "Num , (JP)", 0x8D: "International 7", 0x8E: "International 8",
    0x8F: "International 9", 0x90: "Hangul/English", 0x91: "Hanja", 0x92: "Katakana", 0x93: "Hiragana",
    0x94: "Zenkaku/Hankaku", 0x95: "Lang 6", 0x96: "Lang 7", 0x97: "Lang 8", 0x98: "Lang 9",
    0x99: "Alt Erase", 0x9A: "SysReq", 0x9B: "Cancel", 0x9C: "Clear", 0x9D: "Prior", 0x9E: "Return",
    0x9F: "Separator", 0xA0: "Out", 0xA1: "Oper", 0xA2: "Clear/Again", 0xA3: "CrSel", 0xA4: "ExSel",
    0xB0: "Num 00", 0xB1: "Num 000", 0xB6: "Num (", 0xB7: "Num )", 0xBB: "Num Backspace",
    0xE0: "Left Ctrl", 0xE1: "Left Shift", 0xE2: "Left Alt", 0xE3: "Left Win", 0xE4: "Right Ctrl",
    0xE5: "Right Shift", 0xE6: "Right Alt", 0xE7: "Right Win",
}

CONSUMER_NAMES: dict[int, str] = {
    0x0030: "Power", 0x006F: "Screen brightness up", 0x0070: "Screen brightness down",
    0x00B3: "Fast forward", 0x00B4: "Rewind", 0x00B5: "Next track", 0x00B6: "Previous track",
    0x00B7: "Stop", 0x00B8: "Eject", 0x00CD: "Play/Pause", 0x00E2: "Mute", 0x00E9: "Volume up",
    0x00EA: "Volume down", 0x0183: "Media player", 0x018A: "Mail", 0x0192: "Calculator",
    0x0194: "My computer", 0x0196: "Web browser", 0x0221: "Search", 0x0223: "Browser home",
    0x0224: "Browser back", 0x0225: "Browser forward", 0x0226: "Browser stop", 0x0227: "Refresh",
    0x022A: "Bookmarks", 0x029F: "Mission Control", 0x02A0: "Launchpad",
}

SYSTEM_NAMES: dict[int, str] = {0x81: "System power", 0x82: "System sleep", 0x83: "System wake"}

# Vendor special function table `a6` plus `Zv` (index.js 10002), in source order: (vendor name, English, bytes).
FUNCTIONS: tuple[tuple[str, str, tuple[int, ...]], ...] = (
    ("上一曲", "Previous track", (3, 0, 182, 0)),
    ("下一曲", "Next track", (3, 0, 181, 0)),
    ("停止", "Stop", (3, 0, 183, 0)),
    ("播放暂停", "Play/Pause", (3, 0, 205, 0)),
    ("播放器", "Media player", (3, 0, 131, 1)),
    ("火力", "Rapid fire", (11, 0, 0, 0)),
    ("狙击键", "Sniper key", ()),
    ("静音", "Mute", (3, 0, 226, 0)),
    ("音量减", "Volume down", (3, 0, 234, 0)),
    ("音量加", "Volume up", (3, 0, 233, 0)),
    ("计算器", "Calculator", (3, 0, 146, 1)),
    ("fn", "Fn", (10, 1, 0, 0)),
    ("邮件", "Mail", (3, 0, 138, 1)),
    ("我的电脑", "My computer", (3, 0, 148, 1)),
    ("搜索", "Search", (3, 0, 33, 2)),
    ("主页", "Browser home", (3, 0, 35, 2)),
    ("亮度减", "Screen brightness down", (3, 0, 112, 0)),
    ("亮度加", "Screen brightness up", (3, 0, 111, 0)),
    ("呼出siri", "Invoke Siri", (18, 0, 227, 44)),
    ("压枪", "Recoil control", (22, 5, 0, 0)),
    ("开关压枪(持续)", "Recoil control toggle (hold)", (22, 6, 255, 0)),
    ("开关压枪(切换)", "Recoil control toggle (switch)", (22, 7, 255, 0)),
    ("枪械切换加", "Next gun profile", (22, 1, 0, 0)),
    ("枪械切换减", "Previous gun profile", (22, 2, 0, 0)),
    ("枪械切换(循环)", "Cycle gun profile", (22, 3, 0, 0)),
    ("系统电源", "System power", (2, 0, 129, 0)),
    ("系统睡眠", "System sleep", (2, 0, 130, 0)),
    ("电脑唤醒", "System wake", (2, 0, 131, 0)),
    ("(", "(", (0, 0, 229, 38)),
    (")", ")", (0, 0, 229, 39)),
    ("{", "{", (0, 225, 47, 0)),
    ("}", "}", (0, 225, 48, 0)),
    ("切换输入法", "Switch input method", (0, 224, 44, 0)),
    ("缩小", "Zoom out", (0, 0, 227, 45)),
    ("放大", "Zoom in", (0, 0, 227, 46)),
    ("AI function", "AI function", (0, 227, 225, 114)),
    ("麦克风开关", "Microphone on/off", (6, 128, 0, 0)),
    ("返回", "Browser back", (3, 0, 36, 2)),
    ("fn锁屏", "Fn lock screen", (10, 13, 0, 0)),
    ("锁屏", "Lock screen", (0, 0, 227, 15)),
    ("r_FN", "Right Fn", (10, 1, 1, 0)),
    ("音量<->键盘亮度", "Volume/backlight swap", (10, 15, 0, 0)),
    ("音量<->键盘亮度2", "Volume/backlight swap 2", (10, 13, 0, 0)),
    ("音量<->键盘亮度3", "Volume/backlight swap 3", (10, 14, 0, 0)),
    ("刷新", "Refresh", (3, 0, 39, 2)),
    ("程序打开1", "Open program 1", (6, 128, 0, 1)),
    ("程序打开2", "Open program 2", (6, 128, 0, 2)),
    ("程序打开3", "Open program 3", (6, 128, 0, 3)),
    ("dpi_loop", "DPI cycle", (20, 0, 0, 0)),
    ("dpi+", "DPI up", (20, 0, 1, 0)),
    ("dpi-", "DPI down", (20, 0, 2, 0)),
    ("dpi_shift", "DPI shift", (20, 0, 4, 0)),
    ("profile_value", "Profile value", (8, 0, 0, 0)),
    ("Profile加", "Next profile", (8, 0, 1, 0)),
    ("Profile减", "Previous profile", (8, 0, 2, 0)),
    ("profile_loop", "Cycle profile", (8, 0, 3, 0)),
    ("profile_exchange", "Profile 1", (8, 0, 4, 0)),
    ("profile_exchange2", "Profile 2", (8, 0, 4, 1)),
    ("profile_exchange3", "Profile 3", (8, 0, 4, 2)),
    ("profile_exchange4", "Profile 4", (8, 0, 4, 3)),
    ("profile_exchange5", "Profile 5", (8, 0, 4, 4)),
    ("Open website", "Open website", (18, 0, 0, 0)),
    ("OLED_FontColor", "OLED font colour", (11, 10, 1, 0)),
    ("OLED_BackColor", "OLED background colour", (11, 10, 2, 0)),
    ("OLED_Confirm", "OLED confirm", (11, 10, 3, 0)),
    ("WIN_L", "Win+L", (0, 0, 227, 15)),
    ("Ctrl_SHIFT_ESC", "Ctrl+Shift+Esc", (0, 224, 225, 41)),
    ("WIN_D", "Win+D", (0, 0, 227, 7)),
    ("WIN_E", "Win+E", (0, 0, 227, 8)),
    ("Ctrl_C", "Ctrl+C", (0, 0, 224, 6)),
    ("Ctrl_V", "Ctrl+V", (0, 0, 224, 25)),
    ("KEYCODE_F13", "F13", (0, 104, 0, 0)),
    ("倒计时", "Countdown timer", (10, 24, 0, 0)),
)
FUNCTION_BY_NAME: dict[str, Code] = {n: c for n, _e, c in FUNCTIONS if c}  # vendor name to bytes
# Qv in the app: values of a6 computed before `倒计时` was merged in, so [10,24,0,0] is not a function there.
_QV: tuple[Code, ...] = tuple(c for n, _e, c in FUNCTIONS if c and n != "倒计时")
_A6_NAME: dict[Code, str] = {}
for _n, _e, _c in FUNCTIONS:
    if _c:
        _A6_NAME.setdefault(_c, _n)  # Object.keys().find: first in source order wins

MOUSE_NAMES: dict[str, str] = {
    "Left": "Mouse left", "Right": "Mouse right", "Middle": "Mouse wheel click", "Forward": "Mouse forward",
    "Back": "Mouse back", "Dpi": "DPI", "WheelForward": "Wheel forward", "WheelBack": "Wheel back",
    "WheelLeft": "Wheel left", "WheelRight": "Wheel right", "Key_1": "Key 1", "Key_2": "Key 2",
    "SCROLLUP": "Wheel up", "SCROLLDOWN": "Wheel down", "XUP": "Mouse X up", "XDOWN": "Mouse X down",
    "YUP": "Mouse Y up", "YDOWN": "Mouse Y down", "AI": "AI assistant", "PRINT_SCREEN": "Print Screen",
    "WIN_D": "Win+D", "DPI_INC": "DPI up", "DPI_DEC": "DPI down", "CTRL_C": "Ctrl+C", "CTRL_V": "Ctrl+V",
    "CTRL_X": "Ctrl+X", "PAIR": "Pair", "Computer": "My computer", "LEDMODELOOP": "Cycle lighting mode",
    "PageUp": "Page Up", "PageDown": "Page Down",
}
_PA_CODE: dict[str, Code] = {k: c for k, _v, _d, c in PA if c}
_PA_GE: dict[str, int] = {k: v for k, v, _d, _c in PA}
_PA_BY_CODE: dict[Code, str] = {}
_PA_GE_BY_CODE: dict[Code, int] = {}
for _k, _v, _d, _c in PA:
    if _c:
        _PA_BY_CODE.setdefault(_c, _k)
        _PA_GE_BY_CODE.setdefault(_c, _v)
_UM_CODE: dict[str, Code] = dict(UM)
_UM_BY_CODE: dict[Code, str] = {}
for _k, _c in UM:
    _UM_BY_CODE.setdefault(_c, _k)

PROFILE_OPS = {0: "Profile value", 1: "Next profile", 2: "Previous profile", 3: "Cycle profile", 4: "Profile"}

# Names for firmware-internal and lighting codes. Entries marked "(unconfirmed)" are inferred from their
# position in the default Fn layers only; the vendor app never names them.
_EXTRA_NAMES: dict[Code, str] = {
    (10, 1, 0, 0): "Fn", (10, 1, 1, 0): "Right Fn", (10, 36, 0, 0): "Right Fn", (10, 5, 0, 0): "Pair",
    (10, 9, 0, 0): "Backlight on/off", (10, 12, 0, 0): "Power save", (10, 13, 0, 0): "Fn lock screen",
    (10, 14, 0, 0): "Volume/backlight swap 3", (10, 15, 0, 0): "Volume/backlight swap",
    (10, 24, 0, 0): "Countdown timer / AI", (10, 32, 0, 0): "Microphone",
    (10, 2, 0, 0): "Reset or Fn lock (unconfirmed)", (10, 3, 0, 0): "Win lock (unconfirmed)",
    (10, 8, 0, 0): "Battery indicator (unconfirmed)",
    (14, 0, 0, 0): "Bluetooth 1 (unconfirmed)", (14, 0, 1, 0): "Bluetooth 2 (unconfirmed)",
    (14, 0, 2, 0): "Bluetooth 3 (unconfirmed)", (14, 0, 5, 0): "2.4 GHz (unconfirmed)",
    (14, 0, 6, 0): "USB (unconfirmed)",
    (13, 1, 0, 0): "Cycle lighting mode", (13, 2, 1, 0): "Backlight brighter", (13, 2, 2, 0): "Backlight dimmer",
    (13, 3, 1, 0): "Lighting speed up (unconfirmed)", (13, 3, 2, 0): "Lighting speed down (unconfirmed)",
    (13, 5, 1, 0): "Lighting colour cycle (unconfirmed)", (13, 6, 0, 0): "LED mode 1", (13, 6, 1, 0): "LED mode 2",
    (19, 0, 0, 0): "Open website (driver)", (19, 3, 1, 0): "Type 19 entry 1 (unknown)",
    (19, 3, 2, 0): "Type 19 entry 2 (unknown)", (19, 3, 3, 0): "Type 19 entry 3 (unknown)",
    (11, 0, 0, 0): "Rapid fire",
}


def _code(raw: Iterable[int]) -> Code:
    t = tuple(int(x) for x in raw)
    if len(t) != 4:
        raise ValueError(f"a key code has 4 bytes, got {len(t)}")
    if any(not 0 <= x <= 255 for x in t):
        raise ValueError(f"key code bytes must be 0..255: {t}")
    return t  # type: ignore[return-value]


def _build_code_names() -> dict[Code, str]:
    names: dict[Code, str] = {}
    for n, e, c in FUNCTIONS:
        if c:
            names.setdefault(c, e)
    for c, n in _EXTRA_NAMES.items():
        names.setdefault(c, n)
    for k, _v, _d, c in PA:
        if c:
            names.setdefault(c, MOUSE_NAMES.get(k, k))
    return names


CODE_NAMES: dict[Code, str] = _build_code_names()

# htmlCode to keyboard usage (first Br entry wins, keyboard usages only)
USAGE_BY_CODE: dict[str, int] = {}
for _h, _l, _v in BR:
    if _h and 0 < _v <= 255:
        USAGE_BY_CODE.setdefault(_h, _v)
USAGE_BY_CODE.setdefault("NumpadEqual", 0x67)


# ---------------------------------------------------------------------------------------------------------
# Identity helpers (hidToMatrix / matrixToHid)
# ---------------------------------------------------------------------------------------------------------

def hid_to_matrix(n: int) -> list[int]:
    """The app's hidToMatrix: <= 255 is a keyboard usage, larger values are the big-endian 4 bytes."""
    if n <= 255:
        return [0, 0, n, 0]
    return [n >> 24 & 255, n >> 16 & 255, n >> 8 & 255, n & 255]


def matrix_to_hid(m: Sequence[int]) -> int:
    """The app's matrixToHid: plain usage, else the mouse table's ge value, else the big-endian u32."""
    m = tuple(m)
    if m[0] == 0 and m[1] == 0 and m[3] == 0:
        return m[2]
    if m in _PA_GE_BY_CODE:
        return _PA_GE_BY_CODE[m]
    return m[0] << 24 | m[1] << 16 | m[2] << 8 | m[3]


def code_at(matrix: Sequence[int], pos: int) -> Code:
    return tuple(matrix[4 * pos:4 * pos + 4])  # type: ignore[return-value]


def pos_of_hid(hid: int, index: int = 0, matrix: Sequence[int] = DEFAULT_MATRIX) -> int | None:
    """Position of the `index`-th occurrence of `hid` (an "original" value) in the default matrix."""
    if hid == 50449664:  # MediaPlayPause duplicate, the app swaps it before lookup
        hid = 50384128
    if hid < 0:  # a mouse table ge value
        want = next((_PA_CODE[k] for k, v in _PA_GE.items() if v == hid and k in _PA_CODE), None)
        if want is None:
            return None
    else:
        want = tuple(hid_to_matrix(hid))
    seen = 0
    for p in range(len(matrix) // 4):
        if code_at(matrix, p) == want:
            if seen == index:
                return p
            seen += 1
    return None


def pos_of_code(html_code: str, matrix: Sequence[int] = DEFAULT_MATRIX) -> int | None:
    """Position of a key by its htmlCode name (Escape, KeyA, AudioVolumeDown, ...)."""
    base, index = html_code, 0
    for suffix in ("_index1", "_2"):
        if html_code.endswith(suffix):
            base, index = html_code[:-len(suffix)], 1
    for h, _l, v in BR:
        if h == base:
            return pos_of_hid(v, index, matrix)
    return None


def hid_at_pos(pos: int, matrix: Sequence[int] = DEFAULT_MATRIX) -> int:
    """The "original" value of a position (0 for unused positions)."""
    return matrix_to_hid(code_at(matrix, pos))


def name_of(code: Sequence[int]) -> str | None:
    return CODE_NAMES.get(tuple(code))  # type: ignore[arg-type]


def _hex(code: Sequence[int]) -> str:
    return "".join(f"{b:02X}" for b in code)


def _usage_name(u: int) -> str:
    return HID_NAMES.get(u, f"0x{u:02X}")


# ---------------------------------------------------------------------------------------------------------
# KeyAction family
# ---------------------------------------------------------------------------------------------------------

class MacroMode(IntEnum):
    REPEAT = 0  # repeat_times: play N times (N from the macro header)
    TOGGLE = 1  # on_off: press to start looping, press again to stop
    HOLD = 2    # touch_repeat: repeat while held (not allowed on knob positions)


MACRO_MODE_NAMES = {MacroMode.REPEAT: "repeat", MacroMode.TOGGLE: "toggle", MacroMode.HOLD: "while held"}


def _byte(name: str, v: int, lo: int = 0, hi: int = 255) -> None:
    if not isinstance(v, int) or not lo <= v <= hi:
        raise ValueError(f"{name} must be an int in {lo}..{hi}, got {v!r}")


@dataclass(frozen=True)
class KeyAction:
    """What a key does. Subclasses hold their data; `code()` gives the 4 matrix bytes."""

    kind = "action"

    def code(self) -> Code:
        raise NotImplementedError

    @property
    def label(self) -> str:
        return _hex(self.code())

    @property
    def app_type(self) -> str | None:
        """The vendor app's config type for these bytes (None when the app would emit nothing)."""
        return app_config(self.code())[0]

    def __str__(self) -> str:
        return self.label


@dataclass(frozen=True)
class Disabled(KeyAction):
    kind = "disabled"

    def code(self) -> Code:
        return (0, 0, 0, 0)

    @property
    def label(self) -> str:
        return "Disabled"


@dataclass(frozen=True)
class Key(KeyAction):
    """A single keyboard usage in the default slot: [0, 0, usage, 0]."""
    usage: int
    kind = "key"

    def __post_init__(self):
        _byte("usage", self.usage, 1)

    def code(self) -> Code:
        return (0, 0, self.usage, 0)

    @property
    def label(self) -> str:
        return _usage_name(self.usage)


@dataclass(frozen=True)
class Combo(KeyAction):
    """[0, k1, k2, k3]: up to three keyboard usages pressed together. Byte 1 is not a modifier mask.

    The slots are kept as stored ([0, u, 0, 0] and [0, 0, u, 0] are both a single key). `Combo.of` builds
    what the vendor's combo picker writes: the picked keys in order from byte 1.
    """
    k1: int = 0
    k2: int = 0
    k3: int = 0
    kind = "combo"

    def __post_init__(self):
        for n in ("k1", "k2", "k3"):
            _byte(n, getattr(self, n))

    @classmethod
    def of(cls, *usages: int) -> "Combo":
        if not 1 <= len(usages) <= 3:
            raise ValueError("a combination has 1 to 3 keys")
        u = list(usages) + [0] * (3 - len(usages))
        return cls(*u)

    @property
    def usages(self) -> tuple[int, ...]:
        return tuple(u for u in (self.k1, self.k2, self.k3) if u)

    def code(self) -> Code:
        return (0, self.k1, self.k2, self.k3)

    @property
    def label(self) -> str:
        return "+".join(_usage_name(u) for u in self.usages) or "Disabled"


@dataclass(frozen=True)
class Consumer(KeyAction):
    """Consumer control usage (media, volume, launch keys): [3, 0, lo, hi]."""
    usage: int
    kind = "consumer"

    def __post_init__(self):
        _byte("usage", self.usage, 0, 0xFFFF)

    def code(self) -> Code:
        return (3, 0, self.usage & 255, self.usage >> 8)

    @property
    def label(self) -> str:
        return CONSUMER_NAMES.get(self.usage, f"Consumer 0x{self.usage:04X}")


@dataclass(frozen=True)
class System(KeyAction):
    """Generic Desktop system control: [2, 0, usage, 0] (0x81 power, 0x82 sleep, 0x83 wake)."""
    usage: int
    kind = "system"

    def __post_init__(self):
        _byte("usage", self.usage)

    def code(self) -> Code:
        return (2, 0, self.usage, 0)

    @property
    def label(self) -> str:
        return SYSTEM_NAMES.get(self.usage, f"System 0x{self.usage:02X}")


@dataclass(frozen=True)
class Mouse(KeyAction):
    """A mouse function by its `pa` table name (Left, Right, Middle, Forward, Back, SCROLLUP, ...)."""
    name: str
    kind = "mouse"

    def __post_init__(self):
        if self.name not in _PA_CODE:
            raise ValueError(f"unknown mouse function {self.name!r}")

    def code(self) -> Code:
        return _PA_CODE[self.name]

    @property
    def label(self) -> str:
        return MOUSE_NAMES.get(self.name, self.name)


@dataclass(frozen=True)
class Macro(KeyAction):
    """[9, mode, index, 0]. The repeat count lives in the macro buffer header (hallboard.macros.Macro.repeat),
    not in the key code; `repeat` here is carried along for the GUI only and is not encoded or compared."""
    index: int
    mode: MacroMode = MacroMode.REPEAT
    repeat: int | None = field(default=None, compare=False)
    kind = "macro"

    def __post_init__(self):
        _byte("index", self.index, 0, 49)
        object.__setattr__(self, "mode", MacroMode(self.mode))

    def code(self) -> Code:
        return (9, int(self.mode), self.index, 0)

    @property
    def label(self) -> str:
        return f"Macro {self.index + 1} ({MACRO_MODE_NAMES[self.mode]})"


@dataclass(frozen=True)
class _Raw(KeyAction):
    raw: Code

    def __post_init__(self):
        object.__setattr__(self, "raw", _code(self.raw))

    def code(self) -> Code:
        return self.raw

    @property
    def name(self) -> str | None:
        return CODE_NAMES.get(self.raw)

    @property
    def label(self) -> str:
        return self.name or f"{self.kind.capitalize()} {_hex(self.raw)}"


@dataclass(frozen=True)
class Internal(_Raw):
    """Firmware functions by type byte: 6 mic/program launch, 10 Fn and internal, 11 rapid fire/OLED,
    14 connection, 18 OS shortcuts, 19 (unnamed), 20 DPI, 22 SnapKey/recoil, 23 MDS."""
    kind = "function"


@dataclass(frozen=True)
class Lighting(_Raw):
    """Lighting control, type 13."""
    kind = "lighting"


@dataclass(frozen=True)
class Profile(KeyAction):
    """[8, 0, op, arg]: op 0 value, 1 next, 2 previous, 3 cycle, 4 select profile `arg` (0 based)."""
    op: int
    arg: int = 0
    kind = "profile"

    def __post_init__(self):
        _byte("op", self.op)
        _byte("arg", self.arg)

    def code(self) -> Code:
        return (8, 0, self.op, self.arg)

    @property
    def label(self) -> str:
        if self.op == 4:
            return f"Profile {self.arg + 1}"
        return PROFILE_OPS.get(self.op, f"Profile op {self.op}") if self.arg == 0 else _hex(self.code())


@dataclass(frozen=True)
class ModTap(KeyAction):
    """ConfigMT, [24, tap, hold, time/10]. On the TK75 mod-tap is set up through magnetism mode 3 and key
    matrix sub-profiles instead (see settings.md 2.7); this type is kept for completeness."""
    tap: int
    hold: int
    time_ms: int = 200
    kind = "mod_tap"

    def __post_init__(self):
        _byte("tap", self.tap)
        _byte("hold", self.hold)
        _byte("time_ms", self.time_ms, 0, 2550)

    def code(self) -> Code:
        return (24, self.tap, self.hold, self.time_ms // 10)

    @property
    def label(self) -> str:
        return f"Tap {_usage_name(self.tap)} / hold {_usage_name(self.hold)} ({self.time_ms} ms)"


@dataclass(frozen=True)
class Gamepad(KeyAction):
    """Gamepad/joystick function from the `um` table (type 21). Not offered for the TK75."""
    name: str
    kind = "gamepad"

    def __post_init__(self):
        if self.name not in _UM_CODE:
            raise ValueError(f"unknown gamepad function {self.name!r}")

    def code(self) -> Code:
        return _UM_CODE[self.name]

    @property
    def label(self) -> str:
        return f"Gamepad {self.name}"


@dataclass(frozen=True)
class Unknown(_Raw):
    """Anything else, kept verbatim. The vendor app shows these as "system key" and does not remap them."""
    kind = "unknown"

    @property
    def label(self) -> str:
        return self.name or f"System key {_hex(self.raw)}"


_INTERNAL_TYPES = {6, 10, 11, 14, 18, 19, 20, 22, 23}


# ---------------------------------------------------------------------------------------------------------
# encode / decode
# ---------------------------------------------------------------------------------------------------------

def encode(action: KeyAction) -> list[int]:
    """KeyAction to the 4 matrix bytes (configToMatrix)."""
    return list(action.code())


def decode(raw: Sequence[int]) -> KeyAction:
    """4 matrix bytes to a KeyAction, in the vendor's matrixToConfigs match order.

    Where the app's config would lose information (a macro mode above 2, a mouse code not in its table, a
    nonzero byte 3 it ignores, an unknown gamepad code) the bytes become `Unknown` so they survive a round
    trip. Codes the app lumps together as ConfigFunction/ConfigUnknown are split by type byte.
    """
    c = _code(raw)
    b0, b1, b2, b3 = c
    if c == (0, 0, 0, 0):
        return Disabled()
    if b0 == 9:
        return Macro(b2, MacroMode(b1)) if b1 in (0, 1, 2) and b3 == 0 and b2 <= 49 else Unknown(c)
    if b0 == 1:
        name = _PA_BY_CODE.get(c)
        return Mouse(name) if name else Unknown(c)
    if b0 == 21:
        name = _UM_BY_CODE.get(c)
        return Gamepad(name) if name else Unknown(c)
    if b0 == 0:
        return Key(b2) if b1 == 0 and b3 == 0 else Combo(b1, b2, b3)
    if b0 == 3 and b1 == 0:
        return Consumer(b2 | b3 << 8)
    if b0 == 2 and b1 == 0 and b3 == 0:
        return System(b2)
    if b0 == 8 and b1 == 0:
        return Profile(b2, b3)
    if b0 == 13:
        return Lighting(c)
    if b0 == 24:
        return ModTap(b1, b2, b3 * 10)
    if b0 in _INTERNAL_TYPES:
        return Internal(c)
    return Unknown(c)


def app_config(raw: Sequence[int]) -> tuple[str | None, str | None]:
    """The vendor app's classification of 4 bytes (matrixToConfigs, steps 3.1 to 3.12 of keys.md 1.5).

    Returns (type, name): type is forbidden, ConfigMacro, ConfigMouse, ConfigGamepad, combo, ConfigFunction,
    ConfigControlRecoil, ConfigSnap, ConfigMDS, ConfigMT or ConfigUnknown (None when the app emits nothing);
    name is the a6/pa/um key or the macro mode where there is one.
    """
    c = _code(raw)
    if c == (0, 0, 0, 0):
        return "forbidden", None
    if c[0] == 9:
        return "ConfigMacro", {0: "repeat_times", 1: "on_off", 2: "touch_repeat"}.get(c[1], "repeat_times")
    if c[0] == 1:
        return "ConfigMouse", _PA_BY_CODE.get(c)
    if c[0] == 21:
        name = _UM_BY_CODE.get(c)
        return ("ConfigGamepad", name) if name else (None, None)
    if c[0] == 0:
        return "combo", None
    if c in _QV:
        name = _A6_NAME.get(c)
        return ("ConfigFunction", name) if name else ("ConfigUnknown", None)
    if c[0] == 11:
        return "ConfigFunction", "火力"
    if c[0] == 22 and c[1] in (4, 6, 7):
        return "ConfigControlRecoil", {4: "normal", 6: "switch_keep", 7: "switch_toggle"}[c[1]]
    if c[0] == 22:
        return "ConfigSnap", None
    if c[0] == 23:
        return "ConfigMDS", None
    if c[0] == 24:
        return "ConfigMT", None
    return "ConfigUnknown", None


def function_action(name: str) -> KeyAction:
    """Action for a vendor function name from FUNCTIONS (Chinese source name or English name)."""
    for n, e, c in FUNCTIONS:
        if c and name in (n, e):
            return decode(c)
    raise KeyError(name)


def matrix_to_actions(matrix: Sequence[int], base: Sequence[int] = DEFAULT_MATRIX,
                      only_changed: bool = False) -> dict[int, KeyAction]:
    """Decode a whole matrix. Positions that are zero in both `matrix` and `base` (unused) are left out;
    with `only_changed` only positions that differ from `base` are returned (like the vendor app)."""
    if len(matrix) % 4:
        raise ValueError("matrix length must be a multiple of 4")
    out: dict[int, KeyAction] = {}
    for p in range(len(matrix) // 4):
        cur = code_at(matrix, p)
        ref = code_at(base, p) if 4 * p + 4 <= len(base) else (0, 0, 0, 0)
        if only_changed and cur == ref:
            continue
        if cur == (0, 0, 0, 0) and ref == (0, 0, 0, 0):
            continue
        out[p] = decode(cur)
    return out


def actions_to_matrix(actions: Mapping[int, KeyAction], base: Sequence[int] = DEFAULT_MATRIX) -> list[int]:
    """A copy of `base` with the given positions replaced."""
    out = list(base)
    n = len(out) // 4
    for p, a in actions.items():
        if not 0 <= p < n:
            raise ValueError(f"position {p} out of range 0..{n - 1}")
        out[4 * p:4 * p + 4] = encode(a)
    return out


# ---------------------------------------------------------------------------------------------------------
# TK75 layout
# ---------------------------------------------------------------------------------------------------------

KNOB_POSITIONS = (90, 91, 92)       # rotate left (volume down), rotate right (volume up), press (play/pause)
UNDRAWN_POSITIONS = (80, 96, 97, 98)  # ANSI backslash switch position and the three type-19 entries

_PITCH, _ORIGIN_X, _ORIGIN_Y = 46.0, 1.0, 11.0
# Knob: circle cx 747, cy 26, r 26 px, in key units
KNOB = {"cx": round((747 - _ORIGIN_X) / _PITCH, 3), "cy": round((26 - _ORIGIN_Y) / _PITCH, 3),
        "r": round(26 / _PITCH, 3)}

_LABELS = {
    "Backquote": "`", "Digit1": "1", "Digit2": "2", "Digit3": "3", "Digit4": "4", "Digit5": "5",
    "Digit6": "6", "Digit7": "7", "Digit8": "8", "Digit9": "9", "Digit0": "0", "Minus": "-", "Equal": "=",
    "BracketLeft": "[", "BracketRight": "]", "Semicolon": ";", "Quote": "'", "IntlRo": "#",
    "IntlBackslash": "\\", "Comma": ",", "Period": ".", "Slash": "/",
    "AudioVolumeDown": "Knob left", "MediaPlayPause": "Knob press", "AudioVolumeUp": "Knob right",
}


@dataclass(frozen=True)
class LayoutKey:
    label: str              # short English legend
    code: str               # vendor htmlCode
    pos: int                # matrix position
    x: float                # key units, 1u = one 46 px key pitch
    y: float
    w: float
    h: float
    knob: bool = False      # one of the three knob regions (x/w are the clip rectangle of the circle)
    px: tuple[int, int, int, int] = (0, 0, 0, 0)  # the vendor SVG rectangle (x, y, w, h), authoritative


def _layout() -> tuple[LayoutKey, ...]:
    keys = []
    for code, svg_label, pos, px, u in LAYOUT_RAW:
        knob = pos in KNOB_POSITIONS
        if knob:
            x, y = (px[0] - _ORIGIN_X) / _PITCH, (px[1] - _ORIGIN_Y) / _PITCH
            w, h = px[2] / _PITCH, px[3] / _PITCH
            x, y, w, h = (round(v, 3) for v in (x, y, w, h))
        else:
            x, y, w, h = u
        keys.append(LayoutKey(_LABELS.get(code, svg_label), code, pos, x, y, w, h, knob, tuple(px)))
    keys.sort(key=lambda k: (round(k.y, 2), k.x))
    return tuple(keys)


LAYOUT: tuple[LayoutKey, ...] = _layout()


# ---------------------------------------------------------------------------------------------------------
# Key picker (same choices as the vendor's remap page)
# ---------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class PickerEntry:
    id: str                 # htmlCode, vendor function name or mode name
    label: str
    action: KeyAction | None = None   # for combo categories: Key(usage); combine with Combo.of
    usage: int | None = None          # keyboard usage for combo entries


@dataclass(frozen=True)
class PickerCategory:
    id: str
    title: str
    entries: tuple[PickerEntry, ...]
    max_select: int = 1     # 3 for the combination tabs
    note: str = ""


_COMBO_BASIC = (
    [(f"Key{chr(c)}", chr(c)) for c in range(ord("A"), ord("Z") + 1)]
    + [(f"Digit{d}", f"{d}") for d in "1234567890"]
    + [("Minus", "-"), ("Equal", "="), ("BracketLeft", "["), ("BracketRight", "]"), ("Semicolon", ";"),
       ("Quote", "'"), ("Comma", ","), ("Period", "."), ("Slash", "/"), ("Backslash", "\\"), ("Backquote", "`")]
)
_COMBO_EXTENDED = (
    [("Escape", "Esc"), ("Tab", "Tab"), ("CapsLock", "Caps Lock"), ("Backspace", "Backspace"),
     ("Enter", "Enter"), ("Space", "Space"), ("ControlLeft", "Left Ctrl"), ("ControlRight", "Right Ctrl"),
     ("ShiftLeft", "Left Shift"), ("ShiftRight", "Right Shift"), ("AltLeft", "Left Alt"),
     ("AltRight", "Right Alt"), ("MetaLeft", "Win"), ("ContextMenu", "Menu"), ("ArrowUp", "Up"),
     ("ArrowLeft", "Left"), ("ArrowDown", "Down"), ("ArrowRight", "Right"), ("PrintScreen", "Print Screen"),
     ("ScrollLock", "Scroll Lock"), ("Pause", "Pause"), ("Home", "Home"), ("Insert", "Insert"), ("End", "End"),
     ("Delete", "Delete"), ("PageUp", "Page Up"), ("PageDown", "Page Down")]
    + [(f"F{i}", f"F{i}") for i in range(1, 13)]
    + [(f"Numpad{i}", f"Num {i}") for i in range(10)]
    + [("NumpadDivide", "Num /"), ("NumpadDecimal", "Num ."), ("NumpadMultiply", "Num *"),
       ("NumpadAdd", "Num +"), ("NumpadSubtract", "Num -"), ("NumLock", "Num Lock")]
)
_FUNCTION_PICK = ("fn", "上一曲", "下一曲", "停止", "播放暂停", "静音", "音量加", "音量减", "播放器", "计算器", "邮件",
                  "我的电脑", "搜索", "主页", "亮度加", "亮度减", "刷新", "放大", "缩小")
_MOUSE_PICK = ("Right", "Left", "Middle", "SCROLLUP", "SCROLLDOWN", "Forward", "Back")


def _combo_entries(items) -> tuple[PickerEntry, ...]:
    out = []
    for code, label in items:
        u = USAGE_BY_CODE[code]
        out.append(PickerEntry(code, label, Key(u), u))
    return tuple(out)


def _picker() -> tuple[PickerCategory, ...]:
    eng = {n: e for n, e, _c in FUNCTIONS}
    return (
        PickerCategory("combo_basic", "Basic characters", _combo_entries(_COMBO_BASIC), 3,
                       "Up to 3 keys from both combination lists; written as Combo.of(*usages)."),
        PickerCategory("combo_extended", "Extended characters", _combo_entries(_COMBO_EXTENDED), 3),
        PickerCategory("macro", "Macro", tuple(PickerEntry(m.name.lower(), MACRO_MODE_NAMES[m].capitalize(),
                                                           Macro(0, m)) for m in MacroMode), 1,
                       "Pick a macro slot (0..49) and a mode; 'while held' is not allowed on knob positions."),
        PickerCategory("functions", "Functions", tuple(PickerEntry(n, eng[n], function_action(n))
                                                       for n in _FUNCTION_PICK)),
        PickerCategory("mouse", "Mouse functions", tuple(PickerEntry(k, MOUSE_NAMES[k], Mouse(k))
                                                         for k in _MOUSE_PICK)),
        PickerCategory("disable", "Disable key", (PickerEntry("disable", "Disable key", Disabled()),), 1,
                       "On the Fn layer this tab is 'Clear function' and writes the same bytes."),
    )


PICKER: tuple[PickerCategory, ...] = _picker()
