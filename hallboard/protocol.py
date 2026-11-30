"""Feature report protocol of Rongyuan ry5088 magnetic keyboards (Gamakay TK75 V5 and relatives).

Every command is a 64-byte feature report (report id 0) on the vendor interface (usage page 0xFFFF,
usage 2). Byte 0 is the command, byte 7 (or 8 for lighting writes) is a checksum: 255 - (sum of the
bytes before it) & 255. A read is a write followed by a get feature report.
"""
from __future__ import annotations

import struct
import threading
import time
from dataclasses import dataclass, field

VID, PID = 0x3151, 0x5030

# commands (names follow the vendor app)
SET_RESET, SET_REPORT, SET_PROFILE, SET_DEBOUNCE = 1, 3, 4, 6
SET_LEDPARAM, SET_SLEDPARAM, SET_KBOPTION, SET_KEYMATRIX, SET_MACRO, SET_USERPIC = 7, 8, 9, 10, 11, 12
SET_SYNC_COLOR, SET_FN, SET_SLEEPTIME, SET_USERGIF, SET_AUTOOSEN = 15, 16, 17, 18, 23
SET_MAG_REPORT, SET_MAG_CAL_MIN, SET_MAG_CAL_MAX = 27, 28, 30
SET_OLED_SYSINFO, SET_TFT_DATA, SET_OLED_LANGUAGE, SET_OLED_CLOCK, SET_SCREEN_24BIT = 34, 37, 39, 40, 41
SET_MULTI_MAGNETISM, SET_FLASH_ERASE = 101, 172
GET_RF_VERSION, GET_REPORT, GET_PROFILE, GET_LEDONOFF, GET_DEBOUNCE = 128, 131, 132, 133, 134
GET_LEDPARAM, GET_SLEDPARAM, GET_KBOPTION, GET_KEYMATRIX, GET_MACRO, GET_USERPIC = 135, 136, 137, 138, 139, 140
GET_USB_VERSION, GET_FN, GET_SLEEPTIME, GET_AUTOOSEN = 143, 144, 145, 151
GET_TFT_DATA, GET_SCREEN_24BIT, GET_OLED_VERSION, GET_MLED_VERSION = 165, 169, 173, 174
GET_MULTI_MAGNETISM = 229

REPORT_RATES = [8000, 4000, 2000, 1000, 500, 250, 125]
SYSTEMS = ["win", "mac", "ios", "android"]

LIGHT_MODES = ["LightOff", "LightAlwaysOn", "LightBreath", "LightNeon", "LightWave", "LightRipple",
               "LightRaindrop", "LightSnake", "LightPressAction", "LightConverage", "LightSineWave",
               "LightKaleidoscope", "LightLineWave", "LightUserPicture", "LightLaser", "LightCircleWave",
               "LightDazzing", "LightRainDown", "LightMeteor", "LightPressActionOff", "LightMusicFollow3",
               "LightScreenColor", "LightMusicFollow2", "LightTrain", "LightFireWorks", "LightUserColor"]
SIDE_MODES = ["LightOff", "LightAlwaysOn", "LightBreath", "LightNeon", "LightWave", "LightSnake", "LightMusicFollow2"]
MAXSPEED, DAZZLE, NORMAL = 4, 8, 7
COMMON_COLORS = {0: 0xFF0000, 1: 0xFF8000, 2: 0xFFFF00, 3: 0x00FF00, 4: 0x00FFFF, 5: 0x0000FF, 6: 0xFF00FF}
WHITE_ON_WIRE = 0xFAFFFA  # the firmware's "white"

MAG_OPTIONS = {"normal": 0, "dks": 2, "mt": 3, "tgl_hold": 4, "tgl_dots": 5, "snap": 7}


def checksum(cmd: list[int], bit: int = 7) -> list[int]:
    """Pad short commands to 9 bytes and put the checksum at `bit` (the length of longer packets is kept)."""
    r = list(cmd) + [0] * max(0, 9 - len(cmd))
    r[bit] = 255 - (sum(r[:bit]) & 255)
    return r


