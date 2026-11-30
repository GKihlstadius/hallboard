"""Travel calibration wizard, live travel test, factory reset confirmation."""
from __future__ import annotations

import collections

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import magnet
from ..i18n import tr
from . import theme
from .keyboard import KeyboardView
from .widgets import banner, button, muted

MAX_MM = 3.3


class CalibrationDialog(QDialog):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.setWindowTitle(tr("Travel calibration"))
        self.resize(980, 620)
        self.cal: magnet.Calibration | None = None
        self._polling = False
        self.running = False
        lay = QVBoxLayout(self)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)

        intro = QWidget()
        il = QVBoxLayout(intro)
        title = QLabel(tr("Travel calibration"))
        title.setObjectName("pageTitle")
        il.addWidget(title)
        il.addWidget(muted(tr("Calibrate after you change switches, after a firmware update, or when keys "
                              "trigger at the wrong depth. Use the USB cable: over a wireless connection the "
                              "keyboard sends no progress.")))
        il.addWidget(banner(tr("Step 1: take your hands off the keyboard. Hallboard first measures the rest "
                               "position of every switch (2 seconds).\nStep 2: press every key slowly all the "
                               "way down and hold it for about a second, until it turns green.\nStep 3: click "
                               "Finish.")))
        il.addStretch(1)
        self.start_btn = button(tr("Start calibration"), self.start, "primary")
        il.addLayout(self._row(button(tr("Cancel"), self.reject), self.start_btn))
        self.stack.addWidget(intro)

        run = QWidget()
        rl = QVBoxLayout(run)
        self.state = QLabel(tr("Measuring the rest position, do not touch the keyboard..."))
        self.state.setStyleSheet("font-weight: 600; font-size: 12pt;")
        rl.addWidget(self.state)
        self.kbd = KeyboardView(multi=False)
        self.kbd.show_knob = False
        self.kbd.interactive = False
        rl.addWidget(self.kbd, 1)
        self.count = QProgressBar()
        self.count.setRange(0, len(magnet.KEY_POSITIONS))
        self.count.setFormat(tr("%v of %m keys calibrated"))
        rl.addWidget(self.count)
        self.finish_btn = button(tr("Finish"), self.finish, "primary")
        self.finish_btn.setEnabled(False)
        rl.addLayout(self._row(button(tr("Cancel"), self.reject), self.finish_btn))
        self.stack.addWidget(run)

        self.timer = QTimer(self)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self._poll)

    @staticmethod
    def _row(*widgets):
        h = QHBoxLayout()
        h.addStretch(1)
        for w in widgets:
            h.addWidget(w)
        return h

    def start(self):
        if self.session.kb is None:
            self.session.error.emit(tr("No keyboard connected"))
            return
        self.cal = magnet.Calibration(self.session.kb)
        self.stack.setCurrentIndex(1)
        self.running = True
        self.session.call(lambda kb: self.cal.start(), done=self._started, error=lambda m: self._failed(m),
                          label=tr("Calibration"))

    def _failed(self, msg):
        self.running = False
        self.state.setText(tr("Calibration failed: {msg}").format(msg=msg))

    def _started(self, ok):
        if not ok:
            self._failed(tr("the keyboard did not accept the command"))
            return
        self.state.setText(tr("Now press every key to the bottom and hold it for a second."))
        self.finish_btn.setEnabled(True)
        self.timer.start()

    def _poll(self):
        if self._polling or self.cal is None:
            return
        self._polling = True
        self.session.call(lambda kb: self.cal.poll(), done=self._polled,
                          error=lambda m: setattr(self, "_polling", False))

    def _polled(self, values: dict):
        self._polling = False
        self.kbd.bars = dict(values)
        self.kbd.bar_done = set(self.cal.done)
        self.kbd.update()
        self.count.setValue(len(self.cal.done))
        if not self.cal.missing():
            self.state.setText(tr("Every key is calibrated. Click Finish."))

    def _stop(self, then=None):
        self.timer.stop()
        if self.running and self.cal is not None:
            self.running = False
            self.session.call(lambda kb: self.cal.finish(), done=lambda _: then and then(),
                              label=tr("Calibration"))
        elif then:
            then()

    def finish(self):
        missing = len(self.cal.missing()) if self.cal else 0
        if missing:
            self.session.status.emit(tr("Calibration finished, {n} keys were not pressed").format(n=missing))
        self._stop(lambda: QDialog.accept(self))

    def reject(self):
        self._stop()
        super().reject()

    def closeEvent(self, ev):
        self._stop()
        super().closeEvent(ev)


class _Bridge(QObject):
    travel = Signal(float)


