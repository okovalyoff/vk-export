"""
Модуль логирования.
Централизованная настройка логгера для всего приложения.
"""

import logging
import sys
from pathlib import Path
from typing import Optional

_logger: Optional[logging.Logger] = None


def setup_logger(out_dir: str = "export", name: str = "vk_export") -> logging.Logger:
    """
    Настраивает и возвращает логгер приложения.

    Создаёт директорию для логов, настраивает вывод в файл и консоль.

    Args:
        out_dir: Директория для сохранения лог-файла
        name: Имя логгера

    Returns:
        logging.Logger: Настроенный логгер
    """
    global _logger

    if _logger is not None:
        return _logger

    # Создаём директорию для логов
    Path(out_dir).mkdir(parents=True, exist_ok=True)

    # Создаём логгер
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    # Форматтер
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Хэндлер для файла
    file_handler = logging.FileHandler(
        filename=f"{out_dir}/export.log",
        encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    # Хэндлер для консоли
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    # Добавляем хэндлеры
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    _logger = logger
    return logger


def get_logger() -> logging.Logger:
    """
    Возвращает глобальный логгер.

    Returns:
        logging.Logger: Логгер приложения

    Raises:
        RuntimeError: Если логгер не был инициализирован
    """
    if _logger is None:
        raise RuntimeError("Логгер не инициализирован. Сначала вызовите setup_logger().")
    return _logger
