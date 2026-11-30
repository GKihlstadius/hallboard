"""Macro editor: record from the keyboard, edit events and delays, write to macro slot 0."""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QRadioButton, QSpinBox,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ... import macros as M
from ...hidmap import hid_from_native_scancode
from ...i18n import tr
from ...keys import HID_NAMES
from ..session import MACRO_SLOT
from ..widgets import banner, button, card, muted

BUTTON_NAMES = {"left": "Left button", "right": "Right button", "middle": "Middle button", "back": "Back button",
                "forward": "Forward button"}


def _qt_key_table() -> dict[int, int]:
    K = Qt.Key
    t = {int(getattr(K, f"Key_{chr(c)}")): 4 + c - ord("A") for c in range(ord("A"), ord("Z") + 1)}
    t.update({int(getattr(K, f"Key_{d}")): 0x1E + (d - 1) % 10 if d else 0x27 for d in range(10)})
    t.update({int(getattr(K, f"Key_F{i}")): 0x3A + i - 1 for i in range(1, 13)})
    t.update({int(getattr(K, f"Key_F{i}")): 0x68 + i - 13 for i in range(13, 25)})
    pairs = {
        "Escape": 0x29, "Return": 0x28, "Enter": 0x28, "Backspace": 0x2A, "Tab": 0x2B, "Backtab": 0x2B,
        "Space": 0x2C, "Minus": 0x2D, "Equal": 0x2E, "BracketLeft": 0x2F, "BracketRight": 0x30,
        "Backslash": 0x31, "Semicolon": 0x33, "Apostrophe": 0x34, "QuoteLeft": 0x35, "Comma": 0x36,
        "Period": 0x37, "Slash": 0x38, "CapsLock": 0x39, "Print": 0x46, "ScrollLock": 0x47, "Pause": 0x48,
        "Insert": 0x49, "Home": 0x4A, "PageUp": 0x4B, "Delete": 0x4C, "End": 0x4D, "PageDown": 0x4E,
        "Right": 0x4F, "Left": 0x50, "Down": 0x51, "Up": 0x52, "NumLock": 0x53, "Menu": 0x65,
        "Shift": 0xE1, "Control": 0xE0, "Alt": 0xE2, "Meta": 0xE3, "AltGr": 0xE6, "Super_L": 0xE3,
        "Exclam": 0x1E, "At": 0x1F, "NumberSign": 0x20, "Dollar": 0x21, "Percent": 0x22, "AsciiCircum": 0x23,
        "Ampersand": 0x24, "Asterisk": 0x25, "ParenLeft": 0x26, "ParenRight": 0x27, "Underscore": 0x2D,
        "Plus": 0x2E, "BraceLeft": 0x2F, "BraceRight": 0x30, "Bar": 0x31, "Colon": 0x33, "QuoteDbl": 0x34,
        "AsciiTilde": 0x35, "Less": 0x36, "Greater": 0x37, "Question": 0x38, "Aring": 0x2F,
        "Adiaeresis": 0x34, "Odiaeresis": 0x33,
    }
    for name, u in pairs.items():
        k = getattr(K, f"Key_{name}", None)
        if k is not None:
            t[int(k)] = u
    return t


QT_TO_HID = _qt_key_table()


def usage_from_event(ev) -> int | None:
    u = hid_from_native_scancode(ev.nativeScanCode(), QGuiApplication.platformName())
    if u is None:
        u = QT_TO_HID.get(int(ev.key()))
    return u if u is not None and 4 <= u <= 239 else None


def event_text(e) -> str:
    if isinstance(e, M.KeyEvent):
        name = HID_NAMES.get(e.usage, f"0x{e.usage:02X}")
        return tr("{key} down").format(key=name) if e.down else tr("{key} up").format(key=name)
    if isinstance(e, M.MouseButton):
        name = tr(BUTTON_NAMES[e.button])
        return tr("{key} down").format(key=name) if e.down else tr("{key} up").format(key=name)
    if isinstance(e, M.MouseMove):
        return tr("Mouse move {dx}, {dy}").format(dx=e.dx, dy=e.dy)
    return str(e)


