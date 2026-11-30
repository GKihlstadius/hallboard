"""More: versions, application settings, factory reset, about."""
from __future__ import annotations

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QScrollArea,
                               QVBoxLayout, QWidget)

from ... import __version__, autostart
from ...i18n import LANGUAGES, tr
from ..session import version_text
from ..widgets import button, muted


class MorePage(QWidget):
    theme_changed = Signal(str)
    tray_changed = Signal(bool)
    factory_reset_requested = Signal()

    def __init__(self, session, settings: QSettings, parent=None):
        super().__init__(parent)
        self.session = session
        self.qs = settings
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        lay = QHBoxLayout(body)
        col1, col2 = QVBoxLayout(), QVBoxLayout()
        lay.addLayout(col1, 1)
        lay.addLayout(col2, 1)

        dev = QGroupBox(tr("Keyboard"))
        self.dev_form = QFormLayout(dev)
        self.fields = {}
        for key, label in (("name", "Model"), ("conn", "Connection"), ("id", "Device id"), ("usb", "Firmware (USB)"),
                           ("rf", "Firmware (wireless)"), ("screen", "Firmware (screen)"),
                           ("light", "Firmware (light)"), ("sync", "Light sync support"),
                           ("profile", "Active profile")):
            lab = QLabel("-")
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.fields[key] = lab
            self.dev_form.addRow(tr(label), lab)
        self.dev_form.addRow(muted(tr("Firmware updates are not part of Hallboard: a failed flash can make the "
                                      "keyboard unusable, and the vendor's update server needs its own app.")))
        col1.addWidget(dev)

        danger = QGroupBox(tr("Factory settings"))
        dl = QVBoxLayout(danger)
        dl.addWidget(muted(tr("Erases every profile, key map, Fn layer, magnetic switch setting, macro and light "
                              "setting on the keyboard.")))
        self.reset_btn = button(tr("Restore factory settings..."), self.factory_reset_requested.emit, "danger")
        dl.addWidget(self.reset_btn, 0, Qt.AlignLeft)
        col1.addWidget(danger)
        col1.addStretch(1)

        app = QGroupBox(tr("Hallboard"))
        af = QFormLayout(app)
        self.lang = QComboBox()
        self.lang.addItem(tr("System language"), "")
        for code, name in LANGUAGES.items():
            self.lang.addItem(name, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(settings.value("language", "", str))))
        self.lang.currentIndexChanged.connect(self._lang_changed)
        af.addRow(tr("Language"), self.lang)
        self.lang_note = muted("")
        af.addRow(self.lang_note)
        self.theme = QComboBox()
        for tid, name in (("system", "Follow the system"), ("light", "Light theme"), ("dark", "Dark theme")):
            self.theme.addItem(tr(name), tid)
        self.theme.setCurrentIndex(max(0, self.theme.findData(settings.value("theme", "system", str))))
        self.theme.currentIndexChanged.connect(lambda _: self.theme_changed.emit(self.theme.currentData()))
        af.addRow(tr("Theme"), self.theme)
        self.autostart = QCheckBox(tr("Start at login (in the tray)"))
        self.autostart.setChecked(autostart.is_enabled())
        self.autostart.toggled.connect(self._autostart)
        af.addRow(self.autostart)
        self.tray = QCheckBox(tr("Show an icon in the tray"))
        self.tray.setChecked(settings.value("tray", True, bool))
        self.tray.toggled.connect(self._tray)
        af.addRow(self.tray)
        self.close_to_tray = QCheckBox(tr("Closing the window keeps Hallboard in the tray"))
        self.close_to_tray.setChecked(settings.value("close_to_tray", True, bool))
        self.close_to_tray.toggled.connect(lambda v: self.qs.setValue("close_to_tray", v))
        af.addRow(self.close_to_tray)
        col2.addWidget(app)

        about = QGroupBox(tr("About"))
        al = QVBoxLayout(about)
        text = QLabel(tr(
            "Hallboard {version}: open source settings for the Gamakay TK75 V5 magnetic keyboard on Linux. MIT "
            "license.\n\nHallboard is an independent project. It is not made by, endorsed by or affiliated with "
            "Gamakay or Rongyuan.\n\nNot included: firmware updates (a failed flash can brick the keyboard) and the "
            "vendor's online community and account (they need the vendor's servers and account).\n\nKnown "
            "firmware limit: only macro slot 1 keeps its data, so the keyboard holds one macro.").format(
            version=__version__))
        text.setWordWrap(True)
        text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        al.addWidget(text)
        col2.addWidget(about)
        col2.addStretch(1)
        for sig in (session.loaded, session.profile_changed, session.connected):
            sig.connect(self.refresh)
        self.refresh()

    def refresh(self, *_):
        s = self.session
        v = s.versions
        f = self.fields
        f["name"].setText("Gamakay TK75 V5" if s.kb else "-")
        f["conn"].setText(s.connection_name)
        f["id"].setText(str(s.info.get("id", "-")))
        f["usb"].setText(version_text(v.get("usb", 0)) if v else "-")
        f["rf"].setText(version_text(v.get("rf", 0)) if v else "-")
        f["screen"].setText(version_text(v.get("screen", 0)) if v else "-")
        f["light"].setText(version_text(v.get("light", 0)) if v else "-")
        f["sync"].setText((tr("yes") if s.light_sync else tr("no")) if v else "-")
        f["profile"].setText(str(s.profile + 1) if s.kb else "-")

    def _lang_changed(self, _):
        self.qs.setValue("language", self.lang.currentData())
        self.lang_note.setText(tr("The new language is used the next time Hallboard starts."))

    def _autostart(self, on):
        try:
            autostart.set_enabled(on)
            self.session.status.emit(tr("Starts at login") if on else tr("Does not start at login"))
        except OSError as e:
            self.session.error.emit(str(e))

    def _tray(self, on):
        self.qs.setValue("tray", on)
        self.tray_changed.emit(on)
