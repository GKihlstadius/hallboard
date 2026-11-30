"""Light and dark theme: a palette, a style sheet and the colours the drawn widgets use."""
from __future__ import annotations

from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtCore import Qt

LIGHT = {
    "bg": "#eef0f3", "surface": "#ffffff", "surface2": "#e4e7ec", "border": "#cfd4dc", "text": "#1b1f27",
    "muted": "#5d6574", "accent": "#2f6fdb", "accent_text": "#ffffff", "accent_soft": "#d6e3fa",
    "warn": "#c98a0b", "warn_soft": "#fbefd2", "danger": "#c93c37", "ok": "#2f9e5d", "sidebar": "#1f2430",
    "sidebar_text": "#c9cfdb", "sidebar_active": "#2f6fdb", "key": "#2b303b", "key_text": "#eef1f6",
    "key_border": "#151820", "board": "#d5d9e0", "disabled_key": "#7a5a10", "locked_key": "#474d5a",
}
DARK = {
    "bg": "#15171c", "surface": "#1d2027", "surface2": "#272b34", "border": "#353a46", "text": "#e5e8ee",
    "muted": "#959caa", "accent": "#5b8cff", "accent_text": "#0d1220", "accent_soft": "#22304f",
    "warn": "#e0a526", "warn_soft": "#3a3018", "danger": "#e5615b", "ok": "#4cc17f", "sidebar": "#0f1115",
    "sidebar_text": "#aeb5c2", "sidebar_active": "#5b8cff", "key": "#2d323d", "key_text": "#eef1f6",
    "key_border": "#0b0d11", "board": "#0f1115", "disabled_key": "#6b500f", "locked_key": "#3a3f4a",
}

_current = dict(LIGHT)
_name = "light"


def colors() -> dict[str, str]:
    return _current


def c(name: str) -> QColor:
    return QColor(_current[name])


def is_dark() -> bool:
    return _name == "dark"


def system_is_dark() -> bool:
    app = QGuiApplication.instance()
    if app is None:
        return False
    try:
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:
        return app.palette().color(QPalette.Window).lightness() < 128


def style_sheet(t: dict[str, str]) -> str:
    return f"""
QWidget {{ color: {t['text']}; font-size: 10pt; }}
QMainWindow, QDialog, #page {{ background: {t['bg']}; }}
#sidebar {{ background: {t['sidebar']}; }}
#sidebar QListWidget {{ background: transparent; border: none; color: {t['sidebar_text']}; outline: 0; }}
#sidebar QListWidget::item {{ padding: 9px 14px; border-radius: 6px; margin: 1px 8px; }}
#sidebar QListWidget::item:selected {{ background: {t['sidebar_active']}; color: white; }}
#sidebar QListWidget::item:hover:!selected {{ background: rgba(255,255,255,0.07); }}
#brand {{ color: white; font-size: 17pt; font-weight: 600; padding: 14px 16px 2px 16px; }}
#brandSub {{ color: {t['sidebar_text']}; padding: 0 16px 10px 16px; font-size: 9pt; }}
#deviceCard {{ background: rgba(255,255,255,0.06); border-radius: 8px; margin: 8px; }}
#deviceCard QLabel {{ color: {t['sidebar_text']}; }}
#deviceName {{ color: white; font-weight: 600; font-size: 11pt; }}
#resetLink {{ color: {t['sidebar_text']}; background: transparent; border: none; text-align: left; padding: 8px 16px; }}
#resetLink:hover {{ color: white; text-decoration: underline; }}
#header {{ background: {t['surface']}; border-bottom: 1px solid {t['border']}; }}
#pageTitle {{ font-size: 14pt; font-weight: 600; }}
#card, QGroupBox {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px; }}
QGroupBox {{ margin-top: 14px; padding: 10px 8px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {t['muted']}; font-weight: 600; }}
#muted, .muted {{ color: {t['muted']}; }}
#banner {{ background: {t['warn_soft']}; border: 1px solid {t['warn']}; border-radius: 6px; padding: 8px 10px; }}
#infoBanner {{ background: {t['accent_soft']}; border: 1px solid {t['accent']}; border-radius: 6px; padding: 8px 10px; }}
QPushButton {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 6px; padding: 6px 12px; }}
QPushButton:hover {{ border-color: {t['accent']}; }}
QPushButton:pressed {{ background: {t['accent_soft']}; }}
QPushButton:checked {{ background: {t['accent']}; color: {t['accent_text']}; border-color: {t['accent']}; }}
QPushButton:disabled {{ color: {t['muted']}; background: {t['bg']}; }}
QPushButton#primary {{ background: {t['accent']}; color: {t['accent_text']}; border-color: {t['accent']}; font-weight: 600; }}
QPushButton#primary:disabled {{ background: {t['surface2']}; color: {t['muted']}; border-color: {t['border']}; }}
QPushButton#danger {{ background: {t['danger']}; color: white; border-color: {t['danger']}; font-weight: 600; }}
QPushButton#danger:disabled {{ background: {t['surface2']}; color: {t['muted']}; border-color: {t['border']}; }}
QPushButton#chip {{ padding: 4px 2px; min-width: 34px; font-size: 9pt; }}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 5px; padding: 4px 6px; }}
QAbstractSpinBox {{ padding-right: 22px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ subcontrol-origin: border; width: 20px; background: {t['surface2']}; border-left: 1px solid {t['border']}; }}
QAbstractSpinBox::up-button {{ subcontrol-position: top right; border-top-right-radius: 5px; }}
QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; border-bottom-right-radius: 5px; }}
QAbstractSpinBox::up-arrow {{ image: url({t['_up']}); width: 10px; height: 10px; }}
QAbstractSpinBox::down-arrow {{ image: url({t['_down']}); width: 10px; height: 10px; }}
QComboBox {{ padding-right: 22px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 22px; border: none; }}
QComboBox::down-arrow {{ image: url({t['_down']}); width: 10px; height: 10px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; selection-background-color: {t['accent']}; }}
QTabWidget::pane {{ border: 1px solid {t['border']}; border-radius: 8px; background: {t['surface']}; top: -1px; }}
QTabBar::tab {{ background: transparent; padding: 8px 16px; border: none; color: {t['muted']}; font-weight: 600; }}
QTabBar::tab:selected {{ color: {t['text']}; border-bottom: 2px solid {t['accent']}; }}
QTabBar::tab:hover {{ color: {t['text']}; }}
QListWidget, QTableWidget, QTreeWidget {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 6px; }}
QListWidget#categories {{ background: {t['surface2']}; border: none; border-radius: 6px; outline: 0; }}
QListWidget#categories::item {{ padding: 10px 12px; border-radius: 5px; }}
QListWidget#categories::item:selected {{ background: {t['accent']}; color: {t['accent_text']}; }}
QHeaderView::section {{ background: {t['surface2']}; border: none; padding: 5px; color: {t['muted']}; }}
QTableWidget {{ gridline-color: {t['border']}; selection-background-color: {t['accent_soft']}; selection-color: {t['text']}; }}
QProgressBar {{ background: {t['surface2']}; border: none; border-radius: 4px; text-align: center; min-height: 14px; }}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 4px; }}
QStatusBar {{ background: {t['surface']}; border-top: 1px solid {t['border']}; }}
QStatusBar QLabel#statusError {{ color: {t['danger']}; }}
QSlider::groove:horizontal {{ height: 4px; background: {t['surface2']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {t['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {t['surface']}; border: 2px solid {t['accent']}; width: 12px; height: 12px; margin: -6px 0; border-radius: 7px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QCheckBox, QRadioButton {{ spacing: 6px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 14px; height: 14px; border: 1px solid {t['muted']}; background: {t['surface']}; }}
QCheckBox::indicator {{ border-radius: 3px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; image: url({t['_check']}); }}
QRadioButton::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; image: url({t['_dot']}); }}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ background: {t['surface2']}; border-color: {t['border']}; }}
QToolTip {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; }}
"""


