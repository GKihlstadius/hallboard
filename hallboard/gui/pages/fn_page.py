"""Fn layer: what Fn plus a key does, per system (Windows and Mac)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ... import keys as K
from ...i18n import tr
from ..keyboard import KeyboardView
from ..picker import KeyPicker, action_label, short_label
from ..widgets import button, card, muted

POS_LABEL = {k.pos: k.label for k in K.LAYOUT}


def locked(a: K.KeyAction) -> bool:
    """Keys the vendor app refuses to change on the Fn layer: unknown system codes and Fn itself."""
    return isinstance(a, K.Unknown) or a.code() in ((10, 1, 0, 0), (10, 1, 1, 0))


class FnPage(QWidget):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.system = "win"
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        top = QHBoxLayout()
        self.kbd = KeyboardView()
        self.kbd.selection_changed.connect(self._selection_changed)
        top.addWidget(self.kbd, 1)
        side = QVBoxLayout()
        side.addWidget(QLabel(tr("Layer for")))
        self.sys_group = QButtonGroup(self)
        for i, (sid, text) in enumerate((("win", tr("Windows")), ("mac", tr("Mac")))):
            b = QPushButton(text)
            b.setCheckable(True)
            b.setChecked(i == 0)
            self.sys_group.addButton(b, i)
            side.addWidget(b)
        self.sys_group.idClicked.connect(self._system_changed)
        self.legend = muted("")
        side.addWidget(self.legend)
        side.addStretch(1)
        side.addWidget(button(tr("Clear selection"), self.kbd.clear_selection))
        side.addWidget(button(tr("Reset selected keys"), self.reset_keys,
                              tip=tr("Give the selected keys their default Fn function back")))
        sidew = QWidget()
        sidew.setLayout(side)
        sidew.setFixedWidth(200)
        top.addWidget(sidew)
        lay.addLayout(top, 4)
        c, cl = card()
        self.info = QLabel()
        self.info.setWordWrap(True)
        cl.addWidget(self.info)
        self.picker = KeyPicker(fn_layer=True)
        self.picker.applied.connect(self.apply)
        cl.addWidget(self.picker, 1)
        lay.addWidget(c, 5)
        session.fn_changed.connect(self.refresh)
        self.refresh()

    def _system_changed(self, i):
        self.system = ("win", "mac")[i]
        self.refresh()

    def refresh(self, *_):
        s = self.session
        default = K.DEFAULT_FN_WIN if self.system == "win" else K.DEFAULT_FN_MAC
        kb = self.kbd
        kb.labels.clear()
        kb.sublabels.clear()
        kb.marks.clear()
        enabled = set()
        for k in K.LAYOUT:
            a = s.fn_action_at(self.system, k.pos)
            if locked(a):
                kb.marks[k.pos] = "locked"
            else:
                enabled.add(k.pos)
            if not isinstance(a, K.Disabled):
                kb.sublabels[k.pos] = short_label(a)
            if a.code() != K.code_at(default, k.pos):
                kb.marks[k.pos] = "disabled" if isinstance(a, K.Disabled) else "modified"
        kb.enabled_positions = enabled
        kb.set_selection([p for p in kb.selection if p in enabled], emit=False)
        self.legend.setText(tr("The small text is what Fn plus the key does. Grey keys are system keys and "
                               "cannot be changed here."))
        kb.update()
        self._selection_changed(kb.selection)

    def _selection_changed(self, sel):
        if not sel:
            self.info.setText(tr("Click a key: you choose what Fn plus that key does."))
        elif len(sel) == 1:
            a = self.session.fn_action_at(self.system, sel[0])
            self.info.setText(tr("Fn + {key} now does: {action}").format(key=POS_LABEL.get(sel[0], sel[0]),
                                                                         action=action_label(a)))
        else:
            self.info.setText(tr("{n} keys selected").format(n=len(sel)))

    def apply(self, action):
        sel = list(self.kbd.selection)
        if not sel:
            self.session.error.emit(tr("Select one or more keys first"))
            return
        self.session.remap_fn(self.system, sel, action)

    def reset_keys(self):
        sel = list(self.kbd.selection)
        if not sel:
            self.session.error.emit(tr("Select one or more keys first"))
            return
        self.session.remap_fn(self.system, sel, None)
