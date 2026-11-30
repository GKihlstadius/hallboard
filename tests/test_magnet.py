import pytest

from fake_device import chk_ok, fake_keyboard
from hallboard import magnet
from hallboard.magnet import (KEY_POSITIONS, Calibration, KeyMag, LiveTravel, pack_stages, read_all,
                              set_dks_bindings, set_mt_bindings, set_snap_pair, unpack_stages, write_all,
                              write_key)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(magnet, "_sleep", lambda s: None)


@pytest.fixture
def dev():
    return fake_keyboard()


def test_firmware_and_step(dev):
    kb, _ = dev
    assert kb.firmware == 1285 and kb.step() == 200 and kb.has_top_dead_zone()


def test_read_all_fixture(dev):
    kb, t = dev
    mags = read_all(kb)
    assert sorted(mags) == list(KEY_POSITIONS) and len(mags) == 83
    for m in mags.values():
        assert m.mode == "normal" and not m.rt
        assert m.actuation == 2.0 and m.release == 2.0
        assert m.bottom_dz == 0.3 and m.top_dz == 0.0
        assert m.switch_type == 0 and m.snap_partner is None
    # only the reads the app does: no RT, DKS, MT or snap key, so ops 2, 3, 4, 10, 5, 9 are skipped
    reads = [(q[1], q[3]) for q in t.queries]
    assert reads == ([(7, i) for i in range(2)] + [(0, i) for i in range(4)] + [(1, i) for i in range(4)]
                     + [(6, i) for i in range(4)] + [(252, i) for i in range(2)] + [(251, i) for i in range(2)])
    assert all(q[:3] == [229, q[1], 1] and chk_ok(q) for q in t.queries)
    assert t.sent == []


def test_conditional_reads(dev):
    kb, t = dev
    t.mag[7][14] = 0x80 | 2   # W: DKS with RT
    t.mag[7][15] = 3          # S: MT
    t.mag[10][0 * 128 + 14] = 0b01000110
    t.mag[5][15] = 25
    mags = read_all(kb)
    ops = []
    for q in t.queries:
        if q[1] not in ops:
            ops.append(q[1])
    assert ops == [7, 0, 1, 6, 2, 3, 4, 10, 5, 252, 251]
    assert mags[14].mode == "dks" and mags[14].rt and mags[14].rt_press == 0.3
    assert mags[14].dks_stages[0] == 0b01000110 and mags[14].dks_travel == 0.3
    assert mags[15].mode == "mt" and mags[15].mt_ms == 250


def test_write_all_no_change_sends_nothing(dev):
    kb, t = dev
    mags = read_all(kb)
    t.clear()
    assert write_all(kb, mags.copy(), mags)
    assert t.sent == []


def _expected_op0_packets(values):
    data = []
    for v in values:
        data += [v & 255, v >> 8]
    out = []
    for i in range(5):
        last = int(i == 4)
        # header as setMultiMagnetismInfo builds it: [0x65, op, 1, chunk, last, 0, 0] + Bit7 checksum
        head = [101, 0, 1, i, last, 0, 0, 255 - ((101 + 0 + 1 + i + last) & 255)]
        part = data[i * 56:(i + 1) * 56]
        out.append(head + part + [0] * (56 - len(part)))
    return out


def test_write_all_one_key_actuation(dev):
    kb, t = dev
    mags = read_all(kb)
    t.clear()
    new = mags.copy()
    new[14].actuation = 1.2   # W
    assert write_all(kb, new, mags)
    # the vendor sends only op 0 (5 chunks, last flag on chunk 4): ops 7, 1, 2, 3, 6, 4, 5, 9, 251, 252 equal
    values = [400] * 126 + [0, 0]
    values[14] = 240
    assert t.sent == _expected_op0_packets(values)
    assert [p[7] for p in t.sent] == [153, 152, 151, 150, 148]
    assert all(chk_ok(p) for p in t.sent)
    again = read_all(kb)
    assert again[14].actuation == 1.2 and again[13].actuation == 2.0


