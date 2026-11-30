"""The drawn TK75 keyboard: selection, labels, state colours, per-key colours and travel bars."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import keys as K
from . import theme

X0, Y0, X1, Y1 = -0.15, -0.4, 16.95, 6.4   # drawing bounds in key units
GAP = 0.07
PITCH = 46.0

KEYS: tuple[K.LayoutKey, ...] = K.LAYOUT
ALL_POSITIONS: tuple[int, ...] = tuple(k.pos for k in KEYS)
KNOB_SET = set(K.KNOB_POSITIONS)


def _luma(c: QColor) -> float:
    return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()


class KeyboardView(QWidget):
    selection_changed = Signal(list)
    painted = Signal(int)
    picked = Signal(int)

    def __init__(self, parent=None, multi: bool = True):
        super().__init__(parent)
        self.multi = multi
        self.selection: list[int] = []
        self.labels: dict[int, str] = {}
        self.sublabels: dict[int, str] = {}
        self.badges: dict[int, str] = {}
        self.marks: dict[int, str] = {}          # modified, disabled, locked, special
        self.colors: dict[int, QColor] = {}      # per-key fill (painter, animation preview)
        self.bars: dict[int, float] = {}         # 0..1 from the bottom
        self.bar_done: set[int] = set()
        self.enabled_positions: set[int] = set(ALL_POSITIONS)
        self.paint_mode = False
        self.interactive = True
        self.show_knob = True
        self._drag_start: QPointF | None = None
        self._drag_now: QPointF | None = None
        self._painting = False
        self.setMouseTracking(False)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setMinimumSize(560, 210)
        self.setFocusPolicy(Qt.NoFocus)

    # ---------- geometry ----------
    def sizeHint(self) -> QSize:
        return QSize(860, 330)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, w: int) -> int:
        return int(w * (Y1 - Y0) / (X1 - X0))

    def _unit(self) -> tuple[float, float, float]:
        u = min(self.width() / (X1 - X0), self.height() / (Y1 - Y0))
        ox = (self.width() - u * (X1 - X0)) / 2 - X0 * u
        oy = (self.height() - u * (Y1 - Y0)) / 2 - Y0 * u
        return u, ox, oy

    def key_rect(self, k: K.LayoutKey) -> QRectF:
        """From the vendor SVG rectangle (46 px per key unit, origin 1, 11), which is authoritative."""
        u, ox, oy = self._unit()
        s = u / PITCH
        x, y, w, h = k.px
        if not any(k.px):
            return QRectF(ox + (k.x + GAP) * u, oy + (k.y + GAP) * u, (k.w - 2 * GAP) * u, (k.h - 2 * GAP) * u)
        return QRectF(ox + (x - 1) * s, oy + (y - 11) * s, w * s, h * s)

    def _knob_circle(self) -> QRectF:
        u, ox, oy = self._unit()
        cx, cy, r = K.KNOB["cx"], K.KNOB["cy"], K.KNOB["r"]
        return QRectF(ox + (cx - r) * u, oy + (cy - r) * u, 2 * r * u, 2 * r * u)

    def key_path(self, k: K.LayoutKey) -> QPainterPath:
        path = QPainterPath()
        r = self.key_rect(k)
        if k.knob:
            circ = QPainterPath()
            circ.addEllipse(self._knob_circle())
            path.addRect(r)
            return path.intersected(circ)
        rad = max(2.0, r.height() * 0.12)
        path.addRoundedRect(r, rad, rad)
        return path

    def key_at(self, pt: QPointF) -> int | None:
        for k in KEYS:
            if k.knob and not self.show_knob:
                continue
            if self.key_path(k).contains(pt):
                return k.pos
        return None

    def center_of(self, pos: int) -> QPointF:
        for k in KEYS:
            if k.pos == pos:
                return self.key_rect(k).center()
        return QPointF()

    # ---------- state ----------
    def set_selection(self, positions, emit: bool = True):
        sel = [p for p in positions if p in self.enabled_positions]
        if sel != self.selection:
            self.selection = sel
            self.update()
            if emit:
                self.selection_changed.emit(list(sel))

    def select_all(self):
        self.set_selection([p for p in ALL_POSITIONS if p not in KNOB_SET or self.show_knob])

    def clear_selection(self):
        self.set_selection([])

    def clear_overlays(self):
        self.labels.clear()
        self.sublabels.clear()
        self.badges.clear()
        self.marks.clear()
        self.colors.clear()
        self.bars.clear()
        self.bar_done.clear()
        self.update()

    # ---------- painting ----------
    def paintEvent(self, ev):
        t = theme.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        u, ox, oy = self._unit()
        board = QRectF(ox + X0 * u, oy + (Y0 + 0.05) * u, (X1 - X0) * u, (Y1 - Y0 - 0.1) * u)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t["board"]))
        p.drawRoundedRect(board, u * 0.25, u * 0.25)
        if self.show_knob:
            p.setBrush(QColor(t["key_border"]))
            p.drawEllipse(self._knob_circle().adjusted(-u * 0.04, -u * 0.04, u * 0.04, u * 0.04))
        base_font = QFont(self.font())
        for k in KEYS:
            if k.knob and not self.show_knob:
                continue
            self._paint_key(p, k, u, t, base_font)
        if self._drag_start is not None and self._drag_now is not None and not self.paint_mode:
            r = QRectF(self._drag_start, self._drag_now).normalized()
            p.setPen(QPen(QColor(t["accent"]), 1, Qt.DashLine))
            fill = QColor(t["accent"])
            fill.setAlpha(40)
            p.setBrush(fill)
            p.drawRect(r)
        p.end()

    def _paint_key(self, p: QPainter, k: K.LayoutKey, u: float, t: dict, base_font: QFont):
        pos = k.pos
        r = self.key_rect(k)
        path = self.key_path(k)
        mark = self.marks.get(pos)
        fill = QColor(t["key"])
        if mark == "modified":
            fill = QColor(t["accent"]).darker(130) if not theme.is_dark() else QColor(t["accent"]).darker(170)
        elif mark == "disabled":
            fill = QColor(t["disabled_key"])
        elif mark == "locked":
            fill = QColor(t["locked_key"])
        elif mark == "special":
            fill = QColor(t["ok"]).darker(160)
        if pos in self.colors:
            fill = QColor(self.colors[pos])
        enabled = pos in self.enabled_positions
        if not enabled:
            fill = QColor(fill)
            fill.setAlpha(110)
        p.setPen(QPen(QColor(t["key_border"]), max(1.0, u * 0.03)))
        p.setBrush(fill)
        p.drawPath(path)
        frac = self.bars.get(pos)
        if frac is not None and frac > 0:
            bar = QRectF(r.left(), r.bottom() - r.height() * min(1.0, frac), r.width(), r.height() * min(1.0, frac))
            clip = QPainterPath()
            clip.addRect(bar)
            col = QColor(t["ok"] if pos in self.bar_done else t["accent"])
            col.setAlpha(200)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawPath(path.intersected(clip))
        elif pos in self.bar_done:
            col = QColor(t["ok"])
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawPath(path)
        if pos in self.selection:
            p.setPen(QPen(QColor(t["accent"]) if not self.colors else QColor("#ffffff"), max(2.0, u * 0.06)))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            if self.colors:
                p.setPen(QPen(QColor("#000000"), 1))
                p.drawPath(path)
        if k.knob:
            return
        text_col = QColor(t["key_text"])
        if pos in self.colors or mark == "special":
            text_col = QColor("#111111") if _luma(fill) > 140 else QColor("#f4f4f4")
        if not enabled:
            text_col.setAlpha(120)
        p.setPen(text_col)
        label = self.labels.get(pos, k.label)
        sub = self.sublabels.get(pos)
        f = QFont(base_font)
        size = max(6.0, u * 0.22)
        f.setPointSizeF(size)
        p.setFont(f)
        inner = r.adjusted(u * 0.06, u * 0.04, -u * 0.06, -u * 0.04)
        if self.badges.get(pos):
            inner = inner.adjusted(0, u * 0.14, 0, 0)
        fm = QFontMetrics(f)
        if sub:
            top = QRectF(inner.left(), inner.top(), inner.width(), inner.height() * 0.55)
            p.drawText(top, Qt.AlignCenter, fm.elidedText(label, Qt.ElideRight, int(top.width())))
            f2 = QFont(base_font)
            f2.setPointSizeF(max(5.5, u * 0.16))
            p.setFont(f2)
            fm2 = QFontMetrics(f2)
            bot = QRectF(inner.left(), inner.top() + inner.height() * 0.5, inner.width(), inner.height() * 0.5)
            acc = QColor(t["accent"]).lighter(170) if pos not in self.colors else text_col
            p.setPen(acc)
            p.drawText(bot, Qt.AlignCenter, fm2.elidedText(sub, Qt.ElideRight, int(bot.width())))
        else:
            if fm.horizontalAdvance(label) > inner.width():
                f.setPointSizeF(max(5.5, size * 0.78))
                p.setFont(f)
                fm = QFontMetrics(f)
            if fm.horizontalAdvance(label) > inner.width() and " " in label and k.h >= 1:
                p.drawText(inner, Qt.AlignCenter | Qt.TextWordWrap, label)
            else:
                p.drawText(inner, Qt.AlignCenter, fm.elidedText(label, Qt.ElideRight, int(inner.width())))
        badge = self.badges.get(pos)
        if badge:
            f3 = QFont(base_font)
            f3.setPointSizeF(max(5.0, u * 0.14))
            p.setFont(f3)
            p.setPen(QColor(t["warn"]) if not theme.is_dark() else QColor(t["warn"]).lighter(120))
            p.drawText(r.adjusted(u * 0.06, u * 0.02, 0, 0), Qt.AlignLeft | Qt.AlignTop, badge)

    # ---------- mouse ----------
    def mousePressEvent(self, ev):
        if not self.interactive:
            return
        pos = self.key_at(ev.position())
        if self.paint_mode:
            if pos is not None and pos in self.enabled_positions:
                if ev.button() == Qt.RightButton:
                    self.picked.emit(pos)
                else:
                    self._painting = True
                    self.painted.emit(pos)
            return
        if ev.button() != Qt.LeftButton:
            return
        mods = ev.modifiers()
        if pos is not None and pos in self.enabled_positions:
            if self.multi and mods & (Qt.ControlModifier | Qt.ShiftModifier):
                sel = list(self.selection)
                if pos in sel:
                    sel.remove(pos)
                else:
                    sel.append(pos)
                self.set_selection(sel)
            else:
                self.set_selection([pos])
        elif self.multi:
            self._drag_start = ev.position()
            self._drag_now = ev.position()
            if not mods & (Qt.ControlModifier | Qt.ShiftModifier):
                self.set_selection([])

    def mouseMoveEvent(self, ev):
        if self.paint_mode and self._painting:
            pos = self.key_at(ev.position())
            if pos is not None and pos in self.enabled_positions:
                self.painted.emit(pos)
            return
        if self._drag_start is not None:
            self._drag_now = ev.position()
            self.update()

    def mouseReleaseEvent(self, ev):
        self._painting = False
        if self._drag_start is not None and self._drag_now is not None:
            r = QRectF(self._drag_start, self._drag_now).normalized()
            hit = [k.pos for k in KEYS if (not k.knob or self.show_knob) and r.intersects(self.key_rect(k))]
            sel = list(self.selection)
            for p in hit:
                if p not in sel:
                    sel.append(p)
            self._drag_start = self._drag_now = None
            self.set_selection(sel)
            self.update()
