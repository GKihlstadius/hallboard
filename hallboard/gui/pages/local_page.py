"""Local configuration: save the whole keyboard configuration to a JSON file and write it back."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QCheckBox, QFileDialog, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QMessageBox,
                               QProgressBar, QVBoxLayout, QWidget)

from ... import config
from ...i18n import tr
from ..widgets import banner, button, muted

PART_NAMES = {"settings": "Device settings", "light": "Main and side light", "keys": "Key maps of all profiles",
              "magnetism": "Magnetic switches of all profiles", "fn": "Fn layers (Windows and Mac)",
              "macro": "Macro", "userpic": "Per-key pictures"}


class LocalPage(QWidget):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.setObjectName("page")
        self.loaded: dict | None = None
        self.loaded_path: Path | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.addWidget(banner(tr("A configuration file holds everything on the keyboard: all three profiles with "
                                "their key maps and magnetic switch settings, both Fn layers, the macro, the "
                                "lights, the per-key pictures and the device settings. Files stay on this "
                                "computer."), "info"))
        row = QHBoxLayout()
        lay.addLayout(row)

        g1 = QGroupBox(tr("Save"))
        l1 = QVBoxLayout(g1)
        l1.addWidget(muted(tr("Reads everything from the keyboard and saves it as a JSON file. Reading the "
                              "magnetic switches switches through the profiles and back.")))
        l1.addWidget(button(tr("Save device configuration..."), self.save_config, "primary"))
        l1.addWidget(button(tr("Export a backup..."), self.export_backup))
        l1.addStretch(1)
        row.addWidget(g1, 1)

        g2 = QGroupBox(tr("Load and apply"))
        l2 = QVBoxLayout(g2)
        l2.addWidget(button(tr("Load configuration file..."), self.load_config))
        self.summary = muted(tr("No file loaded."))
        l2.addWidget(self.summary)
        self.part_boxes: dict[str, QCheckBox] = {}
        grid = QGridLayout()
        for i, part in enumerate(config.PARTS):
            cb = QCheckBox(tr(PART_NAMES[part]))
            cb.setChecked(True)
            cb.setEnabled(False)
            self.part_boxes[part] = cb
            grid.addWidget(cb, i // 2, i % 2)
        l2.addLayout(grid)
        self.apply_btn = button(tr("Write to keyboard"), self.apply_config, "primary")
        self.apply_btn.setEnabled(False)
        l2.addWidget(self.apply_btn)
        l2.addStretch(1)
        row.addWidget(g2, 1)

        self.progress = QProgressBar()
        self.progress.setValue(0)
        lay.addWidget(self.progress)
        self.state = QLabel("")
        lay.addWidget(self.state)
        lay.addStretch(1)

    def _progress(self, f, text):
        self.progress.setValue(int(f * 100))
        if text:
            self.state.setText(tr("Working: {what}").format(what=tr(text)))

    # ---------- save ----------
    def _snapshot(self, path: Path, label: str):
        def job(kb, progress):
            cfg = config.snapshot(kb, progress=progress)
            config.save(cfg, path)
            return path

        def ok(p):
            self.progress.setValue(100)
            self.state.setText(tr("Saved {file}").format(file=p))
            self.session.status.emit(tr("Saved {file}").format(file=p))

        self.session.call(job, done=ok, progress=True, on_progress=self._progress, label=label)

    def save_config(self, path=None):
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, tr("Save device configuration"),
                                                  str(Path.home() / "hallboard-config.json"), "JSON (*.json)")
        if path:
            self._snapshot(Path(path), tr("Save device configuration"))

    def export_backup(self, path=None):
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, tr("Export a backup"),
                                                  str(Path.home() / config.default_backup_name()), "JSON (*.json)")
        if path:
            self._snapshot(Path(path), tr("Backup"))

    # ---------- load and apply ----------
    def load_config(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, tr("Load configuration file"), str(Path.home()),
                                                  "JSON (*.json)")
        if not path:
            return
        try:
            cfg = config.load(path)
        except Exception as e:
            self.session.error.emit(tr("Cannot use {file}: {err}").format(file=path, err=e))
            return
        self.loaded, self.loaded_path = cfg, Path(path)
        have = set(config.parts_in(cfg))
        for part, cb in self.part_boxes.items():
            cb.setEnabled(part in have)
            cb.setChecked(part in have)
        dev = cfg.get("device", {})
        self.summary.setText(tr("{file}\nSaved {when}, firmware V{fw:X}, {n} profile(s)").format(
            file=self.loaded_path.name, when=cfg.get("created", "?"), fw=dev.get("usb", 0),
            n=len(cfg.get("profiles", []))))
        self.apply_btn.setEnabled(True)

    def apply_config(self, confirm: bool = True):
        if not self.loaded:
            return
        parts = [p for p, cb in self.part_boxes.items() if cb.isChecked() and cb.isEnabled()]
        if not parts:
            self.session.error.emit(tr("Choose at least one part"))
            return
        if confirm and QMessageBox.question(
                self, tr("Write to keyboard"),
                tr("Replace these parts of the keyboard's configuration?\n\n{parts}").format(
                    parts="\n".join(tr(PART_NAMES[p]) for p in parts))) != QMessageBox.Yes:
            return
        cfg = self.loaded

        def job(kb, progress):
            config.apply(kb, cfg, parts, progress=progress)
            return True

        def ok(_):
            self.progress.setValue(100)
            self.state.setText(tr("Configuration written. Reading the keyboard again."))
            self.session.read_all()

        self.session.call(job, done=ok, progress=True, on_progress=self._progress, label=tr("Write configuration"))
