"""Lighting: main light, per-key colours, per-key animation, side light."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QProgressBar, QSlider, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from ... import perkey
from ...i18n import tr
from ...lighting import MAIN_MODES, SIDE, main_info, side_info
from ...protocol import Light
from ..keyboard import KeyboardView
from ..widgets import ColorButton, Swatches, button, muted

PIC_POSITIONS = set(perkey.KEYS) - {80}


def _slider(lo, hi):
    s = QSlider(Qt.Horizontal)
    s.setRange(lo, hi)
    s.setPageStep(1)
    s.setTickPosition(QSlider.TicksBelow)
    return s


class LightTab(QWidget):
    """Main or side light: mode, colour, rainbow, brightness, speed, direction. Changes apply live."""

    def __init__(self, session, side: bool = False):
        super().__init__()
        self.session, self.side = session, side
        self.modes = SIDE if side else MAIN_MODES
        outer = QVBoxLayout(self)
        lay = QHBoxLayout()
        outer.addLayout(lay)
        outer.addStretch(1)
        g = QGroupBox(tr("Side light") if side else tr("Main light"))
        f = QFormLayout(g)
        self.mode = QComboBox()
        for m in self.modes:
            self.mode.addItem(tr(m.label), m.name)
        f.addRow(tr("Effect"), self.mode)
        crow = QHBoxLayout()
        self.color = ColorButton()
        self.swatches = Swatches()
        crow.addWidget(self.color)
        crow.addWidget(self.swatches, 1)
        f.addRow(tr("Colour"), crow)
        self.rainbow = QCheckBox(tr("Rainbow (many colours)"))
        f.addRow("", self.rainbow)
        self.bright = _slider(0, 4)
        f.addRow(tr("Brightness"), self.bright)
        self.speed = _slider(0, 4)
        f.addRow(tr("Speed"), self.speed)
        self.option = QComboBox()
        f.addRow(tr("Direction / variant"), self.option)
        self.note = muted("")
        f.addRow(self.note)
        lay.addWidget(g, 3)
        lay.addStretch(1)
        self._loading = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.apply)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.color.colorChanged.connect(lambda _: self._changed())
        self.swatches.chosen.connect(lambda c: (self.color.setRgb(c), self._changed()))
        for w in (self.rainbow,):
            w.toggled.connect(self._changed)
        for w in (self.bright, self.speed):
            w.valueChanged.connect(self._changed)
        self.option.currentIndexChanged.connect(self._changed)
        session.light_changed.connect(self.load)
        self.load()

    def info(self):
        name = self.mode.currentData()
        return side_info(name) if self.side else main_info(name)

    def _update_controls(self):
        m = self.info()
        self.color.setEnabled(m.rgb and not self.rainbow.isChecked())
        self.swatches.setEnabled(m.rgb and not self.rainbow.isChecked())
        self.rainbow.setEnabled(m.dazzle)
        self.speed.setEnabled(m.max_speed > 0)
        self.speed.setMaximum(max(1, m.max_speed))
        self.option.setEnabled(bool(m.options))
        notes = {"LightUserPicture": tr("Shows the per-key picture chosen under Direction / variant. Paint it on "
                                        "the Per-key colours tab."),
                 "LightUserColor": tr("Plays the per-key animation written on the Per-key animation tab."),
                 "LightMusicFollow2": tr("Needs colours streamed from the computer, see Light sync."),
                 "LightScreenColor": tr("Needs colours streamed from the computer, see Light sync.")}
        self.note.setText(notes.get(m.name, ""))

    def _mode_changed(self):
        m = self.info()
        was = self._loading
        self._loading = True
        cur = self.option.currentIndex()
        self.option.clear()
        for o in m.options:
            self.option.addItem(tr(o))
        if m.options:
            self.option.setCurrentIndex(min(max(0, cur), len(m.options) - 1))
        self._loading = was
        self._update_controls()
        self._changed()

    def _changed(self, *_):
        self._update_controls()
        if not self._loading:
            self.timer.start()

    def light(self) -> Light:
        m = self.info()
        return Light(mode=m.name, speed=min(self.speed.value(), m.max_speed) if m.max_speed else 0,
                     bright=self.bright.value(), option=max(0, self.option.currentIndex()) if m.options else 0,
                     rgb=self.color.rgb(), dazzle=self.rainbow.isChecked() and m.dazzle)

    def load(self):
        l = self.session.side if self.side else self.session.light
        self._loading = True
        i = self.mode.findData(l.mode)
        if i < 0:
            self.mode.addItem(l.mode, l.mode)
            i = self.mode.count() - 1
        self.mode.setCurrentIndex(i)
        m = self.info()
        self.option.clear()
        for o in m.options:
            self.option.addItem(tr(o))
        if m.options:
            self.option.setCurrentIndex(min(l.option, len(m.options) - 1))
        self.color.setRgb(l.rgb)
        self.rainbow.setChecked(l.dazzle)
        self.bright.setValue(l.bright)
        self.speed.setMaximum(max(1, m.max_speed))
        self.speed.setValue(l.speed)
        self._loading = False
        self._update_controls()

    def apply(self):
        self.session.set_light(self.light(), side=self.side)


class PerKeyTab(QWidget):
    """Paint a colour per key and store it as one of five pictures (LightUserPicture)."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.colors: dict[int, int] = {p: 0x202020 for p in PIC_POSITIONS}
        lay = QVBoxLayout(self)
        self.kbd = KeyboardView()
        self.kbd.paint_mode = True
        self.kbd.show_knob = False
        self.kbd.enabled_positions = set(PIC_POSITIONS)
        self.kbd.painted.connect(self.paint)
        self.kbd.picked.connect(self.pick)
        lay.addWidget(self.kbd, 1)
        row = QHBoxLayout()
        self.brush = ColorButton(0xFF3030)
        row.addWidget(QLabel(tr("Brush")))
        row.addWidget(self.brush)
        sw = Swatches()
        sw.chosen.connect(lambda c: self.brush.setRgb(c))
        row.addWidget(sw)
        row.addWidget(button(tr("Fill all"), self.fill_all))
        row.addWidget(button(tr("Clear all"), lambda: self.fill_all(0)))
        row.addWidget(button(tr("From image..."), self.from_image))
        row.addStretch(1)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(muted(tr("Click or drag over keys to paint. Right click takes a key's colour.")), 1)
        self.slot = QComboBox()
        for i in range(perkey.SLOTS):
            self.slot.addItem(tr("Picture {n}").format(n=i + 1), i)
        row2.addWidget(self.slot)
        row2.addWidget(button(tr("Read from keyboard"), self.read))
        row2.addWidget(button(tr("Write and show"), self.write, "primary"))
        lay.addLayout(row2)
        self._redraw()

    def _redraw(self):
        self.kbd.colors = {p: QColor(c) for p, c in self.colors.items()}
        self.kbd.update()

    def paint(self, pos):
        self.colors[pos] = self.brush.rgb()
        self._redraw()

    def pick(self, pos):
        self.brush.setRgb(self.colors.get(pos, 0))

    def fill_all(self, rgb=None):
        c = self.brush.rgb() if rgb is None or rgb is False else rgb
        self.colors = {p: c for p in PIC_POSITIONS}
        self._redraw()

    def from_image(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, tr("Image"), str(Path.home()),
                                                  tr("Images (*.png *.jpg *.jpeg *.gif *.webp *.bmp)"))
        if not path:
            return
        try:
            cols = perkey.image_to_colors(path, fit="cover")
        except Exception as e:
            self.session.error.emit(str(e))
            return
        self.colors = {p: cols.get(p, 0) for p in PIC_POSITIONS}
        self._redraw()

    def read(self):
        slot = self.slot.currentData()

        def ok(buf):
            cols = perkey.buffer_to_colors(buf, PIC_POSITIONS)
            self.colors = cols
            self._redraw()

        self.session.call(lambda kb: kb.get_user_picture(slot), done=ok, label=tr("Read picture"))

    def write(self):
        slot = self.slot.currentData()
        colors = dict(self.colors)
        bright = self.session.light.bright or 4

        def job(kb):
            perkey.set_user_picture(kb, colors, slot, show=True, bright=bright)
            return Light(mode="LightUserPicture", bright=bright, option=slot)

        def ok(light):
            self.session.light = light
            self.session.light_changed.emit()

        self.session.call(job, done=ok, label=tr("Per-key picture"))