def rows_from_macro(m: M.Macro) -> list[list]:
    rows: list[list] = []
    for e in m.events:
        if isinstance(e, M.Delay):
            if rows:
                rows[-1][1] += e.ms
        else:
            rows.append([e, 0])
    for r in rows:
        r[1] = max(1, r[1])
    return rows


def macro_from_rows(rows, repeat: int) -> M.Macro:
    ev: list = []
    for e, d in rows:
        ev += [e, M.Delay(int(d))]
    return M.Macro(ev, repeat)


class RecordPad(QFrame):
    """Focus target for recording: keys typed here (and mouse buttons clicked here) become events."""
    recorded = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setObjectName("card")
        self.setMinimumHeight(70)
        self.recording = False
        lay = QVBoxLayout(self)
        self.label = QLabel()
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setWordWrap(True)
        lay.addWidget(self.label)
        self.set_recording(False)

    def set_recording(self, on: bool):
        self.recording = on
        self.label.setText(tr("Recording: type here. Mouse buttons clicked in this box are recorded too.")
                           if on else tr("Press Record, then type in this box."))
        if on:
            self.setFocus()

    def keyPressEvent(self, ev):
        if not self.recording:
            return super().keyPressEvent(ev)
        if not ev.isAutoRepeat():
            u = usage_from_event(ev)
            if u is not None:
                self.recorded.emit(M.KeyEvent(u, True))
        ev.accept()

    def keyReleaseEvent(self, ev):
        if not self.recording:
            return super().keyReleaseEvent(ev)
        if not ev.isAutoRepeat():
            u = usage_from_event(ev)
            if u is not None:
                self.recorded.emit(M.KeyEvent(u, False))
        ev.accept()

    def _button(self, ev):
        return {Qt.LeftButton: "left", Qt.RightButton: "right", Qt.MiddleButton: "middle",
                Qt.BackButton: "back", Qt.ForwardButton: "forward"}.get(ev.button())

    def mousePressEvent(self, ev):
        self.setFocus()
        b = self._button(ev)
        if self.recording and b:
            self.recorded.emit(M.MouseButton(b, True))

    def mouseReleaseEvent(self, ev):
        b = self._button(ev)
        if self.recording and b:
            self.recorded.emit(M.MouseButton(b, False))

    def focusNextPrevChild(self, nxt):
        return False if self.recording else super().focusNextPrevChild(nxt)


