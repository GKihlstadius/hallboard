"""Light sync: music spectrum or screen colours streamed to the keys (cmd 15).

The TK75 V5 says no in its 0x8F answer (byte 11), yet the stream works: tested on the real keyboard
in the static, screen colour and music modes. So the page never gates on that flag."""
from __future__ import annotations

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton,
                               QRadioButton, QVBoxLayout, QWidget)

from ... import sync
from ...i18n import tr
from ..widgets import ColorButton, banner, muted


class GridPreview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.grid = None
        self.setMinimumHeight(150)

    def set_grid(self, grid):
        self.grid = grid
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0c0d10"))
        cols, rows = sync.COLS, sync.ROWS
        w, h = self.width() / cols, self.height() / rows
        for r in range(rows):
            for c in range(cols):
                if self.grid is not None:
                    R, G, B = (int(v) for v in self.grid[r, c, :3])
                    col = QColor(R, G, B)
                else:
                    col = QColor("#1b1d22")
                p.fillRect(QRectF(c * w + 1, r * h + 1, w - 2, h - 2), col)
        p.end()


class _Bridge(QObject):
    frame = Signal(object)
    failed = Signal(str)


class SyncPage(QWidget):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.setObjectName("page")
        self.thread = None
        self.bridge = _Bridge()
        self.bridge.frame.connect(lambda g: self.preview.set_grid(g))
        self.bridge.failed.connect(self._failed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        self.support = banner("")
        lay.addWidget(self.support)
        row = QHBoxLayout()
        lay.addLayout(row)

        mg = QGroupBox(tr("Music"))
        mf = QFormLayout(mg)
        self.style = QComboBox()
        for sid, name in (("spectrum", "Spectrum"), ("matrix", "Level bar"), ("circle", "Circle")):
            self.style.addItem(tr(name), sid)
        mf.addRow(tr("Style"), self.style)
        self.cycle = QRadioButton(tr("Changing colours"))
        self.fixed = QRadioButton(tr("One colour"))
        self.cycle.setChecked(True)
        g = QButtonGroup(self)
        g.addButton(self.cycle)
        g.addButton(self.fixed)
        mf.addRow(tr("Colour"), self.cycle)
        crow = QHBoxLayout()
        crow.addWidget(self.fixed)
        self.color = ColorButton(0x40A0FF)
        crow.addWidget(self.color)
        crow.addStretch(1)
        mf.addRow("", crow)
        mf.addRow(muted(tr("Listens to what this computer plays (PipeWire or PulseAudio, through parec).")))
        self.music_btn = QPushButton(tr("Start music sync"))
        self.music_btn.setObjectName("primary")
        self.music_btn.setCheckable(True)
        self.music_btn.toggled.connect(self.toggle_music)
        mf.addRow(self.music_btn)
        row.addWidget(mg, 1)

        sg = QGroupBox(tr("Screen"))
        sf = QFormLayout(sg)
        self.ratio = QComboBox()
        for name in sync.RATIOS:
            self.ratio.addItem(tr("Whole screen") if name == "original" else name, name)
        self.ratio.setCurrentIndex(list(sync.RATIOS).index("2.35:1"))
        sf.addRow(tr("Area"), self.ratio)
        sf.addRow(muted(tr("Averages the middle of the screen. On KDE Plasma Hallboard must be started from its "
                           "installed menu entry to be allowed to take screenshots.")))
        self.screen_btn = QPushButton(tr("Start screen sync"))
        self.screen_btn.setObjectName("primary")
        self.screen_btn.setCheckable(True)
        self.screen_btn.toggled.connect(self.toggle_screen)
        sf.addRow(self.screen_btn)
        row.addWidget(sg, 1)

        lay.addWidget(QLabel(tr("What is sent to the keys")))
        self.preview = GridPreview()
        lay.addWidget(self.preview, 1)
        self.state = muted("")
        lay.addWidget(self.state)
        session.loaded.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.support.setText(tr("The keys follow the music or the screen while the sync runs. Stopping the sync "
                                "puts your light settings back."))

    def _failed(self, msg):
        self.session.error.emit(tr("Light sync stopped: {err}").format(err=msg))
        self.stop()

    def _common(self):
        b = self.bridge
        return dict(restore=self.session.light, on_frame=lambda g: b.frame.emit(g),
                    on_error=lambda e: b.failed.emit(str(e)))

    def toggle_music(self, on):
        self.music_btn.setText(tr("Stop music sync") if on else tr("Start music sync"))
        if not on:
            if isinstance(self.thread, sync.MusicSync):
                self._stop_thread()
            return
        self.screen_btn.setChecked(False)
        if not self._ready():
            self.music_btn.setChecked(False)
            return
        kw = self._common()
        if self.session.fake:
            from ...fake import fake_parec_cmd
            kw["cmd"] = fake_parec_cmd()
        color = None if self.cycle.isChecked() else self.color.rgb()
        self.thread = sync.MusicSync(self.session.kb, style=self.style.currentData(), color=color, **kw)
        self.thread.start()
        self.state.setText(tr("Music sync running"))

    def toggle_screen(self, on):
        self.screen_btn.setText(tr("Stop screen sync") if on else tr("Start screen sync"))
        if not on:
            if isinstance(self.thread, sync.ScreenSync):
                self._stop_thread()
            return
        self.music_btn.setChecked(False)
        if not self._ready():
            self.screen_btn.setChecked(False)
            return
        kw = self._common()
        if self.session.fake:
            from ...fake import FakeCapture
            kw["capture"] = FakeCapture()
        self.thread = sync.ScreenSync(self.session.kb, ratio=self.ratio.currentData(), **kw)
        self.thread.start()
        self.state.setText(tr("Screen sync running"))

    def _ready(self) -> bool:
        if self.session.kb is None:
            self.session.error.emit(tr("No keyboard connected"))
            return False
        self._stop_thread()
        return True

    def _stop_thread(self):
        t, self.thread = self.thread, None
        if t is not None:
            t.stop(join=False)
            self.state.setText(tr("Stopped. {n} frames were sent.").format(n=t.frames_sent))

    def stop(self):
        self._stop_thread()
        for b, text in ((self.music_btn, tr("Start music sync")), (self.screen_btn, tr("Start screen sync"))):
            if b.isChecked():
                b.blockSignals(True)
                b.setChecked(False)
                b.blockSignals(False)
            b.setText(text)

    def shutdown(self):
        t, self.thread = self.thread, None
        if t is not None:
            t.stop(join=True, timeout=1.5)
