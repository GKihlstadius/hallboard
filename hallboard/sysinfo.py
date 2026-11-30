"""Linux system metrics for the screen's system info page (cmd 34, rea/specs/screen_sync.md 2.3).

Field units on the wire: disk free/total, memory used/total in GB (bytes / 2^30, rounded), CPU usage in
percent, CPU temperature in degrees C. Differences from the vendor app: the real memory total is sent
(the app sends garbage), and network is the current throughput from /proc/net/dev deltas in a
configurable unit (default KB/s; the app divides bytes/s by 2^30 and therefore always sends 0; the unit
the firmware expects is unknown).

All paths are relative to `root` (default "/") so tests can use a fake tree.
"""
from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

GIB = 1 << 30
NET_UNITS = {"B": 1, "KB": 1 << 10, "MB": 1 << 20, "GB": 1 << 30}
# hwmon driver name: sensor labels in order of preference
CPU_SENSORS = {
    "k10temp": ("Tdie", "Tctl"),
    "zenpower": ("Tdie", "Tctl"),
    "coretemp": ("Package id 0",),
    "cpu_thermal": (),
    "fam15h_power": (),
}
SKIP_IFACES = ("lo",)


def js_round(x: float) -> int:
    import math
    return math.floor(x + 0.5)


@dataclass
class CpuTimes:
    idle: int = 0
    total: int = 0


@dataclass
class SysInfo:
    disk_free: int = 0          # bytes
    disk_total: int = 0
    mem_used: int = 0
    mem_total: int = 0
    cpu_pct: float = 0.0
    cpu_temp: float | None = None
    net_rx_total: int = 0       # bytes since boot
    net_tx_total: int = 0
    net_rx_rate: float = 0.0    # bytes/s
    net_tx_rate: float = 0.0
    extra: dict = field(default_factory=dict)


def _p(root: str | os.PathLike, rel: str) -> Path:
    return Path(root) / rel.lstrip("/")


# ---------- parsers ----------

def read_meminfo(root="/") -> tuple[int, int]:
    """(used, total) bytes; used = MemTotal - MemAvailable (what LHM calls "Memory Used")."""
    vals = {}
    for line in _p(root, "proc/meminfo").read_text().splitlines():
        k, _, rest = line.partition(":")
        parts = rest.split()
        if parts:
            vals[k.strip()] = int(parts[0]) * (1024 if len(parts) > 1 and parts[1] == "kB" else 1)
    total = vals.get("MemTotal", 0)
    avail = vals.get("MemAvailable")
    if avail is None:
        avail = vals.get("MemFree", 0) + vals.get("Buffers", 0) + vals.get("Cached", 0)
    return max(0, total - avail), total


def read_cpu_times(root="/") -> CpuTimes:
    for line in _p(root, "proc/stat").read_text().splitlines():
        if line.startswith("cpu "):
            v = [int(x) for x in line.split()[1:]]
            v += [0] * (8 - len(v))
            idle = v[3] + v[4]                  # idle + iowait
            total = sum(v[:8])                  # guest time is already in user/nice
            return CpuTimes(idle, total)
    raise ValueError("no cpu line in /proc/stat")


def cpu_percent(a: CpuTimes, b: CpuTimes) -> float:
    dt = b.total - a.total
    if dt <= 0:
        return 0.0
    return max(0.0, min(100.0, 100.0 * (1 - (b.idle - a.idle) / dt)))


def _read_milli(path: Path) -> float | None:
    try:
        return int(path.read_text().strip()) / 1000.0
    except (OSError, ValueError):
        return None


def read_cpu_temp(root="/") -> float | None:
    """CPU temperature in degrees C from hwmon: k10temp/zenpower Tdie or Tctl, coretemp Package id 0."""
    base = _p(root, "sys/class/hwmon")
    if not base.is_dir():
        return None
    found: dict[str, Path] = {}
    for hw in sorted(base.iterdir(), key=lambda p: p.name):
        try:
            name = (hw / "name").read_text().strip()
        except OSError:
            continue
        if name in CPU_SENSORS and name not in found:
            found[name] = hw
    for name, labels in CPU_SENSORS.items():
        hw = found.get(name)
        if hw is None:
            continue
        inputs = sorted(hw.glob("temp*_input"), key=lambda p: int(p.name[4:-6] or 0))
        labelled = {}
        for inp in inputs:
            lab = inp.with_name(inp.name.replace("_input", "_label"))
            try:
                labelled[lab.read_text().strip()] = inp
            except OSError:
                pass
        for want in labels:
            if want in labelled and (t := _read_milli(labelled[want])) is not None:
                return t
        for inp in inputs:
            if (t := _read_milli(inp)) is not None:
                return t
    return None