def test_write_all_first_write_sends_everything(dev):
    kb, t = dev
    mags = read_all(kb)
    t.clear()
    assert write_all(kb, mags)
    ops = []
    for p in t.sent:
        if not ops or ops[-1] != p[1]:
            ops.append(p[1])
    assert ops == [7, 0, 1, 2, 3, 6, 4, 5, 9, 251, 252]
    lasts = [(p[1], p[3]) for p in t.sent if p[4]]
    # vendor quirk: the last flag of the 5/9/251 group ignores a following switch type write, so the final
    # chunk of op 251 and the final chunk of op 252 both carry it
    assert lasts == [(251, 2), (252, 2)]
    assert all(chk_ok(p) for p in t.sent)


def test_write_all_dks_key(dev):
    kb, t = dev
    mags = read_all(kb)
    t.clear()
    new = mags.copy()
    new[14] = KeyMag(mode="dks", dks_travel=0.7, dks_stages=[pack_stages([1, 0, 0, 0]), 0, 0, 0],
                     rt_press=0.0, rt_release=0.0, top_dz=0.0)
    assert write_all(kb, new, mags)
    seq = []
    for p in t.sent:
        key = (p[1], p[2])
        if not seq or seq[-1] != key:
            seq.append(key)
    # mode table, then 0/1/6 (a DKS key carries no travel in the vendor shape, so 0), 4, then op 8 single
    assert seq == [(7, 1), (0, 1), (1, 1), (6, 1), (4, 1), (8, 0)]
    assert [p[4] for p in t.sent].count(1) == 1 and t.sent[-1][4] == 1
    assert t.sent[-1][:4] == [101, 8, 0, 14] and t.sent[-1][8:12] == [1, 0, 0, 0]
    back = read_all(kb)
    assert back[14].mode == "dks" and back[14].dks_travel == 0.7 and back[14].dks_stages[0] == 1


def test_write_key_single_actuation(dev):
    kb, t = dev
    mags = read_all(kb)
    t.clear()
    new = mags.copy()[14]
    new.actuation = 1.2
    assert write_key(kb, 14, new, mags[14])
    assert t.sent == [[101, 0, 0, 14, 1, 0, 0, 255 - 116, 240, 0] + [0] * 54]


def test_write_key_rounds_instead_of_truncating(dev):
    kb, t = dev
    mags = read_all(kb)
    t.clear()
    new = mags.copy()[14]
    new.actuation = 0.29          # 0.29 * 200 = 57.999..., the vendor would send 57
    new.release = 0.29
    write_key(kb, 14, new, mags[14])
    assert [(p[1], p[4], p[8], p[9]) for p in t.sent] == [(0, 0, 58, 0), (1, 1, 58, 0)]


def test_write_key_without_previous(dev):
    kb, t = dev
    m = KeyMag(rt=True, actuation=1.0, release=1.0, rt_press=0.1, rt_release=0.15, bottom_dz=0.2, top_dz=0.1,
               switch_type=56)
    write_key(kb, 9, m)
    assert [(p[1], p[3], p[4]) for p in t.sent] == [(7, 9, 0), (0, 9, 0), (1, 9, 0), (6, 9, 0), (2, 9, 0),
                                                    (3, 9, 0), (251, 9, 1), (252, 9, 1)]
    assert t.sent[0][8] == 0x80
    assert [p[8] | p[9] << 8 for p in t.sent[1:6]] == [200, 200, 40, 20, 30]
    assert t.sent[6][8] == 20 and t.sent[7][8] == 56
    assert all(chk_ok(p) for p in t.sent)


def test_write_key_mode_change(dev):
    kb, t = dev
    mags = read_all(kb)
    t.clear()
    new = KeyMag(mode="mt", mt_ms=300, rt_press=0.0, rt_release=0.0, top_dz=0.0)
    write_key(kb, 15, new, mags[15])
    assert [(p[1], p[4], p[8]) for p in t.sent] == [(7, 0, 3), (5, 1, 30)]


def test_snap_pair(dev):
    kb, t = dev
    mags = read_all(kb)
    t.clear()
    mags[9].rt = True
    assert set_snap_pair(kb, mags, 9, 21)    # A and D
    assert [(p[1], p[2], p[3], p[4], p[8]) for p in t.sent] == [
        (7, 0, 9, 0, 0x87), (7, 0, 21, 0, 7), (9, 0, 9, 0, 21), (9, 0, 21, 1, 9)]
    assert mags[9].snap_partner == 21 and mags[21].snap_partner == 9
    back = read_all(kb)
    assert back[9].mode == "snap" and back[9].snap_partner == 21 and back[21].snap_partner == 9
    with pytest.raises(ValueError):
        set_snap_pair(kb, mags, 9, 15)


