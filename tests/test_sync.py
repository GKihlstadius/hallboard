import threading
import time

import numpy as np
import pytest

from hallboard import sync


def test_centered_crop():
    assert sync.centered_crop(1920, 1080, 2.35) == (0, 132, 1920, 817)   # round(131.5) = 132
    assert sync.centered_crop(1000, 1000, 2.0) == (0, 250, 1000, 500)
    assert sync.centered_crop(1000, 100, 2.0) == (400, 0, 200, 100)
    assert sync.centered_crop(800, 600, -1) == (0, 0, 800, 600)


def test_area_average_blocks():
    a = np.zeros((12, 42, 3), np.uint8)
    a[:2, :2] = (200, 100, 50)
    a[10:, 40:] = (10, 20, 30)
    a[0, 2] = (40, 0, 0)
    g = sync.area_average(a)
    assert g.shape == (6, 21, 3)
    assert tuple(g[0, 0]) == (200, 100, 50)
    assert tuple(g[5, 20]) == (10, 20, 30)
    assert tuple(g[0, 1]) == (10, 0, 0)
    uneven = sync.area_average(np.full((7, 23, 3), 77, np.uint8))
    assert (uneven == 77).all()
    with pytest.raises(ValueError):
        sync.area_average(np.zeros((5, 21, 3), np.uint8))


def test_screen_grid_crops_bars():
    a = np.zeros((1080, 1920, 3), np.uint8)
    a[132:949] = (0, 128, 255)   # letterboxed film; the black bars are outside the 2.35 crop
    g = sync.screen_grid(a)
    assert (g == (0, 128, 255)).all()
    rgba = np.zeros((60, 210, 4), np.uint8)
    rgba[...] = (200, 100, 50, 128)
    assert tuple(sync.screen_grid(rgba, -1)[0, 0]) == (100, 50, 25)


def test_payload_row_major_and_matrix():
    g = np.zeros((6, 21, 3), np.uint8)
    g[1, 2] = (1, 2, 3)
    p = sync.grid_to_payload(g)
    assert len(p) == 378
    assert p[(1 * 21 + 2) * 3:(1 * 21 + 2) * 3 + 3] == [1, 2, 3]
    g = np.zeros((6, 21, 3), np.uint8)
    g[5, 0] = (9, 8, 7)   # LCtrl cell
    m = sync.grid_to_payload(g, "matrix")
    assert len(m) == 378 and m[15:18] == [9, 8, 7]
    with pytest.raises(ValueError):
        sync.grid_to_payload(np.zeros((21, 6, 3)))


def test_reorder_bands():
    assert sync.reorder_bands(list(range(32))) == [31, 30, 29] + list(range(29))


def test_color_cycle():
    c = sync.ColorCycle()
    a, b, d = c.step()
    assert a == (254, 1, 0) and b == (1, 0, 254) and d == (0, 254, 1)
    for _ in range(254):
        c.step()
    assert c.phase == 1


def test_spectrum_render():
    bands = np.zeros(32)
    g = sync.render_music(bands, 0xFFFFFF)
    assert g.sum() == 0
    bands[:] = 1.0
    g = sync.render_music(bands, 0xFFFFFF)
    assert (g == 255).all()
    bands[:] = 0.5
    g = sync.render_music(bands, 0xFF0000)
    assert (g[:3] == 0).all() and (g[3:, :, 0] == 255).all() and (g[3:, :, 1:] == 0).all()
    bands = np.zeros(32)
    bands[3] = 1.0   # t3 is bar 6 after t31, t30, t29, t0..t2: x 6/32..7/32 of 21 = 3.94..4.59
    g = sync.render_music(bands, 0xFFFFFF)
    lit = np.flatnonzero(g[5, :, 0])
    assert lit.tolist() == [3, 4] and g[5, 4, 0] > g[5, 3, 0]


def test_gradient_and_styles():
    cols = sync.gradient_columns([(255, 0, 0), (0, 255, 0), (0, 0, 255)], 315)
    assert cols[0, 0] > 250 and cols[157, 1] > 250 and cols[-1, 2] > 250
    g = sync.render_music(np.full(32, 0.2), 0x00FF00, style="matrix")
    assert (g[:, :10, 1] == 255).all() and (g[:, 11:, 1] == 0).all()
    g = sync.render_music(np.full(32, 0.1), 0x00FF00, style="circle")
    assert g[3, 10, 1] > 0 and g[0, 0, 1] == 0


def test_band_analyzer():
    an = sync.BandAnalyzer()
    t = np.arange(512) / 44100
    tone = np.sin(2 * np.pi * 1000 * t)
    lv = an.levels(tone)
    assert lv.shape == (32,)
    k = int(np.argmax(lv))
    lo, hi = an.edges[k]
    assert lo * 44100 / 512 <= 1100 and hi * 44100 / 512 >= 900
    assert an.levels(np.zeros(512)).max() == 0
    s1 = an(tone)
    assert np.isclose(s1[k], lv[k] / 5)   # attack over 5 frames
    s2 = an(np.zeros(512))
    assert np.isclose(s2[k], s1[k] * 0.85)


def test_band_edges_cover_range():
    e = sync.band_edges()
    assert len(e) == 32 and all(hi > lo >= 1 for lo, hi in e) and e[-1][1] <= 257


def test_raw_to_rgb():
    w, h, stride = 2, 1, 12
    data = bytes([1, 2, 3, 255, 4, 5, 6, 255] + [0] * 4)
    assert sync.raw_to_rgb(data, w, h, stride, 6)[0, 0].tolist() == [3, 2, 1]
    assert sync.raw_to_rgb(data, w, h, stride, 17)[0, 1].tolist() == [4, 5, 6]
    with pytest.raises(sync.CaptureError):
        sync.raw_to_rgb(data, w, h, stride, 99)


class FakeKb:
    def __init__(self):
        self.frames = []
        self.lights = []

    def send_sync_colors(self, rgb):
        self.frames.append(list(rgb))

    def set_light(self, l):
        self.lights.append(l)


class FakeCapture:
    name = "fake"

    def __init__(self):
        self.closed = False

    def grab(self):
        time.sleep(0.005)
        return np.full((90, 315, 3), 40, np.uint8)

    def close(self):
        self.closed = True


def test_screen_sync_thread():
    kb, cap = FakeKb(), FakeCapture()
    s = sync.ScreenSync(kb, capture=cap, period=0.005, restore="restore-me")
    s.start()
    deadline = time.time() + 2
    while not kb.frames and time.time() < deadline:
        time.sleep(0.01)
    s.stop()
    assert not s.is_alive() and cap.closed and s.error is None
    assert kb.frames and kb.frames[0] == [40] * 378
    assert kb.lights == ["restore-me"]


def test_open_capture_reports_errors():
    class Bad:
        name = "bad"

        def __init__(self, output):
            raise sync.CaptureError("nope")

    with pytest.raises(sync.CaptureError, match="bad: nope"):
        sync.open_capture(backends=(Bad,))


def test_supports_light_sync():
    class T:
        def __init__(self, b):
            self.b = b

        def query(self, cmd, bit=7, pause=0.01):
            return [0x8F] + [0] * 10 + [self.b] + [0] * 52

    class K:
        def __init__(self, b):
            self.t = T(b)

    assert sync.supports_light_sync(K(1)) and not sync.supports_light_sync(K(0))
