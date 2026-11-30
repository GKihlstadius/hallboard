"""Drive the whole GUI against the simulated keyboard and save a screenshot of every page and dialog.

    QT_QPA_PLATFORM=offscreen python tools/gui_smoke.py OUTDIR [--lang sv] [--theme dark] [--prefix hb_]

Every step checks what reached the fake keyboard; the script exits non-zero on the first failure.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from hallboard import i18n, keys as K  # noqa: E402
from hallboard.gui import theme  # noqa: E402
from hallboard.gui.app import MainWindow, make_app  # noqa: E402
from hallboard.gui.dialogs import CalibrationDialog, FactoryResetDialog, LiveTravelDialog  # noqa: E402
from hallboard.gui.session import Session  # noqa: E402

FAILS: list[str] = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def pump(ms: int):
    """Process events while letting Python threads run (QTest.qWait keeps the GIL while it sleeps)."""
    from PySide6.QtWidgets import QApplication
    end = time.monotonic() + ms / 1000
    while True:
        QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def wait_idle(s: Session, timeout=30.0, settle=0.15):
    end = time.monotonic() + timeout
    pump(30)
    while s.worker.pending and time.monotonic() < end:
        pump(20)
    pump(int(settle * 1000))
    if s.worker.pending:
        import traceback
        where = traceback.extract_stack()[-2]
        print(f"FAIL worker still busy after {timeout:.0f} s (line {where.lineno})")
        FAILS.append(f"worker still busy after {timeout:.0f} s (line {where.lineno})")


def test_images(d: Path):
    still = Image.new("RGB", (300, 200), (20, 30, 60))
    dr = ImageDraw.Draw(still)
    dr.ellipse((90, 40, 210, 160), fill=(240, 180, 40))
    dr.text((10, 10), "Hallboard", fill=(255, 255, 255))
    still.save(d / "still.png")
    frames = []
    for i in range(12):
        im = Image.new("RGB", (160, 120), (0, 0, 0))
        dr = ImageDraw.Draw(im)
        x = 10 + i * 11
        dr.rectangle((x, 30, x + 30, 90), fill=(255, 60 + i * 15, 80))
        dr.ellipse((60, 10 + i * 5, 100, 50 + i * 5), fill=(40, 200, 255))
        frames.append(im)
    frames[0].save(d / "anim.gif", save_all=True, append_images=frames[1:], duration=80, loop=0)
    return d / "still.png", d / "anim.gif"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--lang", default="en")
    ap.add_argument("--theme", default="light")
    ap.add_argument("--prefix", default="hb_")
    ap.add_argument("--quick", action="store_true", help="screenshots of the main pages only")
    a = ap.parse_args()
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="hallboard-smoke-"))
    os.environ["XDG_CONFIG_HOME"] = str(tmp / "config")
    still, anim = test_images(tmp)

    app, _ = make_app([])
    QSettings.setDefaultFormat(QSettings.IniFormat)
    qs = QSettings(str(tmp / "hallboard.ini"), QSettings.IniFormat)
    i18n.set_language(a.lang)
    theme.apply(app, a.theme)
    s = Session(fake=True)
    errors: list[str] = []
    s.error.connect(lambda m: (errors.append(m), print("  status error:", m)))
    w = MainWindow(s, qs)
    w.resize(1280, 860)
    w.show()
    s.connect_device()
    wait_idle(s)
    t = s.t
    check(s.is_loaded and len(s.mags) > 80, "device read on connect")

    def shot(name, widget=None):
        pump(250)
        (widget or w).grab().save(str(out / f"{a.prefix}{name}.png"))
        print("  saved", out / f"{a.prefix}{name}.png")

    kp = w.pages["keyboard"]
    prof = s.profile

    # ---------- custom keys ----------
    w.show_page("keyboard")
    kp.select_tab("keys")
    kp.kbd.set_selection([9])
    kp.keys_tab.picker.pick_combo("ControlLeft", "KeyC")
    kp.keys_tab.picker.apply_btn.click()
    wait_idle(s)
    check(t.keymatrix[(prof, 0)][36:40] == [0, 0xE0, 6, 0], "combo Ctrl+C on A")
    kp.kbd.set_selection([3])
    kp.keys_tab.picker.show_category("disable")
    kp.keys_tab.picker.single_buttons[-1].click()
    kp.keys_tab.picker.apply_btn.click()
    wait_idle(s)
    check(t.keymatrix[(prof, 0)][12:16] == [0, 0, 0, 0], "disable Caps Lock")
    kp.kbd.set_selection([6])
    kp.keys_tab.picker.show_category("macro")
    kp.keys_tab.picker.select_macro_mode(1)
    kp.keys_tab.picker.apply_btn.click()
    wait_idle(s)
    check(t.keymatrix[(prof, 0)][24:28] == [9, 1, 0, 0], "macro toggle on F1")
    kp.kbd.set_selection([12])
    kp.keys_tab.picker.show_category("functions")
    kp.keys_tab.picker.single_buttons[4].click()
    kp.keys_tab.picker.apply_btn.click()
    wait_idle(s)
    check(K.decode(t.keymatrix[(prof, 0)][48:52]).kind == "consumer", "function on F2")
    kp.kbd.set_selection([18])
    kp.keys_tab.picker.show_category("mouse")
    kp.keys_tab.picker.single_buttons[-3].click()
    kp.keys_tab.picker.apply_btn.click()
    wait_idle(s)
    check(K.decode(t.keymatrix[(prof, 0)][72:76]).kind == "mouse", "mouse function on F3")
    kp.kbd.set_selection([12])
    kp.reset_btn.click()
    wait_idle(s)
    check(t.keymatrix[(prof, 0)][48:52] == list(K.code_at(K.DEFAULT_MATRIX, 12)), "reset F2")
    kp.kbd.set_selection([9])
    kp.keys_tab.picker.show_category("combo")
    kp.keys_tab.picker.pick_combo("ShiftLeft", "KeyA")
    shot("keyboard_keys")

    # ---------- magnetic switches ----------
    kp.select_tab("magnet")
    kp.kbd.set_selection([14, 9, 15, 21])
    mt = kp.magnet_tab
    mt.act.setValue(1.2)
    mt.rt_on.setChecked(True)
    mt.rt_press.setValue(0.15)
    mt.rt_rel.setValue(0.25)
    mt.apply_btn.click()
    wait_idle(s)
    acts = t.mag[t.profile][0]
    check(acts[2 * 14] | acts[2 * 14 + 1] << 8 == 240, "W actuation 1.2 mm (240 raw)")
    check(t.mag[t.profile][7][9] & 0x80 == 0x80, "A rapid trigger on")
    check(t.mag[t.profile][2][2 * 21] | t.mag[t.profile][2][2 * 21 + 1] << 8 == 30, "D RT press 0.15 mm")
    mt.scope_all.setChecked(True)
    mt.bdz.setValue(0.2)
    mt.rt_on.setChecked(False)
    mt.act.setValue(1.8)
    mt.apply_btn.click()
    wait_idle(s)
    check(t.mag[t.profile][6][2 * 41] == 40, "all keys bottom dead zone 0.2 mm")
    mt.scope_sel.setChecked(True)
    kp.kbd.set_selection([14, 9, 15, 21])
    mt.act.setValue(1.0)
    mt.rt_on.setChecked(True)
    mt.apply_btn.click()
    wait_idle(s)
    kp.kbd.set_selection([9])
    shot("keyboard_magnet")

    # ---------- advanced ----------
    kp.select_tab("advanced")
    adv = kp.adv_tab
    kp.kbd.set_selection([8])  # Q: DKS
    adv.mode_group.button(0).click()
    adv.dks_bind[0].set_action(K.Key(0x14))
    adv.dks_bind[1].set_action(K.Combo.of(0xE1, 0x14))
    adv.dks_stage[0][0].setCurrentIndex(1)
    adv.dks_stage[1][1].setCurrentIndex(2)
    adv.dks_travel.setValue(1.1)
    adv.apply_btn.click()
    wait_idle(s)
    check(t.mag[t.profile][7][8] & 0x7F == 2, "Q is DKS")
    check(t.keymatrix[(prof, 1)][32:36] == [0, 0xE1, 0x14, 0], "DKS row 2 binding in sub-profile 1")
    kp.kbd.set_selection([20])  # E: MT
    adv.mode_group.button(1).click()
    adv.mt_hold.set_action(K.Key(0xE0))
    adv.mt_tap.set_action(K.Key(0x08))
    adv.mt_time.setValue(250)
    adv.apply_btn.click()
    wait_idle(s)
    check(t.mag[t.profile][7][20] & 0x7F == 3 and t.mag[t.profile][5][20] == 25, "E is MT 250 ms")
    kp.kbd.set_selection([26])  # R: TGL
    adv.mode_group.button(2).click()
    adv.tgl_dots.setChecked(True)
    adv.tgl_bind.set_action(K.Key(0x15))
    adv.apply_btn.click()
    wait_idle(s)
    check(t.mag[t.profile][7][26] & 0x7F == 5, "R is TGL rapid fire")
    kp.kbd.set_selection([9])  # A + D snap
    adv.mode_group.button(3).click()
    adv.snap_other.setCurrentIndex(adv.snap_other.findData(21))
    adv.apply_btn.click()
    wait_idle(s)
    check(t.mag[t.profile][9][9] == 21 and t.mag[t.profile][9][21] == 9, "A and D are a snap pair")
    kp.kbd.set_selection([26])
    adv.normal_btn.click()
    wait_idle(s)
    check(t.mag[t.profile][7][26] & 0x7F == 0, "R back to normal")
    kp.kbd.set_selection([8])
    shot("keyboard_advanced_dks")
    kp.kbd.set_selection([9])
    shot("keyboard_advanced_snap")

    # ---------- other settings ----------
    kp.select_tab("other")
    ot = kp.other_tab
    ot.rate.setCurrentIndex(ot.rate.findData(1000))
    ot.wasd.setChecked(True)
    ot.rt_stab.setCurrentIndex(2)
    ot.sleep_bt.setValue(10)
    ot.findChild(type(ot.rate))  # noqa
    [b for b in ot.findChildren(type(kp.reset_btn)) if b.text() == i18n.tr("Apply")][0].click()
    wait_idle(s)
    check(t.simple[131][2] == 3, "report rate 1000 Hz")
    check(t.simple[137][5] == 1 and t.simple[137][4] == 2, "WASD swap and RT stability 50 %")
    check(t.simple[145][8] | t.simple[145][9] << 8 == 600, "Bluetooth light off after 10 min")
    shot("keyboard_other")

    # ---------- calibration ----------
    kp.select_tab("magnet")
    cal = CalibrationDialog(s, kp)
    cal.resize(1000, 620)
    cal.show()
    shot("calibration_intro", cal)
    cal.start_btn.click()
    wait_idle(s, settle=0.1)
    pump(2200)
    shot("calibration", cal)
    check(len(cal.cal.done) > 10, f"calibration progress ({len(cal.cal.done)} keys)")
    cal.finish()
    wait_idle(s)
    check(not t.cal_max, "calibration finished (1E 00 sent)")

    # ---------- live travel ----------
    kp.kbd.set_selection([14])
    lt = LiveTravelDialog(s, kp)
    lt.show()
    lt.toggle.setChecked(True)
    wait_idle(s, settle=0.1)
    pump(1600)
    check(t.mag_report, "travel stream on (cmd 27)")
    shot("live_travel", lt)
    lt.toggle.setChecked(False)
    wait_idle(s)
    check(not t.mag_report, "travel stream off")
    lt.close()

    # ---------- profile switch ----------
    w.profile.setCurrentIndex(0)
    w.profile.activated.emit(0)
    wait_idle(s)
    check(t.profile == 0 and s.profile == 0, "switch to profile 1")
    w.profile.activated.emit(prof)
    wait_idle(s)
    check(t.profile == prof, "back to the profile that was active")

    # ---------- Fn layer ----------
    w.show_page("fn")
    fp = w.pages["fn"]
    fp.sys_group.button(1).click()
    fp.kbd.set_selection([36])
    fp.picker.show_category("functions")
    fp.picker.single_buttons[7].click()
    fp.picker.apply_btn.click()
    wait_idle(s)
    check(t.fn[(1, 0)][144:148] == K.encode(fp.picker.action), "Fn+F6 on the Mac layer")
    fp.sys_group.button(0).click()
    fp.kbd.set_selection([16])
    fp.picker.show_category("disable")
    fp.picker.single_buttons[-1].click()
    fp.picker.apply_btn.click()
    wait_idle(s)
    check(t.fn[(0, 0)][64:68] == [0, 0, 0, 0], "clear Fn+Z on the Windows layer")
    fp.reset_keys()
    wait_idle(s)
    check(t.fn[(0, 0)][64:68] == list(K.code_at(K.DEFAULT_FN_WIN, 16)), "reset Fn+Z")
    fp.kbd.set_selection([16])
    shot("fn")

    # ---------- macro ----------
    w.show_page("macro")
    mp = w.pages["macro"]
    mp.clear()
    mp.rec_btn.setChecked(True)
    for key in (Qt.Key_H, Qt.Key_E, Qt.Key_J):
        QTest.keyPress(mp.pad, key)
        pump(40)
        QTest.keyRelease(mp.pad, key)
        pump(60)
    QTest.mouseClick(mp.pad, Qt.LeftButton)
    mp.rec_btn.setChecked(False)
    check(len(mp.rows) == 8, f"recorded 8 events ({len(mp.rows)})")
    mp.table.selectRow(len(mp.rows) - 1)
    mp.add_delay()
    mp.repeat.setValue(3)
    mp.save_btn.click()
    wait_idle(s)
    check(t.macros[0][0] == 3 and t.macros[0][2] == 0x0B, "macro saved in slot 0 with repeat 3")
    check(not any(e for e in errors if "macro" in e.lower()), "macro verified after save")
    mp.table.selectRow(1)
    shot("macro")

    # ---------- display ----------
    w.show_page("display")
    dp = w.pages["display"]
    dp.load_file(anim)
    check(len(dp.previews) == 12, "GIF loaded with 12 frames")
    dp.upload()
    wait_idle(s)
    check(t.screen_bytes > 1000, f"animation uploaded ({t.screen_bytes} bytes)")
    dp.load_file(still)
    dp.fit.setCurrentIndex(1)
    dp.zoom.setValue(150)
    dp.rebuild()
    dp.layer.setCurrentIndex(1)
    before = t.screen_bytes
    dp.upload()
    wait_idle(s)
    check(t.screen_bytes > before, "still image written to layer 2")
    dp.sync_clock()
    wait_idle(s)
    check(t.clock_set is not None and t.clock_set[0] >= 2024, "clock synced")
    dp.lang.setCurrentIndex(0)
    dp.set_language()
    wait_idle(s)
    dp.sysinfo.setChecked(True)
    pump(1500)
    check(t.sysinfo is not None, "system info sent")
    dp.clear_screen(confirm=False)
    wait_idle(s, timeout=10)
    check(t.erase_started is not None, "screen erase sent")
    shot("display")
    dp.sysinfo.setChecked(False)

    # ---------- light ----------
    w.show_page("light")
    lp = w.pages["light"]
    lp.select_tab("main")
    m = lp.main
    m.mode.setCurrentIndex(m.mode.findData("LightWave"))
    m.color.setRgb(0x2080FF)
    m.bright.setValue(3)
    m.speed.setValue(3)
    m.option.setCurrentIndex(2)
    pump(400)
    wait_idle(s)
    check(t.simple[135][1] == 4 and t.simple[135][4] >> 4 == 2 and t.simple[135][5:8] == [0x20, 0x80, 0xFF],
          "main light wave, down, blue")
    shot("light_main")
    lp.select_tab("perkey")
    pk = lp.perkey
    pk.from_image(str(still))
    pk.brush.setRgb(0x00FF66)
    for p in (9, 15, 21, 14):
        pk.paint(p)
    pk.slot.setCurrentIndex(1)
    pk.write()
    wait_idle(s)
    check(t.userpic.get(1, [0] * 384)[14 * 3:14 * 3 + 3] == [0, 255, 0x66], "per-key picture 2 written")
    check(t.simple[135][1] == 13, "light switched to the per-key picture")
    shot("light_perkey")
    lp.select_tab("anim")
    an = lp.anim
    an.load(str(anim))
    pump(300)
    an.upload()
    wait_idle(s, timeout=60)
    check(t.gif_frames == 12, f"per-key animation 12 frames ({t.gif_frames})")
    shot("light_anim")
    lp.select_tab("side")
    sd = lp.side
    sd.mode.setCurrentIndex(sd.mode.findData("LightBreath"))
    sd.rainbow.setChecked(True)
    pump(400)
    wait_idle(s)
    check(t.simple[136][1] == 2 and t.simple[136][4] & 15 == 8, "side light breathing rainbow")
    shot("light_side")

    # ---------- light sync ----------
    w.show_page("sync")
    sp = w.pages["sync"]
    sp.music_btn.setChecked(True)
    pump(2500)
    check(t.sync_frames > 5, f"music sync frames sent ({t.sync_frames})")
    shot("sync")
    sp.screen_btn.setChecked(True)
    pump(1200)
    n = t.sync_frames
    pump(500)
    check(t.sync_frames > n, "screen sync frames sent")
    sp.screen_btn.setChecked(False)
    pump(500)
    check(sp.thread is None, "sync stopped")

    # ---------- local configuration ----------
    w.show_page("local")
    lo = w.pages["local"]
    cfg_path = tmp / "cfg.json"
    lo.save_config(str(cfg_path))
    wait_idle(s, timeout=60)
    check(cfg_path.is_file(), "configuration saved")
    t.keymatrix[(prof, 0)][36:40] = [0, 0, 4, 0]
    lo.load_config(str(cfg_path))
    lo.apply_config(confirm=False)
    wait_idle(s, timeout=60)
    wait_idle(s, timeout=60)
    check(t.keymatrix[(prof, 0)][36:40] == [0, 0xE0, 6, 0], "configuration applied back (A = Ctrl+C)")
    lo.export_backup(str(tmp / "backup.json"))
    wait_idle(s, timeout=60)
    check((tmp / "backup.json").is_file(), "backup exported")
    shot("local")

    # ---------- more ----------
    w.show_page("more")
    mo = w.pages["more"]
    mo.autostart.setChecked(True)
    check((tmp / "config" / "autostart" / "hallboard-tray.desktop").is_file(), "autostart entry written")
    mo.autostart.setChecked(False)
    check(not (tmp / "config" / "autostart" / "hallboard-tray.desktop").exists(), "autostart entry removed")
    shot("more")
    fr = FactoryResetDialog(w)
    fr.show()
    check(not fr.ok.isEnabled(), "factory reset locked until the word is typed")
    QTest.keyClicks(fr.edit, i18n.tr("RESET"))
    check(fr.ok.isEnabled(), "factory reset unlocked")
    shot("factory_reset", fr)
    fr.close()
    s.factory_reset()
    wait_idle(s, timeout=30)
    wait_idle(s, timeout=30)
    check(t.keymatrix[(0, 0)] == list(K.DEFAULT_MATRIX) and s.profile == 0, "factory reset")

    # ---------- tray menu ----------
    w.set_tray(True)
    if w.tray is not None:
        check(len(w.profile_actions) == 3, "tray menu with three profiles")
    else:
        print("  (no system tray on this platform, tray menu not shown)")

    # error in the status bar
    s.error.emit("example error message")
    w.show_page("keyboard")
    kp.select_tab("keys")
    shot("keyboard_after_reset")

    w.quitting = True
    w.shutdown()
    print()
    print("FAILED:" if FAILS else "all checks passed", *FAILS, sep="\n  ")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