class TravelBar(QWidget):
    """One vertical bar 0 to 3.3 mm with 0.1 mm ticks and the actuation and release points."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mm = 0.0
        self.actuation = 2.0
        self.release = 2.0
        self.setMinimumSize(130, 300)

    def paintEvent(self, ev):
        t = theme.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(50, 10, 40, self.height() - 20)
        p.setPen(QPen(QColor(t["border"]), 1))
        p.setBrush(QColor(t["surface2"]))
        p.drawRoundedRect(r, 6, 6)
        h = r.height() * min(1.0, self.mm / MAX_MM)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t["ok"] if self.mm >= self.actuation else t["accent"]))
        p.drawRoundedRect(QRectF(r.left(), r.top(), r.width(), h), 6, 6)
        p.setPen(QPen(QColor(t["muted"]), 1))
        f = p.font()
        f.setPointSizeF(7.5)
        p.setFont(f)
        for i in range(34):
            y = r.top() + r.height() * i / 33
            ln = 10 if i % 5 == 0 else 5
            p.drawLine(QPointF(r.left() - ln, y), QPointF(r.left(), y))
            if i % 5 == 0:
                p.drawText(QRectF(0, y - 8, r.left() - 12, 16), Qt.AlignRight | Qt.AlignVCenter, f"{i / 10:.1f}")
        for val, key, name in ((self.actuation, "warn", tr("press")), (self.release, "danger", tr("release"))):
            y = r.top() + r.height() * min(1.0, val / MAX_MM)
            p.setPen(QPen(QColor(t[key]), 2))
            p.drawLine(QPointF(r.left() - 4, y), QPointF(r.right() + 4, y))
            p.drawText(QRectF(r.right() + 6, y - 8, 60, 16), Qt.AlignLeft | Qt.AlignVCenter, name)
        p.end()


class TravelGraph(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.values: collections.deque = collections.deque(maxlen=240)
        self.setMinimumHeight(110)

    def add(self, mm: float):
        self.values.append(mm)
        self.update()

    def paintEvent(self, ev):
        t = theme.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(t["surface2"]))
        if len(self.values) > 1:
            w, h = self.width(), self.height()
            n = self.values.maxlen
            pts = [QPointF(w - (len(self.values) - 1 - i) * w / (n - 1), 4 + (h - 8) * min(1.0, v / MAX_MM))
                   for i, v in enumerate(self.values)]
            p.setPen(QPen(QColor(t["accent"]), 2))
            p.drawPolyline(QPolygonF(pts))
        p.end()


class LiveTravelDialog(QDialog):
    """cmd 27 travel stream of the pressed key plus every key's travel from op 254."""

    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.setWindowTitle(tr("Live travel test"))
        self.resize(1080, 560)
        self.live: magnet.LiveTravel | None = None
        self.source = None
        self._polling = False
        self.bridge = _Bridge()
        self.bridge.travel.connect(self._on_travel)
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        self.bar = TravelBar()
        left.addWidget(self.bar, 1)
        self.mm_label = QLabel("0.00 mm")
        self.mm_label.setAlignment(Qt.AlignCenter)
        self.mm_label.setStyleSheet("font-size: 16pt; font-weight: 600;")
        left.addWidget(self.mm_label)
        lay.addLayout(left)
        right = QVBoxLayout()
        right.addWidget(muted(tr("Press any key. The bar shows how deep the key you press is, as the keyboard "
                                 "reports it. The keyboard drawing shows every key at once.")))
        self.kbd = KeyboardView(multi=False)
        self.kbd.show_knob = False
        self.kbd.interactive = False
        right.addWidget(self.kbd, 1)
        self.graph = TravelGraph()
        right.addWidget(self.graph)
        self.toggle = QPushButton(tr("Start"))
        self.toggle.setObjectName("primary")
        self.toggle.setCheckable(True)
        self.toggle.toggled.connect(self._toggled)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.toggle)
        row.addWidget(button(tr("Close"), self.reject))
        right.addLayout(row)
        lay.addLayout(right, 1)
        self.timer = QTimer(self)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self._poll)
        sel = None
        for p in getattr(parent, "selected_keys", lambda: [])() or []:
            sel = p
            break
        m = session.mags.get(sel) if sel is not None else None
        if m is None and session.mags:
            m = next(iter(session.mags.values()))
        if m is not None:
            self.bar.actuation, self.bar.release = m.actuation, m.release

    def _on_travel(self, mm: float):
        self.bar.mm = mm
        self.bar.update()
        self.mm_label.setText(f"{mm:.2f} mm")
        self.graph.add(mm)

    def _toggled(self, on: bool):
        self.toggle.setText(tr("Stop") if on else tr("Start"))
        if on:
            self.start()
        else:
            self.stop()

    def start(self):
        bridge = self.bridge
        session = self.session

        def job(kb):
            src = session.event_source()
            live = magnet.LiveTravel(kb, src, lambda raw, mm: bridge.travel.emit(mm))
            live.start()
            return src, live

        def ok(res):
            self.source, self.live = res
            self.timer.start()

        session.call(job, done=ok, error=lambda m: self.toggle.setChecked(False), label=tr("Live travel test"))

    def _poll(self):
        if self._polling:
            return
        self._polling = True
        step = self.session.kb.step() if self.session.kb else 200
        self.session.call(lambda kb: kb.live_travel(), done=lambda v: self._polled(v, step),
                          error=lambda m: setattr(self, "_polling", False))

    def _polled(self, values, step):
        self._polling = False
        self.kbd.bars = {p: min(1.0, values[p] / step / MAX_MM) for p in magnet.KEY_POSITIONS if p < len(values)}
        self.kbd.update()

    def stop(self):
        self.timer.stop()
        live, src = self.live, self.source
        self.live = self.source = None
        if live is not None:
            def job(kb):
                live.stop()
                close = getattr(src, "close", None)
                if close:
                    close()
            self.session.call(job)

    def reject(self):
        self.stop()
        super().reject()

    def closeEvent(self, ev):
        self.stop()
        super().closeEvent(ev)


class FactoryResetDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Restore factory settings"))
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        self.word = tr("RESET")
        lay.addWidget(banner(tr("This erases every key map, Fn layer, magnetic switch setting, macro and light "
                                "setting on the keyboard, in all three profiles. It cannot be undone. Save a "
                                "backup on the Local configuration page first if you want to keep anything.")))
        lay.addWidget(QLabel(tr("Type {word} to confirm:").format(word=self.word)))
        self.edit = QLineEdit()
        self.edit.textChanged.connect(self._check)
        lay.addWidget(self.edit)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button(tr("Cancel"), self.reject))
        self.ok = button(tr("Restore factory settings"), self.accept, "danger")
        self.ok.setEnabled(False)
        row.addWidget(self.ok)
        lay.addLayout(row)

    def _check(self, text):
        self.ok.setEnabled(text.strip().upper() == self.word.upper())
