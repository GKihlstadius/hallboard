import numpy as np
import pytest
from PIL import Image

from hallboard import screen
from hallboard.protocol import Keyboard, checksum
from hallboard.screen import BBox


class Rec:
    """Records 64 byte wire packets; scripted answers for queries."""

    def __init__(self, answers=None):
        self.sent, self.queries = [], []
        self.answers = list(answers or [])

    @staticmethod
    def wire(cmd, bit=7):
        p = checksum(cmd, bit)
        return p + [0] * (64 - len(p))

    def send(self, cmd, bit=7, pause=0.01):
        self.sent.append(self.wire(cmd, bit))
        return True

    def query(self, cmd, bit=7, pause=0.01):
        self.queries.append(self.wire(cmd, bit))
        return self.answers.pop(0) if self.answers else None


def synthetic():
    a = np.zeros((128, 128, 3), np.uint8)
    a[10, 20] = (255, 0, 0)          # top left of the box
    a[40, 50] = (0, 0, 255)          # bottom right of the box
    a[11, 20] = (0, 255, 0)          # second pixel of column 20
    a[10, 21] = (0x12, 0x34, 0x56)   # first pixel of column 21
    return Image.fromarray(a, "RGB")


def test_bbox_exclusive():
    assert screen.bounding_box(synthetic()) == BBox(20, 10, 51, 41)
    assert screen.bounding_box(np.zeros((128, 128, 3), np.uint8)) == BBox()


def test_rgb565_column_major_big_endian():
    img = synthetic()
    bbox = screen.bounding_box(img)
    data = screen.encode_rgb565(img, bbox)
    assert len(data) == 31 * 31 * 2
    assert data[0:2] == bytes([0xF8, 0x00])                 # (20,10) red
    assert data[2:4] == bytes([0x07, 0xE0])                 # (20,11) green: next in the same column
    v = screen.rgb565(0x12, 0x34, 0x56)
    col21 = 31 * 2                                          # column 21 starts after 31 pixels
    assert data[col21:col21 + 2] == bytes([v >> 8, v & 255])
    assert data[-2:] == bytes([0x00, 0x1F])                 # (50,40) blue, last
    assert screen.rgb565(255, 255, 255) == 0xFFFF


def test_decode_roundtrip():
    img = synthetic()
    f = screen.prepare_image(img, layer=2)
    out = np.asarray(screen.preview(f)[0])
    assert tuple(out[10, 20]) == (255, 0, 0)
    assert tuple(out[40, 50]) == (0, 0, 255)
    assert out[0, 0].sum() == 0


def test_auto_size_letterbox():
    assert screen.auto_size(256, 128) == (0, 32, 128, 64)
    assert screen.auto_size(100, 300) == (43, 0, 43, 128)   # w ceil(42.67) = 43, x round(42.5) = 43
    img = Image.new("RGB", (256, 128), (255, 255, 255))
    f = screen.prepare_image(img)
    assert f.bbox == BBox(0, 32, 128, 96)


