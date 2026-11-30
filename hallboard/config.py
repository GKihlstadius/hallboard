"""Whole device configuration as JSON: read everything from the keyboard, save it, apply it back.

The file holds every profile's key matrices (all 4 sub-profiles, so DKS/MT/TGL bindings are kept) and
magnetism, both Fn layers, the macro in slot 0, the main and side light, the per-key pictures and the
device settings. Byte arrays are stored as hex strings.

    cfg = snapshot(kb)              # reads; switches profiles to read their magnetism, then switches back
    save(cfg, "tk75.json")
    apply(kb, load("tk75.json"))    # writes everything (or only `parts`)
"""
from __future__ import annotations

import dataclasses
import json
import time
from pathlib import Path
from typing import Callable, Iterable

from . import magnet
from .magnet import KeyMag, MagMap
from .protocol import Keyboard, Light
from .settings import PROFILE_COUNT, DeviceSettings

FORMAT = "hallboard-config"
VERSION = 1
PARTS = ("settings", "light", "keys", "magnetism", "fn", "macro", "userpic")
MACRO_SLOT = 0          # the only slot the TK75 firmware keeps (see README)
USERPIC_SLOTS = 5
SUBS = 4

Progress = Callable[[float, str], None]


def _hex(data: Iterable[int]) -> str:
    return bytes(int(b) & 255 for b in data).hex()


def _unhex(s: str) -> list[int]:
    return list(bytes.fromhex(s))


def _mags_to_json(mags: MagMap) -> dict:
    return {"keys": {str(p): dataclasses.asdict(m) for p, m in sorted(mags.items())},
            "raw": {str(op): list(v) for op, v in sorted(mags.raw.items())}}


def _mags_from_json(d: dict) -> MagMap:
    fields = {f.name for f in dataclasses.fields(KeyMag)}
    keys = {int(p): KeyMag(**{k: v for k, v in m.items() if k in fields}) for p, m in d.get("keys", {}).items()}
    return MagMap(keys, raw={int(op): list(v) for op, v in d.get("raw", {}).items()})


def snapshot(kb: Keyboard, progress: Progress | None = None, all_profiles: bool = True) -> dict:
    """Read the whole configuration. Magnetism belongs to the active profile, so with `all_profiles` the
    keyboard is switched through every profile and back to the one that was active."""
    def step(f, what):
        if progress:
            progress(f, what)

    info = kb.identify()
    active = kb.get_profile() or 0
    step(0.02, "settings")
    s = DeviceSettings.read(kb)
    settings = {k: v for k, v in dataclasses.asdict(s).items() if k not in ("kb_option_raw", "power_save")}
    light, side = kb.get_light(), kb.get_light(side=True)
    cfg: dict = {
        "format": FORMAT, "version": VERSION, "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "device": {"id": info["id"], "usb": info["usb"], "rf": info["rf"]},
        "active_profile": active,
        "settings": settings,
        "light": dataclasses.asdict(light) if light else None,
        "side_light": dataclasses.asdict(side) if side else None,
        "profiles": [],
    }
    profiles = range(PROFILE_COUNT) if all_profiles else [active]
    n = len(profiles)
    current = active
    try:
        for i, p in enumerate(profiles):
            step(0.05 + 0.6 * i / n, f"profile {p + 1}")
            subs = [_hex(kb.get_key_matrix(p, sub)) for sub in range(SUBS)]
            if p != current:
                kb.set_profile(p)
                current = p
            mags = magnet.read_all(kb)
            cfg["profiles"].append({"profile": p, "keymatrix": subs, "magnetism": _mags_to_json(mags)})
    finally:
        if current != active:
            kb.set_profile(active)
    step(0.7, "fn layers")
    cfg["fn"] = {"win": _hex(kb.get_fn_matrix(0, "win")), "mac": _hex(kb.get_fn_matrix(0, "mac"))}
    step(0.8, "macro")
    cfg["macro"] = {"slot": MACRO_SLOT, "data": _hex(kb.get_macro_raw(MACRO_SLOT))}
    step(0.85, "per-key pictures")
    cfg["userpic"] = {str(i): _hex(kb.get_user_picture(i)[:378]) for i in range(USERPIC_SLOTS)}
    step(1.0, "done")
    return cfg


