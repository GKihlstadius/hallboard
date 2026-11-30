"""Keyboard settings: custom keys, magnetic switches, advanced keys (DKS, MT, TGL, Snap), other settings."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout,
                               QLabel, QPushButton, QRadioButton, QScrollArea, QSpinBox, QStackedWidget, QTabWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ... import keys as K
from ... import magnet
from ...i18n import tr
from ...magnet import KeyMag, pack_stages, unpack_stages
from ...protocol import REPORT_RATES
from ..dialogs import CalibrationDialog, LiveTravelDialog
from ..keyboard import ALL_POSITIONS, KNOB_SET, KeyboardView
from ..picker import BindingDialog, KeyPicker, action_label, short_label
from ..widgets import ValueSlider, banner, button, muted

POS_LABEL = {k.pos: k.label for k in K.LAYOUT}
MAG_POSITIONS = set(magnet.KEY_POSITIONS) & set(POS_LABEL)
MODE_NAMES = {"normal": "Normal", "dks": "DKS", "mt": "MT", "tgl_hold": "TGL", "tgl_dots": "TGL", "snap": "Snap"}
STAGES = ("Nothing", "Tap", "Hold to next stage", "Hold past next stage")


def key_name(pos: int) -> str:
    return POS_LABEL.get(pos, str(pos))


def default_action(pos: int) -> K.KeyAction:
    return K.decode(K.code_at(K.DEFAULT_MATRIX, pos))


# ------------------------------------------------------------------------------------------------------
class CustomKeysTab(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page = page
        lay = QVBoxLayout(self)
        self.info = QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        self.picker = KeyPicker()
        self.picker.applied.connect(self.apply)
        lay.addWidget(self.picker, 1)

    def selection_changed(self, sel):
        s = self.page.session
        if not sel:
            self.info.setText(tr("Click a key on the keyboard above (Ctrl+click or drag to select several)."))
        elif len(sel) == 1:
            a = s.action_at(sel[0])
            self.info.setText(tr("{key} now does: {action}").format(key=key_name(sel[0]), action=action_label(a)))
        else:
            self.info.setText(tr("{n} keys selected").format(n=len(sel)))

    def apply(self, action):
        sel = self.page.selected_keys()
        if not sel:
            self.page.session.error.emit(tr("Select one or more keys first"))
            return
        if isinstance(action, K.Macro) and action.mode == K.MacroMode.HOLD and set(sel) & KNOB_SET:
            self.page.session.error.emit(tr("'While held' cannot be used on the knob"))
            return
        self.page.session.remap(sel, action)


# ------------------------------------------------------------------------------------------------------
class MagnetTab(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page = page
        lim = magnet.LIMITS
        outer = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel(tr("Apply to")))
        self.scope_sel = QRadioButton(tr("Selected keys"))
        self.scope_all = QRadioButton(tr("All keys"))
        self.scope_sel.setChecked(True)
        top.addWidget(self.scope_sel)
        top.addWidget(self.scope_all)
        self.sel_info = muted("")
        top.addWidget(self.sel_info)
        top.addStretch(1)
        top.addWidget(button(tr("Live travel test"), page.open_live_travel))
        self.apply_btn = button(tr("Apply"), self.apply, "primary")
        top.addWidget(self.apply_btn)
        outer.addLayout(top)
        lay = QHBoxLayout()
        outer.addLayout(lay, 1)

        travel = QGroupBox(tr("Travel"))
        f = QVBoxLayout(travel)
        self.act = ValueSlider(lim["actuation"]["min"], lim["actuation"]["max"], 0.01, 2, " mm")
        f.addWidget(QLabel(tr("Actuation point")))
        f.addWidget(self.act)
        self.sep_release = QCheckBox(tr("Separate release point"))
        self.sep_release.toggled.connect(self._sep_toggled)
        f.addWidget(self.sep_release)
        self.rel = ValueSlider(lim["release"]["min"], lim["release"]["max"], 0.01, 2, " mm")
        f.addWidget(self.rel)
        self.act.valueChanged.connect(self._act_changed)
        f.addStretch(1)
        lay.addWidget(travel, 1)

        rt = QGroupBox(tr("Rapid trigger"))
        f2 = QVBoxLayout(rt)
        self.rt_on = QCheckBox(tr("Rapid trigger on"))
        self.rt_on.toggled.connect(self._rt_toggled)
        f2.addWidget(self.rt_on)
        self.rt_press = ValueSlider(0.01, lim["rt_press"]["max"], 0.01, 2, " mm")
        self.rt_rel = ValueSlider(0.01, lim["rt_release"]["max"], 0.01, 2, " mm")
        f2.addWidget(QLabel(tr("Press sensitivity")))
        f2.addWidget(self.rt_press)
        f2.addWidget(QLabel(tr("Release sensitivity")))
        f2.addWidget(self.rt_rel)
        f2.addStretch(1)
        lay.addWidget(rt, 1)

        dz = QGroupBox(tr("Dead zones and switch"))
        f3 = QVBoxLayout(dz)
        self.bdz = ValueSlider(0.0, lim["bottom_dz"]["max"], 0.01, 2, " mm")
        self.tdz = ValueSlider(0.0, lim["top_dz"]["max"], 0.01, 2, " mm")
        self.bdz.setToolTip(tr("How far from the bottom the key counts as released."))
        self.tdz.setToolTip(tr("Travel ignored at the start of the press."))
        f3.addWidget(QLabel(tr("Bottom dead zone")))
        f3.addWidget(self.bdz)
        f3.addWidget(QLabel(tr("Top dead zone")))
        f3.addWidget(self.tdz)
        self.switch = QComboBox()
        for code, name in {**magnet.SWITCH_TYPES, **magnet.SWITCH_TYPE_FALLBACK}.items():
            self.switch.addItem(tr(name), code)
        f3.addWidget(QLabel(tr("Switch type")))
        f3.addWidget(self.switch)
        f3.addStretch(1)
        lay.addWidget(dz, 1)
        self._rt_toggled(False)
        self._sep_toggled(False)

    def _sep_toggled(self, on):
        self.rel.setEnabled(on)
        if not on:
            self.rel.setValue(self.act.value())

    def _act_changed(self, v):
        if not self.sep_release.isChecked():
            self.rel.setValue(v)

    def _rt_toggled(self, on):
        self.rt_press.setEnabled(on)
        self.rt_rel.setEnabled(on)

    def load(self, m: KeyMag | None):
        if m is None:
            return
        self.act.setValue(m.actuation or 2.0)
        sep = abs((m.release or 0) - (m.actuation or 0)) > 0.004
        self.sep_release.setChecked(sep)
        self.rel.setValue(m.release or m.actuation or 2.0)
        self.rt_on.setChecked(m.rt)
        self.rt_press.setValue(m.rt_press or 0.2)
        self.rt_rel.setValue(m.rt_release or 0.2)
        self.bdz.setValue(m.bottom_dz)
        self.tdz.setEnabled(m.top_dz is not None)
        self.tdz.setValue(m.top_dz or 0.0)
        i = self.switch.findData(m.switch_type)
        self.switch.setCurrentIndex(i if i >= 0 else self.switch.count() - 1)

    def selection_changed(self, sel):
        s = self.page.session
        keys = [p for p in sel if p in MAG_POSITIONS]
        self.sel_info.setText(tr("Selected keys: {n}").format(n=len(keys)))
        if keys and keys[0] in s.mags:
            self.load(s.mags[keys[0]])

    def targets(self) -> list[int]:
        s = self.page.session
        if self.scope_all.isChecked():
            return sorted(p for p in s.mags if p in MAG_POSITIONS)
        return [p for p in self.page.selected_keys() if p in MAG_POSITIONS and p in s.mags]

    def apply(self):
        s = self.page.session
        targets = self.targets()
        if not targets:
            s.error.emit(tr("Select one or more keys first (the knob has no magnetic switch)"))
            return
        new = {}
        for p in targets:
            m = s.mags[p]
            new[p] = replace(m, actuation=self.act.value(), release=self.rel.value(), rt=self.rt_on.isChecked(),
                             rt_press=self.rt_press.value() if self.rt_on.isChecked() else m.rt_press or 0.2,
                             rt_release=self.rt_rel.value() if self.rt_on.isChecked() else m.rt_release or 0.2,
                             bottom_dz=self.bdz.value(),
                             top_dz=self.tdz.value() if m.top_dz is not None else None,
                             switch_type=self.switch.currentData(), dks_stages=list(m.dks_stages))
            if self.rel.value() > magnet.LIMITS["max_travel"]["max"] - self.bdz.value() + 1e-9:
                s.error.emit(tr("The release point must be above the bottom dead zone"))
                return
        s.write_mags(new)


# ------------------------------------------------------------------------------------------------------
class BindingButton(QPushButton):
    def __init__(self, title: str):
        super().__init__(tr("Choose..."))
        self.title = title
        self.action: K.KeyAction | None = None
        self.clicked.connect(self._choose)

    def set_action(self, a: K.KeyAction | None):
        self.action = None if a is None or isinstance(a, K.Disabled) else a
        self.setText(action_label(self.action) if self.action else tr("Choose..."))

    def _choose(self):
        d = BindingDialog(self.title, self.action, self)
        if d.exec():
            self.set_action(d.result_action)

    def raw(self) -> list[int] | None:
        return K.encode(self.action) if self.action else None


class AdvancedTab(QWidget):
    MODES = ("dks", "mt", "tgl", "snap")

    def __init__(self, page):
        super().__init__()
        self.page = page
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.mode_group = QButtonGroup(self)
        for i, (mid, text) in enumerate((("dks", tr("DKS (dynamic keystroke)")), ("mt", tr("MT (hold / tap)")),
                                         ("tgl", tr("TGL (toggle)")), ("snap", tr("Snap (SOCD)")))):
            b = QPushButton(text)
            b.setCheckable(True)
            self.mode_group.addButton(b, i)
            top.addWidget(b)
        self.mode_group.buttons()[0].setChecked(True)
        top.addStretch(1)
        self.key_info = QLabel()
        top.addWidget(self.key_info)
        lay.addLayout(top)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.mode_group.idClicked.connect(self.stack.setCurrentIndex)
        self.stack.addWidget(self._dks_page())
        self.stack.addWidget(self._mt_page())
        self.stack.addWidget(self._tgl_page())
        self.stack.addWidget(self._snap_page())
        row = QHBoxLayout()
        row.addWidget(muted(tr("Advanced keys work on one key at a time. Click a key on the keyboard above.")), 1)
        self.normal_btn = button(tr("Back to a normal key"), self.to_normal)
        self.apply_btn = button(tr("Apply to the selected key"), self.apply, "primary")
        row.addWidget(self.normal_btn)
        row.addWidget(self.apply_btn)
        lay.addLayout(row)

    # ---- pages ----
    def _dks_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        f = QFormLayout()
        self.dks_travel = ValueSlider(0.5, 2.5, 0.01, 2, " mm")
        self.dks_travel.setValue(0.7)
        f.addRow(tr("Trigger point"), self.dks_travel)
        lay.addLayout(f)
        g = QGridLayout()
        heads = (tr("Binding"), tr("Pressed past the trigger point"), tr("Bottom (3.2 mm)"),
                 tr("Released from the bottom"), tr("Released past the trigger point"))
        for c, h in enumerate(heads):
            lab = QLabel(h)
            lab.setObjectName("muted")
            lab.setWordWrap(True)
            g.addWidget(lab, 0, c)
        self.dks_bind: list[BindingButton] = []
        self.dks_stage: list[list[QComboBox]] = []
        for r in range(4):
            b = BindingButton(tr("DKS binding {n}").format(n=r + 1))
            self.dks_bind.append(b)
            g.addWidget(b, r + 1, 0)
            combos = []
            for s in range(4):
                cb = QComboBox()
                for v, name in enumerate(STAGES if s < 3 else STAGES[:2]):
                    cb.addItem(tr(name), v)
                g.addWidget(cb, r + 1, s + 1)
                combos.append(cb)
            self.dks_stage.append(combos)
        lay.addLayout(g)
        lay.addWidget(muted(tr("Each binding row can fire at four points of one key press. 'Hold to next stage' "
                               "keeps the binding pressed until the next point.")))
        lay.addStretch(1)
        return w

    def _mt_page(self):
        w = QWidget()
        f = QFormLayout(w)
        self.mt_hold = BindingButton(tr("Hold action"))
        self.mt_tap = BindingButton(tr("Tap action"))
        self.mt_time = QSpinBox()
        self.mt_time.setRange(10, 1000)
        self.mt_time.setSingleStep(10)
        self.mt_time.setValue(200)
        self.mt_time.setSuffix(" ms")
        f.addRow(tr("When held"), self.mt_hold)
        f.addRow(tr("When tapped"), self.mt_tap)
        f.addRow(tr("Hold time"), self.mt_time)
        f.addRow(muted(tr("Shorter than the hold time sends the tap action, longer sends the hold action. "
                          "Stored in steps of 10 ms.")))
        return w

    def _tgl_page(self):
        w = QWidget()
        f = QFormLayout(w)
        self.tgl_hold = QRadioButton(tr("Long press (latched key stays held)"))
        self.tgl_dots = QRadioButton(tr("Rapid fire (latched key repeats)"))
        self.tgl_hold.setChecked(True)
        f.addRow(tr("Variant"), self.tgl_hold)
        f.addRow("", self.tgl_dots)
        self.tgl_bind = BindingButton(tr("TGL binding"))
        f.addRow(tr("Binding"), self.tgl_bind)
        f.addRow(muted(tr("A tap switches continuous triggering on or off, holding works like a normal key.")))
        return w

    def _snap_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        f = QFormLayout()
        self.snap_other = QComboBox()
        for p in sorted(MAG_POSITIONS, key=lambda p: (next(k.y for k in K.LAYOUT if k.pos == p),
                                                     next(k.x for k in K.LAYOUT if k.pos == p))):
            self.snap_other.addItem(key_name(p), p)
        f.addRow(tr("Pair the selected key with"), self.snap_other)
        lay.addLayout(f)
        lay.addWidget(muted(tr("When both keys of a pair are held, only the one pressed last counts (for "
                               "example A and D in games). A key can be in one pair only.")))
        self.pairs = QTableWidget(0, 3)
        self.pairs.setHorizontalHeaderLabels([tr("Key 1"), tr("Key 2"), ""])
        self.pairs.horizontalHeader().setStretchLastSection(True)
        self.pairs.verticalHeader().setVisible(False)
        lay.addWidget(self.pairs, 1)
        return w

    # ---- state ----
    def refresh(self):
        s = self.page.session
        seen, rows = set(), []
        for p, m in sorted(s.mags.items()):
            if m.mode == "snap" and m.snap_partner is not None and p not in seen:
                seen |= {p, m.snap_partner}
                rows.append((p, m.snap_partner))
        self.pairs.setRowCount(len(rows))
        for i, (a, b) in enumerate(rows):
            self.pairs.setItem(i, 0, QTableWidgetItem(key_name(a)))
            self.pairs.setItem(i, 1, QTableWidgetItem(key_name(b)))
            btn = button(tr("Remove"), lambda _=False, a=a: s.clear_mode(a))
            self.pairs.setCellWidget(i, 2, btn)

    def selection_changed(self, sel):
        s = self.page.session
        p = sel[0] if sel else None
        if p is None or p not in s.mags:
            self.key_info.setText(tr("No key selected"))
            self.apply_btn.setEnabled(False)
            self.normal_btn.setEnabled(False)
            return
        m = s.mags[p]
        self.apply_btn.setEnabled(True)
        self.normal_btn.setEnabled(m.mode != "normal")
        self.key_info.setText(tr("{key}: {mode}").format(key=key_name(p), mode=tr(MODE_NAMES[m.mode])))
        idx = {"dks": 0, "mt": 1, "tgl_hold": 2, "tgl_dots": 2, "snap": 3}.get(m.mode)
        if idx is not None:
            self.mode_group.button(idx).setChecked(True)
            self.stack.setCurrentIndex(idx)
        subs = [s.action_at(p, sub=r) for r in range(4)]
        if m.mode == "dks":
            self.dks_travel.setValue(m.dks_travel or 0.7)
            for r in range(4):
                self.dks_bind[r].set_action(subs[r])
                for st, v in enumerate(unpack_stages(m.dks_stages[r])):
                    self.dks_stage[r][st].setCurrentIndex(min(v, self.dks_stage[r][st].count() - 1))
        else:
            for r in range(4):
                self.dks_bind[r].set_action(None)
                for cb in self.dks_stage[r]:
                    cb.setCurrentIndex(0)
            self.dks_bind[0].set_action(s.action_at(p))
            self.dks_stage[0][0].setCurrentIndex(1)
        if m.mode == "mt":
            self.mt_hold.set_action(subs[0])
            self.mt_tap.set_action(subs[1])
            self.mt_time.setValue(m.mt_ms or 200)
        else:
            self.mt_hold.set_action(None)
            self.mt_tap.set_action(s.action_at(p))
        if m.mode in ("tgl_hold", "tgl_dots"):
            (self.tgl_hold if m.mode == "tgl_hold" else self.tgl_dots).setChecked(True)
            self.tgl_bind.set_action(subs[0])
        else:
            self.tgl_bind.set_action(s.action_at(p))
        if m.mode == "snap" and m.snap_partner is not None:
            i = self.snap_other.findData(m.snap_partner)
            if i >= 0:
                self.snap_other.setCurrentIndex(i)

    def to_normal(self):
        sel = self.page.selected_keys()
        if sel:
            self.page.session.clear_mode(sel[0])

    def apply(self):
        s = self.page.session
        sel = self.page.selected_keys()
        if not sel or sel[0] not in s.mags:
            s.error.emit(tr("Select a key first"))
            return
        p = sel[0]
        m = s.mags[p]
        mode = self.MODES[self.mode_group.checkedId()]
        if mode == "dks":
            stages = []
            for r in range(4):
                vals = [cb.currentData() for cb in self.dks_stage[r]]
                stages.append(pack_stages(vals))
            new = replace(m, mode="dks", snap_partner=None, dks_travel=self.dks_travel.value(), dks_stages=stages)
            s.set_binding_mode(p, new, [b.raw() for b in self.dks_bind])
        elif mode == "mt":
            if not self.mt_hold.action or not self.mt_tap.action:
                s.error.emit(tr("Choose both a hold and a tap action"))
                return
            new = replace(m, mode="mt", snap_partner=None, mt_ms=self.mt_time.value(), dks_stages=list(m.dks_stages))
            s.set_binding_mode(p, new, [self.mt_hold.raw(), self.mt_tap.raw()])
        elif mode == "tgl":
            if not self.tgl_bind.action:
                s.error.emit(tr("Choose a binding"))
                return
            variant = "tgl_hold" if self.tgl_hold.isChecked() else "tgl_dots"
            new = replace(m, mode=variant, snap_partner=None, dks_stages=list(m.dks_stages))
            s.set_binding_mode(p, new, [self.tgl_bind.raw()])
        else:
            other = self.snap_other.currentData()
            if other == p:
                s.error.emit(tr("A snap pair needs two different keys"))
                return
            for k in (p, other):
                mk = s.mags.get(k)
                if mk and mk.mode == "snap" and mk.snap_partner not in (p, other):
                    s.error.emit(tr("{key} is already in a pair, remove that pair first").format(key=key_name(k)))
                    return
            s.snap_pair(p, other)


# ------------------------------------------------------------------------------------------------------
class OtherTab(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page = page
        lay = QHBoxLayout(self)
        g1 = QGroupBox(tr("Keyboard"))
        f = QFormLayout(g1)
        self.os_win = QRadioButton(tr("Windows"))
        self.os_mac = QRadioButton(tr("Mac"))
        osrow = QHBoxLayout()
        osrow.addWidget(self.os_win)
        osrow.addWidget(self.os_mac)
        osrow.addStretch(1)
        f.addRow(tr("System mode"), osrow)
        self.auto_os = QCheckBox(tr("Detect the system automatically"))
        f.addRow("", self.auto_os)
        self.rate = QComboBox()
        for hz in REPORT_RATES:
            self.rate.addItem(f"{hz} Hz", hz)
        f.addRow(tr("Report rate"), self.rate)
        self.anti = QCheckBox(tr("Anti-mistouch"))
        f.addRow("", self.anti)
        self.rt_stab = QComboBox()
        for v in (0, 25, 50, 75, 100):
            self.rt_stab.addItem(tr("Off") if v == 0 else f"{v} %", v)
        f.addRow(tr("Rapid trigger stability"), self.rt_stab)
        self.wasd = QCheckBox(tr("Swap WASD and the arrow keys"))
        f.addRow("", self.wasd)
        lay.addWidget(g1, 1)
        g2 = QGroupBox(tr("Sleep (wireless)"))
        f2 = QFormLayout(g2)
        self.sleep_bt = self._minutes()
        self.sleep_rf = self._minutes()
        self.deep_bt = self._minutes(1)
        self.deep_rf = self._minutes()
        f2.addRow(tr("Bluetooth: light off after"), self.sleep_bt)
        f2.addRow(tr("2.4 GHz: light off after"), self.sleep_rf)
        f2.addRow(tr("Bluetooth: deep sleep after"), self.deep_bt)
        f2.addRow(tr("2.4 GHz: deep sleep after"), self.deep_rf)
        f2.addRow(muted(tr("0 means never. The keyboard stores seconds; Hallboard shows whole minutes.")))
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button(tr("Undo changes"), self.load))
        row.addWidget(button(tr("Apply"), self.apply, "primary"))
        f2.addRow(row)
        lay.addWidget(g2, 1)

    @staticmethod
    def _minutes(lo=0):
        sp = QSpinBox()
        sp.setRange(lo, 1092)
        sp.setSuffix(" min")
        return sp

    def load(self):
        st = self.page.session.settings
        (self.os_mac if st.system == "mac" else self.os_win).setChecked(True)
        self.auto_os.setChecked(st.auto_os)
        i = self.rate.findData(st.report_rate)
        self.rate.setCurrentIndex(max(0, i))
        self.anti.setChecked(st.anti_mistouch)
        self.rt_stab.setCurrentIndex(max(0, self.rt_stab.findData(st.rt_stab)))
        self.wasd.setChecked(st.wasd_swap)
        self.sleep_bt.setValue(round(st.sleep_bt / 60))
        self.sleep_rf.setValue(round(st.sleep_rf / 60))
        self.deep_bt.setValue(max(1, round(st.deep_sleep_bt / 60)))
        self.deep_rf.setValue(round(st.deep_sleep_rf / 60))

    def apply(self):
        s = self.page.session
        st = s.settings_copy()
        st.system = "mac" if self.os_mac.isChecked() else "win"
        st.auto_os = self.auto_os.isChecked()
        st.report_rate = self.rate.currentData()
        st.anti_mistouch = self.anti.isChecked()
        st.rt_stab = self.rt_stab.currentData()
        st.wasd_swap = self.wasd.isChecked()

        def sec(spin, old):
            return old if round(old / 60) == spin.value() else spin.value() * 60

        st.sleep_bt = min(64800, sec(self.sleep_bt, st.sleep_bt))
        st.sleep_rf = min(64800, sec(self.sleep_rf, st.sleep_rf))
        st.deep_sleep_bt = min(64800, max(10, sec(self.deep_bt, st.deep_sleep_bt)))
        st.deep_sleep_rf = min(65535, sec(self.deep_rf, st.deep_sleep_rf))
        errs = st.validate()
        if errs:
            s.error.emit("; ".join(errs))
            return
        s.write_settings(st)


# ------------------------------------------------------------------------------------------------------
class KeyboardPage(QWidget):
    TABS = ("keys", "magnet", "advanced", "other")

    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        top = QHBoxLayout()
        self.kbd = KeyboardView()
        self.kbd.selection_changed.connect(self._selection_changed)
        top.addWidget(self.kbd, 1)
        side = QVBoxLayout()
        self.legend = QLabel()
        self.legend.setWordWrap(True)
        self.legend.setTextFormat(Qt.RichText)
        side.addWidget(self.legend)
        side.addStretch(1)
        side.addWidget(button(tr("Select all"), self.kbd.select_all))
        side.addWidget(button(tr("Clear selection"), self.kbd.clear_selection))
        self.reset_btn = button(tr("Reset selected keys"), self.reset_keys,
                                tip=tr("Give the selected keys their factory function back"))
        side.addWidget(self.reset_btn)
        side.addWidget(button(tr("Travel calibration"), self.open_calibration, "primary"))
        sidew = QWidget()
        sidew.setLayout(side)
        sidew.setFixedWidth(200)
        top.addWidget(sidew)
        lay.addLayout(top, 4)
        self.tabs = QTabWidget()
        self.keys_tab = CustomKeysTab(self)
        self.magnet_tab = MagnetTab(self)
        self.adv_tab = AdvancedTab(self)
        self.other_tab = OtherTab(self)
        self.tabs.addTab(self.keys_tab, tr("Custom keys"))
        self.tabs.addTab(self.magnet_tab, tr("Magnetic switches"))
        self.tabs.addTab(self.adv_tab, tr("Advanced keys"))
        self.tabs.addTab(self.other_tab, tr("Other settings"))
        self.tabs.currentChanged.connect(self._tab_changed)
        lay.addWidget(self.tabs, 5)
        for sig in (session.keys_changed, session.mags_changed, session.profile_changed):
            sig.connect(self.refresh)
        session.settings_changed.connect(self.other_tab.load)
        self._tab_changed(0)

    def selected_keys(self) -> list[int]:
        return list(self.kbd.selection)

    def _selection_changed(self, sel):
        tab = self.TABS[self.tabs.currentIndex()]
        {"keys": self.keys_tab, "magnet": self.magnet_tab, "advanced": self.adv_tab}.get(
            tab, self.keys_tab).selection_changed(sel)

    def _tab_changed(self, i):
        tab = self.TABS[i]
        self.kbd.multi = tab != "advanced"
        self.kbd.show_knob = tab == "keys" or tab == "other"
        if tab in ("magnet", "advanced"):
            self.kbd.enabled_positions = set(MAG_POSITIONS)
        else:
            self.kbd.enabled_positions = set(ALL_POSITIONS)
        sel = [p for p in self.kbd.selection if p in self.kbd.enabled_positions]
        if tab == "advanced":
            sel = sel[:1]
        self.kbd.set_selection(sel, emit=False)
        self.reset_btn.setVisible(tab == "keys")
        self.refresh()
        self._selection_changed(self.kbd.selection)

    def refresh(self, *_):
        s = self.session
        tab = self.TABS[self.tabs.currentIndex()]
        kb = self.kbd
        kb.labels.clear()
        kb.sublabels.clear()
        kb.badges.clear()
        kb.marks.clear()
        t = lambda key: tr(key)
        if tab in ("keys", "other"):
            for k in K.LAYOUT:
                a = s.action_at(k.pos)
                if a.code() != default_action(k.pos).code():
                    if isinstance(a, K.Disabled):
                        kb.marks[k.pos] = "disabled"
                        kb.sublabels[k.pos] = t("off")
                    else:
                        kb.marks[k.pos] = "modified"
                        kb.sublabels[k.pos] = short_label(a)
            self.legend.setText(self._legend([("modified", t("Changed key")), ("disabled", t("Disabled key"))]))
        elif tab == "magnet":
            for p, m in s.mags.items():
                kb.badges[p] = f"{m.actuation:.2f}" if m.mode in ("normal", "snap") else ""
                if m.rt:
                    kb.sublabels[p] = "RT"
                    kb.marks[p] = "modified"
                if m.mode != "normal":
                    kb.marks[p] = "special"
                    kb.sublabels[p] = (kb.sublabels.get(p, "") + " " + MODE_NAMES[m.mode]).strip()
            self.legend.setText(self._legend([("modified", t("Rapid trigger on")), ("special", t("Advanced key"))])
                                + "<br>" + t("The small number is the actuation point in mm."))
        elif tab == "advanced":
            for p, m in s.mags.items():
                if m.mode != "normal":
                    kb.marks[p] = "special"
                    kb.sublabels[p] = MODE_NAMES[m.mode]
            self.adv_tab.refresh()
            self.legend.setText(self._legend([("special", t("Advanced key"))]))
        kb.update()
        self._selection_changed(kb.selection)

    def _legend(self, items) -> str:
        from .. import theme
        c = theme.colors()
        col = {"modified": c["accent"], "disabled": c["disabled_key"], "special": c["ok"]}
        rows = [f"<span style='color:{col[k]}; font-size:14pt'>&#9632;</span> {text}" for k, text in items]
        return "<b>" + tr("Profile {n}").format(n=self.session.profile + 1) + "</b><br>" + "<br>".join(rows)

    def reset_keys(self):
        sel = self.selected_keys()
        if not sel:
            self.session.error.emit(tr("Select one or more keys first"))
            return
        self.session.reset_keys(sel)

    def open_calibration(self):
        d = CalibrationDialog(self.session, self)
        self.last_dialog = d
        d.exec()

    def open_live_travel(self):
        d = LiveTravelDialog(self.session, self)
        self.last_dialog = d
        d.exec()

    def select_tab(self, name: str):
        self.tabs.setCurrentIndex(self.TABS.index(name))
