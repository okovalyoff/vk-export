"""
Модуль экспорта сообщений в текстовые файлы.
Разбивает экспорт на части по лимиту символов (для Telegram).
"""

import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field

from tqdm import tqdm

from .attachments import AttachmentSaver, AttachmentResult


@dataclass
class ExportStats:
    """Статистика экспорта."""
    parts: int = 0
    messages: int = 0
    attachments_saved: int = 0
    attachments_cached: int = 0
    attachments_failed: int = 0


class TxtWriter:
    """
    Класс для экспорта сообщений в текстовые файлы.

    Особенности:
    - Разбивает вывод на части по лимиту символов
    - Сохраняет вложения с плейсхолдерами в тексте
    - Использует кэширование для повторных вложений
    """

    def __init__(
        self,
        out_dir: str,
        txt_prefix: str,
        limit_chars: int,
        datetime_format: str,
        filename_mask: str,
        my_id: int,
        peer_name: str,
        attachment_saver: Optional[AttachmentSaver] = None
    ):
        """
        Инициализация писателя.

        Args:
            out_dir: Директория для вывода
            txt_prefix: Префикс имён файлов
            limit_chars: Лимит символов на файл
            datetime_format: Формат даты/времени
            filename_mask: Маска для имён файлов вложений
            my_id: ID текущего пользователя
            peer_name: Имя собеседника
            attachment_saver: Сохранятель вложений
        """
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)

        self.txt_prefix = txt_prefix
        self.limit_chars = limit_chars
        self.datetime_format = datetime_format
        self.filename_mask = filename_mask
        self.my_id = my_id
        self.peer_name = peer_name
        self.attachment_saver = attachment_saver

        self.logger = logging.getLogger("vk_export")

        # Буфер для текущей части
        self._buffer: str = ""
        self._current_part: int = 1

        # Статистика
        self._stats = ExportStats()

    def _format_message(self, msg: Dict[str, Any]) -> str:
        """
        Форматирует сообщение для записи.

        Args:
            msg: Словарь с данными сообщения

        Returns:
            Отформатированная строка
        """
        dt = datetime.fromtimestamp(msg["date"])
        text = msg.get("text", "")

        # Обрабатываем вложения
        placeholders = []
        attachments = msg.get("attachments", [])

        if self.attachment_saver and attachments:
            ts = dt.strftime(self.filename_mask)

            for att in attachments:
                att_type = att.get("type", "unknown")
                result: AttachmentResult = self.attachment_saver.save(att, ts, att_type)

                if result.success:
                    placeholders.append(f"[{result.filename}]")
                    self._stats.attachments_saved += 1
                    if result.cached:
                        self._stats.attachments_cached += 1
                else:
                    self._stats.attachments_failed += 1
                    self.logger.warning(
                        f"Не удалось сохранить вложение: {result.error}"
                    )

        # Добавляем плейсхолдеры вложений к тексту
        if placeholders:
            text = f"{text} {' '.join(placeholders)}".strip()

        # Определяем отправителя
        from_id = msg.get("from_id")
        sender = "Я" if from_id == self.my_id else self.peer_name

        # Форматируем строку
        timestamp = dt.strftime(self.datetime_format)
        return f"[{timestamp}] {sender}: {text}\n"

    def _write_part(self) -> None:
        """Записывает текущий буфер в файл."""
        if not self._buffer:
            return

        filename = f"{self.txt_prefix}_{self._current_part:03d}.txt"
        filepath = self.out_dir / filename

        filepath.write_text(self._buffer, encoding="utf-8")
        self.logger.debug(f"Записана часть {self._current_part}: {filename}")

        self._buffer = ""
        self._current_part += 1

    def write_message(self, msg: Dict[str, Any]) -> None:
        """
        Записывает сообщение в экспорт.

        Если буфер превышает лимит, записывает текущую часть и начинает новую.

        Args:
            msg: Словарь с данными сообщения
        """
        line = self._format_message(msg)

        # Проверяем, нужно ли создать новый файл
        if self._buffer and len(self._buffer) + len(line) > self.limit_chars:
            self._write_part()

        self._buffer += line
        self._stats.messages += 1

    def write_messages(
        self,
        messages: List[Dict[str, Any]],
        show_progress: bool = True
    ) -> None:
        """
        Записывает список сообщений.

        Args:
            messages: Список сообщений
            show_progress: Показывать прогресс-бар
        """
        iterator = tqdm(messages, desc="Экспорт в TXT", unit="сообщ.") if show_progress else messages

        for msg in iterator:
            self.write_message(msg)

    def finish(self) -> Dict[str, int]:
        """
        Завершает экспорт и возвращает статистику.

        Returns:
            Словарь со статистикой экспорта
        """
        # Записываем остаток буфера
        self._write_part()

        self._stats.parts = self._current_part - 1 if self._current_part > 1 else 1

        self.logger.info(
            f"Экспорт TXT завершён: {self._stats.parts} частей, "
            f"{self._stats.messages} сообщений, "
            f"{self._stats.attachments_saved} вложений сохранено "
            f"({self._stats.attachments_cached} из кэша), "
            f"{self._stats.attachments_failed} ошибок"
        )

        return {
            "parts": self._stats.parts,
            "messages": self._stats.messages,
            "attachments_saved": self._stats.attachments_saved,
            "attachments_cached": self._stats.attachments_cached,
            "attachments_failed": self._stats.attachments_failed
        }