def _arrows(color: str) -> tuple[str, str]:
    """Small arrow images for spin boxes and combo boxes, drawn once per colour into the temp dir."""
    import tempfile
    from pathlib import Path

    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainter, QPixmap, QPolygonF

    d = Path(tempfile.gettempdir()) / "hallboard-theme"
    d.mkdir(exist_ok=True)
    out = []
    for name, pts in (("up", ((2, 8), (12, 8), (7, 3))), ("down", ((2, 4), (12, 4), (7, 9)))):
        f = d / f"{name}-{color.lstrip('#')}.png"
        if not f.exists():
            pm = QPixmap(14, 12)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
            p.end()
            pm.save(str(f))
        out.append(f.as_posix())
    return out[0], out[1]


def _marks() -> tuple[str, str]:
    """White check mark and dot for checked check boxes and radio buttons."""
    import tempfile
    from pathlib import Path

    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainter, QPen, QPixmap

    d = Path(tempfile.gettempdir()) / "hallboard-theme"
    d.mkdir(exist_ok=True)
    check, dot = d / "check.png", d / "dot.png"
    if not check.exists():
        pm = QPixmap(14, 14)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#ffffff"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(3, 7.5), QPointF(6, 10.5), QPointF(11, 4)])
        p.end()
        pm.save(str(check))
    if not dot.exists():
        pm = QPixmap(14, 14)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(7, 7), 3, 3)
        p.end()
        pm.save(str(dot))
    return check.as_posix(), dot.as_posix()


def apply(app, name: str = "system") -> str:
    """name: system, light or dark. Returns the theme in use."""
    global _current, _name
    dark = system_is_dark() if name == "system" else name == "dark"
    _name = "dark" if dark else "light"
    _current = dict(DARK if dark else LIGHT)
    t = _current
    pal = QPalette()
    for role, key in ((QPalette.Window, "bg"), (QPalette.Base, "surface"), (QPalette.AlternateBase, "surface2"),
                      (QPalette.Text, "text"), (QPalette.WindowText, "text"), (QPalette.Button, "surface2"),
                      (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"),
                      (QPalette.HighlightedText, "accent_text"), (QPalette.ToolTipBase, "surface"),
                      (QPalette.ToolTipText, "text"), (QPalette.PlaceholderText, "muted")):
        pal.setColor(role, QColor(t[key]))
    app.setPalette(pal)
    up, down = _arrows(t["muted"])
    check, dot = _marks()
    app.setStyleSheet(style_sheet({**t, "_up": up, "_down": down, "_check": check, "_dot": dot}))
    return _name
