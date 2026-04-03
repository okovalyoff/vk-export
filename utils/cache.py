"""
Модуль кэширования вложений.
Предотвращает повторную загрузку уже скачанных файлов.
"""

import json
import hashlib
from pathlib import Path
from typing import Optional, Dict, Any
from dataclasses import dataclass, asdict
from datetime import datetime


@dataclass
class CacheEntry:
    """Запись в кэше."""
    url_hash: str
    filename: str
    attachment_type: str
    downloaded_at: str
    original_url: str


class AttachmentCache:
    """
    Кэш для отслеживания уже скачанных вложений.

    Использует JSON-файл для персистентности между запусками.
    Определяет дубликаты по хэшу URL вложения.
    """

    def __init__(self, cache_file: str = "export/.cache.json"):
        """
        Инициализация кэша.

        Args:
            cache_file: Путь к файлу кэша
        """
        self.cache_file = Path(cache_file)
        self._cache: Dict[str, CacheEntry] = {}
        self._load()

    def _load(self) -> None:
        """Загружает кэш из файла."""
        if self.cache_file.exists():
            try:
                data = json.loads(self.cache_file.read_text(encoding="utf-8"))
                self._cache = {
                    k: CacheEntry(**v) for k, v in data.items()
                }
            except (json.JSONDecodeError, KeyError):
                self._cache = {}

    def _save(self) -> None:
        """Сохраняет кэш в файл."""
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        data = {k: asdict(v) for k, v in self._cache.items()}
        self.cache_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    @staticmethod
    def _hash_url(url: str) -> str:
        """Создаёт хэш URL для идентификации."""
        return hashlib.md5(url.encode()).hexdigest()[:16]

    def get(self, url: str) -> Optional[str]:
        """
        Проверяет, был ли URL уже загружен.

        Args:
            url: URL вложения

        Returns:
            Имя файла если уже загружен, иначе None
        """
        url_hash = self._hash_url(url)
        entry = self._cache.get(url_hash)
        return entry.filename if entry else None

    def set(self, url: str, filename: str, attachment_type: str) -> None:
        """
        Добавляет запись в кэш.

        Args:
            url: URL вложения
            filename: Имя сохранённого файла
            attachment_type: Тип вложения (photo, doc, etc.)
        """
        url_hash = self._hash_url(url)
        self._cache[url_hash] = CacheEntry(
            url_hash=url_hash,
            filename=filename,
            attachment_type=attachment_type,
            downloaded_at=datetime.now().isoformat(),
            original_url=url
        )
        self._save()

    def exists(self, url: str) -> bool:
        """
        Проверяет наличие URL в кэше.

        Args:
            url: URL вложения

        Returns:
            True если URL уже в кэше
        """
        return self._hash_url(url) in self._cache

    def stats(self) -> Dict[str, Any]:
        """
        Возвращает статистику кэша.

        Returns:
            Словарь со статистикой
        """
        by_type: Dict[str, int] = {}
        for entry in self._cache.values():
            by_type[entry.attachment_type] = by_type.get(entry.attachment_type, 0) + 1

        return {
            "total_cached": len(self._cache),
            "by_type": by_type
        }

    def clear(self) -> None:
        """Очищает кэш."""
        self._cache = {}
        if self.cache_file.exists():
            self.cache_file.unlink()
