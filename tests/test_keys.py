import json
from pathlib import Path

import pytest

from hallboard import keys as k

BACKUP = json.loads((Path(__file__).parent.parent / "backup" / "tk75-backup-20261130-2023.json").read_text())
LAYERS = [BACKUP["keymatrix"][n] for n in ("0", "1", "2")]
FN = [BACKUP["fn"][n] for n in ("0-0", "1-0")]


def test_default_tables():
    assert len(k.DEFAULT_MATRIX) == len(k.DEFAULT_FN_WIN) == len(k.DEFAULT_FN_MAC) == 512
    assert k.code_at(k.DEFAULT_MATRIX, 65) == (10, 1, 0, 0)
    assert len(k.BR) == 184
    assert k.FUNCTION_BY_NAME["播放器"] == (3, 0, 131, 1)


def test_layer0_positions():
    a = k.matrix_to_actions(LAYERS[0])
    assert a[0] == k.Key(0x29) and a[0].label == "Esc"
    assert a[41] == k.Key(0x2C) and a[41].label == "Space"
    assert (a[82], a[83], a[77], a[89]) == (k.Key(0x52), k.Key(0x51), k.Key(0x50), k.Key(0x4F))
    assert a[90] == k.Consumer(0xEA) and a[90].label == "Volume down"
    assert a[91] == k.Consumer(0xE9) and a[91].label == "Volume up"
    assert a[92] == k.Consumer(0xCD) and a[92].label == "Play/Pause"
    assert a[65] == k.Internal((10, 1, 0, 0)) and a[65].label == "Fn"
    # the owner's board: F12 remapped to Print Screen through the combo picker, ANSI backslash slot off
    assert a[72] == k.Combo(0x46) and a[72].label == "Print Screen"
    assert a[80] == k.Disabled()


def test_layout_matches_default_matrix():
    by_pos = {key.pos: key for key in k.LAYOUT}
    assert len(by_pos) == len(k.LAYOUT) == 85
    for key in k.LAYOUT:
        assert k.pos_of_code(key.code) == key.pos
    assert by_pos[0].label == "Esc" and (by_pos[0].x, by_pos[0].y) == (0, 0)
    assert by_pos[41].w == 7
    knob = [key for key in k.LAYOUT if key.knob]
    assert sorted(key.pos for key in knob) == [90, 91, 92]
    assert [key.label for key in sorted(knob, key=lambda key: key.x)] == ["Knob left", "Knob press", "Knob right"]
    drawn = set(by_pos) | set(k.UNDRAWN_POSITIONS)
    used = {p for p in range(k.POSITIONS) if any(k.code_at(k.DEFAULT_MATRIX, p))}
    assert drawn == used


def test_position_helpers():
    assert k.pos_of_hid(41) == 0
    assert k.pos_of_hid(50449664) == 92  # MediaPlayPause duplicate maps to the knob press
    assert k.pos_of_code("AudioVolumeDown") == 90
    assert k.hid_at_pos(65) == 167837696
    assert k.hid_at_pos(23) == 0
    assert k.matrix_to_hid([1, 0, 240, 0]) == -1000
    assert k.hid_to_matrix(50391552) == [3, 0, 234, 0]


@pytest.mark.parametrize("matrix", LAYERS + FN + [k.DEFAULT_FN_WIN, k.DEFAULT_FN_MAC, k.BASE_CLASS_MATRIX],
                         ids=["layer0", "layer1", "layer2", "fn_win", "fn_mac", "def_win", "def_mac", "base"])
