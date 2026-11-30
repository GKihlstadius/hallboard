"""A fake vendor interface: records every packet as it would go on the wire (64 bytes, checksum in
place) and answers queries from the real read-only backup, applying writes to its own copy."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from hallboard.protocol import Keyboard, checksum

BACKUP = Path(__file__).resolve().parent.parent / "backup" / "tk75-backup-20261130-2023.json"

_QUERY_KEYS = {143: "usb_version", 128: "rf_version", 174: "mled_version", 173: "oled_version",
               131: "report", 132: "profile", 133: "ledonoff", 134: "debounce", 135: "ledparam",
               136: "sledparam", 137: "kboption", 145: "sleeptime", 151: "autoosen"}
_TWO_BYTE = {0, 1, 2, 3, 4, 6, 254}


def load_backup() -> dict:
    return json.loads(BACKUP.read_text(encoding="utf-8"))


class FakeTransport:
    def __init__(self, backup: dict | None = None):
        self.state = copy.deepcopy(backup or load_backup())
        self.mag = {int(k): list(v) for k, v in self.state["magnetism"].items()}
        self.sent: list[list[int]] = []      # write packets (not the query requests)
        self.queries: list[list[int]] = []   # query requests

    def clear(self):
        self.sent.clear()
        self.queries.clear()

    def _wire(self, cmd, bit):
        pkt = checksum(cmd, bit)
        return pkt + [0] * (64 - len(pkt))

    def _table(self, op):
        if op not in self.mag:
            self.mag[op] = [0] * (512 if op == 10 else 256 if op in _TWO_BYTE else 128)
        return self.mag[op]

    def send(self, cmd, bit=7, pause=0.01):
        pkt = self._wire(cmd, bit)
        self.sent.append(pkt)
        self._apply(pkt)
        return True

    def query(self, cmd, bit=7, pause=0.01):
        pkt = self._wire(cmd, bit)
        self.queries.append(pkt)
        c = pkt[0]
        if c == 229:
            op, page = pkt[1], pkt[3]
            data = self._table(op)[page * 64:(page + 1) * 64]
            return data + [0] * (64 - len(data))
        key = _QUERY_KEYS.get(c)
        if key is None:
            return None
        return list(self.state[key][:64])

    def _apply(self, p):
        c = p[0]
        s = self.state
        if c == 9:
            s["kboption"][1:6] = p[1:6]
        elif c == 3:
            s["report"][2] = p[2]
        elif c == 6:
            s["debounce"][1] = p[1]
        elif c == 17:
            s["sleeptime"][8:16] = p[8:16]
        elif c == 23:
            s["autoosen"][1] = p[1]
        elif c == 4:
            s["profile"][1] = p[1]
        elif c == 101:
            op, bulk, idx = p[1], p[2], p[3]
            if bulk:
                t = self._table(op)
                n = len(t) - idx * 56
                if n > 0:
                    t[idx * 56:idx * 56 + min(56, n)] = p[8:8 + min(56, n)]
            elif op == 8:
                t = self._table(10)
                for r in range(4):
                    t[r * 128 + idx] = p[8 + r]
            elif op in _TWO_BYTE:
                self._table(op)[2 * idx:2 * idx + 2] = p[8:10]
            else:
                self._table(op)[idx] = p[8]


def fake_keyboard(backup: dict | None = None) -> tuple[Keyboard, FakeTransport]:
    t = FakeTransport(backup)
    kb = Keyboard(t)
    kb.identify()
    t.clear()
    return kb, t


def chk_ok(pkt, bit=7) -> bool:
    return pkt[bit] == 255 - (sum(pkt[:bit]) & 255)
