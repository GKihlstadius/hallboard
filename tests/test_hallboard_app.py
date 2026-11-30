"""Non-GUI logic added for the application: fake keyboard, config files, lighting names, autostart,
crop, key mapping, translations and the command line."""
import ast
import json
import re
from pathlib import Path

import pytest
from PIL import Image

from hallboard import (autostart, config, fake, hidmap, i18n, imaging, keys as K, lighting, macros, magnet, protocol,
                       settings)
from hallboard.__main__ import main
from hallboard.i18n_sv import SV

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(protocol.time, "sleep", lambda s: None)
    monkeypatch.setattr(settings, "_sleep", lambda s: None)
    monkeypatch.setattr(magnet, "_sleep", lambda s: None)


# ---------- fake keyboard ----------
def test_fake_reads_backup_and_defaults():
    kb, t = fake.fake_keyboard()
    assert kb.firmware == 0x0505
    assert len(kb.get_key_matrix(0)) == 512
    kb2, _ = fake.fake_keyboard(state=fake.default_state())
    assert kb2.get_key_matrix(1) == list(K.DEFAULT_MATRIX)
    assert kb2.get_fn_matrix(0, "mac") == list(K.DEFAULT_FN_MAC)
    assert len(magnet.read_all(kb2)) > 80


def test_fake_applies_writes():
    kb, t = fake.fake_keyboard()
    kb.set_key(1, 9, [0, 0xE0, 6, 0])
    assert K.code_at(kb.get_key_matrix(1), 9) == (0, 0xE0, 6, 0)
    m = list(K.DEFAULT_MATRIX)
    m[0:4] = [0, 0, 0, 0]
    kb.set_key_matrix(m, 2, 3)
    assert kb.get_key_matrix(2, 3) == m
    kb.set_fn_key(0, 16, [3, 0, 0xE2, 0], "mac")
    assert K.code_at(kb.get_fn_matrix(0, "mac"), 16) == (3, 0, 0xE2, 0)
    kb.set_light(protocol.Light(mode="LightWave", speed=1, bright=2, option=3, rgb=0x123456))
    assert kb.get_light() == protocol.Light("LightWave", 1, 2, 3, 0x123456, False)


def test_fake_macro_slot_limit():
    kb, t = fake.fake_keyboard()
    data = list(macros.encode(macros.Macro([macros.KeyEvent(4), macros.Delay(20), macros.KeyEvent(4, False),
                                            macros.Delay(20)], 2)))
    kb.set_macro_raw(0, data)
    assert kb.get_macro_raw(0)[:len(data)] == data
    kb.set_macro_raw(5, data)
    assert macros.is_blank(kb.get_macro_raw(5))


def test_fake_profiles_keep_their_magnetism():
    kb, t = fake.fake_keyboard()
    kb.set_profile(0)
    mags = magnet.read_all(kb)
    new = mags.copy()
    new[9].actuation = 0.5
    assert magnet.write_all(kb, new, mags)
    kb.set_profile(1)
    assert magnet.read_all(kb)[9].actuation != 0.5
    kb.set_profile(0)
    assert magnet.read_all(kb)[9].actuation == 0.5


def test_fake_factory_reset():
    kb, t = fake.fake_keyboard()
    kb.set_key(0, 9, [0, 0, 0, 0])
    settings.factory_reset(kb)
    assert kb.get_key_matrix(0) == list(K.DEFAULT_MATRIX)
    assert kb.get_profile() == 0


def test_fake_calibration_and_stream():
    kb, t = fake.fake_keyboard()
    cal = magnet.Calibration(kb)
    assert cal.start()
    assert t.cal_max
    cal.finish()
    assert not t.cal_max
    kb.t.send([27, 1])
    src = fake.FakeEventSource(t)
    assert src.read(64, 1)[0] == 27
    kb.t.send([27, 0])
    assert src.read(64, 1) == []


# ---------- configuration files ----------
def test_config_roundtrip(tmp_path):
    kb, t = fake.fake_keyboard()
    active = kb.get_profile()
    cfg = config.snapshot(kb)
    assert kb.get_profile() == active
    assert len(cfg["profiles"]) == 3 and config.validate(cfg) == []
    p = config.save(cfg, tmp_path / "c.json")
    loaded = config.load(p)
    assert set(config.parts_in(loaded)) == set(config.PARTS)

    kb2, t2 = fake.fake_keyboard(state=fake.default_state())
    config.apply(kb2, loaded)
    for prof in range(3):
        for sub in range(4):
            assert kb2.get_key_matrix(prof, sub) == kb.get_key_matrix(prof, sub)
        kb.set_profile(prof)
        kb2.set_profile(prof)
        a, b = magnet.read_all(kb), magnet.read_all(kb2)
        assert {p: m.actuation for p, m in a.items()} == {p: m.actuation for p, m in b.items()}
    assert kb2.get_fn_matrix(0, "win") == kb.get_fn_matrix(0, "win")
    assert kb2.get_light() == kb.get_light()
    assert kb2.get_macro_raw(0)[:20] == kb.get_macro_raw(0)[:20]


def test_config_apply_parts_only():
    kb, t = fake.fake_keyboard()
    cfg = config.snapshot(kb)
    kb2, t2 = fake.fake_keyboard(state=fake.default_state())
    t2.clear()
    config.apply(kb2, cfg, ["light"])
    assert {p[0] for p in t2.sent} <= {7, 8, 4}


def test_config_rejects_other_files(tmp_path):
    f = tmp_path / "x.json"
    f.write_text(json.dumps({"hello": 1}))
    with pytest.raises(ValueError):
        config.load(f)


