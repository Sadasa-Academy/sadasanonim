"""Menjalankan pekerjaan berat (pindai, anonimkan, pulihkan) di thread terpisah agar UI tidak membeku."""

from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QThread, Signal


class _Job(QObject):
    progress = Signal(str, float)
    done = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, fn: Callable[..., Any]):
        super().__init__()
        self.fn = fn

    def run(self) -> None:
        from ..engine import Cancelled, _safe_error
        try:
            result = self.fn(lambda msg, frac: self.progress.emit(msg, float(frac)))
        except Cancelled:
            self.cancelled.emit()
            return
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self.failed.emit(_safe_error(exc))
            return
        self.done.emit(result)


class Runner(QObject):
    """Satu pekerjaan latar belakang. `fn(progress)` dijalankan di QThread."""

    progress = Signal(str, float)
    done = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, fn: Callable[..., Any], parent=None):
        super().__init__(parent)
        self.thread = QThread()
        self.job = _Job(fn)
        self.job.moveToThread(self.thread)
        self.thread.started.connect(self.job.run)
        self.job.progress.connect(self.progress)
        for sig, out in ((self.job.done, self.done), (self.job.failed, self.failed), (self.job.cancelled, self.cancelled)):
            sig.connect(out)
            sig.connect(self.thread.quit)
        self.thread.finished.connect(self.job.deleteLater)

    def start(self) -> None:
        self.thread.start()

    def wait(self, ms: int = 60000) -> bool:
        return self.thread.wait(ms)
