"""Lighting modes offered for the TK75 V5 (rea/specs/settings.md 3.2 and 3.3), colour parsing."""
from __future__ import annotations

from dataclasses import dataclass

from .protocol import LIGHT_MODES, SIDE_MODES


@dataclass(frozen=True)
class ModeInfo:
    name: str                 # protocol name (LIGHT_MODES / SIDE_MODES)
    label: str                # English display name
    max_speed: int = 4        # 0 = no speed control
    options: tuple[str, ...] = ()
    rgb: bool = True          # colour picker
    dazzle: bool = True       # rainbow switch


MAIN_MODES: tuple[ModeInfo, ...] = (
    ModeInfo("LightAlwaysOn", "Static", 0),
    ModeInfo("LightBreath", "Breathing"),
    ModeInfo("LightNeon", "Spectrum cycle", rgb=False, dazzle=False),
    ModeInfo("LightWave", "Wave", options=("Right", "Left", "Down", "Up")),
    ModeInfo("LightRipple", "Ripple"),
    ModeInfo("LightRaindrop", "Raindrop"),
    ModeInfo("LightSnake", "Snake", options=("Zigzag", "Spiral")),
    ModeInfo("LightPressAction", "Reactive"),
    ModeInfo("LightPressActionOff", "Reactive off"),
    ModeInfo("LightConverage", "Converge"),
    ModeInfo("LightSineWave", "Sine wave"),
    ModeInfo("LightKaleidoscope", "Kaleidoscope", options=("Outward", "Inward")),
    ModeInfo("LightLineWave", "Line wave", options=("Right", "Left")),
    ModeInfo("LightLaser", "Laser"),
    ModeInfo("LightCircleWave", "Circle wave", options=("Counter-clockwise", "Clockwise")),
    ModeInfo("LightDazzing", "Dazzle"),
    ModeInfo("LightRainDown", "Rain down"),
    ModeInfo("LightMeteor", "Meteor"),
    ModeInfo("LightUserPicture", "Per-key picture", 0,
             options=("Picture 1", "Picture 2", "Picture 3", "Picture 4", "Picture 5"), rgb=False, dazzle=False),
    ModeInfo("LightUserColor", "Per-key animation", 0, rgb=False, dazzle=False),
    ModeInfo("LightMusicFollow2", "Music (keyboard)", 0, options=("Upright", "Separate", "Intersect")),
    ModeInfo("LightScreenColor", "Screen colour", 0, rgb=False, dazzle=False),
    ModeInfo("LightOff", "Off", 0, rgb=False, dazzle=False),
)

SIDE: tuple[ModeInfo, ...] = (
    ModeInfo("LightOff", "Off", 0, rgb=False, dazzle=False),
    ModeInfo("LightAlwaysOn", "Static", 0),
    ModeInfo("LightBreath", "Breathing", 3),
    ModeInfo("LightNeon", "Spectrum cycle", 3, rgb=False, dazzle=False),
    ModeInfo("LightWave", "Wave", 3),
    ModeInfo("LightSnake", "Snake", 3),
)

MAIN_BY_NAME = {m.name: m for m in MAIN_MODES}
SIDE_BY_NAME = {m.name: m for m in SIDE}
assert all(m.name in LIGHT_MODES for m in MAIN_MODES) and all(m.name in SIDE_MODES for m in SIDE)

PRESET_COLORS = (0xFF0000, 0xFF8000, 0xFFFF00, 0x00FF00, 0x00FFFF, 0x0000FF, 0xFF00FF, 0xFFFFFF)

_NAMED = {"red": 0xFF0000, "orange": 0xFF8000, "yellow": 0xFFFF00, "green": 0x00FF00, "cyan": 0x00FFFF,
          "blue": 0x0000FF, "magenta": 0xFF00FF, "purple": 0x8000FF, "pink": 0xFF69B4, "white": 0xFFFFFF}


def main_info(name: str) -> ModeInfo:
    return MAIN_BY_NAME.get(name) or ModeInfo(name, name)


def side_info(name: str) -> ModeInfo:
    return SIDE_BY_NAME.get(name) or ModeInfo(name, name, 3)


def find_mode(text: str, side: bool = False) -> str:
    """Protocol mode name from a loose name: 'wave', 'LightWave', 'static', 'always-on', 'breathing'."""
    t = text.strip().lower().replace("-", "").replace("_", "").replace(" ", "")
    table = SIDE if side else MAIN_MODES
    names = SIDE_MODES if side else LIGHT_MODES
    for n in names:
        if t in (n.lower(), n.lower().removeprefix("light")):
            return n
    for m in table:
        if t == m.label.lower().replace(" ", "").replace("-", ""):
            return m.name
    aliases = {"on": "LightAlwaysOn", "alwayson": "LightAlwaysOn", "breathe": "LightBreath",
               "spectrum": "LightNeon", "reactive": "LightPressAction", "picture": "LightUserPicture"}
    if t in aliases:
        return aliases[t]
    raise ValueError(f"unknown light mode {text!r}")


def parse_color(text: str) -> int:
    """'#ff8000', 'ff8000', '0xff8000', 'red' or 'r,g,b' to 0xRRGGBB."""
    t = text.strip().lower()
    if t in _NAMED:
        return _NAMED[t]
    if "," in t:
        r, g, b = (int(x) for x in t.split(","))
        if not all(0 <= v <= 255 for v in (r, g, b)):
            raise ValueError(f"colour components must be 0..255: {text!r}")
        return r << 16 | g << 8 | b
    t = t.removeprefix("#").removeprefix("0x")
    if len(t) == 3:
        t = "".join(ch * 2 for ch in t)
    if len(t) != 6:
        raise ValueError(f"not a colour: {text!r}")
    return int(t, 16)


def color_hex(rgb: int) -> str:
    return f"#{rgb & 0xFFFFFF:06x}"
