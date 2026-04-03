"""
Модуль для сохранения вложений из сообщений VK.
Поддерживает различные типы вложений: фото, документы, стикеры, анимации.
"""

import logging
from pathlib import Path
from typing import Optional, Tuple
from dataclasses import dataclass

import requests

from utils.cache import AttachmentCache


@dataclass
class AttachmentResult:
    """Результат сохранения вложения."""
    success: bool
    filename: Optional[str] = None
    error: Optional[str] = None
    cached: bool = False


class AttachmentSaver:
    """
    Класс для сохранения вложений из сообщений VK.

    Поддерживаемые типы:
    - photo: фотографии (выбирается максимальный размер)
    - doc: документы
    - sticker: стикеры
    - animation: GIF-анимации

    Использует кэширование для предотвращения повторных загрузок.
    """

    def __init__(
        self,
        out_dir: str,
        attachments_dir: str,
        filename_mask: str,
        cache: Optional[AttachmentCache] = None
    ):
        """
        Инициализация сохранятеля вложений.

        Args:
            out_dir: Корневая директория экспорта
            attachments_dir: Поддиректория для вложений
            filename_mask: Маска для имён файлов
            cache: Опциональный кэш для отслеживания загруженных файлов
        """
        self.attachments_path = Path(out_dir) / attachments_dir
        self.attachments_path.mkdir(parents=True, exist_ok=True)
        self.filename_mask = filename_mask
        self.cache = cache
        self.logger = logging.getLogger("vk_export")

        # Счётчики для уникальности имён
        self._filename_counters: dict = {}

    def _get_unique_filename(self, base_name: str, ext: str) -> Tuple[str, Path]:
        """
        Генерирует уникальное имя файла.

        Args:
            base_name: Базовое имя (обычно timestamp)
            ext: Расширение файла

        Returns:
            Кортеж (имя_файла, полный_путь)
        """
        filename = f"{base_name}{ext}"
        path = self.attachments_path / filename

        # Если файл существует, добавляем счётчик
        counter = 1
        while path.exists():
            filename = f"{base_name}-{counter:03d}{ext}"
            path = self.attachments_path / filename
            counter += 1

        return filename, path

    def _download_file(self, url: str, path: Path) -> bool:
        """
        Скачивает файл по URL.

        Args:
            url: URL файла
            path: Путь для сохранения

        Returns:
            True при успехе
        """
        try:
            response = requests.get(url, timeout=60)
            response.raise_for_status()
            path.write_bytes(response.content)
            return True
        except requests.RequestException as e:
            self.logger.error(f"Ошибка скачивания {url}: {e}")
            return False

    def _extract_url_and_ext(self, attachment: dict) -> Tuple[Optional[str], str]:
        """
        Извлекает URL и расширение из вложения.

        Args:
            attachment: Словарь с данными вложения

        Returns:
            Кортеж (url, расширение)
        """
        att_type = attachment.get("type")
        data = attachment.get(att_type, {})

        if att_type == "photo":
            sizes = data.get("sizes", [])
            if sizes:
                # Выбираем фото максимального размера
                best = max(sizes, key=lambda x: x.get("width", 0))
                return best.get("url"), ".jpg"

        elif att_type == "doc":
            url = data.get("url")
            ext = data.get("ext", "dat")
            return url, f".{ext}" if ext else ".dat"

        elif att_type == "sticker":
            # Пробуем получить стикер с фоном или без
            images = data.get("images_with_background") or data.get("images", [])
            if images:
                # Берём максимальный размер
                best = max(images, key=lambda x: x.get("width", 0))
                return best.get("url"), ".png"

        elif att_type == "animation":
            url = data.get("animation", {}).get("mp4")
            return url, ".mp4" if url else None, ".mp4"

        elif att_type == "video":
            # Видео требует отдельной обработки через video.get
            self.logger.debug(f"Видео пропущено: {data.get('id')}")
            return None, ""

        elif att_type == "audio":
            # Аудио требует отдельной обработки
            self.logger.debug(f"Аудио пропущено: {data.get('id')}")
            return None, ""

        elif att_type == "wall":
            # Запись на стене - пропускаем
            self.logger.debug(f"Запись на стене пропущена: {data.get('id')}")
            return None, ""

        return None, ""

    def save(
        self,
        attachment: dict,
        timestamp: str,
        att_type: str
    ) -> AttachmentResult:
        """
        Сохраняет вложение на диск.

        Args:
            attachment: Словарь с данными вложения
            timestamp: Временная метка для имени файла
            att_type: Тип вложения для логирования

        Returns:
            AttachmentResult с результатом операции
        """
        # Извлекаем URL и расширение
        url_ext = self._extract_url_and_ext(attachment)
        url = url_ext[0] if len(url_ext) == 2 else None
        ext = url_ext[1] if len(url_ext) >= 2 else ""

        if not url:
            return AttachmentResult(
                success=False,
                error="Не удалось извлечь URL из вложения"
            )

        # Проверяем кэш
        if self.cache:
            cached_filename = self.cache.get(url)
            if cached_filename:
                # Проверяем, что файл действительно существует
                cached_path = self.attachments_path / cached_filename
                if cached_path.exists():
                    self.logger.debug(f"Найдено в кэше: {cached_filename}")
                    return AttachmentResult(
                        success=True,
                        filename=cached_filename,
                        cached=True
                    )

        # Генерируем уникальное имя файла
        filename, path = self._get_unique_filename(timestamp, ext)

        # Скачиваем файл
        if self._download_file(url, path):
            # Добавляем в кэш
            if self.cache:
                self.cache.set(url, filename, att_type)

            self.logger.debug(f"Вложение сохранено: {filename}")
            return AttachmentResult(
                success=True,
                filename=filename
            )

        return AttachmentResult(
            success=False,
            error="Ошибка скачивания"
        )


def save_attachment(
    attachment: dict,
    timestamp: str,
    saver: AttachmentSaver
) -> AttachmentResult:
    """
    Функция-обёртка для сохранения вложения.

    Args:
        attachment: Словарь с данными вложения
        timestamp: Временная метка
        saver: Экземпляр AttachmentSaver

    Returns:
        AttachmentResult с результатом
    """
    att_type = attachment.get("type", "unknown")
    return saver.save(attachment, timestamp, att_type)
