import os
from types import SimpleNamespace

import pytest

from hallboard import sysinfo

MEMINFO = """MemTotal:       32768000 kB
MemFree:         1000000 kB
MemAvailable:   20480000 kB
Buffers:          100000 kB
"""
STAT1 = "cpu  100 0 100 700 100 0 0 0 0 0\ncpu0 1 2 3 4\n"
STAT2 = "cpu  200 0 200 1300 100 0 0 0 0 0\ncpu0 1 2 3 4\n"
NETDEV = """Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo: 5000 10 0 0 0 0 0 0 5000 10 0 0 0 0 0 0
enp6s0: {rx} 100 0 0 0 0 0 0 {tx} 50 0 0 0 0 0 0
 wlan0: 1000 1 0 0 0 0 0 0 2000 1 0 0 0 0 0 0
"""


def write(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def hwmon(root, n, name, temps):
    d = f"sys/class/hwmon/hwmon{n}"
    write(root, f"{d}/name", name + "\n")
    for i, (label, milli) in enumerate(temps, 1):
        write(root, f"{d}/temp{i}_input", f"{milli}\n")
        if label:
            write(root, f"{d}/temp{i}_label", label + "\n")


def fake_root(tmp_path, rx=10_000_000, tx=1_000_000, stat=STAT1):
    write(tmp_path, "proc/meminfo", MEMINFO)
    write(tmp_path, "proc/stat", stat)
    write(tmp_path, "proc/net/dev", NETDEV.format(rx=rx, tx=tx))
    return tmp_path


def test_meminfo(tmp_path):
    used, total = sysinfo.read_meminfo(fake_root(tmp_path))
    assert total == 32768000 * 1024 and used == (32768000 - 20480000) * 1024


def test_cpu_percent(tmp_path):
    a = sysinfo.read_cpu_times(fake_root(tmp_path))
    write(tmp_path, "proc/stat", STAT2)
    b = sysinfo.read_cpu_times(tmp_path)
    assert a.idle == 800 and a.total == 1000
    assert sysinfo.cpu_percent(a, b) == pytest.approx(100 * (1 - 600 / 800))
    assert sysinfo.cpu_percent(b, b) == 0.0


def test_temp_k10temp_prefers_tdie_then_tctl(tmp_path):
    hwmon(tmp_path, 0, "nvme", [("Composite", 40000)])
    hwmon(tmp_path, 1, "k10temp", [("Tctl", 61250), ("Tccd1", 55000)])
    assert sysinfo.read_cpu_temp(tmp_path) == 61.25
    hwmon(tmp_path, 1, "k10temp", [("Tctl", 71000), ("Tdie", 61000)])
    assert sysinfo.read_cpu_temp(tmp_path) == 61.0


def test_temp_coretemp_and_zenpower(tmp_path):
    hwmon(tmp_path, 0, "coretemp", [("Core 0", 50000), ("Package id 0", 58000)])
    assert sysinfo.read_cpu_temp(tmp_path) == 58.0
    root2 = tmp_path / "z"
    hwmon(root2, 3, "zenpower", [("Tdie", 45500), ("Tctl", 45500)])
    assert sysinfo.read_cpu_temp(root2) == 45.5
    assert sysinfo.read_cpu_temp(tmp_path / "none") is None


def test_net_dev(tmp_path):
    rx, tx = sysinfo.read_net_dev(fake_root(tmp_path))
    assert (rx, tx) == (10_000_000 + 1000, 1_000_000 + 2000)
    assert sysinfo.read_net_dev(tmp_path, only=["wlan0"]) == (1000, 2000)


def test_disk():
    st = SimpleNamespace(f_bavail=100, f_blocks=400, f_frsize=1 << 30)
    assert sysinfo.read_disk("/", lambda p: st) == (100 << 30, 400 << 30)


def test_collector_and_packet_values(tmp_path):
    root = fake_root(tmp_path)
    hwmon(root, 0, "k10temp", [("Tctl", 64600)])
    st = SimpleNamespace(f_bavail=int(512.6 * 4), f_blocks=1863 * 4, f_frsize=1 << 28)
    now = [100.0]
    c = sysinfo.Collector(root, statvfs=lambda p: st, clock=lambda: now[0])
    c.prime()
    write(root, "proc/stat", STAT2)
    write(root, "proc/net/dev", NETDEV.format(rx=10_000_000 + 2 * 1024 * 300, tx=1_000_000 + 2 * 1024 * 40))
    now[0] = 102.0
    info = c.collect()
    assert info.cpu_pct == pytest.approx(25.0)
    assert info.net_rx_rate == pytest.approx(300 * 1024) and info.net_tx_rate == pytest.approx(40 * 1024)
    v = sysinfo.packet_values(info)
    assert v == {"disk_free_gb": 513, "disk_total_gb": 1863, "mem_used_gb": 12, "mem_total_gb": 31,
                 "cpu_pct": 25, "cpu_temp": 65, "net_up_gb": 40, "net_down_gb": 300}
    assert sysinfo.packet_values(info, "MB")["net_down_gb"] == 0
    info.net_rx_rate = 1e12
    assert sysinfo.packet_values(info)["net_down_gb"] == 0xFFFF


class FakeKb:
    def __init__(self):
        self.calls = []

    def set_clock(self):
        self.calls.append("clock")
        return True

    def set_sysinfo(self, **kw):
        self.calls.append(kw)
        return True


def test_pusher_sends_clock_then_info(tmp_path):
    root = fake_root(tmp_path)
    st = SimpleNamespace(f_bavail=1, f_blocks=2, f_frsize=1 << 30)
    kb = FakeKb()
    p = sysinfo.SysInfoPusher(kb, interval=0.05, collector=sysinfo.Collector(root, statvfs=lambda x: st))
    p.start()
    import time
    deadline = time.time() + 3
    while p.sent < 2 and time.time() < deadline:
        time.sleep(0.02)
    p.stop()
    assert not p.is_alive()
    assert kb.calls[0] == "clock" and kb.calls.count("clock") == 1
    assert kb.calls[1]["mem_total_gb"] == 31 and kb.calls[1]["disk_total_gb"] == 2
    with pytest.raises(ValueError):
        sysinfo.SysInfoPusher(kb, net_unit="TB")