# ---------- lighting ----------
def test_find_mode_and_colors():
    assert lighting.find_mode("wave") == "LightWave"
    assert lighting.find_mode("Static") == "LightAlwaysOn"
    assert lighting.find_mode("breathing") == "LightBreath"
    assert lighting.find_mode("LightNeon") == "LightNeon"
    assert lighting.find_mode("wave", side=True) == "LightWave"
    with pytest.raises(ValueError):
        lighting.find_mode("disco")
    assert lighting.parse_color("#ff8000") == 0xFF8000
    assert lighting.parse_color("f80") == 0xFF8800
    assert lighting.parse_color("red") == 0xFF0000
    assert lighting.parse_color("1,2,3") == 0x010203
    with pytest.raises(ValueError):
        lighting.parse_color("#12")


# ---------- autostart ----------
def test_autostart(tmp_path):
    assert not autostart.is_enabled(tmp_path)
    p = autostart.enable("hallboard", tmp_path)
    assert p == tmp_path / "autostart" / "hallboard-tray.desktop"
    assert "Exec=hallboard --tray" in p.read_text()
    assert autostart.is_enabled(tmp_path)
    autostart.disable(tmp_path)
    assert not autostart.is_enabled(tmp_path)


# ---------- crop ----------
def test_crop_box():
    assert imaging.crop_box(300, 200) == (50, 0, 250, 200)
    assert imaging.crop_box(300, 200, zoom=2) == (100, 50, 200, 150)
    assert imaging.crop_box(300, 200, ox=-1) == (0, 0, 200, 200)
    assert imaging.crop_box(300, 200, ox=1) == (100, 0, 300, 200)
    img = Image.new("RGB", (300, 200))
    assert imaging.crop_image(img, "fit") is img
    assert imaging.crop_image(img, "fill").size == (200, 200)


def test_load_frames(tmp_path):
    frames = [Image.new("RGB", (10, 10), (i * 60, 0, 0)) for i in range(4)]
    frames[0].save(tmp_path / "a.gif", save_all=True, append_images=frames[1:], duration=70)
    imgs, delays = imaging.load_frames(tmp_path / "a.gif")
    assert len(imgs) == 4 and delays == [70] * 4


# ---------- key mapping ----------
def test_evdev_to_hid():
    assert hidmap.hid_from_native_scancode(30 + 8, "xcb") == 0x04       # KEY_A
    assert hidmap.hid_from_native_scancode(29 + 8, "wayland") == 0xE0   # KEY_LEFTCTRL
    assert hidmap.hid_from_native_scancode(97 + 8, "wayland") == 0xE4   # KEY_RIGHTCTRL
    assert hidmap.hid_from_native_scancode(103 + 8, "xcb") == 0x52      # KEY_UP
    assert hidmap.hid_from_native_scancode(30, "windows") is None
    assert len(set(hidmap.EVDEV_TO_HID.values())) == len(hidmap.EVDEV_TO_HID)


# ---------- translations ----------
def _source_strings() -> set[str]:
    out = set()
    for f in (ROOT / "hallboard").rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", None) in ("tr", "t") and n.args \
                    and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                out.add(n.args[0].value)
    return out


def test_swedish_covers_every_string():
    want = _source_strings()
    want |= {e.label for c in K.PICKER if c.id not in ("combo_basic", "combo_extended") for e in c.entries}
    want |= {c.title for c in K.PICKER}
    want |= {m.label for m in lighting.MAIN_MODES + lighting.SIDE}
    want |= {o for m in lighting.MAIN_MODES for o in m.options}
    want |= set(magnet.SWITCH_TYPES.values()) | set(magnet.SWITCH_TYPE_FALLBACK.values())
    missing = sorted(s for s in want if s not in SV)
    assert missing == []


def test_translations_keep_placeholders_and_avoid_dashes():
    for k, v in SV.items():
        assert set(re.findall(r"\{[^}]*\}", k)) == set(re.findall(r"\{[^}]*\}", v)), k
        assert " till " not in v and "," not in v, k


def test_language_switch():
    try:
        assert i18n.set_language("sv") == "sv"
        assert i18n.tr("Quit") == "Avsluta"
        assert i18n.tr("not translated") == "not translated"
        i18n.set_language("en")
        assert i18n.tr("Quit") == "Quit"
    finally:
        i18n.set_language("en")


def test_no_dashes_in_sources():
    files = list((ROOT / "hallboard").rglob("*.py"))
    files += [ROOT / n for n in ("README.md", "GUIDE.md", "PKGBUILD", "pyproject.toml") if (ROOT / n).exists()]
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert " till " not in text and "," not in text, f


# ---------- command line ----------
def test_cli(tmp_path, capsys):
    assert main(["--fake", "info"]) == 0
    assert "Firmware USB     V505" in capsys.readouterr().out
    f = tmp_path / "b.json"
    assert main(["--fake", "backup", str(f)]) == 0
    assert config.load(f)["format"] == config.FORMAT
    assert main(["--fake", "restore", str(f)]) == 0
    assert main(["--fake", "restore", "--only", "light,macro", str(f)]) == 0
    assert main(["--fake", "restore", "--only", "nonsense", str(f)]) == 2
    capsys.readouterr()
    assert main(["--fake", "profile", "2"]) == 0
    assert "profile 2" in capsys.readouterr().out
    assert main(["--fake", "profile", "7"]) == 2
    assert main(["--fake", "light", "wave", "#00ff00"]) == 0
    assert main(["--fake", "light", "breath", "rainbow", "--brightness", "1"]) == 0
    assert main(["--fake", "light", "disco"]) == 2
