"""Structured file and GUI-streamable logging setup."""

import logging
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional


class GuiLogHandler(logging.Handler):
    """Forwards formatted log lines to a thread-safe GUI callback."""

    def __init__(self, callback: Callable[[str], None]) -> None:
        super().__init__()
        self._callback = callback

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            self._callback(msg)
        except Exception:
            self.handleError(record)


def setup_logger(
    logs_dir: Path,
    gui_callback: Optional[Callable[[str], None]] = None,
    level: int = logging.INFO,
) -> logging.Logger:
    """Configure application logger writing to daily log files and optional GUI sink."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("fun_science_studio")
    logger.setLevel(level)
    logger.propagate = False

    # Clear existing handlers to avoid duplicate lines on reload
    logger.handlers.clear()

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )

    log_file = logs_dir / f"studio_{datetime.now().strftime('%Y%m%d')}.log"
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    if gui_callback is not None:
        gui_handler = GuiLogHandler(gui_callback)
        gui_handler.setFormatter(formatter)
        logger.addHandler(gui_handler)

    return logger