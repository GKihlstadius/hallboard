"""Small shared widgets."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QColorDialog, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QPushButton, QSlider,
                               QVBoxLayout, QWidget)

from ..i18n import tr
from ..lighting import PRESET_COLORS


def banner(text: str, kind: str = "warn") -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setObjectName("banner" if kind == "warn" else "infoBanner")
    lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lab


def muted(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("muted")
    lab.setWordWrap(True)
    return lab


def button(text: str, slot=None, kind: str = "", tip: str = "") -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    if tip:
        b.setToolTip(tip)
    if slot:
        b.clicked.connect(slot)
    return b


def card(layout_cls=QVBoxLayout, margins: int = 12) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("card")
    lay = layout_cls(f)
    lay.setContentsMargins(margins, margins, margins, margins)
    return f, lay


def hbox(*items, stretch_end: bool = False, spacing: int = 8) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    for it in items:
        if it is None:
            lay.addStretch(1)
        elif isinstance(it, QWidget):
            lay.addWidget(it)
        else:
            lay.addLayout(it)
    if stretch_end:
        lay.addStretch(1)
    return lay


class ValueSlider(QWidget):
    """A slider and a spin box for one decimal value (mm, ms, percent)."""
    valueChanged = Signal(float)

    def __init__(self, lo: float, hi: float, step: float, decimals: int = 2, suffix: str = "", parent=None):
        super().__init__(parent)
        self.lo, self.hi, self.step = lo, hi, step
        self.scale = round(1 / step) if step < 1 else 1
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(round(lo * self.scale), round(hi * self.scale))
        self.slider.setSingleStep(max(1, round(step * self.scale)))
        self.spin = QDoubleSpinBox()
        self.spin.setRange(lo, hi)
        self.spin.setSingleStep(step)
        self.spin.setDecimals(decimals)
        self.spin.setSuffix(suffix)
        self.spin.setMinimumWidth(92)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.spin)
        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)
        self._sync = False

    def _from_slider(self, v):
        if self._sync:
            return
        self._sync = True
        self.spin.setValue(v / self.scale)
        self._sync = False
        self.valueChanged.emit(self.value())

    def _from_spin(self, v):
        if self._sync:
            return
        self._sync = True
        self.slider.setValue(round(v * self.scale))
        self._sync = False
        self.valueChanged.emit(self.value())

    def value(self) -> float:
        return round(self.spin.value(), 4)

    def setValue(self, v: float):
        self._sync = True
        v = max(self.lo, min(self.hi, v))
        self.spin.setValue(v)
        self.slider.setValue(round(v * self.scale))
        self._sync = False

    def setRange(self, lo: float, hi: float):
        self.lo, self.hi = lo, hi
        self.spin.setRange(lo, hi)
        self.slider.setRange(round(lo * self.scale), round(hi * self.scale))


class ColorButton(QPushButton):
    colorChanged = Signal(int)

    def __init__(self, rgb: int = 0xFFFFFF, parent=None):
        super().__init__(parent)
        self._rgb = rgb
        self.setMinimumWidth(110)
        self.clicked.connect(self._pick)
        self._refresh()

    def rgb(self) -> int:
        return self._rgb

    def setRgb(self, rgb: int, emit: bool = False):
        self._rgb = rgb & 0xFFFFFF
        self._refresh()
        if emit:
            self.colorChanged.emit(self._rgb)

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == ev.Type.EnabledChange:
            self._refresh()

    def _refresh(self):
        c = QColor(self._rgb)
        if not self.isEnabled():
            c = QColor("#8a8f99")
        fg = "#000000" if c.lightness() > 140 else "#ffffff"
        self.setText(c.name().upper())
        self.setStyleSheet(f"QPushButton {{ background: {c.name()}; color: {fg}; border: 1px solid #888; }}")

    def _pick(self):
        c = QColorDialog.getColor(QColor(self._rgb), self, tr("Choose a colour"))
        if c.isValid():
            self.setRgb(c.rgb() & 0xFFFFFF, emit=True)


class Swatches(QWidget):
    chosen = Signal(int)

    def __init__(self, colors=PRESET_COLORS, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        for rgb in colors:
            b = QPushButton()
            b.setFixedSize(24, 24)
            b.setToolTip(QColor(rgb).name().upper())
            b.setStyleSheet(f"QPushButton {{ background: {QColor(rgb).name()}; border: 1px solid #777; "
                            f"border-radius: 12px; padding: 0; }}")
            b.clicked.connect(lambda _=False, c=rgb: self.chosen.emit(c))
            lay.addWidget(b)
        lay.addStretch(1)


class Section(QWidget):
    """A titled block without a frame."""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        t = QLabel(title)
        t.setStyleSheet("font-weight: 600;")
        self.lay.addWidget(t)