def test_round_trip_matrices(matrix):
    for p in range(len(matrix) // 4):
        raw = list(k.code_at(matrix, p))
        assert k.encode(k.decode(raw)) == raw, (p, raw)
    assert k.actions_to_matrix(k.matrix_to_actions(matrix), base=[0] * len(matrix)) == list(matrix)
    assert k.actions_to_matrix(k.matrix_to_actions(matrix, only_changed=True)) == list(matrix)


def test_round_trip_every_type_byte():
    for b0 in range(256):
        for rest in ((0, 0, 0), (1, 2, 3), (0, 205, 0), (255, 255, 255), (3, 60, 1)):
            raw = [b0, *rest]
            assert k.encode(k.decode(raw)) == raw


def test_decode_types():
    assert k.decode([0, 0, 0, 0]) == k.Disabled()
    assert k.decode([0, 224, 6, 0]) == k.Combo(224, 6) and k.decode([0, 224, 6, 0]).label == "Left Ctrl+C"
    assert k.decode([9, 1, 3, 0]) == k.Macro(3, k.MacroMode.TOGGLE)
    assert isinstance(k.decode([9, 5, 3, 0]), k.Unknown)  # the app would turn mode 5 into repeat
    assert k.decode([1, 0, 241, 0]) == k.Mouse("Right")
    assert k.decode([1, 0, 245, 255]) == k.Mouse("SCROLLDOWN")
    assert isinstance(k.decode([1, 0, 99, 0]), k.Unknown)
    assert k.decode([2, 0, 130, 0]) == k.System(0x82)
    assert k.decode([3, 0, 159, 2]).label == "Mission Control"
    assert k.decode([8, 0, 4, 2]) == k.Profile(4, 2) and k.decode([8, 0, 4, 2]).label == "Profile 3"
    assert isinstance(k.decode([13, 2, 1, 0]), k.Lighting)
    assert k.decode([24, 4, 225, 20]) == k.ModTap(4, 225, 200)
    assert k.decode([21, 0, 3, 0]) == k.Gamepad("Dirbut4")
    assert isinstance(k.decode([10, 2, 0, 0]), k.Internal)
    assert isinstance(k.decode([255, 255, 255, 1]), k.Unknown)


def test_app_config_matches_spec_tables():
    fn = k.DEFAULT_FN_WIN
    assert k.app_config(k.code_at(fn, 0)) == ("ConfigUnknown", None)
    assert k.app_config(k.code_at(fn, 6)) == ("ConfigFunction", "播放器")
    assert k.app_config(k.code_at(fn, 16)) == ("ConfigFunction", "profile_exchange")
    assert k.app_config(k.code_at(fn, 38)) == ("combo", None)
    assert k.app_config([10, 13, 0, 0]) == ("ConfigFunction", "fn锁屏")  # first match in source order
    assert k.app_config([10, 24, 0, 0]) == ("ConfigUnknown", None)        # not in Qv
    assert k.app_config([11, 7, 0, 0]) == ("ConfigFunction", "火力")
    assert k.app_config([22, 4, 2, 0]) == ("ConfigControlRecoil", "normal")
    assert k.app_config([22, 9, 4, 0]) == ("ConfigSnap", None)
    assert k.app_config([21, 9, 9, 9]) == (None, None)
    mac = k.DEFAULT_FN_MAC
    assert k.app_config(k.code_at(mac, 18)) == ("ConfigUnknown", None)   # consumer 0x029F is not in a6
    assert k.app_config(k.code_at(mac, 11)) == ("combo", None)


def test_encode_builders():
    assert k.encode(k.Combo.of(0xE0, 0x06)) == [0, 0xE0, 0x06, 0]
    assert k.encode(k.Key(4)) == [0, 0, 4, 0]
    assert k.encode(k.Consumer(0x0183)) == [3, 0, 0x83, 0x01]
    assert k.encode(k.Macro(7, k.MacroMode.HOLD, repeat=3)) == [9, 2, 7, 0]
    assert k.Macro(7, repeat=3) == k.Macro(7)
    assert k.encode(k.Mouse("DPI_DEC")) == [0, 2, 0, 20]
    assert k.encode(k.function_action("Calculator")) == [3, 0, 146, 1]
    with pytest.raises(ValueError):
        k.Combo.of(1, 2, 3, 4)
    with pytest.raises(ValueError):
        k.Mouse("Nope")
    with pytest.raises(ValueError):
        k.decode([1, 2, 3])


def test_picker():
    cats = {c.id: c for c in k.PICKER}
    assert set(cats) == {"combo_basic", "combo_extended", "macro", "functions", "mouse", "disable"}
    assert len(cats["functions"].entries) == 19
    assert cats["functions"].entries[0].action == k.Internal((10, 1, 0, 0))
    assert [e.action for e in cats["mouse"].entries][:2] == [k.Mouse("Right"), k.Mouse("Left")]
    assert cats["combo_basic"].max_select == 3
    assert next(e for e in cats["combo_extended"].entries if e.id == "Escape").usage == 0x29
    for c in k.PICKER:
        for e in c.entries:
            assert e.action is not None and k.decode(k.encode(e.action)).code() == e.action.code()
