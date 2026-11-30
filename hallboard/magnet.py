"""Magnetic switch (Hall effect) settings of the Gamakay TK75 V5.

Mirrors the vendor class in rea/chunks/29ac6b74.js (getMultiMagnetismInfo, setMultiMagnetismInfo,
setMagnetismInfoSimple, setSnapKeySimple, calibration and the simulation stream), see
rea/specs/settings.md section 2 and 1.7. Everything talks to a protocol.Keyboard, whose transport is
injectable, so nothing here touches USB by itself.

Units: every travel value in KeyMag is in millimetres, converted to raw table units with
round(mm * kb.step()) (the vendor truncates, which turns 0.29 mm into 0.285 mm at step 200).
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field, replace
from typing import Callable

from .protocol import (GET_MULTI_MAGNETISM, MAG_OPTIONS, PID, SET_MAG_CAL_MAX, SET_MAG_CAL_MIN,
                       SET_MAG_REPORT, VID, Keyboard)

_sleep = time.sleep  # replaced by the tests

SLOTS = 128

# default key matrix of the TK75 (tk75 chunk 9537a4ba.js, keys.md 4.1), only non-zero positions
DEFAULT_KEYS: dict[int, tuple[int, int, int, int]] = {
    **{p: (0, 0, u, 0) for p, u in (
        (0, 41), (1, 53), (2, 43), (3, 57), (4, 225), (5, 224), (6, 58), (7, 30), (8, 20), (9, 4),
        (10, 100), (11, 227), (12, 59), (13, 31), (14, 26), (15, 22), (16, 29), (17, 226), (18, 60),
        (19, 32), (20, 8), (21, 7), (22, 27), (24, 61), (25, 33), (26, 21), (27, 9), (28, 6), (30, 62),
        (31, 34), (32, 23), (33, 10), (34, 25), (36, 63), (37, 35), (38, 28), (39, 11), (40, 5), (41, 44),
        (42, 64), (43, 36), (44, 24), (45, 13), (46, 17), (48, 65), (49, 37), (50, 12), (51, 14), (52, 16),
        (54, 66), (55, 38), (56, 18), (57, 15), (58, 54), (59, 230), (60, 67), (61, 39), (62, 19), (63, 51),
        (64, 55), (66, 68), (67, 45), (68, 47), (69, 52), (70, 56), (71, 228), (72, 69), (73, 46), (74, 48),
        (75, 50), (76, 229), (77, 80), (78, 76), (79, 42), (80, 49), (81, 40), (82, 82), (83, 81), (85, 74),
        (86, 75), (87, 78), (89, 79))},
    65: (10, 1, 0, 0),
    90: (3, 0, 234, 0), 91: (3, 0, 233, 0), 92: (3, 0, 205, 0),
    96: (19, 3, 2, 0), 97: (19, 3, 1, 0), 98: (19, 3, 3, 0),
}
KNOB_POSITIONS = (90, 91, 92)          # nonMagneticKeys
SKIPPED_POSITIONS = (96, 97, 98)       # [19,3,x,0], skipped by _decodeMagnetismKeyModes
KEY_POSITIONS: tuple[int, ...] = tuple(sorted(p for p in DEFAULT_KEYS
                                              if p not in KNOB_POSITIONS + SKIPPED_POSITIONS))

MODES = ("normal", "dks", "mt", "tgl_hold", "tgl_dots", "snap")
_MODE_BY_CODE = {v: k for k, v in MAG_OPTIONS.items()}
BINDING_MODES = ("dks", "mt", "tgl_hold", "tgl_dots")

# op ids of cmd 101 / 229 (enum et, proto:26)
OP_ACT, OP_REL, OP_RT_PRESS, OP_RT_REL, OP_DKS, OP_MT, OP_BDZ, OP_MODE = 0, 1, 2, 3, 4, 5, 6, 7
OP_DKS_FLAGS, OP_SNAP, OP_DKS_FLAGS_ALL, OP_TDZ, OP_SWITCH, OP_TRAVEL = 8, 9, 10, 251, 252, 254
TWO_BYTE_OPS = (OP_ACT, OP_REL, OP_RT_PRESS, OP_RT_REL, OP_DKS, OP_BDZ, OP_TRAVEL)
READ_PAGES = {OP_ACT: 4, OP_REL: 4, OP_RT_PRESS: 4, OP_RT_REL: 4, OP_DKS: 4, OP_BDZ: 4, OP_TRAVEL: 4,
              OP_MT: 2, OP_MODE: 2, OP_SNAP: 2, OP_TDZ: 2, OP_SWITCH: 2, OP_DKS_FLAGS_ALL: 8}

# switch types offered for the TK75 (keys.md 3); 0 is the vendor's fallback "高特" (Gateron)
SWITCH_TYPES = {56: "Mercury magnetic switch", 57: "Phoenix Silent magnetic switch"}
SWITCH_TYPE_FALLBACK = {0: "Gateron (unset / vendor default)"}

CAL_THRESHOLD = 300


def limits(firmware: int) -> dict[str, dict]:
    """Ranges as the vendor UI applies them (settings.md 2.4 to 2.7) for a firmware version."""
    step = 0.1 if firmware < 0x300 else 0.01 if firmware < 0x500 else 0.005
    old = firmware < 0x300
    return {
        "actuation": {"min": 0.1, "max": 4.0 if old else 3.3, "step": step, "default": 2.0, "unit": "mm"},
        # max is really (max travel - bottom dead zone), checked in validate()
        "release": {"min": 0.1, "max": 4.0 if old else 3.3, "step": step, "default": 2.8, "unit": "mm"},
        "rt_press": {"min": step, "max": 2.5 if old else 2.0, "step": step, "default": 0.2, "unit": "mm"},
        "rt_release": {"min": step, "max": 2.5 if old else 2.0, "step": step, "default": 0.2, "unit": "mm"},
        "bottom_dz": {"min": 0.0, "max": 4.0 if old else 1.0, "step": step, "default": 0.3, "unit": "mm"},
        "top_dz": {"min": 0.0, "max": 1.0, "step": step, "default": 0.3, "unit": "mm"},
        "dks_travel": {"min": 0.5, "max": 2.5, "step": 0.01 if step < 0.01 else step, "default": 0.7,
                       "unit": "mm"},
        "dks_bottom": {"min": 3.2, "max": 3.2, "step": 0, "default": 3.2, "unit": "mm"},  # display only
        "mt_ms": {"min": 10, "max": 1000, "step": 10, "default": 200, "unit": "ms"},  # stored as ms / 10
        "max_travel": {"min": 3.3, "max": 3.3, "step": 0, "default": 3.3, "unit": "mm"},
    }


LIMITS = limits(1285)  # the owner's firmware (0x0505, step 200)


@dataclass
class KeyMag:
    mode: str = "normal"
    rt: bool = False
    actuation: float = 2.0
    release: float = 2.8
    rt_press: float = 0.2
    rt_release: float = 0.2
    bottom_dz: float = 0.3
    top_dz: float | None = 0.0          # None when the firmware has no top dead zone (< 0x0400)
    dks_travel: float = 0.7
    dks_stages: list[int] = field(default_factory=lambda: [0, 0, 0, 0])  # one packed byte per binding row
    mt_ms: int = 200
    snap_partner: int | None = None     # matrix position of the other key of a snap pair
    switch_type: int = 0

    def mode_byte(self) -> int:
        return MAG_OPTIONS[self.mode] | (0x80 if self.rt else 0)


class MagMap(dict):
    """dict[pos, KeyMag] that also keeps the raw tables it was read from (for the slots that are not keys)."""

    def __init__(self, *a, raw: dict[int, list[int]] | None = None, **kw):
        super().__init__(*a, **kw)
        self.raw = raw or {}

    def copy(self) -> MagMap:
        return MagMap({p: replace(m, dks_stages=list(m.dks_stages)) for p, m in self.items()}, raw=self.raw)


# ---------- DKS stage packing ----------
def pack_stages(stages: list[int]) -> int:
    """4 stage values (0 none, 1 tap, 2 hold to next stage, 3 hold past next stage), stage 0 in the low bits."""
    s = list(stages) + [0] * (4 - len(stages))
    if any(not 0 <= v <= 3 for v in s) or s[3] > 1:
        raise ValueError(f"bad DKS stages {stages}")
    return s[3] << 6 | s[2] << 4 | s[1] << 2 | s[0]


def unpack_stages(b: int) -> list[int]:
    return [b & 3, b >> 2 & 3, b >> 4 & 3, b >> 6 & 3]


# ---------- conversions ----------
def _raw(mm: float, step: int) -> int:
    return int(mm * step + 0.5)


def _u16(data: list[int]) -> list[int]:
    return [data[i] | data[i + 1] << 8 for i in range(0, len(data) - 1, 2)]


def _le(values: list[int]) -> list[int]:
    out = []
    for v in values:
        out += [v & 255, v >> 8 & 255]
    return out


def _present(mode: str, top_dz: bool) -> set[str]:
    """Fields the vendor record of a mode carries (getMultiMagnetismInfo shapes)."""
    f = {"rt_press", "rt_release"}
    if mode in ("normal", "snap"):
        f |= {"actuation", "release", "bottom_dz"} | ({"top_dz"} if top_dz else set())
    elif mode == "dks":
        f |= {"dks_travel", "dks_stages"}
    elif mode == "mt":
        f |= {"mt_ms"}
    return f


def validate(m: KeyMag, firmware: int) -> list[str]:
    """Problems with a KeyMag for this firmware (empty list = fine). Only fields the mode uses are checked."""
    lim, errs = limits(firmware), []
    if m.mode not in MODES:
        errs.append(f"mode {m.mode!r}")

    def chk(name, v):
        l = lim[name]
        if not l["min"] - 1e-9 <= v <= l["max"] + 1e-9:
            errs.append(f"{name} {v} outside {l['min']}..{l['max']}")

    used = _present(m.mode, firmware >= 0x400 and m.top_dz is not None)
    for name in ("actuation", "release", "bottom_dz", "top_dz", "dks_travel", "mt_ms"):
        if name in used:
            chk(name, getattr(m, name))
    if "release" in used and m.release > lim["max_travel"]["max"] - m.bottom_dz + 1e-9:
        errs.append(f"release {m.release} deeper than max travel minus bottom dead zone")
    if m.rt:
        chk("rt_press", m.rt_press)
        chk("rt_release", m.rt_release)
    if m.mode == "dks":
        for b in m.dks_stages:
            if not 0 <= b <= 255 or b >> 6 > 1:
                errs.append(f"dks stage byte {b}")
    if m.mode == "snap" and (m.snap_partner is None or not 0 <= m.snap_partner < SLOTS):
        errs.append("snap without partner")
    if not 0 <= m.switch_type <= 255:
        errs.append(f"switch type {m.switch_type}")
    return errs


# ---------- read ----------
def read_all(kb: Keyboard) -> MagMap:
    """Read every key the way getMultiMagnetismInfo does: ops 7, 0, 1, 6, then 2+3 if any key has RT,
    4+10 if any DKS, 5 if any MT, 9 if any snap, 252 (switch type, replaceable on the TK75) and 251 if
    firmware >= 0x0400. Ops that are not read leave their fields at 0 like the vendor."""
    if not kb.firmware:
        kb.identify()
    step, tdz = kb.step(), kb.has_top_dead_zone()
    raw: dict[int, list[int]] = {}

    def get(op):
        data = kb.get_magnetism_table(op, READ_PAGES[op])
        raw[op] = _u16(data)[:SLOTS] if op in TWO_BYTE_OPS else data
        return raw[op]

    modes = get(OP_MODE)
    decoded = {p: (_MODE_BY_CODE.get(modes[p] & 0x7F, "normal"), bool(modes[p] & 0x80)) for p in KEY_POSITIONS}
    act, rel, bdz = get(OP_ACT), get(OP_REL), get(OP_BDZ)
    zero = [0] * SLOTS
    any_mode = lambda name: any(m == name for m, _ in decoded.values())
    rtp, rtr = (get(OP_RT_PRESS), get(OP_RT_REL)) if any(f for _, f in decoded.values()) else (zero, zero)
    dks, flags = (get(OP_DKS), get(OP_DKS_FLAGS_ALL)) if any_mode("dks") else (zero, [0] * SLOTS * 4)
    mt = get(OP_MT) if any_mode("mt") else zero
    snap = get(OP_SNAP) if any_mode("snap") else zero
    sw = get(OP_SWITCH)
    top = get(OP_TDZ) if tdz else zero

    out = MagMap(raw=raw)
    for p in KEY_POSITIONS:
        mode, fire = decoded[p]
        out[p] = KeyMag(mode=mode, rt=fire, actuation=act[p] / step, release=rel[p] / step,
                        rt_press=rtp[p] / step, rt_release=rtr[p] / step, bottom_dz=bdz[p] / step,
                        top_dz=top[p] / step if tdz else None, dks_travel=dks[p] / step,
                        dks_stages=[flags[r * SLOTS + p] for r in range(4)], mt_ms=mt[p] * 10,
                        snap_partner=snap[p] if mode == "snap" else None, switch_type=sw[p])
    return out


# ---------- bulk write ----------
def _tables(mags: dict[int, KeyMag], step: int, tdz: bool, base: dict[int, list[int]]) -> dict[int, list[int]]:
    """Per-slot raw values of every bulk op, as setMultiMagnetismInfo builds them. Fields a mode does not
    carry are written as 0 (the vendor's behaviour); slots that are not keys keep their raw read value."""
    ops = [OP_MODE, OP_ACT, OP_REL, OP_RT_PRESS, OP_RT_REL, OP_BDZ, OP_DKS, OP_MT, OP_SNAP, OP_SWITCH]
    if tdz:
        ops.append(OP_TDZ)
    t = {op: list(base.get(op, [0] * SLOTS))[:SLOTS] for op in ops}
    for op in ops:
        t[op] += [0] * (SLOTS - len(t[op]))
    for p, m in mags.items():
        has = _present(m.mode, tdz and m.top_dz is not None)
        t[OP_MODE][p] = m.mode_byte()
        t[OP_ACT][p] = _raw(m.actuation, step) if "actuation" in has else 0
        t[OP_REL][p] = _raw(m.release, step) if "release" in has else 0
        t[OP_BDZ][p] = _raw(m.bottom_dz, step) if "bottom_dz" in has else 0
        t[OP_RT_PRESS][p] = _raw(m.rt_press, step)
        t[OP_RT_REL][p] = _raw(m.rt_release, step)
        t[OP_DKS][p] = _raw(m.dks_travel, step) if "dks_travel" in has else 0
        t[OP_MT][p] = int(m.mt_ms / 10 + 0.5) if "mt_ms" in has else 0
        t[OP_SNAP][p] = m.snap_partner if m.mode == "snap" and m.snap_partner is not None else 0
        t[OP_SWITCH][p] = m.switch_type
        if tdz:
            t[OP_TDZ][p] = _raw(m.top_dz, step) if "top_dz" in has else 0
    return t


def _keyset(mags: dict[int, KeyMag], mode: str) -> list[tuple[int, KeyMag]]:
    return [(p, mags[p]) for p in sorted(mags) if mags[p].mode == mode]


def write_all(kb: Keyboard, mags: dict[int, KeyMag], previous: dict[int, KeyMag] | None = None) -> bool:
    """setMultiMagnetismInfo: send only the tables that differ from `previous` (everything when None).

    Order: op 7, then 0, 1, 2, 3, 6, 4, then 5, 9, 251, then a single op 8 per DKS key (when any DKS key
    changed), a single op 9 per snap key (when any snap key changed), 500 ms pause, op 252. Byte 4 (last)
    is 1 only on the final packet of the transaction (op 252 always ends with 1)."""
    if not kb.firmware:
        kb.identify()
    step, tdz = kb.step(), kb.has_top_dead_zone()
    for p, m in mags.items():
        errs = validate(m, kb.firmware)
        if errs:
            raise ValueError(f"key {p}: {'; '.join(errs)}")
    base = getattr(mags, "raw", None) or getattr(previous, "raw", None) or {}
    new = _tables(mags, step, tdz, base)
    old = _tables(previous, step, tdz, getattr(previous, "raw", None) or base) if previous is not None else {}
    changed = lambda op: new.get(op) != old.get(op)

    first = [op for op in (OP_ACT, OP_REL, OP_RT_PRESS, OP_RT_REL, OP_BDZ, OP_DKS) if changed(op)]
    second = [op for op in (OP_MT, OP_SNAP) + ((OP_TDZ,) if tdz else ()) if changed(op)]
    dks_new, snap_new = _keyset(mags, "dks"), _keyset(mags, "snap")
    dks_changed = dks_new != (_keyset(previous, "dks") if previous is not None else [])
    snap_changed = snap_new != (_keyset(previous, "snap") if previous is not None else [])
    sw_changed = changed(OP_SWITCH)

    def table(op):
        return _le(new[op]) if op in TWO_BYTE_OPS else list(new[op])

    if changed(OP_MODE):
        last = not first and not second and not dks_changed and not sw_changed and not snap_changed
        if not kb.set_magnetism_table(OP_MODE, table(OP_MODE), last):
            return False
    for i, op in enumerate(first):
        last = not second and i == len(first) - 1 and not dks_changed and not snap_changed
        if not kb.set_magnetism_table(op, table(op), last):
            return False
    for i, op in enumerate(second):
        last = i == len(second) - 1 and not dks_changed and not snap_changed
        if not kb.set_magnetism_table(op, table(op), last):
            return False
    if dks_changed:
        for i, (p, m) in enumerate(dks_new):
            if not kb.set_magnetism_key(OP_DKS_FLAGS, p, list(m.dks_stages), i == len(dks_new) - 1):
                return False
    if snap_changed:
        for i, (p, m) in enumerate(snap_new):
            if not kb.set_magnetism_key(OP_SNAP, p, [m.snap_partner or 0], i == len(snap_new) - 1):
                return False
    _sleep(0.5)
    if sw_changed and not kb.set_magnetism_table(OP_SWITCH, table(OP_SWITCH), True):
        return False
    _sleep(0.1)
    return True


# ---------- single key ----------
def _payload(op: int, m: KeyMag, step: int) -> list[int]:
    if op in (OP_ACT, OP_REL, OP_BDZ, OP_RT_PRESS, OP_RT_REL, OP_DKS):
        name = {OP_ACT: "actuation", OP_REL: "release", OP_BDZ: "bottom_dz", OP_RT_PRESS: "rt_press",
                OP_RT_REL: "rt_release", OP_DKS: "dks_travel"}[op]
        v = _raw(getattr(m, name), step)
        return [v & 255, v >> 8]
    if op == OP_DKS_FLAGS:
        return list(m.dks_stages)
    if op == OP_MT:
        return [int(m.mt_ms / 10 + 0.5)]
    if op == OP_TDZ:
        return [_raw(m.top_dz or 0, step)]
    raise ValueError(op)


_SINGLE_ORDER = ((OP_ACT, "actuation"), (OP_REL, "release"), (OP_BDZ, "bottom_dz"), (OP_RT_PRESS, "rt_press"),
                 (OP_RT_REL, "rt_release"), (OP_DKS, "dks_travel"), (OP_DKS_FLAGS, "dks_stages"),
                 (OP_MT, "mt_ms"), (OP_TDZ, "top_dz"))


def write_key(kb: Keyboard, pos: int, mag: KeyMag, previous: KeyMag | None = None) -> bool:
    """setMagnetismInfoSimple for one key. Without `previous` every field of the mode is sent (RT values
    only if RT is on); with it only changed fields (RT values only if both carry them and they differ).
    Op 7 goes first when the mode or RT flag changed (always without `previous`), then the value ops with
    last=1 on the final one, then op 252 alone if the switch type changed."""
    if not kb.firmware:
        kb.identify()
    if not 0 <= pos < SLOTS:
        return False
    errs = validate(mag, kb.firmware)
    if errs:
        raise ValueError(f"key {pos}: {'; '.join(errs)}")
    step, tdz = kb.step(), kb.has_top_dead_zone()
    has = _present(mag.mode, tdz and mag.top_dz is not None)
    ops = []
    if previous is None:
        for op, name in _SINGLE_ORDER:
            if name in has and (name not in ("rt_press", "rt_release") or mag.rt):
                ops.append(op)
    else:
        had = _present(previous.mode, tdz and previous.top_dz is not None)
        for op, name in _SINGLE_ORDER:
            if name not in has:
                continue
            if name in ("rt_press", "rt_release"):
                if name in had and _payload(op, mag, step) != _payload(op, previous, step):
                    ops.append(op)
            elif name not in had or _payload(op, mag, step) != _payload(op, previous, step):
                ops.append(op)
    if previous is None or mag.mode != previous.mode or mag.rt != previous.rt:
        if not kb.set_magnetism_key(OP_MODE, pos, [mag.mode_byte()], not ops):
            return False
        if not ops:
            _sleep(0.1)
    for i, op in enumerate(ops):
        if not kb.set_magnetism_key(op, pos, _payload(op, mag, step), i == len(ops) - 1):
            return False
    if ops:
        _sleep(0.1)
    if previous is None or mag.switch_type != previous.switch_type:
        if not kb.set_magnetism_key(OP_SWITCH, pos, [mag.switch_type], True):
            return False
        _sleep(0.1)
    return True


def set_snap_pair(kb: Keyboard, mags: dict[int, KeyMag], a: int, b: int, layer: int | None = None) -> bool:
    """setSnapKeySimple: both keys become snap (keeping their RT bit) and point at each other.
    Packets: 7(a), 7(b), 9(a)=b, 9(b)=a, last flag only on the final one. A key that was DKS/MT/TGL gets
    its sub-profile bindings restored first when `layer` (profile) is given, like the vendor app."""
    if a == b:
        raise ValueError("a snap pair needs two different keys")
    for p, other in ((a, b), (b, a)):
        partner = mags[p].snap_partner if mags[p].mode == "snap" else None
        if partner is not None and partner != other:
            raise ValueError(f"key {p} is already paired with {partner}, clear that pair first")
    if layer is not None:
        for p in (a, b):
            if mags[p].mode in BINDING_MODES and not clear_bindings(kb, layer, p):
                return False
    ma = replace(mags[a], mode="snap", snap_partner=b)
    mb = replace(mags[b], mode="snap", snap_partner=a)
    ok = (kb.set_magnetism_key(OP_MODE, a, [ma.mode_byte()], False)
          and kb.set_magnetism_key(OP_MODE, b, [mb.mode_byte()], False)
          and kb.set_magnetism_key(OP_SNAP, a, [b], False)
          and kb.set_magnetism_key(OP_SNAP, b, [a], True))
    if ok:
        mags[a], mags[b] = ma, mb
    return ok


def clear_snap_pair(kb: Keyboard, mags: dict[int, KeyMag], pos: int) -> bool:
    """Turn a snap key and its partner back into normal keys (one write_key each)."""
    m = mags[pos]
    if m.mode != "snap":
        return True
    for p in [pos] + ([m.snap_partner] if m.snap_partner is not None and m.snap_partner in mags else []):
        new = replace(mags[p], mode="normal", snap_partner=None)
        if not write_key(kb, p, new, mags[p]):
            return False
        mags[p] = new
    return True


# ---------- DKS / MT / TGL bindings (key matrix sub-profiles) ----------
FORBIDDEN = [0, 0, 0, 0]


def _bind(kb: Keyboard, layer: int, pos: int, actions: list[list[int] | None]) -> bool:
    """setKeyConfigSimple per sub-profile: [0x0A, layer, pos, 0, 0, last, sub, chk, b0, b1, b2, b3].
    Byte 5 is 1 only on the last sub-profile written."""
    for sub, a in enumerate(actions):
        code = list(a) if a is not None else FORBIDDEN
        if len(code) != 4:
            raise ValueError(f"binding must be 4 raw bytes, got {code}")
        if not kb.set_key(layer, pos, code, sub=sub, save=sub == len(actions) - 1):
            return False
        _sleep(0.1)
    return True


def set_dks_bindings(kb: Keyboard, layer: int, pos: int, four_actions_raw4: list[list[int] | None]) -> bool:
    """DKS binding rows 0..3 go into key matrix sub-profiles 0..3 of profile `layer` at `pos` (cmd 10,
    byte 6 = row). Empty rows (None) are written as forbidden [0,0,0,0]. Write these before write_key /
    write_all with mode "dks"; dks_stages[row] then says at which stages row `row` fires."""
    acts = list(four_actions_raw4) + [None] * (4 - len(four_actions_raw4))
    return _bind(kb, layer, pos, acts[:4])


def set_mt_bindings(kb: Keyboard, layer: int, pos: int, hold_raw4: list[int] | None,
                    tap_raw4: list[int] | None) -> bool:
    """MT: sub-profile 0 = hold action, sub-profile 1 = tap action (2 and 3 untouched, like the app)."""
    return _bind(kb, layer, pos, [hold_raw4, tap_raw4])


def set_tgl_binding(kb: Keyboard, layer: int, pos: int, raw4: list[int] | None) -> bool:
    """TGL (tgl_hold / tgl_dots): one binding in sub-profile 0."""
    return _bind(kb, layer, pos, [raw4])


def clear_bindings(kb: Keyboard, layer: int, pos: int, default_raw4: list[int] | None = None) -> bool:
    """What the app sends when a DKS/MT/TGL key goes back to normal or snap: sub-profile 0 = the key's
    default code, sub-profiles 1 to 3 = forbidden."""
    d = list(default_raw4) if default_raw4 is not None else list(DEFAULT_KEYS.get(pos, FORBIDDEN))
    return _bind(kb, layer, pos, [d, None, None, None])


# ---------- calibration ----------
class Calibration:
    """setJiaoZhunKaiGuan / getJiaoZhunXinXiLoop (settings.md 1.7).

    start(): 1C 01, 2 s with hands off, 1C 00, 1E 01. Then the user presses every key to the bottom and
    holds it (1 s wired, 4 s wireless) while poll() reads op 254 (4 pages, one u16 per slot); a key counts
    as calibrated at value >= 300 (>= 1 on firmware < 0x0300). finish() (also used to cancel): 1E 00.
    The vendor does not poll in wireless mode."""

    def __init__(self, kb: Keyboard, positions: tuple[int, ...] = KEY_POSITIONS):
        self.kb = kb
        self.positions = positions
        self.done: set[int] = set()
        self.running = False

    @property
    def threshold(self) -> int:
        return CAL_THRESHOLD if self.kb.firmware >= 0x300 else 1

    def start(self) -> bool:
        if not self.kb.firmware:
            self.kb.identify()
        self.done.clear()
        ok = self.kb.t.send([SET_MAG_CAL_MIN, 1])
        _sleep(0.1)
        _sleep(2.0)
        ok = self.kb.t.send([SET_MAG_CAL_MIN, 0]) and ok
        _sleep(0.1)
        ok = self.kb.t.send([SET_MAG_CAL_MAX, 1]) and ok
        _sleep(0.1)
        self.running = ok
        return ok

    def read_values(self) -> list[int]:
        data = []
        for page in range(4):
            r = self.kb.t.query([GET_MULTI_MAGNETISM, OP_TRAVEL, 1, page], pause=0.001)
            data += r if r else [0] * 64
        return _u16(data)[:SLOTS]

    def poll(self) -> dict[int, float]:
        """One read of every key: progress 0..1 per position (value / threshold, capped)."""
        vals, th = self.read_values(), self.threshold
        out = {}
        for p in self.positions:
            out[p] = min(1.0, vals[p] / th)
            if vals[p] >= th:
                self.done.add(p)
        return out

    def missing(self) -> list[int]:
        return [p for p in self.positions if p not in self.done]

    def finish(self) -> bool:
        ok = self.kb.t.send([SET_MAG_CAL_MAX, 0])
        _sleep(0.1)
        self.running = False
        return ok

    cancel = finish


# ---------- live travel (simulation test) ----------
def find_event_path() -> bytes | None:
    """Path of the event interface (interface 1, usage page 0xFFFF, usage 1)."""
    from .protocol import hid_module
    hid = hid_module()
    devs = hid.enumerate(VID, PID)
    for d in devs:
        if d.get("usage_page") == 0xFFFF and d.get("usage") == 1:
            return d["path"]
    for d in devs:  # hidraw builds of hidapi without usage info
        if d.get("interface_number") == 1:
            return d["path"]
    return None


def open_event_interface(path: bytes | None = None):
    """Open the event interface with hidapi and return the device (has read(size, timeout_ms))."""
    from .protocol import hid_module
    hid = hid_module()
    path = path or find_event_path()
    if path is None:
        raise ConnectionError("event interface of the keyboard not found (3151:5030, interface 1)")
    dev = hid.device()
    dev.open_path(path)
    return dev


class LiveTravel:
    """cmd 27 on/off plus a reader thread for the `1B lo hi` input reports.

    `source` is anything with read(size, timeout_ms) -> list[int] (a hidapi device from
    open_event_interface, or a fake). `on_travel(raw, mm)` gets every sample, `on_event(data)` every
    other report (profile switch, OS switch...). The stream has no key id: it is the key being pressed."""

    def __init__(self, kb: Keyboard, source, on_travel: Callable[[int, float], None],
                 on_event: Callable[[list[int]], None] | None = None):
        self.kb, self.source = kb, source
        self.on_travel, self.on_event = on_travel, on_event
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        if not self.kb.firmware:
            self.kb.identify()
        self.step = self.kb.step()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="hallboard-live-travel", daemon=True)
        self._thread.start()
        ok = self.kb.t.send([SET_MAG_REPORT, 1])
        _sleep(0.1)
        return ok

    def parse(self, data: list[int]) -> int | None:
        d = list(data)
        if len(d) >= 4 and d[0] == 0 and d[1] == SET_MAG_REPORT:  # report id 0 left in front
            d = d[1:]
        if len(d) >= 3 and d[0] == SET_MAG_REPORT:
            return d[1] if self.step == 10 else d[1] | d[2] << 8
        return None

    def _run(self):
        while not self._stop.is_set():
            try:
                data = self.source.read(64, 50)
            except (OSError, ValueError):
                break
            if not data:
                continue
            raw = self.parse(data)
            if raw is not None:
                self.on_travel(raw, raw / self.step)
            elif self.on_event:
                self.on_event(list(data))

    def stop(self) -> bool:
        ok = self.kb.t.send([SET_MAG_REPORT, 0])
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)
        return ok