def test_still_packets_byte_for_byte():
    kb = Keyboard(Rec(answers=[[165, 1] + [0] * 62]))
    sleeps = []
    f = screen.prepare_image(synthetic(), layer=3)
    screen.upload_frames(kb, [f], sleep=sleeps.append)
    t = kb.t
    n = 31 * 31 * 2   # 1922
    hs = t.queries[0]
    expect = [165, 3, 1, 0, n & 255, n >> 8, 0, 0, 20, 10, 51, 41, 0, 0, 0, 0, 0, 0, 0] + [0] * 45
    expect[7] = 255 - (sum(expect[:7]) & 255)
    assert hs == expect
    chunks = -(-n // 56)
    assert len(t.sent) == chunks == 35
    for i, p in enumerate(t.sent):
        size = 56 if i < chunks - 1 else n - 56 * (chunks - 1)
        assert p[:7] == [37, 3, 1, 0, i & 255, i >> 8, size]
        assert p[7] == 255 - (sum(p[:7]) & 255)
        assert bytes(p[8:8 + size]) == f.data[i * 56:i * 56 + size]
        assert p[8 + size:] == [0] * (56 - size)
    assert sleeps == [0.1]


def test_full_frame_chunk_count_and_index_bytes():
    img = Image.new("RGB", (128, 128), (255, 255, 255))
    f = screen.prepare_image(img)
    pkts = screen.data_packets(f)
    assert len(f.data) == 32768 and len(pkts) == 586
    assert pkts[300][4:7] == [300 & 255, 1, 56]
    assert pkts[-1][6] == 8
    hs = screen.handshake_packet(f)
    assert hs[4:6] == [0, 0x80] and hs[16:18] == [0, 0] and hs[8:16] == [0, 0, 128, 128, 0, 0, 0, 0]


def test_black_image_fallback():
    f = screen.prepare_image(Image.new("RGB", (128, 128)))
    assert f.bbox == BBox() and len(f.data) == 32768
    assert screen.handshake_packet(f)[4:6] == [0, 0x80]


def test_handshake_retries_then_fail():
    kb = Keyboard(Rec(answers=[[165, 0]] * 20))
    sleeps = []
    assert not screen.handshake(kb, screen.prepare_image(synthetic()), sleep=sleeps.append)
    assert len(kb.t.queries) == 11 and sleeps == [0.1] * 11
    kb = Keyboard(Rec(answers=[None, [165, 0], [165, 1]]))
    assert screen.handshake(kb, screen.prepare_image(synthetic()), sleep=lambda s: None)
    assert len(kb.t.queries) == 3
    with pytest.raises(IOError):
        screen.upload_frames(Keyboard(Rec()), [screen.prepare_image(synthetic())], sleep=lambda s: None)


def test_layer_range():
    with pytest.raises(ValueError):
        screen.prepare_image(synthetic(), layer=5)


def make_gif(path, n, durations):
    frames = []
    for i in range(n):
        a = np.zeros((64, 64, 3), np.uint8)
        a[i % 64, (i * 3) % 64] = (255, 255, 255)
        a[(i * 7) % 64, 5] = (200, 100, 50)
        frames.append(Image.fromarray(a, "RGB"))
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=durations, loop=0, disposal=2)
    return path


def test_gif_frames_delay_and_union(tmp_path):
    p = make_gif(tmp_path / "a.gif", 4, [20, 40, 1000, 40])
    frames = screen.prepare_gif(p)
    assert len(frames) == 4
    assert {f.delay for f in frames} == {round((20 + 40 + 255 + 40) / 4)}   # 89, 1000 ms capped at 255
    assert len({f.bbox for f in frames}) == 1 and len({len(f.data) for f in frames}) == 1
    assert [f.current for f in frames] == [0, 1, 2, 3] and {f.count for f in frames} == {4}
    assert screen.prepare_gif(p, delay=999)[0].delay == 255


def test_gif_frame_limits(tmp_path):
    p = make_gif(tmp_path / "big.gif", 200, 30)
    frames = screen.prepare_gif(p)
    assert len(frames) == screen.MAX_GIF_FRAMES == 194
    with pytest.raises(ValueError):
        screen.prepare_frames([Image.new("RGB", (8, 8))], 50)
    with pytest.raises(ValueError):
        screen.prepare_frames([Image.new("RGB", (8, 8))] * 195, 50)


def test_average_delay():
    assert screen.average_delay([0, 0]) == 60
    assert screen.average_delay([]) == 50
    assert screen.average_delay([1, 2]) == 2   # Math.round(1.5)


def test_gif_upload_one_handshake(tmp_path):
    p = make_gif(tmp_path / "b.gif", 3, 50)
    kb = Keyboard(Rec(answers=[[165, 1]]))
    prog = []
    frames = screen.upload_gif(kb, p, progress=prog.append)
    assert len(kb.t.queries) == 1
    hs = kb.t.queries[0]
    assert hs[1:4] == [0, 3, 50]
    per = len(screen.data_packets(frames[0]))
    assert len(kb.t.sent) == 3 * per
    assert kb.t.sent[per][:5] == [37, 1, 3, 50, 0]   # chunk index restarts for frame 1
    assert prog[-1] == 1.0


def test_clear_screen():
    kb = Keyboard(Rec(answers=[[172, 0xAA, 0xAA, 0x55, 0x55] + [0] * 59]))
    reports = iter([None, [0x0F, 1, 0], [44, 0, 0]])
    assert screen.clear_screen(kb, read_input=lambda t: next(reports))
    assert kb.t.queries[0][:8] == [172, 0, 0, 0, 0, 0, 0, 255 - 172]
    kb = Keyboard(Rec(answers=[[172, 0]]))
    with pytest.raises(IOError):
        screen.clear_screen(kb, read_input=lambda t: None)
    clock = iter(range(0, 1000, 10))
    kb = Keyboard(Rec(answers=[[172, 0xAA, 0xAA, 0x55, 0x55]]))
    assert not screen.clear_screen(kb, read_input=lambda t: None, timeout=30, clock=lambda: next(clock))
    assert screen.is_erase_done([0, 44, 0, 0])
