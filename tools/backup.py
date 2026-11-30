"""Read-only dump of everything the keyboard reports, for a safe restore point before any write test.

    python tools/backup.py out.json
"""
import json
import sys
import time

import hid

VID, PID = 0x3151, 0x5030


def open_vendor():
    for d in hid.enumerate(VID, PID):
        if d["usage_page"] == 0xFFFF and d["usage"] == 2:
            h = hid.device()
            h.open_path(d["path"])
            return h
    raise SystemExit("keyboard vendor interface not found")


def encode(cmd, bit=7):
    r = list(cmd) + [0] * max(0, 9 - len(cmd))
    r[bit] = 255 - (sum(r[:bit]) & 255)
    return r


def xfer(h, cmd, bit=7, wait=0.01):
    pkt = encode(cmd, bit)
    h.send_feature_report([0] + pkt + [0] * (64 - len(pkt)))
    time.sleep(wait)
    r = h.get_feature_report(0, 65)
    return list(r[1:65]) if len(r) == 65 else list(r[:64])


def main():
    h = open_vendor()
    out = {"time": time.strftime("%Y-%m-%d %H:%M:%S")}
    simple = {"usb_version": 143, "rf_version": 128, "mled_version": 174, "oled_version": 173, "report": 131,
              "profile": 132, "ledonoff": 133, "debounce": 134, "ledparam": 135, "sledparam": 136, "kboption": 137,
              "sleeptime": 145, "autoosen": 151}
    for k, c in simple.items():
        out[k] = xfer(h, [c])
    out["keymatrix"] = {}
    for layer in range(3):
        rows = []
        for chunk in range(8):
            rows += xfer(h, [138, layer, 255, chunk, 0])
        out["keymatrix"][layer] = rows
    out["fn"] = {}
    for system in (0, 1):
        for layer in range(1):
            rows = []
            for chunk in range(8):
                rows += xfer(h, [144, system, layer, 255, chunk])
            out["fn"][f"{system}-{layer}"] = rows
    out["macros"] = {}
    for idx in range(16):
        rows = []
        for chunk in range(4):
            r = xfer(h, [139, idx, chunk])
            rows += r
            if any(r[i:i + 4] == [0, 0, 0, 0] for i in range(0, 61)):
                break
        out["macros"][idx] = rows
    out["userpic"] = {}
    for layer in range(2):
        rows = []
        for chunk in range(6):
            rows += xfer(h, [140, layer, 255, chunk])
        out["userpic"][layer] = rows
    out["magnetism"] = {}
    for op, chunks in ((7, 2), (0, 4), (1, 4), (6, 4), (2, 4), (3, 4), (4, 4), (10, 8), (5, 2), (9, 2), (252, 2), (251, 2)):
        rows = []
        for chunk in range(chunks):
            rows += xfer(h, [229, op, 1, chunk])
        out["magnetism"][op] = rows
    h.close()
    json.dump(out, open(sys.argv[1], "w"), indent=0)
    print("saved", sys.argv[1])
    for k in simple:
        print(k, bytes(out[k][:16]).hex(" "))


if __name__ == "__main__":
    main()
