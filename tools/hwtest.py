"""Hardware round trip tests: every write is read back and then restored to the original bytes.

    python tools/hwtest.py
"""
import dataclasses
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hallboard import keys, macros, magnet, perkey, settings, sysinfo  # noqa: E402
from hallboard.protocol import Keyboard, Transport  # noqa: E402

kb = Keyboard(Transport())
info = kb.identify()
print("device", info)
ok_all = True


def check(name, cond, detail=""):
    global ok_all
    ok_all &= bool(cond)
    print(f"{'OK  ' if cond else 'FAIL'} {name} {detail}")


# 1. one key remap on layer 2, read back, restore
layer = 2
orig = kb.get_key_matrix(layer)
pos = keys.pos_of_hid(0x45)  # F12
kb.set_key(layer, pos, keys.encode(keys.Key(0x46)))
time.sleep(0.3)
now = kb.get_key_matrix(layer)
check("set one key", now[pos * 4:pos * 4 + 4] == [0, 0, 0x46, 0], str(now[pos * 4:pos * 4 + 4]))
kb.set_key_matrix(orig[:512], layer)
time.sleep(0.3)
check("restore matrix", kb.get_key_matrix(layer)[:512] == orig[:512])

# 2. macro slot 20 write, read, restore
before = kb.get_macro_raw(20)
m = macros.Macro([macros.KeyEvent(0x04, True), macros.Delay(30), macros.KeyEvent(0x04, False), macros.Delay(200)], repeat=3)
kb.set_macro_raw(20, list(macros.encode(m)))
got = macros.decode(kb.get_macro_raw(20))
check("macro round trip", got.repeat == 3 and [type(e).__name__ for e in got.events][:2] == ["KeyEvent", "Delay"], str(got)[:120])
kb.set_macro_raw(20, before[:256] if any(before) else [0] * 4)
check("macro restored", kb.get_macro_raw(20)[:16] == before[:16])

# 3. magnetism: one key actuation 2.0 -> 1.5 mm and back
mags = magnet.read_all(kb)
p = keys.pos_of_hid(0x04)  # A
old = dataclasses.replace(mags[p])
new = magnet.MagMap(mags) if hasattr(magnet, "MagMap") else dict(mags)
new[p] = dataclasses.replace(old, actuation=1.5)
check("magnet write", magnet.write_all(kb, new, previous=mags))
time.sleep(0.5)
again = magnet.read_all(kb)
check("magnet read back", abs(again[p].actuation - 1.5) < 0.01, f"{again[p].actuation} mm")
magnet.write_all(kb, mags, previous=again)
time.sleep(0.5)
check("magnet restored", abs(magnet.read_all(kb)[p].actuation - old.actuation) < 0.01)

# 4. settings: WASD swap on and off
s = settings.DeviceSettings.read(kb)
s2 = dataclasses.replace(s, wasd_swap=not s.wasd_swap)
s2.write(kb, previous=s)
time.sleep(0.3)
check("settings write", settings.DeviceSettings.read(kb).wasd_swap == s2.wasd_swap)
s.write(kb, previous=s2)
time.sleep(0.3)
check("settings restored", settings.DeviceSettings.read(kb).wasd_swap == s.wasd_swap)

# 5. per-key picture on slot 0, shown for 2 s, then the old light back
light = kb.get_light()
pic_before = kb.get_user_picture(0)
colors = {lk.pos: (0xFF0000 if i % 2 else 0x0000FF) for i, lk in enumerate(keys.LAYOUT) if not lk.knob}
perkey.set_user_picture(kb, colors, slot=0, show=True)
time.sleep(2)
check("per-key picture", kb.get_light().mode == "LightUserPicture")
kb.set_user_picture(pic_before[:378], 0)
kb.set_light(light)
time.sleep(0.3)
check("light restored", kb.get_light() == light)

# 6. live colours (cmd 15), 2 s of a moving gradient, then restore
from hallboard import sync  # noqa: E402
kb.set_light(dataclasses.replace(light, mode="LightAlwaysOn"))
t0 = time.time()
while time.time() - t0 < 2:
    shift = int((time.time() - t0) * 10)
    import numpy as np
    grid = np.array([[(((c + shift) * 12) % 256, 80, 255 - ((c + shift) * 12) % 256) for c in range(21)] for r in range(6)], dtype=np.uint8)
    kb.send_sync_colors(sync.grid_to_payload(grid, "row"))
    time.sleep(0.03)
kb.set_light(light)
print("     live colours sent (check by eye: a moving gradient means cmd 15 works)")

# 7. clock and system info
check("clock", kb.set_clock())
check("sysinfo packet", kb.set_sysinfo(400, 1900, 12, 32, 23, 48, 1, 5))


print("ALL OK" if ok_all else "SOME FAILED")
