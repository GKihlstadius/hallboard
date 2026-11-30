import dataclasses

import pytest

from fake_device import chk_ok, fake_keyboard
from hallboard import protocol, settings
from hallboard.settings import DeviceSettings, factory_reset, get_profile, profile_count, set_profile


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(settings, "_sleep", lambda s: None)
    monkeypatch.setattr(protocol.time, "sleep", lambda s: None)


@pytest.fixture
def dev():
    return fake_keyboard()


def test_read_fixture(dev):
    kb, _ = dev
    s = DeviceSettings.read(kb)
    assert (s.system, s.fn_index, s.anti_mistouch, s.rt_stab, s.wasd_swap) == ("win", 0, True, 0, False)
    assert s.report_rate == 8000 and s.debounce == 0
    assert (s.sleep_bt, s.sleep_rf, s.deep_sleep_bt, s.deep_sleep_rf) == (120, 1200, 1680, 1680)
    assert s.auto_os is False and s.power_save is False


def test_write_unchanged_sends_nothing(dev):
    kb, t = dev
    s = DeviceSettings.read(kb)
    t.clear()
    assert dataclasses.replace(s).write(kb, s)
    assert t.sent == []


def test_kb_option_layout(dev):
    kb, t = dev
    s = DeviceSettings.read(kb)
    t.clear()
    new = dataclasses.replace(s, rt_stab=50, wasd_swap=True, system="mac")
    new.write(kb, s)
    # [0x09, system, fnIndex, anti-mistouch, RTStab/25, WASDSwap, 0, checksum]
    assert t.sent == [[9, 1, 0, 1, 2, 1, 0, 255 - 14] + [0] * 56]


def test_round_trip(dev):
    kb, t = dev
    s = DeviceSettings.read(kb)
    t.clear()
    new = dataclasses.replace(s, anti_mistouch=False, rt_stab=75, report_rate=1000, debounce=3,
                              sleep_bt=600, sleep_rf=3600, deep_sleep_bt=1800, auto_os=True)
    assert new.write(kb, s)
    assert [p[0] for p in t.sent] == [9, 3, 6, 17, 23]
    assert all(chk_ok(p) for p in t.sent)
    assert t.sent[1][:3] == [3, 0, 3]                       # report rate code in byte 2
    assert t.sent[3][8:16] == [88, 2, 16, 14, 8, 7, 144, 6]  # LE u16 seconds at 8..15
    back = DeviceSettings.read(kb)
    assert back == dataclasses.replace(new, power_save=back.power_save)


def test_validation(dev):
    kb, _ = dev
    with pytest.raises(ValueError):
        DeviceSettings(rt_stab=30).write(kb)
    with pytest.raises(ValueError):
        DeviceSettings(report_rate=300).write(kb)
    with pytest.raises(ValueError):
        DeviceSettings(deep_sleep_bt=5).write(kb)


def test_profiles(dev):
    kb, t = dev
    assert profile_count() == 3
    assert get_profile(kb) == 2
    set_profile(kb, 1)
    assert t.sent[-1][:2] == [4, 1] and chk_ok(t.sent[-1])
    assert get_profile(kb) == 1
    with pytest.raises(ValueError):
        set_profile(kb, 3)


def test_factory_reset(dev):
    kb, t = dev
    assert factory_reset(kb)
    assert t.sent == [[1, 0, 0, 0, 0, 0, 0, 254] + [0] * 56]