def u16(lo: int, hi: int) -> int:
    return lo | hi << 8


def le16_list(data: list[int]) -> list[int]:
    return [data[i] | data[i + 1] << 8 for i in range(0, len(data) - 1, 2)]


def hid_module():
    """hidapi's hidraw backend on Linux (works with the udev uaccess rule, no root), else the default."""
    import sys
    if sys.platform.startswith("linux"):
        try:
            import hidraw
            return hidraw
        except ImportError:
            pass
    import hid
    return hid


class Transport:
    """hidapi on the vendor interface. Works the same on Linux (hidraw) and Windows."""

    def __init__(self, path: bytes | None = None):
        hid = hid_module()
        self.hid = hid
        if path is None:
            path = find_path()
            if path is None:
                raise ConnectionError("Keyboard not found (USB 3151:5030, vendor interface)")
        self.dev = hid.device()
        self.dev.open_path(path)
        self.lock = threading.RLock()

    def close(self):
        self.dev.close()

    def send(self, cmd: list[int], bit: int = 7, pause: float = 0.01) -> bool:
        pkt = checksum(cmd, bit)
        with self.lock:
            if pause:
                time.sleep(pause)
            n = self.dev.send_feature_report([0] + pkt + [0] * (64 - len(pkt)))
        return n > 0

    def query(self, cmd: list[int], bit: int = 7, pause: float = 0.01) -> list[int] | None:
        with self.lock:
            if not self.send(cmd, bit, pause):
                return None
            time.sleep(0.01)
            r = self.dev.get_feature_report(0, 65)
        if not r:
            return None
        return list(r[1:65]) if len(r) == 65 else list(r[:64])


def find_path() -> bytes | None:
    """The vendor interface: usage page 0xFFFF usage 2 (hidraw and Windows), else interface 2
    (hidapi built on libusb reports no usages)."""
    devs = hid_module().enumerate(VID, PID)
    for d in devs:
        if d["usage_page"] == 0xFFFF and d["usage"] == 2:
            return d["path"]
    if all(d["usage_page"] == 0 for d in devs):
        for d in devs:
            if d["interface_number"] == 2:
                return d["path"]
    return None


@dataclass
class Light:
    mode: str = "LightAlwaysOn"
    speed: int = 2          # 0..4, higher is faster
    bright: int = 4         # 0..4
    option: int = 0         # mode specific (direction etc.)
    rgb: int = 0xFFFFFF
    dazzle: bool = False    # rainbow instead of the single colour


@dataclass
class KbOption:
    system: str = "win"
    fn_index: int = 0
    anti_mistouch: bool = False
    rt_stab: int = 0        # 0..125 in steps of 25
    wasd_swap: bool = False
    raw: list[int] = field(default_factory=list)


@dataclass
class Sleep:
    bt: int = 120
    rf: int = 120
    deep_bt: int = 1680
    deep_rf: int = 1680


