"""Display: images and animations for the 128x128 screen, clock, language, system info."""
from __future__ import annotations

from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                               QLabel, QMessageBox, QProgressBar, QRadioButton, QSlider, QSpinBox, QVBoxLayout,
                               QWidget)

from ... import screen
from ...i18n import tr
from ...imaging import crop_image, load_frames
from ..widgets import button, card, muted

PREVIEW = 256


def pil_to_pixmap(img: Image.Image, size: int = PREVIEW) -> QPixmap:
    rgb = img.convert("RGB").resize((size, size), Image.NEAREST)
    data = rgb.tobytes()
    q = QImage(data, rgb.width, rgb.height, rgb.width * 3, QImage.Format_RGB888)
    return QPixmap.fromImage(q.copy())


class DisplayPage(QWidget):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.setObjectName("page")
        self.path: Path | None = None
        self.frames: list[Image.Image] = []
        self.delays: list[int] = []
        self.previews: list[Image.Image] = []
        self.prepared: list[screen.ScreenFrame] = []
        self.frame_i = 0
        self.pusher = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)

        left, ll = card()
        self.preview = QLabel()
        self.preview.setFixedSize(PREVIEW + 4, PREVIEW + 4)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet("background: #000; border-radius: 6px;")
        ll.addWidget(QLabel(tr("Preview (what the screen will show)")))
        ll.addWidget(self.preview, 0, Qt.AlignHCenter)
        self.src_info = muted(tr("No image loaded."))
        ll.addWidget(self.src_info)
        ll.addWidget(button(tr("Load image or GIF..."), self.choose_file, "primary"))
        crop = QGroupBox(tr("Crop"))
        cf = QFormLayout(crop)
        self.fit = QComboBox()
        self.fit.addItem(tr("Whole image (black bars)"), "fit")
        self.fit.addItem(tr("Fill the screen (crop)"), "fill")
        self.fit.currentIndexChanged.connect(self.rebuild)
        cf.addRow(tr("Fit"), self.fit)
        self.zoom = self._slider(100, 400, 100)
        self.ox = self._slider(-100, 100, 0)
        self.oy = self._slider(-100, 100, 0)
        cf.addRow(tr("Zoom"), self.zoom)
        cf.addRow(tr("Horizontal"), self.ox)
        cf.addRow(tr("Vertical"), self.oy)
        ll.addWidget(crop)
        ll.addStretch(1)
        lay.addWidget(left, 2)

        right = QVBoxLayout()
        up = QGroupBox(tr("Write to the screen"))
        uf = QFormLayout(up)
        self.target_still = QRadioButton(tr("Still image"))
        self.target_anim = QRadioButton(tr("Animation"))
        self.target_still.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.target_still)
        grp.addButton(self.target_anim)
        trow = QHBoxLayout()
        trow.addWidget(self.target_still)
        trow.addWidget(self.target_anim)
        trow.addStretch(1)
        uf.addRow(tr("Write as"), trow)
        self.layer = QComboBox()
        for i in range(screen.LAYERS):
            self.layer.addItem(tr("Static layer {n}").format(n=i + 1), i)
        uf.addRow(tr("Layer"), self.layer)
        self.delay = QSpinBox()
        self.delay.setRange(0, screen.MAX_FRAME_DELAY)
        self.delay.setValue(screen.DEFAULT_FRAME_DELAY)
        self.delay.setSuffix(" ms")
        self.delay.valueChanged.connect(self._delay_changed)
        uf.addRow(tr("Image interval"), self.delay)
        uf.addRow(muted(tr("An animation has 2 to {n} frames. Still images go to one of five layers; switch "
                           "between them on the keyboard.").format(n=screen.MAX_GIF_FRAMES)))
        self.progress = QProgressBar()
        self.progress.setValue(0)
        uf.addRow(self.progress)
        self.upload_btn = button(tr("Write to keyboard"), self.upload, "primary")
        self.upload_btn.setEnabled(False)
        row = QHBoxLayout()
        row.addWidget(button(tr("Clear screen..."), self.clear_screen, "danger"))
        row.addStretch(1)
        row.addWidget(self.upload_btn)
        uf.addRow(row)
        right.addWidget(up)

        st = QGroupBox(tr("Screen settings"))
        sf = QFormLayout(st)
        sf.addRow(tr("Clock"), button(tr("Sync clock with this computer"), self.sync_clock))
        lrow = QHBoxLayout()
        self.lang = QComboBox()
        self.lang.addItem(tr("English"), False)
        self.lang.addItem(tr("Chinese"), True)
        lrow.addWidget(self.lang, 1)
        lrow.addWidget(button(tr("Apply"), self.set_language))
        sf.addRow(tr("Screen language"), lrow)
        self.sysinfo = QCheckBox(tr("Show this computer's system info on the screen"))
        self.sysinfo.toggled.connect(self.toggle_sysinfo)
        sf.addRow(self.sysinfo)
        self.interval = QSpinBox()
        self.interval.setRange(1, 60)
        self.interval.setValue(3)
        self.interval.setSuffix(" s")
        sf.addRow(tr("Update every"), self.interval)
        self.net_unit = QComboBox()
        for u in ("KB", "MB", "B"):
            self.net_unit.addItem(f"{u}/s", u)
        sf.addRow(tr("Network unit"), self.net_unit)
        self.sys_values = muted("")
        sf.addRow(self.sys_values)
        right.addWidget(st)
        right.addStretch(1)
        lay.addLayout(right, 3)

        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._next_frame)
        self._rebuild_timer = QTimer(self)
        self._rebuild_timer.setSingleShot(True)
        self._rebuild_timer.setInterval(120)
        self._rebuild_timer.timeout.connect(self.rebuild)
        self._show_black()

    def _slider(self, lo, hi, val):
        s = QSlider(Qt.Horizontal)
        s.setRange(lo, hi)
        s.setValue(val)
        s.valueChanged.connect(lambda _: self._rebuild_timer.start())
        return s

    def _show_black(self):
        self.preview.setPixmap(pil_to_pixmap(Image.new("RGB", (128, 128))))

    # ---------- loading ----------
    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Load image or GIF"), str(Path.home()),
                                              tr("Images (*.png *.jpg *.jpeg *.gif *.webp *.bmp)"))
        if path:
            self.load_file(path)

    def load_file(self, path):
        try:
            self.frames, self.delays = load_frames(path, screen.MAX_GIF_FRAMES)
        except Exception as e:
            self.session.error.emit(tr("Cannot open {file}: {err}").format(file=path, err=e))
            return
        self.path = Path(path)
        anim = len(self.frames) >= screen.MIN_GIF_FRAMES
        self.target_anim.setChecked(anim)
        self.target_still.setChecked(not anim)
        self.target_anim.setEnabled(anim)
        if anim:
            self.delay.setValue(screen.average_delay([min(d, 255) for d in self.delays]))
        self.src_info.setText(tr("{name}: {w} x {h}, {n} frame(s)").format(
            name=self.path.name, w=self.frames[0].width, h=self.frames[0].height, n=len(self.frames)))
        self.rebuild()

    def cropped(self) -> list[Image.Image]:
        mode = self.fit.currentData()
        z, ox, oy = self.zoom.value() / 100, self.ox.value() / 100, self.oy.value() / 100
        return [crop_image(f, mode, z, ox, oy) for f in self.frames]

    def rebuild(self, *_):
        if not self.frames:
            return
        imgs = self.cropped()
        try:
            if self.target_anim.isChecked() and len(imgs) >= screen.MIN_GIF_FRAMES:
                self.prepared = screen.prepare_frames(imgs, self.delay.value())
            else:
                self.prepared = [screen.prepare_image(imgs[0], self.layer.currentData())]
        except ValueError as e:
            self.session.error.emit(str(e))
            return
        self.previews = screen.preview(self.prepared)
        self.frame_i = 0
        self.preview.setPixmap(pil_to_pixmap(self.previews[0]))
        self.upload_btn.setEnabled(True)
        if len(self.previews) > 1:
            self.anim_timer.start(max(20, self.delay.value() or 50))
        else:
            self.anim_timer.stop()

    def _delay_changed(self, v):
        if self.anim_timer.isActive():
            self.anim_timer.setInterval(max(20, v or 50))

    def _next_frame(self):
        if not self.previews:
            return
        self.frame_i = (self.frame_i + 1) % len(self.previews)
        self.preview.setPixmap(pil_to_pixmap(self.previews[self.frame_i]))

    # ---------- device ----------
    def upload(self):
        if not self.frames:
            return
        self.rebuild()
        frames = list(self.prepared)
        if self.target_still.isChecked():
            frames = [screen.prepare_image(self.cropped()[0], self.layer.currentData())]
        self.upload_btn.setEnabled(False)
        self.progress.setValue(0)

        def job(kb, progress):
            screen.upload_frames(kb, frames, progress=lambda f: progress(f, tr("Writing to the screen")))
            return len(frames)

        def done(n):
            self.upload_btn.setEnabled(True)
            self.progress.setValue(100)
            self.session.status.emit(tr("Screen updated ({n} frame(s))").format(n=n))

        def err(msg):
            self.upload_btn.setEnabled(True)

        self.session.call(job, done=done, error=err, progress=True,
                          on_progress=lambda f, t: self.progress.setValue(int(f * 100)), label=tr("Screen upload"))

    def clear_screen(self, confirm: bool = True):
        if confirm:
            ans = QMessageBox.question(self, tr("Clear screen"),
                                       tr("Erase every image and animation stored on the screen? This takes up "
                                          "to a minute and cannot be undone."))
            if ans != QMessageBox.Yes:
                return
        reader = self.session.input_reader()

        def job(kb, progress):
            return screen.clear_screen(kb, read_input=reader, progress=lambda f: progress(f, tr("Erasing")))

        def done(ok):
            self.progress.setValue(100)
            self.session.status.emit(tr("Screen erased") if ok else
                                     tr("The erase is still running on the keyboard; wait a moment before writing"))

        self.progress.setValue(0)
        self.session.call(job, done=done, progress=True, on_progress=lambda f, t: self.progress.setValue(int(f * 100)),
                          label=tr("Clear screen"))

    def sync_clock(self):
        self.session.call(lambda kb: kb.set_clock(), label=tr("Clock synced"))

    def set_language(self):
        chinese = self.lang.currentData()
        self.session.call(lambda kb: kb.set_screen_language(chinese), label=tr("Screen language"))

    def toggle_sysinfo(self, on: bool):
        from ...sysinfo import SysInfoPusher
        if self.pusher is not None:
            self.pusher.stop(join=False)
            self.pusher = None
        if not on:
            self.sys_values.setText("")
            return
        if self.session.kb is None:
            self.session.error.emit(tr("No keyboard connected"))
            self.sysinfo.setChecked(False)
            return
        collector = None
        if self.session.fake:
            from ...fake import FakeCollector
            collector = FakeCollector()
        page = self

        def on_info(info, vals):
            text = tr("CPU {cpu} %, {temp} C, memory {mu} of {mt} GB, disk {df} of {dt} GB free").format(
                cpu=vals["cpu_pct"], temp=vals["cpu_temp"], mu=vals["mem_used_gb"], mt=vals["mem_total_gb"],
                df=vals["disk_free_gb"], dt=vals["disk_total_gb"])
            page.session.status_from_thread(text, target=page.sys_values)

        def on_error(e):
            page.session.status_from_thread(tr("System info stopped: {err}").format(err=e), error=True)

        self.pusher = SysInfoPusher(self.session.kb, interval=self.interval.value(),
                                    net_unit=self.net_unit.currentData(), collector=collector,
                                    on_info=on_info, on_error=on_error)
        self.pusher.start()

    def shutdown(self):
        if self.pusher is not None:
            self.pusher.stop(join=True, timeout=1)
            self.pusher = None
