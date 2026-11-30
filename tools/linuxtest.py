"""Quick Linux hidraw test (run as root in WSL with the keyboard attached through usbipd)."""
import dataclasses
import sys
import time

sys.path.insert(0, "/mnt/c/Users/gabri/Documents/Projekt/gamakay-linux")
from hallboard import keys, magnet  # noqa: E402
from hallboard.protocol import Keyboard, Transport, find_path  # noqa: E402

for _ in range(40):
    if find_path():
        break
    time.sleep(0.25)
print("hidraw path", find_path())
kb = Keyboard(Transport())
print("identify", kb.identify())
light = kb.get_light()
print("light", light)
kb.set_light(dataclasses.replace(light, bright=1))
time.sleep(0.4)
print("dimmed", kb.get_light().bright == 1)
kb.set_light(light)
time.sleep(0.3)
print("light restored", kb.get_light() == light)
mags = magnet.read_all(kb)
print("magnet keys", len(mags), "A actuation", mags[keys.pos_of_hid(0x04)].actuation)
m = kb.get_key_matrix(2)[:512]
pos = keys.pos_of_hid(0x45)
kb.set_key(2, pos, [0, 0, 0x46, 0])
time.sleep(0.3)
print("key write", kb.get_key_matrix(2)[pos * 4:pos * 4 + 4])
kb.set_key_matrix(m, 2)
time.sleep(0.3)
print("matrix restored", kb.get_key_matrix(2)[:512] == m)
print("LINUX TEST DONE")