def validate(cfg: dict) -> list[str]:
    errs = []
    if not isinstance(cfg, dict) or cfg.get("format") != FORMAT:
        return ["not a Hallboard configuration file"]
    if cfg.get("version", 0) > VERSION:
        errs.append(f"made by a newer Hallboard (format {cfg.get('version')})")
    for pr in cfg.get("profiles", []):
        if not 0 <= int(pr.get("profile", -1)) < PROFILE_COUNT:
            errs.append(f"bad profile {pr.get('profile')}")
        if len(pr.get("keymatrix", [])) != SUBS:
            errs.append(f"profile {pr.get('profile')}: {SUBS} key matrices expected")
    if cfg.get("settings"):
        try:
            e = _settings(cfg).validate()
            errs += [f"settings: {x}" for x in e]
        except TypeError as e:
            errs.append(f"settings: {e}")
    return errs


def _settings(cfg: dict) -> DeviceSettings:
    fields = {f.name for f in dataclasses.fields(DeviceSettings)}
    return DeviceSettings(**{k: v for k, v in cfg["settings"].items() if k in fields})


def parts_in(cfg: dict) -> list[str]:
    have = {"settings": bool(cfg.get("settings")), "light": bool(cfg.get("light") or cfg.get("side_light")),
            "keys": bool(cfg.get("profiles")), "magnetism": any(p.get("magnetism") for p in cfg.get("profiles", [])),
            "fn": bool(cfg.get("fn")), "macro": bool(cfg.get("macro")), "userpic": bool(cfg.get("userpic"))}
    return [p for p in PARTS if have[p]]


def apply(kb: Keyboard, cfg: dict, parts: Iterable[str] | None = None, progress: Progress | None = None) -> None:
    """Write a configuration back. Raises ValueError for an invalid file, IOError when a write fails."""
    errs = validate(cfg)
    if errs:
        raise ValueError("; ".join(errs))
    want = set(PARTS if parts is None else parts) & set(parts_in(cfg))
    if not kb.firmware:
        kb.identify()
    active = kb.get_profile() or 0
    jobs: list[tuple[str, Callable[[], bool]]] = []

    if "settings" in want:
        s = _settings(cfg)
        jobs.append(("settings", lambda: s.write(kb)))
    if "light" in want:
        if cfg.get("light"):
            jobs.append(("light", lambda: kb.set_light(Light(**cfg["light"]))))
        if cfg.get("side_light"):
            jobs.append(("side light", lambda: kb.set_light(Light(**cfg["side_light"]), side=True)))
    for pr in cfg.get("profiles", []):
        p = int(pr["profile"])
        if "keys" in want:
            for sub, hx in enumerate(pr["keymatrix"]):
                jobs.append((f"profile {p + 1} keys {sub}",
                             lambda p=p, sub=sub, hx=hx: kb.set_key_matrix(_unhex(hx), p, sub)))
        if "magnetism" in want and pr.get("magnetism"):
            def mag(p=p, d=pr["magnetism"]):
                if (kb.get_profile() or 0) != p:
                    kb.set_profile(p)
                return magnet.write_all(kb, _mags_from_json(d))
            jobs.append((f"profile {p + 1} magnetism", mag))
    if "fn" in want:
        for system in ("win", "mac"):
            if cfg["fn"].get(system):
                jobs.append((f"fn {system}", lambda s=system: kb.set_fn_matrix(_unhex(cfg["fn"][s]), 0, s)))
    if "macro" in want and cfg["macro"].get("data"):
        data = _unhex(cfg["macro"]["data"])[:256]
        jobs.append(("macro", lambda: kb.set_macro_raw(MACRO_SLOT, data)))
    if "userpic" in want:
        for slot, hx in sorted(cfg["userpic"].items()):
            jobs.append((f"picture {int(slot) + 1}", lambda s=int(slot), hx=hx: kb.set_user_picture(_unhex(hx), s)))

    try:
        for i, (what, fn) in enumerate(jobs):
            if progress:
                progress(i / max(1, len(jobs)), what)
            if fn() is False:
                raise IOError(f"writing {what} failed")
    finally:
        if (kb.get_profile() or 0) != active:
            kb.set_profile(active)
    if progress:
        progress(1.0, "done")


def save(cfg: dict, path: str | Path) -> Path:
    p = Path(path)
    p.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return p


def load(path: str | Path) -> dict:
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    errs = validate(cfg)
    if errs:
        raise ValueError("; ".join(errs))
    return cfg


def default_backup_name() -> str:
    return time.strftime("hallboard-backup-%Y%m%d-%H%M%S.json")
