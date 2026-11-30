"""The key picker: combo keys (up to 3), macro, functions, mouse, disable. Same choices as keys.PICKER."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel,
                               QListWidget, QPushButton, QRadioButton, QScrollArea, QStackedWidget, QVBoxLayout,
                               QWidget)

from .. import keys as K
from ..i18n import tr
from .widgets import muted

COLS = 12
TITLES = {"combo": "Combo keys", "macro": "Macro", "functions": "Functions", "mouse": "Mouse",
          "disable": "Disable key"}


def _grid_buttons(entries, on_click, checkable=True, cols=COLS) -> tuple[QWidget, list[QPushButton]]:
    w = QWidget()
    g = QGridLayout(w)
    g.setContentsMargins(0, 0, 0, 0)
    g.setSpacing(4)
    buttons = []
    for i, e in enumerate(entries):
        b = QPushButton(tr(e.label))
        b.setObjectName("chip")
        b.setCheckable(checkable)
        b.setToolTip(tr(e.label))
        b.clicked.connect(lambda _=False, e=e, b=b: on_click(e, b))
        g.addWidget(b, i // cols, i % cols)
        buttons.append(b)
    for c in range(cols):
        g.setColumnStretch(c, 1)
    return w, buttons


class KeyPicker(QWidget):
    """Emits applied(action) when the Apply button is pressed."""
    applied = Signal(object)
    changed = Signal(object)

    def __init__(self, categories=("combo", "macro", "functions", "mouse", "disable"), fn_layer: bool = False,
                 apply_text: str | None = None, show_apply: bool = True, parent=None):
        super().__init__(parent)
        self.fn_layer = fn_layer
        self.combo: list[K.PickerEntry] = []
        self.combo_buttons: dict[str, QPushButton] = {}
        self.single_buttons: list[QPushButton] = []
        self.action: K.KeyAction | None = None
        cats = {c.id: c for c in K.PICKER}

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.cat_list = QListWidget()
        self.cat_list.setObjectName("categories")
        self.cat_list.setFixedWidth(150)
        self.stack = QStackedWidget()
        root.addWidget(self.cat_list)
        right = QVBoxLayout()
        root.addLayout(right, 1)
        right.addWidget(self.stack, 1)
        self.cat_ids: list[str] = []

        for cid in categories:
            title = TITLES[cid]
            if cid == "disable" and fn_layer:
                title = "Clear function"
            self.cat_list.addItem(tr(title))
            self.cat_ids.append(cid)
            self.stack.addWidget(self._page(cid, cats))
        self.cat_list.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.cat_list.setCurrentRow(0)

        bottom = QHBoxLayout()
        self.sel_label = QLabel()
        self.sel_label.setWordWrap(True)
        bottom.addWidget(self.sel_label, 1)
        self.clear_btn = QPushButton(tr("Clear choice"))
        self.clear_btn.clicked.connect(self.clear)
        bottom.addWidget(self.clear_btn)
        self.apply_btn = QPushButton(apply_text or tr("Apply to selected keys"))
        self.apply_btn.setObjectName("primary")
        self.apply_btn.clicked.connect(self._apply)
        self.apply_btn.setVisible(show_apply)
        bottom.addWidget(self.apply_btn)
        right.addLayout(bottom)
        self._update_label()

    # ---------- pages ----------
    def _page(self, cid, cats) -> QWidget:
        if cid == "combo":
            inner = QWidget()
            lay = QVBoxLayout(inner)
            lay.setContentsMargins(0, 0, 6, 0)
            lay.addWidget(muted(tr("Choose up to 3 keys; they are pressed together in the order you pick them.")))
            for sub in ("combo_basic", "combo_extended"):
                c = cats[sub]
                t = QLabel(tr(c.title))
                t.setStyleSheet("font-weight: 600; margin-top: 6px;")
                lay.addWidget(t)
                w, btns = _grid_buttons(c.entries, self._combo_clicked, cols=COLS if sub == "combo_basic" else 10)
                for e, b in zip(c.entries, btns):
                    self.combo_buttons[e.id] = b
                lay.addWidget(w)
            lay.addStretch(1)
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setWidget(inner)
            return sc
        if cid == "macro":
            w = QWidget()
            lay = QVBoxLayout(w)
            lay.addWidget(muted(tr("Bind the macro from the Macro editor page. This firmware keeps only one "
                                   "macro, so every macro key plays the same macro.")))
            self.macro_group = QButtonGroup(self)
            for e in cats["macro"].entries:
                rb = QRadioButton(tr(e.label))
                rb.setProperty("mode", int(e.action.mode))
                self.macro_group.addButton(rb)
                lay.addWidget(rb)
                rb.toggled.connect(self._macro_changed)
            lay.addWidget(muted(tr("Repeat: plays the number of times set in the macro. Toggle: press to start "
                                   "looping, press again to stop. While held: repeats as long as the key is down "
                                   "(not on the knob).")))
            lay.addStretch(1)
            return w
        if cid in ("functions", "mouse"):
            inner = QWidget()
            lay = QVBoxLayout(inner)
            w, btns = _grid_buttons(cats[cid].entries, self._single_clicked, cols=6)
            self.single_buttons += btns
            lay.addWidget(w)
            lay.addStretch(1)
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setWidget(inner)
            return sc
        if cid == "disable":
            w = QWidget()
            lay = QVBoxLayout(w)
            text = tr("Clear function") if self.fn_layer else tr("Disable key")
            b = QPushButton(text)
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, b=b: self._single_clicked(cats["disable"].entries[0], b))
            self.single_buttons.append(b)
            lay.addWidget(muted(tr("The key sends nothing.") if not self.fn_layer
                                else tr("Fn plus this key does nothing.")))
            lay.addWidget(b, 0, Qt.AlignLeft)
            lay.addStretch(1)
            return w
        raise ValueError(cid)

    # ---------- choices ----------
    def _uncheck_others(self, keep=None):
        for b in self.single_buttons:
            if b is not keep:
                b.setChecked(False)
        if keep is not None or self.action is not None:
            for b in self.combo_buttons.values():
                if b is not keep:
                    b.setChecked(False)
        if hasattr(self, "macro_group"):
            self.macro_group.setExclusive(False)
            for rb in self.macro_group.buttons():
                rb.setChecked(False)
            self.macro_group.setExclusive(True)

    def _combo_clicked(self, entry, btn):
        if any(e.id == entry.id for e in self.combo):
            self.combo = [e for e in self.combo if e.id != entry.id]
        else:
            if len(self.combo) >= 3:
                btn.setChecked(False)
                self.sel_label.setText(tr("A combination has at most 3 keys."))
                return
            if not self.combo:
                for b in self.single_buttons:
                    b.setChecked(False)
                if hasattr(self, "macro_group"):
                    self.macro_group.setExclusive(False)
                    for rb in self.macro_group.buttons():
                        rb.setChecked(False)
                    self.macro_group.setExclusive(True)
            self.combo.append(entry)
        for e in self.combo:
            self.combo_buttons[e.id].setChecked(True)
        btn.setChecked(any(e.id == entry.id for e in self.combo))
        usages = [e.usage for e in self.combo]
        if not usages:
            self.action = None
        elif len(usages) == 1:
            self.action = K.Key(usages[0])
        else:
            self.action = K.Combo.of(*usages)
        self._update_label()

    def _single_clicked(self, entry, btn):
        self.combo = []
        self._uncheck_others(keep=btn)
        btn.setChecked(True)
        self.action = entry.action
        self._update_label()

    def _macro_changed(self, on):
        if not on:
            return
        rb = self.macro_group.checkedButton()
        if rb is None:
            return
        self.combo = []
        for b in self.single_buttons:
            b.setChecked(False)
        for b in self.combo_buttons.values():
            b.setChecked(False)
        self.action = K.Macro(0, K.MacroMode(rb.property("mode")))
        self._update_label()

    def select_macro_mode(self, mode: int):
        for rb in self.macro_group.buttons():
            if rb.property("mode") == mode:
                rb.setChecked(True)

    def clear(self):
        self.combo = []
        self.action = None
        self._uncheck_others()
        for b in self.combo_buttons.values():
            b.setChecked(False)
        self._update_label()

    def show_category(self, cid: str):
        if cid in self.cat_ids:
            self.cat_list.setCurrentRow(self.cat_ids.index(cid))

    def pick_combo(self, *html_codes: str):
        """Select combo keys programmatically (used by tests and presets)."""
        self.clear()
        self.show_category("combo")
        for code in html_codes:
            b = self.combo_buttons[code]
            b.click()

    def _update_label(self):
        if self.action is None:
            self.sel_label.setText(tr("Nothing chosen yet."))
        else:
            self.sel_label.setText(tr("Chosen: {label}").format(label=action_label(self.action)))
        self.apply_btn.setEnabled(self.action is not None)
        self.changed.emit(self.action)

    def _apply(self):
        if self.action is not None:
            self.applied.emit(self.action)


def action_label(a: K.KeyAction) -> str:
    if isinstance(a, K.Macro):
        return tr("Macro ({mode})").format(mode=tr(K.MACRO_MODE_NAMES[a.mode]))
    if isinstance(a, K.Disabled):
        return tr("Disabled")
    return tr(a.label)


def short_label(a: K.KeyAction) -> str:
    if isinstance(a, K.Macro):
        return {0: tr("Macro"), 1: tr("M toggle"), 2: tr("M hold")}[int(a.mode)]
    if isinstance(a, K.Combo) and len(a.usages) > 1:
        return "+".join(_short_usage(u) for u in a.usages)
    if isinstance(a, (K.Key, K.Combo)):
        us = a.usages if isinstance(a, K.Combo) else (a.usage,)
        return _short_usage(us[0]) if us else "-"
    return tr(a.label)


_SHORT = {0xE0: "LCtrl", 0xE1: "LShift", 0xE2: "LAlt", 0xE3: "LWin", 0xE4: "RCtrl", 0xE5: "RShift",
          0xE6: "RAlt", 0xE7: "RWin", 0x46: "PrtSc", 0x4B: "PgUp", 0x4E: "PgDn", 0x29: "Esc", 0x2A: "Bksp",
          0x39: "Caps", 0x2C: "Space", 0x4C: "Del", 0x49: "Ins", 0x52: "Up", 0x51: "Down", 0x50: "Left",
          0x4F: "Right"}


def _short_usage(u: int) -> str:
    return _SHORT.get(u, K.HID_NAMES.get(u, f"{u:02X}"))


class BindingDialog(QDialog):
    """Choose a combination of up to 3 keys (or nothing) for DKS, MT and TGL bindings."""

    def __init__(self, title: str, current: K.KeyAction | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(900, 520)
        lay = QVBoxLayout(self)
        self.picker = KeyPicker(("combo", "functions", "mouse", "disable"), show_apply=False)
        lay.addWidget(self.picker, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr("OK"))
        bb.button(QDialogButtonBox.Cancel).setText(tr("Cancel"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.result_action = current

    def accept(self):
        self.result_action = self.picker.action
        super().accept()
