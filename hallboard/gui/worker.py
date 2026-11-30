"""One worker thread with a queue: every hardware call runs here, never on the GUI thread."""
from __future__ import annotations

import itertools
import queue
import traceback
from typing import Any, Callable

from PySide6.QtCore import QThread, Signal


class Worker(QThread):
    """submit(fn, ...) runs fn(*args, **kw) in this thread and calls on_done(result) or on_error(message)
    in the GUI thread. With progress=True fn gets a `progress(fraction, text="")` keyword argument whose
    reports reach on_progress in the GUI thread."""

    _done = Signal(int, object)
    _failed = Signal(int, str)
    _progress = Signal(int, float, str)
    busy_changed = Signal(bool, str)      # busy, label of the running job
    job_failed = Signal(str, str)         # label, message
    job_progress = Signal(float, str)     # fraction, text (any job that reports progress)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.q: queue.Queue = queue.Queue()
        self._ids = itertools.count(1)
        self._jobs: dict[int, tuple] = {}
        self._pending = 0
        self._done.connect(self._on_done)
        self._failed.connect(self._on_failed)
        self._progress.connect(self._on_progress)

    # ---- GUI thread ----
    def submit(self, fn: Callable, *args, on_done: Callable[[Any], None] | None = None,
               on_error: Callable[[str], None] | None = None, on_progress: Callable[[float, str], None] | None = None,
               progress: bool = False, label: str = "", **kw) -> int:
        jid = next(self._ids)
        self._jobs[jid] = (on_done, on_error, on_progress, label)
        self._pending += 1
        if self._pending == 1:
            self.busy_changed.emit(True, label)
        self.q.put((jid, fn, args, kw, progress))
        return jid

    @property
    def pending(self) -> int:
        return self._pending

    def stop(self, wait_ms: int = 3000):
        self.q.put(None)
        self.wait(wait_ms)

    def _finish(self, jid):
        job = self._jobs.pop(jid, (None, None, None, ""))
        self._pending = max(0, self._pending - 1)
        if self._pending == 0:
            self.busy_changed.emit(False, "")
        return job

    def _on_done(self, jid, result):
        on_done = self._finish(jid)[0]
        if on_done:
            on_done(result)

    def _on_failed(self, jid, msg):
        _d, on_error, _p, label = self._finish(jid)
        if on_error:
            on_error(msg)
        self.job_failed.emit(label, msg)

    def _on_progress(self, jid, frac, text):
        job = self._jobs.get(jid)
        if job and job[2]:
            job[2](frac, text)
        self.job_progress.emit(frac, text)

    # ---- worker thread ----
    def run(self):
        while True:
            item = self.q.get()
            if item is None:
                break
            jid, fn, args, kw, progress = item
            if progress:
                kw["progress"] = lambda f, text="", jid=jid: self._progress.emit(jid, float(f), str(text))
            try:
                res = fn(*args, **kw)
            except Exception as e:  # reported in the GUI, the thread keeps running
                msg = str(e) or type(e).__name__
                if not isinstance(e, (IOError, OSError, ValueError, ConnectionError, RuntimeError, KeyError)):
                    msg = f"{type(e).__name__}: {msg}"
                    traceback.print_exc()
                self._failed.emit(jid, msg)
            else:
                self._done.emit(jid, res)
