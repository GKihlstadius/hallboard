"""Start at login through XDG autostart (~/.config/autostart/hallboard-tray.desktop)."""
from __future__ import annotations

import os
from pathlib import Path

FILE_NAME = "hallboard-tray.desktop"
ENTRY = """[Desktop Entry]
Type=Application
Name=Hallboard (tray)
Comment=Keyboard settings in the system tray
Exec={exec} --tray
Icon=input-keyboard
Terminal=false
NoDisplay=true
X-GNOME-Autostart-enabled=true
X-KDE-DBUS-Restricted-Interfaces=org.kde.KWin.ScreenShot2
"""


def autostart_dir(config_home: str | os.PathLike | None = None) -> Path:
    base = config_home or os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "autostart"


def path(config_home=None) -> Path:
    return autostart_dir(config_home) / FILE_NAME


def is_enabled(config_home=None) -> bool:
    p = path(config_home)
    if not p.is_file():
        return False
    text = p.read_text(encoding="utf-8", errors="replace")
    return "Hidden=true" not in text and "X-GNOME-Autostart-enabled=false" not in text


def enable(exec_cmd: str = "hallboard", config_home=None) -> Path:
    p = path(config_home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(ENTRY.format(exec=exec_cmd), encoding="utf-8")
    return p


def disable(config_home=None) -> None:
    p = path(config_home)
    if p.exists():
        p.unlink()


def set_enabled(on: bool, exec_cmd: str = "hallboard", config_home=None) -> None:
    if on:
        enable(exec_cmd, config_home)
    else:
        disable(config_home)
