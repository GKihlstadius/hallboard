import numpy as np
import pytest
from PIL import Image

from hallboard import perkey
from hallboard.protocol import Keyboard, checksum


class Rec:
    def __init__(self):
        self.sent = []

    def send(self, cmd, bit=7, pause=0.01):
        p = checksum(cmd, bit)
        self.sent.append(p + [0] * (64 - len(p)))
        return True

    def query(self, cmd, bit=7, pause=0.01):
        return None


def test_buffer_layout():
    buf = perkey.colors_to_buffer({0: 0x112233, 89: 0xA0B0C0})
    assert len(buf) == 384
    assert buf[0:3] == [0x11, 0x22, 0x33] and buf[267:270] == [0xA0, 0xB0, 0xC0]
    assert perkey.buffer_to_colors(buf, [0, 89, 1]) == {0: 0x112233, 89: 0xA0B0C0, 1: 0}
    with pytest.raises(ValueError):
        perkey.colors_to_buffer({128: 1})


def test_user_picture_packets():
    pk = perkey.user_picture_packets({0: 0xFF0000, 112: 0x0000FF}, slot=2)
    assert len(pk) == 7
    for i, p in enumerate(pk):
        assert p[:7] == [12, 2, 255, i, 42 if i == 6 else 56, int(i == 6), 0]
        assert p[7] == 255 - (sum(p[:7]) & 255)
        assert len(p) == 64
    assert pk[0][8:11] == [255, 0, 0]
    assert pk[6][8:11] == [0, 0, 255]   # pos 112 = byte 336 = start of chunk 6
    with pytest.raises(ValueError):
        perkey.user_picture_packets({}, slot=5)


def test_set_user_picture_shows_slot():
    kb = Keyboard(Rec())
    perkey.set_user_picture(kb, {5: 0x00FF00}, slot=1, show=True, sleep=lambda s: None)
    t = kb.t
    assert len(t.sent) == 8
    light = t.sent[7]
    assert light[0] == 7 and light[1] == 13 and light[4] == 1 << 4 and light[5:8] == [0, 200, 200]


def test_animation_packets_and_limits():
    kb = Keyboard(Rec())
    frames = [{0: 0x010203}, {1: 0x040506}, {2: 0x070809}]
    sleeps = []
    perkey.upload_animation(kb, frames, [5, 300, 20], activate=True, sleep=sleeps.append)
    t = kb.t
    assert t.sent[0][:2] == [7, 25]                                   # LightUserColor
    assert t.sent[1][:9] == [18, 0, 0, 0, 0, 0, 0, 255 - 18, 0]       # start
    data = t.sent[2:]
    assert len(data) == 21
    assert data[0][:7] == [18, 0, 0, 1, 3, 5, 0] and data[0][8:11] == [1, 2, 3]
    assert data[7][:7] == [18, 1, 0, 1, 3, 255, 0] and data[7][11:14] == [4, 5, 6]   # delay clamped
    assert data[20][:7] == [18, 2, 6, 1, 3, 20, 0]
    assert sleeps[:2] == [0.3, 0.5] and sleeps.count(0.005) == 21
    with pytest.raises(ValueError):
        perkey.upload_animation(kb, [{}] * 256, 1, sleep=lambda s: None)
    with pytest.raises(ValueError):
        perkey.upload_animation(kb, [{}] * 2, [1], sleep=lambda s: None)


def test_frame_delay_uint16_le():
    p = perkey.user_gif_frame_packets({}, 0, 1, 0x1234)[0]
    assert p[5:7] == [0x34, 0x12]


def test_key_cells():
    assert perkey.KEY_CELLS[0] == (0, 0)            # Esc
    assert perkey.KEY_CELLS[5] == (0, 5)            # LCtrl
    assert perkey.KEY_CELLS[89][1] == 5             # Right arrow on the bottom row
    assert perkey.KEY_CELLS[82][1] == 4             # Up arrow
    assert perkey.KEY_CELLS[91][0] == 20            # knob at the right edge
    cells = {}
    for p, c in perkey.KEY_CELLS.items():
        if p in (80, 81, 90, 91, 92):
            continue
        assert c not in cells, (p, cells.get(c))
        cells[c] = p


def test_image_to_colors_left_right():
    a = np.zeros((60, 210, 3), np.uint8)
    a[:, :105] = (255, 0, 0)
    a[:, 105:] = (0, 0, 255)
    colors = perkey.image_to_colors(Image.fromarray(a))
    assert colors[0] == 0xFF0000 and colors[3] == 0xFF0000
    assert colors[87] == 0x0000FF and colors[78] == 0x0000FF


def test_grid_fit_modes():
    img = Image.new("RGB", (100, 10), (255, 255, 255))
    assert perkey.image_to_grid(img, fit="stretch").shape == (6, 21, 3)
    g = perkey.image_to_grid(img, fit="contain")
    assert g[0, 10].sum() == 0 and g[3, 10].sum() > 0
    with pytest.raises(ValueError):
        perkey.image_to_grid(img, fit="x")


def test_gif_to_animation(tmp_path):
    frames = [Image.new("RGB", (21, 6), c) for c in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
    p = tmp_path / "k.gif"
    frames[0].save(p, save_all=True, append_images=frames[1:], duration=[100, 5000, 30], loop=0)
    fr, delays = perkey.gif_to_animation(p)
    assert len(fr) == 3 and delays == [10, 255, 3]
    assert fr[1][0] == 0x00FF00
    assert perkey.preview_grid(fr[0]).size == (773, 299)
