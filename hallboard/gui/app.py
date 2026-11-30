"""Main window, tray icon and the GUI entry point."""
from __future__ import annotations

import sys

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QListWidget, QMainWindow,
                               QMenu, QProgressBar, QPushButton, QStackedWidget, QSystemTrayIcon, QVBoxLayout,
                               QWidget)

from .. import i18n
from ..i18n import tr
from ..settings import PROFILE_COUNT
from . import theme
from .dialogs import FactoryResetDialog
from .pages.display_page import DisplayPage
from .pages.fn_page import FnPage
from .pages.keyboard_page import KeyboardPage
from .pages.light_page import LightPage
from .pages.local_page import LocalPage
from .pages.macro_page import MacroPage
from .pages.more_page import MorePage
from .pages.sync_page import SyncPage
from .session import Session

PAGES = (("keyboard", "Keyboard settings"), ("fn", "Fn layer"), ("macro", "Macro editor"),
         ("display", "Display"), ("light", "Lighting"), ("sync", "Light sync"),
         ("local", "Local configuration"), ("more", "More"))


def app_icon(color: str = "#5b8cff") -> QIcon:
    icon = QIcon.fromTheme("input-keyboard")
    if not icon.isNull():
        return icon
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 14, 56, 36, 7, 7)
    p.setBrush(QColor("#ffffff"))
    for row in range(2):
        for col in range(5):
            p.drawRoundedRect(9 + col * 10, 19 + row * 10, 7, 7, 2, 2)
    p.drawRoundedRect(17, 40, 30, 6, 2, 2)
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self, session: Session, qs: QSettings):
        super().__init__()
        self.session, self.qs = session, qs
        self.quitting = False
        self._shut = False
        self.profile_actions: list[QAction] = []
        self.tray: QSystemTrayIcon | None = None
        self.setWindowTitle("Hallboard" + (" " + tr("(simulated keyboard)") if session.fake else ""))
        self.setWindowIcon(app_icon())
        self.resize(1280, 860)
        self.setMinimumSize(1060, 720)

        root = QWidget()
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(220)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 8)
        brand = QLabel("Hallboard")
        brand.setObjectName("brand")
        sl.addWidget(brand)
        sub = QLabel(tr("Magnetic keyboard settings"))
        sub.setObjectName("brandSub")
        sub.setWordWrap(True)
        sl.addWidget(sub)
        self.nav = QListWidget()
        for _pid, title in PAGES:
            self.nav.addItem(tr(title))
        sl.addWidget(self.nav, 1)
        devcard = QFrame()
        devcard.setObjectName("deviceCard")
        dl = QVBoxLayout(devcard)
        self.dev_name = QLabel("TK75 V5")
        self.dev_name.setObjectName("deviceName")
        self.dev_state = QLabel(tr("Connecting..."))
        self.dev_state.setWordWrap(True)
        dl.addWidget(self.dev_name)
        dl.addWidget(self.dev_state)
        sl.addWidget(devcard)
        reset = QPushButton(tr("Restore factory settings"))
        reset.setObjectName("resetLink")
        reset.setCursor(Qt.PointingHandCursor)
        reset.clicked.connect(self.factory_reset)
        sl.addWidget(reset)
        h.addWidget(side)

        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(0)
        header = QFrame()
        header.setObjectName("header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 10, 16, 10)
        self.title = QLabel()
        self.title.setObjectName("pageTitle")
        hl.addWidget(self.title)
        hl.addStretch(1)
        hl.addWidget(QLabel(tr("Profile")))
        self.profile = QComboBox()
        for i in range(PROFILE_COUNT):
            self.profile.addItem(tr("Profile {n}").format(n=i + 1), i)
        self.profile.activated.connect(lambda i: self.session.switch_profile(i))
        hl.addWidget(self.profile)
        self.read_btn = QPushButton(tr("Read device configuration"))
        self.read_btn.setObjectName("primary")
        self.read_btn.clicked.connect(self.read_device)
        hl.addWidget(self.read_btn)
        ml.addWidget(header)

        self.stack = QStackedWidget()
        self.pages = {
            "keyboard": KeyboardPage(session), "fn": FnPage(session), "macro": MacroPage(session),
            "display": DisplayPage(session), "light": LightPage(session), "sync": SyncPage(session),
            "local": LocalPage(session), "more": MorePage(session, qs),
        }
        for pid, _t in PAGES:
            self.stack.addWidget(self.pages[pid])
        ml.addWidget(self.stack, 1)
        h.addWidget(main, 1)
        self.nav.currentRowChanged.connect(self._page_changed)
        self.nav.setCurrentRow(0)

        sb = self.statusBar()
        self.status_label = QLabel(tr("Ready"))
        sb.addWidget(self.status_label, 1)
        self.busy_label = QLabel("")
        self.busy_label.setObjectName("muted")
        sb.addPermanentWidget(self.busy_label)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(180)
        self.progress.setVisible(False)
        sb.addPermanentWidget(self.progress)
        self._clear_timer = QTimer(self)
        self._clear_timer.setSingleShot(True)
        self._clear_timer.timeout.connect(lambda: self._set_status(tr("Ready")))

        more: MorePage = self.pages["more"]
        more.theme_changed.connect(self.set_theme)
        more.tray_changed.connect(self.set_tray)
        more.factory_reset_requested.connect(self.factory_reset)
        session.status.connect(self._set_status)
        session.error.connect(self._set_error)
        session.connected.connect(self._connected)
        session.connection_failed.connect(self._connection_failed)
        session.profile_changed.connect(self._profile_changed)
        session.worker.busy_changed.connect(self._busy)
        session.worker.job_progress.connect(self._job_progress)

    # ---------- status ----------
    def _set_status(self, text):
        self.status_label.setObjectName("")
        self.status_label.setStyleSheet("")
        self.status_label.setText(text)
        self._clear_timer.start(8000)

    def _set_error(self, text):
        self.status_label.setStyleSheet(f"color: {theme.colors()['danger']};")
        self.status_label.setText(tr("Error: {msg}").format(msg=text))
        self._clear_timer.start(15000)

    def _busy(self, busy, label):
        self.busy_label.setText(tr("Working: {what}").format(what=label) if busy and label else
                                (tr("Working...") if busy else ""))
        if not busy:
            self.progress.setVisible(False)
        self.read_btn.setEnabled(not busy)

    def _job_progress(self, frac, text):
        self.progress.setVisible(True)
        self.progress.setValue(int(frac * 100))
        if text:
            self.progress.setFormat(f"{text} %p%")

    # ---------- device ----------
    def _connected(self, info):
        self.dev_state.setText(self.session.connection_name + "\n" + tr("Firmware V{fw:X}").format(fw=info["usb"]))

    def _connection_failed(self, msg):
        self.dev_state.setText(tr("Not connected"))
        self._set_error(tr("Keyboard not found ({msg}). Plug it in with the USB cable and click Read device "
                           "configuration.").format(msg=msg))

    def _profile_changed(self, n):
        self.profile.setCurrentIndex(n)
        if self.tray:
            for a in self.profile_actions:
                a.setChecked(a.data() == n)

    def read_device(self):
        if self.session.kb is None:
            self.session.connect_device()
        else:
            self.session.read_all()

    def factory_reset(self):
        d = FactoryResetDialog(self)
        self.last_dialog = d
        if d.exec():
            self.session.factory_reset()

    def _page_changed(self, i):
        self.stack.setCurrentIndex(i)
        self.title.setText(tr(PAGES[i][1]))

    def show_page(self, pid: str):
        self.nav.setCurrentRow([p for p, _ in PAGES].index(pid))

    # ---------- theme, tray ----------
    def set_theme(self, name):
        self.qs.setValue("theme", name)
        theme.apply(QApplication.instance(), name)
        self.update()
        for w in self.findChildren(QWidget):
            w.update()

    def set_tray(self, on: bool):
        if on and self.tray is None and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(app_icon(), self)
            self.tray.setToolTip("Hallboard")
            menu = QMenu()
            menu.addAction(tr("Open Hallboard"), self.show_window)
            menu.addSeparator()
            group = QActionGroup(menu)
            self.profile_actions = []
            for i in range(PROFILE_COUNT):
                a = QAction(tr("Profile {n}").format(n=i + 1), menu, checkable=True)
                a.setData(i)
                a.setChecked(i == self.session.profile)
                a.triggered.connect(lambda _=False, i=i: self.session.switch_profile(i))
                group.addAction(a)
                menu.addAction(a)
                self.profile_actions.append(a)
            menu.addSeparator()
            menu.addAction(tr("Quit"), self.quit)
            self.tray_menu = menu
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(self._tray_activated)
            self.tray.show()
        elif not on and self.tray is not None:
            self.tray.hide()
            self.tray.deleteLater()
            self.tray = None

    def _tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            if self.isVisible():
                self.hide()
            else:
                self.show_window()

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit(self):
        self.quitting = True
        self.close()
        QApplication.instance().quit()

    def closeEvent(self, ev):
        if not self.quitting and self.tray is not None and self.qs.value("close_to_tray", True, bool):
            self.hide()
            ev.ignore()
            return
        self.shutdown()
        super().closeEvent(ev)

    def shutdown(self):
        if self._shut:
            return
        self._shut = True
        for pid in ("display", "sync"):
            self.pages[pid].shutdown()
        self.session.close()


def make_app(argv=None) -> tuple[QApplication, QSettings]:
    app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("Hallboard")
    app.setOrganizationName("hallboard")
    app.setDesktopFileName("hallboard")
    app.setQuitOnLastWindowClosed(False)
    qs = QSettings("hallboard", "hallboard")
    i18n.set_language(qs.value("language", "", str) or None)
    theme.apply(app, qs.value("theme", "system", str))
    return app, qs


def run(fake: bool = False, tray: bool = False, backup: str | None = None) -> int:
    app, qs = make_app()
    session = Session(fake=fake, backup=backup)
    win = MainWindow(session, qs)
    want_tray = qs.value("tray", True, bool) or tray
    win.set_tray(want_tray)
    if not (tray and win.tray is not None):
        win.show()
    app.aboutToQuit.connect(lambda: (not win.quitting) and win.shutdown())
    app.lastWindowClosed.connect(lambda: win.tray is None and app.quit())
    session.connect_device()
    return app.exec()