class Keyboard:
    """All commands. `t` is a Transport (or a fake for tests)."""

    def __init__(self, t: Transport):
        self.t = t
        self.firmware = 0
        self.device_id = None

    # ---------- identity ----------
    def identify(self) -> dict:
        r = self.t.query([GET_USB_VERSION])
        if not r or r[0] != GET_USB_VERSION:
            raise ConnectionError("no answer from the keyboard")
        self.device_id = struct.unpack("<I", bytes(r[1:5]))[0]
        self.firmware = r[8] << 8 | r[7]
        rf = self.t.query([GET_RF_VERSION])
        return {"id": self.device_id, "usb": self.firmware, "rf": (rf[2] << 8 | rf[1]) if rf else 0,
                "light_sync": bool(r[11] == 1)}

    def step(self) -> int:
        """Units per mm in the magnetism tables, depending on firmware."""
        v = self.firmware
        return 10 if v < 768 else 100 if v < 1280 else 200

    def has_top_dead_zone(self) -> bool:
        return self.firmware >= 1024

    # ---------- simple settings ----------
    def get_profile(self) -> int | None:
        r = self.t.query([GET_PROFILE])
        return r[1] if r else None

    def set_profile(self, n: int) -> bool:
        ok = self.t.send([SET_PROFILE, n])
        time.sleep(0.3)
        return ok

    def get_report_rate(self) -> int | None:
        r = self.t.query([GET_REPORT])
        return REPORT_RATES[r[2]] if r and r[2] < len(REPORT_RATES) else None

    def set_report_rate(self, hz: int) -> bool:
        return self.t.send([SET_REPORT, 0, REPORT_RATES.index(hz)])

    def get_debounce(self) -> int | None:
        r = self.t.query([GET_DEBOUNCE])
        return r[1] if r else None

    def set_debounce(self, v: int) -> bool:
        return self.t.send([SET_DEBOUNCE, v])

    def get_sleep(self) -> Sleep:
        r = self.t.query([GET_SLEEPTIME])
        if not r:
            return Sleep()
        return Sleep(u16(r[8], r[9]), u16(r[10], r[11]), u16(r[12], r[13]), u16(r[14], r[15]))

    def set_sleep(self, s: Sleep) -> bool:
        c = [SET_SLEEPTIME] + [0] * 15
        for i, v in ((8, s.bt), (10, s.rf), (12, s.deep_bt), (14, s.deep_rf)):
            c[i], c[i + 1] = v & 255, v >> 8
        return self.t.send(c)

    def get_kb_option(self) -> KbOption | None:
        r = self.t.query([GET_KBOPTION])
        if not r:
            return None
        return KbOption(system=SYSTEMS[r[1]] if r[1] < 4 else "win", fn_index=r[2], anti_mistouch=bool(r[3]),
                        rt_stab=0 if r[4] > 5 else r[4] * 25, wasd_swap=r[5] == 1, raw=r[:16])

    def get_auto_osen(self) -> bool:
        r = self.t.query([GET_AUTOOSEN])
        return bool(r and r[1] == 1)

    def set_auto_osen(self, on: bool) -> bool:
        return self.t.send([SET_AUTOOSEN, int(on)])

    def get_power_save(self) -> bool | None:
        r = self.t.query([GET_LEDONOFF])
        return None if not r else r[1] == 1

    def reset(self) -> bool:
        ok = self.t.send([SET_RESET])
        time.sleep(2)
        return ok

    # ---------- lighting ----------
    def get_light(self, side: bool = False) -> Light | None:
        r = self.t.query([GET_SLEDPARAM if side else GET_LEDPARAM])
        if not r:
            return None
        modes = SIDE_MODES if side else LIGHT_MODES
        if r[1] >= len(modes):
            return None
        mode = modes[r[1]]
        rgb = r[5] << 16 | r[6] << 8 | r[7]
        opt, low = r[4] >> 4, r[4] & 15
        if low not in (DAZZLE, NORMAL) and low in COMMON_COLORS:
            rgb = COMMON_COLORS[low]
        if rgb == WHITE_ON_WIRE:
            rgb = 0xFFFFFF
        music = mode in ("LightMusicFollow2", "LightMusicFollow3")
        return Light(mode=mode, speed=r[2] if side else MAXSPEED - r[2], bright=r[3], option=opt, rgb=rgb,
                     dazzle=(low == 0) if music else (low == DAZZLE))

    def set_light(self, l: Light, side: bool = False) -> bool:
        modes = SIDE_MODES if side else LIGHT_MODES
        c = [SET_SLEDPARAM if side else SET_LEDPARAM] + [0] * 7
        c[1] = modes.index(l.mode) if l.mode in modes else 0
        low = DAZZLE if l.dazzle else NORMAL
        a = l.option << 4 | low
        music = l.mode in ("LightMusicFollow2", "LightMusicFollow3")
        if side:
            if l.mode == "LightNeon":
                a = 8
            if music:
                a = l.option << 4 | (0 if l.dazzle else 4)
            c[2] = l.speed
        else:
            if l.mode == "LightUserPicture":
                a = l.option << 4
            if music:
                a = l.option << 4 | (0 if l.dazzle else 4)
            if l.mode == "LightScreenColor":
                a = 0
            c[2] = MAXSPEED - l.speed
        c[3], c[4] = l.bright, a
        rgb = WHITE_ON_WIRE if l.rgb == 0xFFFFFF else l.rgb
        c[5], c[6], c[7] = rgb >> 16 & 255, rgb >> 8 & 255, rgb & 255
        if not side and l.mode == "LightUserPicture":
            c[5], c[6], c[7] = 0, 200, 200
        return self.t.send(c, bit=8)

    # ---------- key matrix ----------
    def get_key_matrix(self, layer: int, profile: int = 0) -> list[int]:
        out = []
        for chunk in range(8):
            r = self.t.query([GET_KEYMATRIX, layer, 255, chunk, profile])
            out += r if r else [0] * 64
        return out

    def set_key_matrix(self, matrix: list[int], layer: int, sub: int = 0) -> bool:
        chunks = (len(matrix) + 55) // 56
        for i in range(chunks):
            part = matrix[i * 56:(i + 1) * 56]
            head = [SET_KEYMATRIX, layer, 255, i, len(part), int(i == chunks - 1), sub, 0]
            if not self.t.send(head + part + [0] * (56 - len(part))):
                return False
        time.sleep(0.2)
        return True

    def set_key(self, layer: int, pos: int, code4: list[int], sub: int = 0, save: bool = True) -> bool:
        c = [SET_KEYMATRIX, layer, pos, 0, 0, int(save), sub, 0] + list(code4)
        return self.t.send(c)

    def get_fn_matrix(self, layer: int, system: str = "win") -> list[int]:
        out = []
        for chunk in range(8):
            r = self.t.query([GET_FN, SYSTEMS.index(system) if system in SYSTEMS else 0, layer, 255, chunk])
            out += r if r else [0] * 64
        return out

    def set_fn_matrix(self, matrix: list[int], layer: int, system: str = "win") -> bool:
        for i in range(10):
            part = matrix[i * 56:(i + 1) * 56]
            head = [SET_FN, SYSTEMS.index(system), layer, 255, i, 0 if i == 9 else 56, int(i == 9), 0]
            if not self.t.send(head + part + [0] * (56 - len(part))):
                return False
        time.sleep(0.2)
        return True

    def set_fn_key(self, layer: int, pos: int, code4: list[int], system: str = "win") -> bool:
        c = [SET_FN, SYSTEMS.index(system), layer, pos, 0, 0, 0, 0] + list(code4)
        return self.t.send(c)

    # ---------- macros ----------
    def get_macro_raw(self, idx: int) -> list[int]:
        out = []
        for chunk in range(4):
            r = self.t.query([GET_MACRO, idx, chunk])
            if r is None:
                break
            out += r
            if any(r[i:i + 4] == [0, 0, 0, 0] for i in range(0, 61)):
                break
        return out

    def set_macro_raw(self, idx: int, data: list[int]) -> bool:
        data = list(data) + [0] * (280 - len(data))
        n = max(1, sum(1 for s in range(5) if any(data[s * 56:(s + 1) * 56])))
        for s in range(n):
            head = [SET_MACRO, idx, s, 56, int(s == n - 1), 0, 0, 0]
            if not self.t.send(head + data[s * 56:(s + 1) * 56]):
                return False
        time.sleep(0.2)
        return True

    # ---------- per-key colours ----------
    def get_user_picture(self, layer: int = 0) -> list[int]:
        out = []
        for chunk in range(6):
            r = self.t.query([GET_USERPIC, layer, 255, chunk])
            out += r if r else [0] * 64
        return out

    def set_user_picture(self, rgb: list[int], layer: int = 0) -> bool:
        """rgb: 3 bytes per matrix position (126 positions, 378 bytes)."""
        rgb = list(rgb) + [0] * (378 - len(rgb))
        for i in range(7):
            head = [SET_USERPIC, layer, 255, i, 378 - 56 * 6 if i == 6 else 56, int(i == 6), 0, 0]
            if not self.t.send(head + rgb[i * 56:(i + 1) * 56]):
                return False
        time.sleep(0.2)
        return True

    def send_sync_colors(self, rgb: list[int]) -> None:
        """Live colours for music or screen sync (the keyboard must be in a sync light mode)."""
        n = (len(rgb) + 55) // 56
        for i in range(n):
            head = [SET_SYNC_COLOR, 1, i, 56, int(i == n - 1), 0, 0, 0]
            self.t.send(head + rgb[i * 56:(i + 1) * 56] + [0] * (56 - len(rgb[i * 56:(i + 1) * 56])), pause=0)

    # ---------- magnetism ----------
    def get_magnetism_table(self, op: int, chunks: int) -> list[int]:
        out = []
        for c in range(chunks):
            r = self.t.query([GET_MULTI_MAGNETISM, op, 1, c])
            out += r if r else [0] * 64
        return out

    def set_magnetism_table(self, op: int, data: list[int], last: bool = True) -> bool:
        n = (len(data) + 55) // 56
        for i in range(n):
            part = data[i * 56:(i + 1) * 56]
            head = [SET_MULTI_MAGNETISM, op, 1, i, int(last and i == n - 1), 0, 0, 0]
            if not self.t.send(head + part + [0] * (56 - len(part))):
                return False
        return True

    def set_magnetism_key(self, op: int, pos: int, payload: list[int], last: bool = True) -> bool:
        head = [SET_MULTI_MAGNETISM, op, 0, pos, int(last), 0, 0, 0]
        return self.t.send(head + list(payload))

    def calibrate(self, step: str) -> bool:
        """step: 'min-on', 'min-off', 'max-on', 'max-off'."""
        cmd = SET_MAG_CAL_MIN if step.startswith("min") else SET_MAG_CAL_MAX
        ok = self.t.send([cmd, int(step.endswith("on"))])
        time.sleep(0.2)
        return ok

    def live_travel(self, positions: int = 126) -> list[int]:
        """Current travel of every key (for the live test and calibration display), raw units."""
        return le16_list(self.get_magnetism_table(254, 4))[:positions]

    # ---------- screen ----------
    def set_clock(self, t: time.struct_time | None = None) -> bool:
        t = t or time.localtime()
        c = [SET_OLED_CLOCK] + [0] * 14
        c[8], c[9] = t.tm_year >> 8, t.tm_year & 255
        c[10], c[11], c[12], c[13], c[14] = t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec
        return self.t.send(c, pause=0)

    def set_sysinfo(self, disk_free_gb, disk_total_gb, mem_used_gb, mem_total_gb, cpu_pct, cpu_temp,
                    net_up_gb, net_down_gb) -> bool:
        c = [SET_OLED_SYSINFO] + [0] * 21
        for i, v in ((8, disk_free_gb), (10, disk_total_gb), (12, mem_used_gb), (14, mem_total_gb),
                     (18, net_up_gb), (20, net_down_gb)):
            v = int(max(0, min(v, 65535)))
            c[i], c[i + 1] = v & 255, v >> 8
        c[16], c[17] = int(max(0, min(cpu_pct, 100))), int(max(0, min(cpu_temp, 255)))
        return self.t.send(c)

    def set_screen_language(self, chinese: bool) -> bool:
        return self.t.send([SET_OLED_LANGUAGE, int(chinese)])