class AnimTab(QWidget):
    """Per-key animation from a GIF (LightUserColor)."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.frames: list[dict[int, int]] = []
        self.delays: list[int] = []
        self.i = 0
        lay = QVBoxLayout(self)
        self.kbd = KeyboardView(multi=False)
        self.kbd.show_knob = False
        self.kbd.interactive = False
        lay.addWidget(self.kbd, 1)
        row = QHBoxLayout()
        row.addWidget(button(tr("Load GIF..."), self.choose, "primary"))
        self.fit = QComboBox()
        self.fit.addItem(tr("Stretch"), "stretch")
        self.fit.addItem(tr("Fill (crop)"), "cover")
        self.fit.addItem(tr("Whole image"), "contain")
        row.addWidget(QLabel(tr("Fit")))
        row.addWidget(self.fit)
        self.delay = QSpinBox()
        self.delay.setRange(0, perkey.MAX_DELAY_CS * 10)
        self.delay.setSingleStep(10)
        self.delay.setSuffix(" ms")
        self.delay.setSpecialValueText(tr("from the GIF"))
        row.addWidget(QLabel(tr("Frame time")))
        row.addWidget(self.delay)
        self.info = muted(tr("No animation loaded."))
        row.addWidget(self.info, 1)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        self.progress = QProgressBar()
        row2.addWidget(self.progress, 1)
        self.play = button(tr("Play preview"), self.toggle_preview)
        row2.addWidget(self.play)
        self.upload_btn = button(tr("Write to keyboard"), self.upload, "primary")
        self.upload_btn.setEnabled(False)
        row2.addWidget(self.upload_btn)
        lay.addLayout(row2)
        self.path = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.fit.currentIndexChanged.connect(lambda _: self.path and self.load(self.path))

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Load GIF"), str(Path.home()), tr("Animations (*.gif *.webp *.png)"))
        if path:
            self.load(path)

    def load(self, path):
        try:
            self.frames, self.delays = perkey.gif_to_animation(path, fit=self.fit.currentData())
        except Exception as e:
            self.session.error.emit(str(e))
            return
        self.path = path
        self.i = 0
        self.info.setText(tr("{name}: {n} frame(s)").format(name=Path(path).name, n=len(self.frames)))
        self.upload_btn.setEnabled(bool(self.frames))
        self._show(0)
        self.timer.start(self._interval())
        self.play.setText(tr("Stop preview"))

    def _interval(self) -> int:
        if self.delay.value():
            return max(20, self.delay.value())
        d = self.delays[self.i] if self.delays else 10
        return max(20, d * 10)

    def _show(self, i):
        if self.frames:
            self.kbd.colors = {p: QColor(c) for p, c in self.frames[i].items()}
            self.kbd.update()

    def _tick(self):
        if not self.frames:
            return
        self.i = (self.i + 1) % len(self.frames)
        self._show(self.i)
        self.timer.setInterval(self._interval())

    def toggle_preview(self):
        if self.timer.isActive():
            self.timer.stop()
            self.play.setText(tr("Play preview"))
        elif self.frames:
            self.timer.start(self._interval())
            self.play.setText(tr("Stop preview"))

    def upload(self):
        frames = list(self.frames)
        delays = [self.delay.value() // 10] * len(frames) if self.delay.value() else list(self.delays)
        bright = self.session.light.bright or 4
        self.upload_btn.setEnabled(False)

        def job(kb, progress):
            perkey.upload_animation(kb, frames, delays, progress=lambda f: progress(f, tr("Per-key animation")),
                                    bright=bright)
            return Light(mode="LightUserColor", bright=bright)

        def ok(light):
            self.upload_btn.setEnabled(True)
            self.session.light = light
            self.session.light_changed.emit()

        self.session.call(job, done=ok, error=lambda m: self.upload_btn.setEnabled(True), progress=True,
                          on_progress=lambda f, t: self.progress.setValue(int(f * 100)),
                          label=tr("Per-key animation"))


class LightPage(QWidget):
    TABS = ("main", "perkey", "anim", "side")

    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        self.tabs = QTabWidget()
        self.main = LightTab(session)
        self.perkey = PerKeyTab(session)
        self.anim = AnimTab(session)
        self.side = LightTab(session, side=True)
        self.tabs.addTab(self.main, tr("Main light"))
        self.tabs.addTab(self.perkey, tr("Per-key colours"))
        self.tabs.addTab(self.anim, tr("Per-key animation"))
        self.tabs.addTab(self.side, tr("Side light"))
        lay.addWidget(self.tabs)

    def select_tab(self, name):
        self.tabs.setCurrentIndex(self.TABS.index(name))
