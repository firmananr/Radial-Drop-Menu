"""Menjalankan job file di thread terpisah agar UI tidak freeze."""
from __future__ import annotations

import logging
import threading
import traceback
from typing import Callable

from PySide6.QtCore import QThread, Signal

from .models import TaskResult
from .services.common import Cancelled, Progress

log = logging.getLogger(__name__)


class JobThread(QThread):
    progress = Signal(int, str)
    done = Signal(object)
    crashed = Signal(str)

    def __init__(self, title: str, func: Callable[[Progress], TaskResult]):
        super().__init__()
        self.title = title
        self._func = func
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        prog = Progress(lambda pct, txt: self.progress.emit(pct, txt), self._cancel)
        try:
            self.done.emit(self._func(prog))
        except Cancelled:
            self.done.emit(TaskResult(self.title, cancelled=True))
        except Exception:
            tb = traceback.format_exc()
            log.error("Job '%s' crash:\n%s", self.title, tb)
            self.crashed.emit(tb)
