"""The window against the simulated keyboard, offscreen. tools/gui_smoke.py covers every page in depth."""
import os
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hallboard import i18n, keys as K  # noqa: E402


def pump(ms):
    end = time.monotonic() + ms / 1000
    while True:
        QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def idle(s, timeout=20):
    end = time.monotonic() + timeout
    pump(20)
    while s.worker.pending and time.monotonic() < end:
        pump(20)
    pump(50)
    assert s.worker.pending == 0


@pytest.fixture(scope="module")
def window(tmp_path_factory):
    os.environ["XDG_CONFIG_HOME"] = str(tmp_path_factory.mktemp("cfg"))
    from hallboard.gui.app import MainWindow, make_app
    from hallboard.gui.session import Session
    app, _ = make_app([])
    i18n.set_language("en")
    qs = QSettings(str(tmp_path_factory.mktemp("qs") / "h.ini"), QSettings.IniFormat)
    s = Session(fake=True)
    w = MainWindow(s, qs)
    w.show()
    s.connect_device()
    idle(s)
    yield w, s
    w.quitting = True
    w.shutdown()


def test_loaded(window):
    w, s = window
    assert s.is_loaded and s.kb is not None
    assert w.profile.currentIndex() == s.profile
    for pid in w.pages:
        w.show_page(pid)
        pump(30)
        assert w.stack.currentWidget() is w.pages[pid]


def test_remap_and_reset(window):
    w, s = window
    kp = w.pages["keyboard"]
    w.show_page("keyboard")
    kp.select_tab("keys")
    kp.kbd.set_selection([9, 15])
    kp.keys_tab.picker.pick_combo("ControlLeft", "KeyV")
    kp.keys_tab.picker.apply_btn.click()
    idle(s)
    m = s.t.keymatrix[(s.profile, 0)]
    assert m[36:40] == [0, 0xE0, 0x19, 0] and m[60:64] == [0, 0xE0, 0x19, 0]
    assert kp.kbd.marks[9] == "modified"
    kp.reset_keys()
    idle(s)
    assert s.t.keymatrix[(s.profile, 0)][36:40] == list(K.code_at(K.DEFAULT_MATRIX, 9))


def test_magnet_write(window):
    w, s = window
    kp = w.pages["keyboard"]
    kp.select_tab("magnet")
    kp.kbd.set_selection([14])
    kp.magnet_tab.act.setValue(0.8)
    kp.magnet_tab.apply()
    idle(s)
    t = s.t.mag[s.t.profile][0]
    assert t[28] | t[29] << 8 == 160
    assert abs(s.mags[14].actuation - 0.8) < 1e-9


def test_errors_reach_the_status_bar(window):
    w, s = window
    kp = w.pages["keyboard"]
    kp.select_tab("keys")
    kp.kbd.clear_selection()
    kp.keys_tab.apply(K.Disabled())
    pump(20)
    assert "Select one or more keys first" in w.status_label.text()


def test_macro_page_writes_slot_zero(window):
    from hallboard import macros as M
    w, s = window
    mp = w.pages["macro"]
    mp.rows = [[M.KeyEvent(4, True), 30], [M.KeyEvent(4, False), 30]]
    mp.repeat.setValue(2)
    mp._update()
    mp.save()
    idle(s)
    assert s.t.macros[0][:6] == [2, 0, 4, 0x80 | 30, 4, 30]


def test_tray_menu_switches_profile(window, monkeypatch):
    from PySide6.QtWidgets import QSystemTrayIcon
    w, s = window
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    w.set_tray(True)
    assert w.tray is not None and len(w.profile_actions) == 3
    w.profile_actions[0].trigger()
    idle(s)
    assert s.profile == 0 and s.t.profile == 0
    assert w.profile_actions[0].isChecked()
    w.set_tray(False)
    assert w.tray is None