def read_net_dev(root="/", skip=SKIP_IFACES, only: list[str] | None = None) -> tuple[int, int]:
    """(rx, tx) byte totals summed over interfaces (loopback skipped)."""
    rx = tx = 0
    for line in _p(root, "proc/net/dev").read_text().splitlines()[2:]:
        name, _, rest = line.partition(":")
        name = name.strip()
        if not rest or name in skip or (only is not None and name not in only):
            continue
        v = rest.split()
        rx += int(v[0])
        tx += int(v[8])
    return rx, tx


def read_disk(path: str = "/", statvfs: Callable = None) -> tuple[int, int]:
    """(free, total) bytes of the filesystem at `path`; free is what unprivileged users can use."""
    st = (statvfs or os.statvfs)(path)
    return st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize


# ---------- collector ----------

class Collector:
    """Keeps the previous CPU and network counters so usage and throughput are deltas."""

    def __init__(self, root="/", disk_path: str = "/", statvfs: Callable | None = None,
                 interfaces: list[str] | None = None, clock=time.monotonic):
        self.root, self.disk_path, self.statvfs = root, disk_path, statvfs
        self.interfaces, self.clock = interfaces, clock
        self._cpu: CpuTimes | None = None
        self._net: tuple[int, int] | None = None
        self._t: float | None = None

    def prime(self) -> None:
        self._cpu = read_cpu_times(self.root)
        self._net = read_net_dev(self.root, only=self.interfaces)
        self._t = self.clock()

    def collect(self) -> SysInfo:
        info = SysInfo()
        try:
            info.disk_free, info.disk_total = read_disk(self.disk_path, self.statvfs)
        except OSError:
            pass
        info.mem_used, info.mem_total = read_meminfo(self.root)
        cpu = read_cpu_times(self.root)
        net = read_net_dev(self.root, only=self.interfaces)
        now = self.clock()
        if self._cpu is not None:
            info.cpu_pct = cpu_percent(self._cpu, cpu)
        info.net_rx_total, info.net_tx_total = net
        if self._net is not None and self._t is not None and now > self._t:
            dt = now - self._t
            info.net_rx_rate = max(0, net[0] - self._net[0]) / dt
            info.net_tx_rate = max(0, net[1] - self._net[1]) / dt
        info.cpu_temp = read_cpu_temp(self.root)
        self._cpu, self._net, self._t = cpu, net, now
        return info


def packet_values(info: SysInfo, net_unit: str = "KB") -> dict[str, int]:
    """Arguments for Keyboard.set_sysinfo, already rounded and clamped to the field sizes."""
    div = NET_UNITS[net_unit]
    u16 = lambda v: int(max(0, min(js_round(v), 0xFFFF)))
    return {
        "disk_free_gb": u16(info.disk_free / GIB),
        "disk_total_gb": u16(info.disk_total / GIB),
        "mem_used_gb": u16(info.mem_used / GIB),
        "mem_total_gb": u16(info.mem_total / GIB),
        "cpu_pct": int(max(0, min(js_round(info.cpu_pct), 100))),
        "cpu_temp": int(max(0, min(js_round(info.cpu_temp or 0), 255))),
        "net_up_gb": u16(info.net_tx_rate / div),
        "net_down_gb": u16(info.net_rx_rate / div),
    }


class SysInfoPusher(threading.Thread):
    """Sends the clock once, then system info every `interval` seconds until stop().

    `paused()` may return True to skip sends (the app skips while a music/screen light mode is active).
    """

    def __init__(self, kb, interval: float = 3.0, net_unit: str = "KB", collector: Collector | None = None,
                 send_clock: bool = True, paused: Callable[[], bool] | None = None,
                 on_info: Callable[[SysInfo, dict], None] | None = None,
                 on_error: Callable[[Exception], None] | None = None):
        super().__init__(daemon=True)
        if net_unit not in NET_UNITS:
            raise ValueError(f"net_unit must be one of {list(NET_UNITS)}")
        self.kb, self.interval, self.net_unit = kb, interval, net_unit
        self.collector = collector or Collector()
        self.send_clock, self.paused = send_clock, paused
        self.on_info, self.on_error = on_info, on_error
        self._halt = threading.Event()
        self.sent = 0

    def stop(self, join: bool = True, timeout: float = 2.0) -> None:
        self._halt.set()
        if join and self.is_alive() and threading.current_thread() is not self:
            self.join(timeout)

    def push_once(self) -> dict[str, int]:
        info = self.collector.collect()
        vals = packet_values(info, self.net_unit)
        self.kb.set_sysinfo(**vals)
        self.sent += 1
        if self.on_info:
            self.on_info(info, vals)
        return vals

    def run(self):
        try:
            if self.send_clock:
                self.kb.set_clock()
            self.collector.prime()
            self._halt.wait(0.5)    # a first CPU and network delta
            while not self._halt.is_set():
                if not (self.paused and self.paused()):
                    self.push_once()
                self._halt.wait(self.interval)
        except Exception as e:
            if self.on_error:
                self.on_error(e)
            else:
                raise
