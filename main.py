#!/usr/bin/env python3
"""
VK Dialog Exporter — инструмент для экспорта диалогов ВКонтакте.

Экспортирует историю сообщений в текстовые файлы с вложениями.
Оптимизирован для переноса истории в Telegram.
"""

import time
import argparse
from datetime import datetime
from typing import Optional

from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

from config import load_config, AppConfig
from utils.logger import setup_logger, get_logger
from utils.cache import AttachmentCache
from vk_client import VKClient, VKAPIError
from exporters.txt_exporter import TxtWriter
from exporters.attachments import AttachmentSaver


console = Console()


def parse_args():
    """Парсит аргументы командной строки."""
    parser = argparse.ArgumentParser(
        description="VK Dialog Exporter — экспорт диалогов ВКонтакте",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры:
  python main.py                      # Экспорт с настройками из config.yaml
  python main.py --from-date 2024-01-01 --to-date 2024-12-31
  python main.py --no-attachments     # Экспорт без сохранения вложений
        """
    )
    parser.add_argument(
        "--from-date",
        type=str,
        help="Начальная дата (YYYY-MM-DD)"
    )
    parser.add_argument(
        "--to-date",
        type=str,
        help="Конечная дата (YYYY-MM-DD)"
    )
    parser.add_argument(
        "--no-attachments",
        action="store_true",
        help="Не сохранять вложения"
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Не использовать кэш вложений"
    )
    parser.add_argument(
        "--config",
        type=str,
        default="config.yaml",
        help="Путь к файлу конфигурации (по умолчанию: config.yaml)"
    )
    return parser.parse_args()


def filter_messages_by_date(
    messages: list,
    from_date: Optional[str],
    to_date: Optional[str]
) -> list:
    """
    Фильтрует сообщения по диапазону дат.

    Args:
        messages: Список сообщений
        from_date: Начальная дата (YYYY-MM-DD)
        to_date: Конечная дата (YYYY-MM-DD)

    Returns:
        Отфильтрованный список сообщений
    """
    from_ts = None
    to_ts = None

    if from_date:
        try:
            from_ts = datetime.strptime(from_date, "%Y-%m-%d").timestamp()
        except ValueError:
            console.print(f"[red]Неверный формат начальной даты: {from_date}[/red]")

    if to_date:
        try:
            # Добавляем 23:59:59 к конечной дате
            to_ts = datetime.strptime(to_date, "%Y-%m-%d").timestamp() + 86399
        except ValueError:
            console.print(f"[red]Неверный формат конечной даты: {to_date}[/red]")

    if not from_ts and not to_ts:
        return messages

    return [
        msg for msg in messages
        if (not from_ts or msg.get("date", 0) >= from_ts) and
           (not to_ts or msg.get("date", 0) <= to_ts)
    ]


def print_summary(stats: dict, elapsed: float, config: AppConfig):
    """Выводит сводку экспорта в виде таблицы."""
    table = Table(title="Результаты экспорта VK", show_lines=True)
    table.add_column("Метрика", style="cyan")
    table.add_column("Значение", style="magenta")

    table.add_row("Сообщений экспортировано", str(stats["messages"]))
    table.add_row("Вложений всего", str(stats.get("attachments_total", 0)))
    table.add_row("Вложений сохранено", str(stats["attachments_saved"]))
    table.add_row("Из кэша", str(stats.get("attachments_cached", 0)))
    table.add_row("Ошибок сохранения", str(stats["attachments_failed"]))
    table.add_row("Файлов создано", str(stats["parts"]))
    table.add_row("Время выполнения", f"{elapsed:.2f} сек")
    table.add_row("Директория вывода", config.export.out_dir)

    console.print(table)

    # Предупреждение об ошибках
    if stats["attachments_failed"] > 0:
        console.print(
            f"\n[bold red]⚠ {stats['attachments_failed']} вложений "
            f"не удалось сохранить[/bold red]"
        )


def main():
    """Главная функция приложения."""
    args = parse_args()

    # Загрузка конфигурации
    try:
        config = load_config(args.config)
    except RuntimeError as e:
        console.print(f"[red]Ошибка загрузки конфигурации: {e}[/red]")
        return 1

    # Настройка логирования
    logger = setup_logger(config.export.out_dir)
    logger.info("Запуск VK Exporter")

    start_time = time.time()

    try:
        # Инициализация VK клиента
        vk = VKClient(config.vk.token)

        # Получение информации о пользователях
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            task = progress.add_task("Получение информации о пользователях...", total=None)

            my_id = vk.get_my_id()
            if not my_id:
                console.print("[red]Не удалось получить ID пользователя. Проверьте токен.[/red]")
                return 1

            peer_name = vk.get_user_name(config.vk.peer_id)

            progress.update(task, description=f"Диалог с: {peer_name}")

        console.print(f"\n[bold cyan]Диалог с:[/bold cyan] {peer_name}")
        console.print(f"[bold cyan]Peer ID:[/bold cyan] {config.vk.peer_id}")

        # Загрузка сообщений
        console.print("\n[bold cyan]Загрузка сообщений...[/bold cyan]")
        messages = vk.fetch_messages(config.vk.peer_id)

        if not messages:
            console.print("[yellow]Сообщения не найдены.[/yellow]")
            return 0

        console.print(f"[green]Загружено сообщений:[/green] {len(messages)}")

        # Фильтрация по датам
        filtered = filter_messages_by_date(
            messages,
            args.from_date,
            args.to_date
        )

        if len(filtered) != len(messages):
            console.print(f"[green]После фильтрации:[/green] {len(filtered)}")

        # Подсчёт вложений
        attachments_total = sum(
            len(m.get("attachments", [])) for m in filtered
        )

        # Инициализация кэша
        cache = None if args.no_cache else AttachmentCache(
            f"{config.export.out_dir}/.cache.json"
        )

        # Инициализация сохранятеля вложений
        attachment_saver = None
        if not args.no_attachments and config.options.save_attachments:
            attachment_saver = AttachmentSaver(
                out_dir=config.export.out_dir,
                attachments_dir=config.export.attachments_dir,
                filename_mask=config.format.filename_mask,
                cache=cache
            )

        # Экспорт в TXT
        if config.options.generate_txt:
            console.print("\n[bold green]Экспорт в TXT...[/bold green]")

            txt_writer = TxtWriter(
                out_dir=config.export.out_dir,
                txt_prefix=config.export.txt_prefix,
                limit_chars=config.limits.telegram_txt_chars,
                datetime_format=config.format.datetime,
                filename_mask=config.format.filename_mask,
                my_id=my_id,
                peer_name=peer_name,
                attachment_saver=attachment_saver
            )

            txt_writer.write_messages(filtered)
            result = txt_writer.finish()

            stats = {
                "messages": result["messages"],
                "attachments_total": attachments_total,
                "attachments_saved": result["attachments_saved"],
                "attachments_cached": result["attachments_cached"],
                "attachments_failed": result["attachments_failed"],
                "parts": result["parts"]
            }
        else:
            stats = {
                "messages": len(filtered),
                "attachments_total": attachments_total,
                "attachments_saved": 0,
                "attachments_cached": 0,
                "attachments_failed": 0,
                "parts": 0
            }

        # Статистика кэша
        if cache:
            cache_stats = cache.stats()
            if cache_stats["total_cached"] > 0:
                logger.info(f"Статистика кэша: {cache_stats}")

        elapsed = time.time() - start_time

        # Вывод сводки
        console.print()
        print_summary(stats, elapsed, config)

        logger.info(f"Экспорт завершён за {elapsed:.2f} секунд")

    except VKAPIError as e:
        console.print(f"\n[red]Ошибка VK API: {e}[/red]")
        logger.error(f"Ошибка VK API: {e}")
        return 1
    except KeyboardInterrupt:
        console.print("\n[yellow]Экспорт прерван пользователем.[/yellow]")
        logger.warning("Экспорт прерван пользователем")
        return 130
    except Exception as e:
        console.print(f"\n[red]Неожиданная ошибка: {e}[/red]")
        logger.exception(f"Неожиданная ошибка: {e}")
        return 1

    return 0


if __name__ == "__main__":
    exit(main())