def test_snap_bulk(dev):
    kb, t = dev
    mags = read_all(kb)
    t.clear()
    new = mags.copy()
    new[9].mode, new[9].snap_partner = "snap", 21
    new[21].mode, new[21].snap_partner = "snap", 9
    write_all(kb, new, mags)
    seq = []
    for p in t.sent:
        if not seq or seq[-1] != (p[1], p[2]):
            seq.append((p[1], p[2]))
    assert seq == [(7, 1), (9, 1), (9, 0)]
    singles = [(p[3], p[8], p[4]) for p in t.sent if p[2] == 0]
    assert singles == [(9, 21, 0), (21, 9, 1)]


def test_bindings(dev):
    kb, t = dev
    set_dks_bindings(kb, 0, 14, [[0, 0, 26, 0], None, [0, 0, 44, 0]])
    assert [(p[0], p[1], p[2], p[5], p[6], p[8:12]) for p in t.sent] == [
        (10, 0, 14, 0, 0, [0, 0, 26, 0]), (10, 0, 14, 0, 1, [0, 0, 0, 0]),
        (10, 0, 14, 0, 2, [0, 0, 44, 0]), (10, 0, 14, 1, 3, [0, 0, 0, 0])]
    t.clear()
    set_mt_bindings(kb, 1, 3, [0, 0, 224, 0], [0, 0, 41, 0])
    assert [(p[1], p[2], p[5], p[6], p[10]) for p in t.sent] == [(1, 3, 0, 0, 224), (1, 3, 1, 1, 41)]
    assert all(chk_ok(p) for p in t.sent)


def test_stage_packing():
    assert pack_stages([3, 2, 0, 1]) == 0b01001011
    assert unpack_stages(0b01001011) == [3, 2, 0, 1]
    with pytest.raises(ValueError):
        pack_stages([0, 0, 0, 2])


def test_validate_limits(dev):
    kb, _ = dev
    with pytest.raises(ValueError):
        write_key(kb, 14, KeyMag(actuation=3.5))
    with pytest.raises(ValueError):
        write_key(kb, 14, KeyMag(rt=True, rt_press=2.5))
    assert magnet.LIMITS["rt_press"]["max"] == 2.0 and magnet.limits(0x200)["rt_press"]["max"] == 2.5
    assert magnet.LIMITS["actuation"]["step"] == 0.005


def test_calibration(dev):
    kb, t = dev
    cal = Calibration(kb, positions=(14, 15))
    cal.start()
    assert [p[:2] for p in t.sent] == [[28, 1], [28, 0], [30, 1]]
    t.mag[254] = [0] * 256
    t.mag[254][28:30] = [44, 1]   # slot 14: 300
    t.mag[254][30:32] = [150, 0]  # slot 15: 150
    prog = cal.poll()
    assert prog == {14: 1.0, 15: 0.5} and cal.missing() == [15]
    assert [(q[1], q[3]) for q in t.queries] == [(254, i) for i in range(4)]
    cal.finish()
    assert t.sent[-1][:2] == [30, 0]


class FakeEvents:
    def __init__(self, reports):
        self.reports = list(reports)

    def read(self, n, timeout):
        return self.reports.pop(0) if self.reports else []


def test_live_travel(dev):
    kb, t = dev
    got, events = [], []
    src = FakeEvents([[0x1B, 0x90, 0x01] + [0] * 61, [0x01, 0, 0], [0, 0x1B, 0x2C, 0x01]])
    lt = LiveTravel(kb, src, lambda raw, mm: got.append((raw, mm)), events.append)
    lt.start()
    import time
    for _ in range(100):
        if len(got) == 2 and events:
            break
        time.sleep(0.01)
    lt.stop()
    assert got == [(400, 2.0), (300, 1.5)]
    assert events == [[0x01, 0, 0]]
    assert [p[:2] for p in t.sent] == [[27, 1], [27, 0]]
