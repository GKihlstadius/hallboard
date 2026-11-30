"""Drive the real GUI against the real keyboard: read everything, make reversible changes through the
session (the same calls the pages make), verify by reading the device, restore, screenshot each page.

    QT_QPA_PLATFORM=offscreen python tools/gui_real.py OUTDIR
"""
import dataclasses
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from PySide6.QtWidgets import QApplication  # noqa: E402

from hallboard import keys as K  # noqa: E402
from hallboard.gui.app import MainWindow, make_app  # noqa: E402
from hallboard.gui.session import Session  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
app, _ = make_app([])
s = Session(fake=False)
import tempfile
from PySide6.QtCore import QSettings  # noqa: E402
qs = QSettings(str(Path(tempfile.mkdtemp()) / 'hb.ini'), QSettings.IniFormat)
w = MainWindow(s, qs)
w.resize(1280, 860)
w.show()
s.connect_device()
fails = []
state = {'busy': False}
s.worker.busy_changed.connect(lambda b, label: state.update(busy=b))


def pump(sec=0.2):
    end = time.time() + sec
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def wait_idle(timeout=60):
    end = time.time() + timeout
    pump(0.3)
    while time.time() < end:
        app.processEvents()
        if not state["busy"]:
            pump(0.3)
            return
        time.sleep(0.05)
    fails.append("timeout")


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, detail)
    if not cond:
        fails.append(name)


wait_idle(60)
kb = getattr(s, "kb", None) or s.t and None
check("connected", getattr(s, "is_loaded", False), str(s.connection_name))
from hallboard.protocol import Keyboard
kb = s.kb

# pages, read only
for i, name in enumerate(["keyboard", "fn", "macro", "display", "light", "sync", "local", "more"]):
    try:
        w.nav.setCurrentRow(i)
    except Exception:
        pass
    pump(1.0)
    wait_idle(30)
    w.grab().save(str(out / f"real_{name}.png"))

profile = kb.get_profile()
f12 = K.pos_of_hid(0x45)

# remap F12 -> F13 on the active profile through the session, verify on the device, reset
before = kb.get_key_matrix(profile)[:512]
s.remap([f12], K.Key(0x68))
wait_idle()
now = kb.get_key_matrix(profile)
check("gui remap on device", now[f12 * 4:f12 * 4 + 4] == [0, 0, 0x68, 0], str(now[f12 * 4:f12 * 4 + 4]))
kb.set_key_matrix(before, profile)
time.sleep(0.3)
check("key restored", kb.get_key_matrix(profile)[:512] == before)

# magnetism: A to 1.2 mm with rapid trigger, verify, restore
from hallboard import magnet  # noqa: E402
mags = magnet.read_all(kb)
a = K.pos_of_hid(0x04)
new = {a: dataclasses.replace(mags[a], actuation=1.2, rt=True, rt_press=0.15, rt_release=0.25)}
s.write_mags(new)
wait_idle()
got = magnet.read_all(kb)[a]
check("gui magnet on device", abs(got.actuation - 1.2) < 0.01 and got.rt and abs(got.rt_press - 0.15) < 0.01,
      f"{got.actuation} mm rt={got.rt} {got.rt_press}/{got.rt_release}")
magnet.write_all(kb, mags, previous=magnet.read_all(kb))
time.sleep(0.5)
back = magnet.read_all(kb)[a]
check("magnet restored", abs(back.actuation - mags[a].actuation) < 0.01 and back.rt == mags[a].rt)

# settings: WASD swap through the session, then back
st = s.settings_copy()
s.write_settings(dataclasses.replace(st, wasd_swap=not st.wasd_swap))
wait_idle()
check("gui settings on device", kb.get_kb_option().wasd_swap == (not st.wasd_swap))
s.write_settings(st)
wait_idle()
check("settings restored", kb.get_kb_option().wasd_swap == st.wasd_swap)

# light through the session, then back
light = kb.get_light()
s.set_light(dataclasses.replace(light, mode="LightBreath", rgb=0xFF8000, bright=2))
wait_idle()
check("gui light on device", kb.get_light().mode == "LightBreath")
s.set_light(light)
wait_idle()
check("light restored", kb.get_light() == light)

w.grab().save(str(out / "real_final.png"))
print("ALL OK" if not fails else f"FAILED: {fails}")
s.close()
QApplication.quit()
sys.exit(1 if fails else 0)
