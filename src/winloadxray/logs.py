"""Логирование: app.log — ошибки самой программы, xray.log — вывод ядра."""
from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

LOGGER_NAME = "winloadxray"


def setup_logging(home: str) -> logging.Logger:
    """Настраивает файловый лог (512 КБ x 2 файла) в каталоге данных."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    if logger.handlers:
        return logger
    try:
        os.makedirs(home, exist_ok=True)
        handler = RotatingFileHandler(
            os.path.join(home, "app.log"), maxBytes=512 * 1024, backupCount=2, encoding="utf-8"
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        logger.addHandler(handler)
    except Exception:
        logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


def get_logger() -> logging.Logger:
    return logging.getLogger(LOGGER_NAME)
