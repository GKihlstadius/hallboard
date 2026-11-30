"""hallboard: GUI (default), tray, and command line subcommands.

    hallboard                     open the window
    hallboard --tray              start in the system tray
    hallboard --fake              use a simulated keyboard (no USB access)
    hallboard info                firmware versions, profile, light, settings
    hallboard backup FILE         save the whole configuration
    hallboard restore FILE        write a saved configuration back
    hallboard profile N           switch to onboard profile N (1 to 3)
    hallboard light MODE [COLOR]  set the main light, e.g. `light wave`, `light static #ff8000`, `light breath rainbow`
"""
from __future__ import annotations

import argparse
import dataclasses
import sys

from . import __version__


def _keyboard(args):
    from .protocol import Keyboard
    if args.fake:
        from .fake import FakeTransport
        t = FakeTransport(backup=args.fake_state)
    else:
        from .protocol import Transport
        t = Transport()
    kb = Keyboard(t)
    kb.identify()
    return kb


def _progress(f, text=""):
    sys.stderr.write(f"\r{int(f * 100):3d} % {text:<30}")
    if f >= 1:
        sys.stderr.write("\n")
    sys.stderr.flush()


def cmd_info(args) -> int:
    from .lighting import color_hex, main_info
    from .protocol import GET_MLED_VERSION, GET_OLED_VERSION
    from .settings import DeviceSettings
    from .sync import supports_light_sync
    kb = _keyboard(args)
    info = kb.identify()
    print(f"Device id        {info['id']}")
    print(f"Firmware USB     V{info['usb']:X}")
    print(f"Firmware RF      {('V%X' % info['rf']) if info['rf'] else 'none'}")
    for name, cmd in (("Firmware screen", GET_OLED_VERSION), ("Firmware light", GET_MLED_VERSION)):
        r = kb.t.query([cmd])
        v = (r[2] << 8 | r[1]) if r and r[0] == cmd else 0
        print(f"{name:<16} {('V%X' % v) if v else 'none'}")
    print(f"Light sync       {'yes' if supports_light_sync(kb) else 'no'}")
    print(f"Profile          {(kb.get_profile() or 0) + 1}")
    l = kb.get_light()
    if l:
        col = "rainbow" if l.dazzle else color_hex(l.rgb)
        print(f"Light            {main_info(l.mode).label}, {col}, brightness {l.bright}, speed {l.speed}")
    s = DeviceSettings.read(kb)
    for k, v in dataclasses.asdict(s).items():
        if k != "kb_option_raw":
            print(f"{k:<16} {v}")
    return 0


def cmd_backup(args) -> int:
    from . import config
    kb = _keyboard(args)
    cfg = config.snapshot(kb, progress=_progress)
    config.save(cfg, args.file)
    print(f"saved {args.file}")
    return 0


def cmd_restore(args) -> int:
    from . import config
    cfg = config.load(args.file)
    parts = args.only.split(",") if args.only else None
    if parts:
        bad = set(parts) - set(config.PARTS)
        if bad:
            print(f"unknown part(s): {', '.join(sorted(bad))}; choose from {', '.join(config.PARTS)}", file=sys.stderr)
            return 2
    kb = _keyboard(args)
    config.apply(kb, cfg, parts, progress=_progress)
    print(f"restored {args.file}")
    return 0


def cmd_profile(args) -> int:
    from .settings import PROFILE_COUNT, set_profile
    if not 1 <= args.n <= PROFILE_COUNT:
        print(f"profile must be 1 to {PROFILE_COUNT}", file=sys.stderr)
        return 2
    kb = _keyboard(args)
    set_profile(kb, args.n - 1)
    print(f"profile {(kb.get_profile() or 0) + 1}")
    return 0


def cmd_light(args) -> int:
    from .lighting import color_hex, find_mode, main_info, parse_color
    from .protocol import Light
    try:
        mode = find_mode(args.mode)
        rainbow = bool(args.color) and args.color.lower() in ("rainbow", "dazzle")
        rgb = parse_color(args.color) if args.color and not rainbow else None
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    kb = _keyboard(args)
    cur = kb.get_light() or Light()
    info = main_info(mode)
    new = Light(mode=mode, speed=cur.speed if info.max_speed else 0,
                bright=args.brightness if args.brightness is not None else (cur.bright or 4),
                option=0, rgb=rgb if rgb is not None else cur.rgb, dazzle=rainbow)
    if args.speed is not None:
        new.speed = args.speed
    if not kb.set_light(new):
        print("the keyboard did not accept the light setting", file=sys.stderr)
        return 1
    print(f"light {info.label}, {'rainbow' if new.dazzle else color_hex(new.rgb)}, brightness {new.bright}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="hallboard", description="Settings for the Gamakay TK75 V5 magnetic keyboard.")
    p.add_argument("--version", action="version", version=f"hallboard {__version__}")
    p.add_argument("--fake", action="store_true", help="use a simulated keyboard instead of USB")
    p.add_argument("--fake-state", metavar="JSON", help="backup file the simulated keyboard starts from")
    p.add_argument("--tray", action="store_true", help="start in the system tray")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("info", help="show firmware versions and settings").set_defaults(fn=cmd_info)
    b = sub.add_parser("backup", help="save the whole configuration to a JSON file")
    b.add_argument("file")
    b.set_defaults(fn=cmd_backup)
    r = sub.add_parser("restore", help="write a saved configuration back")
    r.add_argument("file")
    r.add_argument("--only", metavar="PARTS", help="comma separated: settings,light,keys,magnetism,fn,macro,userpic")
    r.set_defaults(fn=cmd_restore)
    pr = sub.add_parser("profile", help="switch the onboard profile")
    pr.add_argument("n", type=int, help="1 to 3")
    pr.set_defaults(fn=cmd_profile)
    lt = sub.add_parser("light", help="set the main light")
    lt.add_argument("mode", help="static, breath, wave, ripple, neon, snake, ... or a LightXxx name")
    lt.add_argument("color", nargs="?", help="#rrggbb, a colour name or 'rainbow'")
    lt.add_argument("--brightness", type=int, choices=range(5), metavar="0-4")
    lt.add_argument("--speed", type=int, choices=range(5), metavar="0-4")
    lt.set_defaults(fn=cmd_light)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "fn", None):
        try:
            return args.fn(args)
        except (ConnectionError, OSError, ValueError) as e:
            print(f"hallboard: {e}", file=sys.stderr)
            return 1
    from .gui.app import run
    return run(fake=args.fake, tray=args.tray, backup=args.fake_state)


if __name__ == "__main__":
    sys.exit(main())
