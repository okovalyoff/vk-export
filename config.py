"""
Модуль загрузки конфигурации.
Читает настройки из .env и config.yaml с приоритетом переменных окружения.
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

import yaml
from dotenv import load_dotenv


# Загружаем .env при импорте модуля
load_dotenv()


@dataclass
class VKConfig:
    """Настройки VK API."""
    token: str
    peer_id: int


@dataclass
class ExportConfig:
    """Настройки экспорта."""
    out_dir: str = "export"
    attachments_dir: str = "attachments"
    txt_prefix: str = "dialog"

    @property
    def full_attachments_dir(self) -> Path:
        """Полный путь к папке с вложениями."""
        return Path(self.out_dir) / self.attachments_dir


@dataclass
class LimitsConfig:
    """Ограничения."""
    telegram_txt_chars: int = 3800


@dataclass
class FormatConfig:
    """Форматы вывода."""
    datetime: str = "%Y-%m-%d %H:%M:%S"
    filename_mask: str = "%Y-%m-%d-%H%M%S"


@dataclass
class OptionsConfig:
    """Опции экспорта."""
    save_attachments: bool = True
    generate_txt: bool = True


@dataclass
class AppConfig:
    """Главная конфигурация приложения."""
    vk: VKConfig
    export: ExportConfig = field(default_factory=ExportConfig)
    limits: LimitsConfig = field(default_factory=LimitsConfig)
    format: FormatConfig = field(default_factory=FormatConfig)
    options: OptionsConfig = field(default_factory=OptionsConfig)


def _get_env_or_yaml(env_key: str, yaml_value: Optional[str], required: bool = False) -> Optional[str]:
    """
    Получает значение из переменной окружения или YAML.

    Приоритет: переменная окружения > YAML > None

    Args:
        env_key: Имя переменной окружения
        yaml_value: Значение из YAML
        required: Обязательно ли наличие значения

    Returns:
        Значение или None
    """
    value = os.getenv(env_key)
    if value:
        return value
    if yaml_value:
        return yaml_value
    if required:
        raise RuntimeError(f"Обязательный параметр не найден: {env_key}")
    return None


def load_config(config_path: str = "config.yaml") -> AppConfig:
    """
    Загружает конфигурацию из .env и YAML-файла.

    Переменные окружения имеют приоритет над YAML.
    Обязательные параметры: VK_TOKEN, VK_PEER_ID

    Args:
        config_path: Путь к файлу конфигурации

    Returns:
        AppConfig: Объект конфигурации

    Raises:
        RuntimeError: Если обязательные параметры не найдены
    """
    # Загружаем YAML если существует
    raw = {}
    yaml_path = Path(config_path)
    if yaml_path.exists():
        raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}

    # Читаем VK настройки (приоритет .env)
    vk_raw = raw.get("vk", {})

    token = _get_env_or_yaml("VK_TOKEN", vk_raw.get("token"), required=True)
    peer_id_str = _get_env_or_yaml("VK_PEER_ID", str(vk_raw.get("peer_id", "")), required=True)

    try:
        peer_id = int(peer_id_str)
    except (TypeError, ValueError):
        raise RuntimeError(f"Некорректный VK_PEER_ID: {peer_id_str}")

    # Читаем остальные настройки из YAML
    export_raw = raw.get("export", {})
    limits_raw = raw.get("limits", {})
    format_raw = raw.get("format", {})
    options_raw = raw.get("options", {})

    return AppConfig(
        vk=VKConfig(
            token=token,
            peer_id=peer_id
        ),
        export=ExportConfig(
            out_dir=export_raw.get("out_dir", "export"),
            attachments_dir=export_raw.get("attachments_dir", "attachments"),
            txt_prefix=export_raw.get("txt_prefix", "dialog")
        ),
        limits=LimitsConfig(
            telegram_txt_chars=limits_raw.get("telegram_txt_chars", 3800)
        ),
        format=FormatConfig(
            datetime=format_raw.get("datetime", "%Y-%m-%d %H:%M:%S"),
            filename_mask=format_raw.get("filename_mask", "%Y-%m-%d-%H%M%S")
        ),
        options=OptionsConfig(
            save_attachments=options_raw.get("save_attachments", True),
            generate_txt=options_raw.get("generate_txt", True)
        )
    )


# Глобальный экземпляр конфигурации (ленивая загрузка)
_config: Optional[AppConfig] = None


def get_config() -> AppConfig:
    """
    Возвращает глобальный экземпляр конфигурации.
    При первом вызове загружает из файлов.

    Returns:
        AppConfig: Объект конфигурации
    """
    global _config
    if _config is None:
        _config = load_config()
    return _config
