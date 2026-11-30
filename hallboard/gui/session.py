"""The connected keyboard as the GUI sees it: a cache of what was read and the operations that change it.

Every device call goes through `call()` (the worker thread). Caches are only touched in the GUI thread,
in the done callbacks, and every change is announced with a signal so the pages can redraw.
"""
from __future__ import annotations

import dataclasses
from dataclasses import replace

from PySide6.QtCore import QObject, Signal

from .. import keys as K
from .. import magnet
from ..i18n import tr
from ..magnet import KeyMag, MagMap
from ..protocol import GET_OLED_VERSION, GET_MLED_VERSION, GET_RF_VERSION, Keyboard, Light
from ..settings import PROFILE_COUNT, DeviceSettings
from .worker import Worker

SUBS = 4
MACRO_SLOT = 0


def version_text(v: int) -> str:
    return f"V{v:X}" if v else tr("none")


class Session(QObject):
    connected = Signal(dict)
    connection_failed = Signal(str)
    loaded = Signal()
    profile_changed = Signal(int)
    keys_changed = Signal()
    fn_changed = Signal()
    mags_changed = Signal()
    settings_changed = Signal()
    light_changed = Signal()
    macro_changed = Signal()
    status = Signal(str)
    error = Signal(str)
    _from_thread = Signal(str, object, bool)

    def __init__(self, fake: bool = False, backup: str | None = None, parent=None):
        super().__init__(parent)
        self.fake, self.backup = fake, backup
        self.worker = Worker(self)
        self.worker.job_failed.connect(self._job_failed)
        self._from_thread.connect(self._show_from_thread)
        self.worker.start()
        self.kb: Keyboard | None = None
        self.t = None
        self.info: dict = {}
        self.versions: dict = {}
        self.profile = 0
        self.keymaps: dict[tuple[int, int], list[int]] = {}
        self.fn: dict[str, list[int]] = {"win": list(K.DEFAULT_FN_WIN), "mac": list(K.DEFAULT_FN_MAC)}
        self.mags = MagMap()
        self.settings = DeviceSettings()
        self.light = Light()
        self.side = Light(mode="LightAlwaysOn")
        self.macro_raw: list[int] = []
        self.light_sync = False
        self.is_loaded = False
        for p in range(PROFILE_COUNT):
            self.keymaps[(p, 0)] = list(K.DEFAULT_MATRIX)
            for s in range(1, SUBS):
                self.keymaps[(p, s)] = [0] * 512

    # ---------- plumbing ----------
    def close(self):
        self.worker.stop()
        if self.t is not None:
            try:
                self.t.close()
            except Exception:
                pass

    def status_from_thread(self, text: str, target=None, error: bool = False):
        """Thread safe: show text in a label (target) or the status bar."""
        self._from_thread.emit(text, target, error)

    def _show_from_thread(self, text, target, error):
        if target is not None:
            target.setText(text)
        elif error:
            self.error.emit(text)
        else:
            self.status.emit(text)

    def _job_failed(self, label, msg):
        self.error.emit(f"{label}: {msg}" if label else msg)

    def call(self, fn, *args, done=None, error=None, label: str = "", progress: bool = False, on_progress=None,
             **kw) -> int | None:
        """Run fn(kb, *args) in the worker. Without a keyboard the call fails at once."""
        if self.kb is None:
            msg = tr("No keyboard connected")
            self.error.emit(msg)
            if error:
                error(msg)
            return None
        kb = self.kb

        def run(*a, **k):
            return fn(kb, *a, **k)

        def ok(res):
            if label:
                self.status.emit(tr("{what}: done").format(what=label))
            if done:
                done(res)

        return self.worker.submit(run, *args, on_done=ok, on_error=error, on_progress=on_progress,
                                  progress=progress, label=label, **kw)

    # ---------- connection ----------
    def connect_device(self):
        fake, backup = self.fake, self.backup

        def job():
            if fake:
                from ..fake import FakeTransport
                t = FakeTransport(backup=backup)
            else:
                from ..protocol import Transport
                t = Transport()
            kb = Keyboard(t)
            info = kb.identify()
            return t, kb, info

        def done(res):
            self.t, self.kb, self.info = res
            self.connected.emit(self.info)
            self.read_all()

        self.worker.submit(job, on_done=done, on_error=self.connection_failed.emit, label=tr("Connecting"))

    @property
    def connection_name(self) -> str:
        if self.kb is None:
            return tr("Not connected")
        return tr("Simulated keyboard") if self.fake else tr("USB")

    # ---------- reading ----------
    @staticmethod
    def _read_everything(kb: Keyboard, progress=None) -> dict:
        from ..sync import supports_light_sync
        rep = progress or (lambda f, t="": None)
        d: dict = {"info": kb.identify()}
        vers = {"usb": kb.firmware, "rf": d["info"]["rf"]}
        for name, cmd in (("screen", GET_OLED_VERSION), ("light", GET_MLED_VERSION)):
            r = kb.t.query([cmd])
            vers[name] = (r[2] << 8 | r[1]) if r and r[0] == cmd else 0
        d["versions"] = vers
        d["profile"] = kb.get_profile() or 0
        rep(0.05, tr("settings"))
        d["settings"] = DeviceSettings.read(kb)
        d["light"], d["side"] = kb.get_light(), kb.get_light(side=True)
        d["keymaps"] = {}
        for p in range(PROFILE_COUNT):
            for s in range(SUBS):
                rep(0.1 + 0.55 * (p * SUBS + s) / (PROFILE_COUNT * SUBS), tr("key maps"))
                d["keymaps"][(p, s)] = kb.get_key_matrix(p, s)
        rep(0.7, tr("Fn layers"))
        d["fn"] = {"win": kb.get_fn_matrix(0, "win"), "mac": kb.get_fn_matrix(0, "mac")}
        rep(0.8, tr("magnetic switches"))
        d["mags"] = magnet.read_all(kb)
        rep(0.95, tr("macro"))
        d["macro"] = kb.get_macro_raw(MACRO_SLOT)
        d["light_sync"] = supports_light_sync(kb)
        rep(1.0, "")
        return d

    def read_all(self, done=None):
        def ok(d):
            self.info, self.versions, self.profile = d["info"], d["versions"], d["profile"]
            self.settings = d["settings"]
            if d["light"]:
                self.light = d["light"]
            if d["side"]:
                self.side = d["side"]
            self.keymaps.update(d["keymaps"])
            self.fn = d["fn"]
            self.mags = d["mags"]
            self.macro_raw = d["macro"]
            self.light_sync = d["light_sync"]
            self.is_loaded = True
            for sig in (self.profile_changed,):
                sig.emit(self.profile)
            for sig in (self.keys_changed, self.fn_changed, self.mags_changed, self.settings_changed,
                        self.light_changed, self.macro_changed, self.loaded):
                sig.emit()
            if done:
                done()

        return self.call(self._read_everything, done=ok, label=tr("Read device configuration"), progress=True)

    # ---------- profiles ----------
    def switch_profile(self, n: int, done=None):
        def job(kb):
            kb.set_profile(n)
            subs = {(n, s): kb.get_key_matrix(n, s) for s in range(SUBS)}
            return subs, magnet.read_all(kb)

        def ok(res):
            subs, mags = res
            self.profile = n
            self.keymaps.update(subs)
            self.mags = mags
            self.profile_changed.emit(n)
            self.keys_changed.emit()
            self.mags_changed.emit()
            if done:
                done()

        return self.call(job, done=ok, label=tr("Profile {n}").format(n=n + 1))

    # ---------- key map ----------
    def action_at(self, pos: int, profile: int | None = None, sub: int = 0) -> K.KeyAction:
        m = self.keymaps[(self.profile if profile is None else profile, sub)]
        return K.decode(K.code_at(m, pos))

    def fn_action_at(self, system: str, pos: int) -> K.KeyAction:
        return K.decode(K.code_at(self.fn[system], pos))

    def remap(self, positions: list[int], action: K.KeyAction, done=None):
        prof = self.profile
        code = K.encode(action)
        positions = list(positions)

        def job(kb):
            for i, p in enumerate(positions):
                if not kb.set_key(prof, p, code, sub=0, save=True):
                    raise IOError(tr("the keyboard did not accept key {pos}").format(pos=p))
            return True

        def ok(_):
            m = self.keymaps[(prof, 0)]
            for p in positions:
                m[4 * p:4 * p + 4] = code
            self.keys_changed.emit()
            if done:
                done()

        return self.call(job, done=ok, label=tr("Remap {n} key(s)").format(n=len(positions)))

    def reset_keys(self, positions: list[int], done=None):
        """Default bytes on the normal layer; magnetic special modes go back to normal."""
        prof = self.profile
        positions = list(positions)
        mags = self.mags.copy()

        def job(kb):
            out = {}
            for p in positions:
                code = list(K.code_at(K.DEFAULT_MATRIX, p))
                kb.set_key(prof, p, code, sub=0, save=True)
                m = mags.get(p)
                if m is not None and m.mode != "normal":
                    if m.mode == "snap":
                        magnet.clear_snap_pair(kb, mags, p)
                    else:
                        magnet.clear_bindings(kb, prof, p)
                        new = replace(m, mode="normal", snap_partner=None)
                        magnet.write_key(kb, p, new, m)
                out[p] = code
            return out, {s: kb.get_key_matrix(prof, s) for s in range(SUBS)}

        def ok(res):
            _codes, subs = res
            self.keymaps.update(subs)
            self.mags = mags
            self.keys_changed.emit()
            self.mags_changed.emit()
            if done:
                done()

        return self.call(job, done=ok, label=tr("Reset {n} key(s)").format(n=len(positions)))

    def remap_fn(self, system: str, positions: list[int], action: K.KeyAction | None, done=None):
        """action None restores the default Fn code of each position."""
        default = K.DEFAULT_FN_WIN if system == "win" else K.DEFAULT_FN_MAC
        positions = list(positions)
        codes = {p: (K.encode(action) if action is not None else list(K.code_at(default, p))) for p in positions}

        def job(kb):
            for p, code in codes.items():
                if not kb.set_fn_key(0, p, code, system):
                    raise IOError(tr("the keyboard did not accept key {pos}").format(pos=p))
            return True

        def ok(_):
            m = self.fn[system]
            for p, code in codes.items():
                m[4 * p:4 * p + 4] = code
            self.fn_changed.emit()
            if done:
                done()

        label = tr("Fn layer: {n} key(s)").format(n=len(positions))
        return self.call(job, done=ok, label=label)

    # ---------- magnetism ----------
    def write_mags(self, new: dict[int, KeyMag], done=None):
        """Write changed keys: one write_key per key for a few keys, a bulk write for many."""
        old = self.mags
        merged = old.copy()
        merged.update({p: replace(m, dks_stages=list(m.dks_stages)) for p, m in new.items()})

        def job(kb):
            if len(new) > 6:
                if not magnet.write_all(kb, merged, old):
                    raise IOError(tr("magnetism write failed"))
            else:
                for p, m in new.items():
                    if not magnet.write_key(kb, p, m, old.get(p)):
                        raise IOError(tr("magnetism write failed"))
            return True

        def ok(_):
            self.mags = merged
            self.mags_changed.emit()
            if done:
                done()

        return self.call(job, done=ok, label=tr("Magnetic switches: {n} key(s)").format(n=len(new)))

    def set_binding_mode(self, pos: int, mag: KeyMag, bindings: list[list[int] | None], done=None):
        """DKS / MT / TGL: write the sub-profile bindings, then the key's magnetism."""
        prof = self.profile
        mags = self.mags.copy()
        old = mags.get(pos)

        def job(kb):
            if old is not None and old.mode == "snap":
                magnet.clear_snap_pair(kb, mags, pos)
            if mag.mode == "dks":
                ok = magnet.set_dks_bindings(kb, prof, pos, bindings)
            elif mag.mode == "mt":
                ok = magnet.set_mt_bindings(kb, prof, pos, bindings[0], bindings[1])
            else:
                ok = magnet.set_tgl_binding(kb, prof, pos, bindings[0])
            if not ok or not magnet.write_key(kb, pos, mag, mags.get(pos)):
                raise IOError(tr("magnetism write failed"))
            return {s: kb.get_key_matrix(prof, s) for s in range(SUBS)}

        def ok(subs):
            self.keymaps.update(subs)
            mags[pos] = mag
            self.mags = mags
            self.keys_changed.emit()
            self.mags_changed.emit()
            if done:
                done()

        return self.call(job, done=ok, label=tr("Advanced key"))

    def clear_mode(self, pos: int, done=None):
        prof = self.profile
        mags = self.mags.copy()

        def job(kb):
            m = mags[pos]
            if m.mode == "snap":
                magnet.clear_snap_pair(kb, mags, pos)
            elif m.mode != "normal":
                magnet.clear_bindings(kb, prof, pos)
                new = replace(m, mode="normal", snap_partner=None)
                magnet.write_key(kb, pos, new, m)
                mags[pos] = new
            return {s: kb.get_key_matrix(prof, s) for s in range(SUBS)}

        def ok(subs):
            self.keymaps.update(subs)
            self.mags = mags
            self.keys_changed.emit()
            self.mags_changed.emit()
            if done:
                done()

        return self.call(job, done=ok, label=tr("Back to a normal key"))

    def snap_pair(self, a: int, b: int, done=None):
        prof = self.profile
        mags = self.mags.copy()

        def job(kb):
            if not magnet.set_snap_pair(kb, mags, a, b, layer=prof):
                raise IOError(tr("magnetism write failed"))
            return {s: kb.get_key_matrix(prof, s) for s in range(SUBS)}

        def ok(subs):
            self.keymaps.update(subs)
            self.mags = mags
            self.mags_changed.emit()
            self.keys_changed.emit()
            if done:
                done()

        return self.call(job, done=ok, label=tr("Snap pair"))

    # ---------- settings, light ----------
    def write_settings(self, new: DeviceSettings, done=None):
        old = self.settings

        def job(kb):
            if not new.write(kb, old):
                raise IOError(tr("settings write failed"))
            return DeviceSettings.read(kb)

        def ok(s):
            self.settings = s
            self.settings_changed.emit()
            if done:
                done()

        return self.call(job, done=ok, label=tr("Settings"))

    def set_light(self, light: Light, side: bool = False, done=None):
        def job(kb):
            if not kb.set_light(light, side=side):
                raise IOError(tr("light write failed"))
            return True

        def ok(_):
            if side:
                self.side = light
            else:
                self.light = light
            self.light_changed.emit()
            if done:
                done()

        return self.call(job, done=ok, label=tr("Side light") if side else tr("Light"))

    def factory_reset(self, done=None):
        from ..settings import factory_reset

        def job(kb):
            if not factory_reset(kb):
                raise IOError(tr("factory reset not accepted"))
            return True

        def ok(_):
            self.read_all(done=done)

        return self.call(job, done=ok, label=tr("Restore factory settings"))

    # ---------- helpers for pages ----------
    def settings_copy(self) -> DeviceSettings:
        return dataclasses.replace(self.settings)

    def event_source(self):
        """Input reports of the travel stream (a second HID interface on real hardware)."""
        if self.fake:
            from ..fake import FakeEventSource
            return FakeEventSource(self.t, self.kb.step() if self.kb else 200)
        return magnet.open_event_interface()

    def input_reader(self):
        if self.fake:
            from ..fake import fake_input_reader
            return fake_input_reader(self.t)
        return None
