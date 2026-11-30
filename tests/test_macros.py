import json
from pathlib import Path

import pytest

from hallboard import macros as m
from hallboard.macros import Delay, KeyEvent, Macro, MouseButton, MouseMove

BACKUP = json.loads((Path(__file__).parent.parent / "backup" / "tk75-backup-20261130-2023.json").read_text())
RAW0 = BACKUP["macros"]["0"]


def test_backup_macro0_decodes():
    mac = m.decode(RAW0)
    assert mac.repeat == 5
    expected = []
    for usage in (0x04, 0x05, 0x06, 0x2C):  # a, b, c, space
        expected += [KeyEvent(usage, True), Delay(30), KeyEvent(usage, False), Delay(30)]
    assert mac.events == expected


def test_backup_macro0_round_trip():
    enc = m.encode(m.decode(RAW0))
    assert list(enc) == RAW0[:len(enc)]
    assert not any(RAW0[len(enc):])
    assert m.encode(m.decode(RAW0), pad=True) == bytes(RAW0) + bytes(256 - len(RAW0))


def test_blank_slots():
    assert m.decode(BACKUP["macros"]["1"]) == Macro([], 0)
    assert m.is_blank(BACKUP["macros"]["2"])
    assert m.decode(BACKUP["macros"]["2"]) == Macro([], 0)


def test_long_delay_records():
    mac = Macro([KeyEvent(4), Delay(127), KeyEvent(4, False), Delay(128), KeyEvent(5), Delay(65535)], 1)
    enc = m.encode(mac)
    assert list(enc) == [1, 0, 4, 0x80 | 127, 4, 0, 128, 0, 5, 0x80, 255, 255]
    assert m.decode(enc) == mac


def test_delay_rules():
    # missing delay and delay 0 become 1 ms; consecutive delays add up
    mac = Macro([KeyEvent(4), KeyEvent(4, False), Delay(0), MouseButton("left"), Delay(100), Delay(100)])
    assert list(m.encode(mac)) == [1, 0, 4, 0x81, 4, 0x01, 240, 0x80, 200, 0]
    with pytest.raises(ValueError):
        m.encode(Macro([Delay(5), KeyEvent(4)]))
    with pytest.raises(ValueError):
        m.encode(Macro([KeyEvent(4), Delay(65536)]))


def test_mouse_buttons():
    events = []
    for b in m.MOUSE_BUTTONS:
        events += [MouseButton(b), Delay(10), MouseButton(b, False), Delay(10)]
    mac = Macro(events, 2)
    assert m.decode(m.encode(mac)) == mac


def test_mouse_moves():
    mac = Macro([MouseMove(-5, 7), Delay(20), MouseMove(127, -128), Delay(1000)], 3)
    enc = m.encode(mac)
    assert list(enc) == [3, 0, 249, 20, 251, 7, 249, 0, 127, 128, 232, 3]
    assert m.decode(enc) == mac
    # the vendor decoder's reading of the short form halves the delay
    assert m.decode(enc, mouse_delay_shift=True).events[1] == Delay(10)


def test_too_long():
    ok = Macro([KeyEvent(4), Delay(5)] * 127, 1)
    assert ok.size == 256
    assert len(m.encode(ok)) == 256
    with pytest.raises(ValueError):
        m.encode(ok, strict=True)
    too_long = Macro(ok.events + [KeyEvent(6), Delay(5)], 1)
    with pytest.raises(ValueError):
        m.encode(too_long)
    with pytest.raises(ValueError):
        m.encode(Macro([KeyEvent(4), Delay(300)] * 64))


def test_validation():
    with pytest.raises(ValueError):
        KeyEvent(240)
    with pytest.raises(ValueError):
        MouseMove(128, 0)
    with pytest.raises(ValueError):
        MouseButton("side")
    with pytest.raises(ValueError):
        m.encode(Macro([KeyEvent(4)], repeat=70000))
    assert m.MAX_SLOTS == 50