class EventDialog(QDialog):
    """Add or edit a key or mouse button event."""

    def __init__(self, mouse: bool = False, current=None, delay: int = 20, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Mouse button") if mouse else tr("Key"))
        f = QFormLayout(self)
        self.mouse = mouse
        self.what = QComboBox()
        if mouse:
            for b, name in BUTTON_NAMES.items():
                self.what.addItem(tr(name), b)
        else:
            for u in sorted(HID_NAMES):
                if 4 <= u <= 239:
                    self.what.addItem(HID_NAMES[u], u)
        f.addRow(tr("Mouse button") if mouse else tr("Key"), self.what)
        self.both = QRadioButton(tr("Press and release"))
        self.down = QRadioButton(tr("Press only"))
        self.up = QRadioButton(tr("Release only"))
        self.both.setChecked(current is None)
        f.addRow(tr("Action"), self.both)
        f.addRow("", self.down)
        f.addRow("", self.up)
        self.delay = QSpinBox()
        self.delay.setRange(1, M.MAX_DELAY)
        self.delay.setValue(delay)
        self.delay.setSuffix(" ms")
        f.addRow(tr("Delay after"), self.delay)
        if current is not None:
            i = self.what.findData(current.button if mouse else current.usage)
            self.what.setCurrentIndex(max(0, i))
            (self.down if current.down else self.up).setChecked(True)
            self.both.setEnabled(False)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def events(self) -> list:
        v = self.what.currentData()
        mk = (lambda d: M.MouseButton(v, d)) if self.mouse else (lambda d: M.KeyEvent(v, d))
        if self.both.isChecked():
            return [mk(True), mk(False)]
        return [mk(self.down.isChecked())]


class MacroPage(QWidget):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.setObjectName("page")
        self.rows: list[list] = []
        self.last_time: float | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.addWidget(banner(tr("This keyboard's firmware keeps only one macro. Hallboard always stores it in "
                                "macro slot 1; macros written to other slots are lost. Every key bound to a "
                                "macro plays this one.")))
        body = QHBoxLayout()
        lay.addLayout(body, 1)

        left, ll = card()
        tools = QHBoxLayout()
        self.rec_btn = QPushButton(tr("Record"))
        self.rec_btn.setCheckable(True)
        self.rec_btn.setObjectName("primary")
        self.rec_btn.toggled.connect(self.set_recording)
        tools.addWidget(self.rec_btn)
        tools.addWidget(button(tr("Add key"), self.add_key))
        tools.addWidget(button(tr("Add mouse button"), self.add_mouse))
        tools.addWidget(button(tr("Edit"), self.edit_row))
        tools.addWidget(button(tr("Delete"), self.delete_rows))
        tools.addWidget(button(tr("Up"), lambda: self.move(-1)))
        tools.addWidget(button(tr("Down"), lambda: self.move(1)))
        tools.addWidget(button(tr("Clear"), self.clear))
        tools.addStretch(1)
        ll.addLayout(tools)
        self.pad = RecordPad()
        self.pad.recorded.connect(self._recorded)
        ll.addWidget(self.pad)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels([tr("Event"), tr("Delay after (ms)")])
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionResizeMode(0, self.table.horizontalHeader().ResizeMode.Stretch)
        self.table.setColumnWidth(1, 150)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.itemChanged.connect(self._item_changed)
        self.table.itemDoubleClicked.connect(lambda it: self.edit_row() if it.column() == 0 else None)
        ll.addWidget(self.table, 1)
        body.addWidget(left, 3)

        right, rl = card()
        f = QFormLayout()
        self.repeat = QSpinBox()
        self.repeat.setRange(1, M.MAX_REPEAT)
        self.repeat.setValue(1)
        f.addRow(tr("Repeat count"), self.repeat)
        self.fixed = QCheckBox(tr("Same delay for every event"))
        self.fixed_ms = QSpinBox()
        self.fixed_ms.setRange(1, M.MAX_DELAY)
        self.fixed_ms.setValue(20)
        self.fixed_ms.setSuffix(" ms")
        f.addRow(self.fixed)
        f.addRow(tr("Fixed delay"), self.fixed_ms)
        f.addRow(button(tr("Use the fixed delay now"), self.apply_fixed))
        self.add_delay_ms = QSpinBox()
        self.add_delay_ms.setRange(1, M.MAX_DELAY)
        self.add_delay_ms.setValue(100)
        self.add_delay_ms.setSuffix(" ms")
        f.addRow(tr("Extra delay"), self.add_delay_ms)
        f.addRow(button(tr("Add delay after the selected event"), self.add_delay))
        rl.addLayout(f)
        self.size_bar = QProgressBar()
        self.size_bar.setRange(0, M.MAX_BYTES)
        rl.addWidget(QLabel(tr("Memory used")))
        rl.addWidget(self.size_bar)
        rl.addWidget(muted(tr("The repeat count is used when a key plays the macro in 'Repeat' mode. Bind the "
                              "macro to a key on the Keyboard settings page (Custom keys, Macro).")))
        rl.addStretch(1)
        rl.addWidget(button(tr("Read from keyboard"), self.read))
        self.save_btn = button(tr("Save to keyboard"), self.save, "primary")
        rl.addWidget(self.save_btn)
        body.addWidget(right, 2)
        session.macro_changed.connect(self.load_from_session)
        self._update()

    # ---------- table ----------
    def _update(self):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.rows))
        for i, (e, d) in enumerate(self.rows):
            it = QTableWidgetItem(event_text(e))
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(i, 0, it)
            self.table.setItem(i, 1, QTableWidgetItem(str(d)))
        self.table.blockSignals(False)
        try:
            size = macro_from_rows(self.rows, self.repeat.value()).size if self.rows else 2
        except ValueError:
            size = M.MAX_BYTES + 1
        self.size_bar.setValue(min(size, M.MAX_BYTES))
        self.size_bar.setFormat(tr("{n} of {max} bytes").format(n=size, max=M.MAX_BYTES))
        self.save_btn.setEnabled(bool(self.rows) and size <= M.MAX_BYTES)

    def _item_changed(self, it):
        if it.column() != 1:
            return
        try:
            v = int(it.text())
        except ValueError:
            v = self.rows[it.row()][1]
        self.rows[it.row()][1] = max(1, min(M.MAX_DELAY, v))
        self._update()

    def selected_rows(self) -> list[int]:
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def _insert(self, events, delay):
        sel = self.selected_rows()
        at = sel[-1] + 1 if sel else len(self.rows)
        for e in events:
            self.rows.insert(at, [e, delay])
            at += 1
        self._update()
        self.table.selectRow(at - 1)

    def add_key(self, mouse=False):
        d = EventDialog(mouse=mouse, delay=self.fixed_ms.value(), parent=self)
        if d.exec():
            self._insert(d.events(), d.delay.value())

    def add_mouse(self):
        self.add_key(mouse=True)

    def edit_row(self):
        sel = self.selected_rows()
        if not sel:
            return
        e, delay = self.rows[sel[0]]
        if isinstance(e, M.MouseMove):
            return
        d = EventDialog(mouse=isinstance(e, M.MouseButton), current=e, delay=delay, parent=self)
        if d.exec():
            self.rows[sel[0]] = [d.events()[0], d.delay.value()]
            self._update()

    def add_delay(self):
        sel = self.selected_rows()
        if not sel and self.rows:
            sel = [len(self.rows) - 1]
        for i in sel:
            self.rows[i][1] = min(M.MAX_DELAY, self.rows[i][1] + self.add_delay_ms.value())
        self._update()

    def delete_rows(self):
        for i in reversed(self.selected_rows()):
            del self.rows[i]
        self._update()

    def move(self, step):
        sel = self.selected_rows()
        if len(sel) != 1:
            return
        i, j = sel[0], sel[0] + step
        if 0 <= j < len(self.rows):
            self.rows[i], self.rows[j] = self.rows[j], self.rows[i]
            self._update()
            self.table.selectRow(j)

    def clear(self):
        self.rows = []
        self._update()

    def apply_fixed(self):
        for r in self.rows:
            r[1] = self.fixed_ms.value()
        self._update()

    # ---------- recording ----------
    def set_recording(self, on: bool):
        self.rec_btn.setText(tr("Stop recording") if on else tr("Record"))
        self.pad.set_recording(on)
        self.last_time = None

    def _recorded(self, e):
        now = time.monotonic()
        if self.rows and self.last_time is not None:
            gap = round((now - self.last_time) * 1000)
            self.rows[-1][1] = self.fixed_ms.value() if self.fixed.isChecked() else max(1, min(M.MAX_DELAY, gap))
        self.last_time = now
        self.rows.append([e, self.fixed_ms.value() if self.fixed.isChecked() else 10])
        self._update()
        self.table.scrollToBottom()

    # ---------- device ----------
    def load_from_session(self):
        raw = self.session.macro_raw
        m = M.decode(raw) if raw else M.Macro([], 0)
        self.rows = rows_from_macro(m)
        self.repeat.setValue(max(1, m.repeat))
        self._update()

    def read(self):
        def ok(raw):
            self.session.macro_raw = raw
            self.load_from_session()
        self.session.call(lambda kb: kb.get_macro_raw(MACRO_SLOT), done=ok, label=tr("Read macro"))

    def save(self):
        try:
            data = list(M.encode(macro_from_rows(self.rows, self.repeat.value())))
        except ValueError as e:
            self.session.error.emit(str(e))
            return

        def job(kb):
            if not kb.set_macro_raw(MACRO_SLOT, data):
                raise IOError(tr("macro write failed"))
            back = kb.get_macro_raw(MACRO_SLOT)
            if bytes(back[:len(data)]) != bytes(data):
                raise IOError(tr("the keyboard did not keep the macro"))
            return back

        def ok(back):
            self.session.macro_raw = back
            self.session.status.emit(tr("Macro saved and verified ({n} bytes)").format(n=len(data)))

        self.session.call(job, done=ok, label=tr("Save macro"))
