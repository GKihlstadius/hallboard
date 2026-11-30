"""Device level settings of the Gamakay TK75 V5 (rea/specs/settings.md section 1).

DeviceSettings.read(kb) reads what the vendor app reads on connect; write(kb, previous) sends only the
commands whose values changed. Nothing here opens a device: `kb` is a protocol.Keyboard with any transport.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .protocol import (REPORT_RATES, SET_KBOPTION, SYSTEMS, Keyboard, Sleep)

_sleep = time.sleep  # replaced by the tests

PROFILE_COUNT = 3  # deviceType.layer = 3, onboard profiles 0, 1, 2 ("板载 1" to "板载 3")

SETTING_LIMITS = {
    "rt_stab": {"min": 0, "max": 100, "step": 25, "default": 0, "unit": "%"},       # 0 = off
    "debounce": {"min": 0, "max": 10, "step": 1, "default": 0, "unit": "?"},         # hidden for the TK75
    "sleep_bt": {"min": 0, "max": 64800, "step": 60, "default": 7200, "unit": "s"},  # 0 = never
    "sleep_rf": {"min": 0, "max": 64800, "step": 60, "default": 7200, "unit": "s"},
    "deep_sleep_bt": {"min": 10, "max": 64800, "step": 60, "default": 1800, "unit": "s"},
    "deep_sleep_rf": {"min": 0, "max": 65535, "step": 1, "default": 1680, "unit": "s"},  # not in the app UI
    "fn_index": {"min": 0, "max": 0, "step": 1, "default": 0, "unit": ""},
}


@dataclass
class DeviceSettings:
    system: str = "win"            # win, mac, ios, android (set by the keyboard's own hotkey)
    fn_index: int = 0
    anti_mistouch: bool = False
    rt_stab: int = 0               # 0, 25, 50, 75, 100 percent
    wasd_swap: bool = False
    report_rate: int = 8000        # Hz, one of REPORT_RATES
    debounce: int = 0              # raw value of cmd 6 (unit unknown, the app hides it)
    sleep_bt: int = 7200           # seconds, light sleep (backlight off) over Bluetooth
    sleep_rf: int = 7200           # seconds, light sleep over 2.4G
    deep_sleep_bt: int = 1800
    deep_sleep_rf: int = 1680
    auto_os: bool = False          # cmd 23, automatic OS detection (no UI in the app)
    power_save: bool | None = None  # cmd 133, read only (the vendor setter is a stub)
    kb_option_raw: list[int] = field(default_factory=list, compare=False, repr=False)

    @classmethod
    def read(cls, kb: Keyboard) -> DeviceSettings:
        o = kb.get_kb_option()
        s = kb.get_sleep()
        d = cls(report_rate=kb.get_report_rate() or 8000, debounce=kb.get_debounce() or 0,
                sleep_bt=s.bt, sleep_rf=s.rf, deep_sleep_bt=s.deep_bt, deep_sleep_rf=s.deep_rf,
                auto_os=kb.get_auto_osen(), power_save=kb.get_power_save())
        if o is not None:
            d.system, d.fn_index, d.anti_mistouch = o.system, o.fn_index, o.anti_mistouch
            d.rt_stab, d.wasd_swap, d.kb_option_raw = o.rt_stab, o.wasd_swap, o.raw
        return d

    def validate(self) -> list[str]:
        errs = []
        if self.system not in SYSTEMS:
            errs.append(f"system {self.system!r}")
        if self.rt_stab not in (0, 25, 50, 75, 100):
            errs.append(f"rt_stab {self.rt_stab} (0..100 in steps of 25)")
        if self.report_rate not in REPORT_RATES:
            errs.append(f"report rate {self.report_rate}")
        if not 0 <= self.fn_index <= 255:
            errs.append(f"fn_index {self.fn_index}")
        if not 0 <= self.debounce <= 255:
            errs.append(f"debounce {self.debounce}")
        for name in ("sleep_bt", "sleep_rf", "deep_sleep_bt", "deep_sleep_rf"):
            l, v = SETTING_LIMITS[name], getattr(self, name)
            if not l["min"] <= v <= l["max"]:
                errs.append(f"{name} {v} outside {l['min']}..{l['max']}")
        return errs

    def kb_option_packet(self) -> list[int]:
        """setKBOption: [0x09, system, fnIndex, anti-mistouch, RTStab/25, WASDSwap, 0] + checksum at 7."""
        return [SET_KBOPTION, SYSTEMS.index(self.system), self.fn_index, int(self.anti_mistouch),
                self.rt_stab // 25, int(self.wasd_swap), 0]

    def write(self, kb: Keyboard, previous: DeviceSettings | None = None) -> bool:
        """Send what differs from `previous` (everything writable when None). Order: KB option (cmd 9),
        report rate (cmd 3), debounce (cmd 6), sleep times (cmd 17), auto OS (cmd 23). The system byte is
        written back as read. power_save is never written."""
        errs = self.validate()
        if errs:
            raise ValueError("; ".join(errs))
        p = previous
        ok = True

        def diff(*names):
            return p is None or any(getattr(self, n) != getattr(p, n) for n in names)

        if diff("system", "fn_index", "anti_mistouch", "rt_stab", "wasd_swap"):
            ok = kb.t.send(self.kb_option_packet()) and ok
            _sleep(0.1)
        if diff("report_rate"):
            ok = kb.set_report_rate(self.report_rate) and ok
            _sleep(0.1)
        if diff("debounce"):
            ok = kb.set_debounce(self.debounce) and ok
            _sleep(0.1)
        if diff("sleep_bt", "sleep_rf", "deep_sleep_bt", "deep_sleep_rf"):
            ok = kb.set_sleep(Sleep(self.sleep_bt, self.sleep_rf, self.deep_sleep_bt, self.deep_sleep_rf)) and ok
            _sleep(0.1)
        if diff("auto_os"):
            ok = kb.set_auto_osen(self.auto_os) and ok
            _sleep(0.1)
        return ok


# ---------- profiles ----------
def profile_count(kb: Keyboard | None = None) -> int:
    return PROFILE_COUNT


def get_profile(kb: Keyboard) -> int | None:
    """Active onboard profile 0..2 (cmd 132)."""
    return kb.get_profile()


def set_profile(kb: Keyboard, n: int) -> bool:
    """Switch the onboard profile (cmd 4). Key matrices and magnetism follow the profile, so re-read
    them afterwards (the app reloads keys and magnetism only)."""
    if not 0 <= n < PROFILE_COUNT:
        raise ValueError(f"profile {n} (the TK75 has {PROFILE_COUNT})")
    return kb.set_profile(n)


# ---------- reset ----------
def factory_reset(kb: Keyboard) -> bool:
    """Restore Factory Settings: cmd 1 and a 2 s wait. Wipes key maps, magnetism and lighting of every
    profile on the keyboard. There is no partial reset command."""
    return kb.reset()
