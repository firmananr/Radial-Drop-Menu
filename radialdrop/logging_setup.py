from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from .config import log_path


def setup_logging(debug: bool = False) -> None:
    root = logging.getLogger("radialdrop")
    if root.handlers:
        return
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    fh = RotatingFileHandler(log_path(), maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if sys.stderr:  # pythonw.exe tidak punya stderr
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)

    def hook(exc_type, exc, tb):
        root.critical("Uncaught exception", exc_info=(exc_type, exc, tb))
        if sys.__excepthook__:
            sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = hook
