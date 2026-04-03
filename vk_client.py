"""
Клиент для работы с VK API.
Обеспечивает взаимодействие с API ВКонтакте для получения сообщений и информации о пользователях.
"""

import time
import logging
from typing import Optional, List, Dict, Any

import requests


class VKAPIError(Exception):
    """Исключение при ошибке VK API."""
    def __init__(self, error_code: int, error_msg: str):
        self.error_code = error_code
        self.error_msg = error_msg
        super().__init__(f"Ошибка VK API {error_code}: {error_msg}")


class VKClient:
    """
    Клиент для работы с VK API.

    Предоставляет методы для:
    - Получения информации о пользователях
    - Загрузки истории сообщений
    - Обработки ошибок API с повторными попытками
    """

    API_URL = "https://api.vk.com/method/"

    def __init__(self, token: str, version: str = "5.131"):
        """
        Инициализация клиента.

        Args:
            token: Access token VK API
            version: Версия API (по умолчанию 5.131)
        """
        self.token = token
        self.version = version
        self.logger = logging.getLogger("vk_export")

    def _api_call(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        max_retries: int = 3,
        retry_delay: float = 1.0
    ) -> Optional[Dict[str, Any]]:
        """
        Выполняет запрос к VK API с обработкой ошибок и повторными попытками.

        Args:
            method: Название метода API
            params: Параметры запроса
            max_retries: Максимальное количество попыток
            retry_delay: Задержка между попытками (секунды)

        Returns:
            Ответ API или None при ошибке

        Raises:
            VKAPIError: При критической ошибке API
        """
        if params is None:
            params = {}

        params.update({
            "access_token": self.token,
            "v": self.version
        })

        for attempt in range(max_retries):
            try:
                response = requests.get(
                    f"{self.API_URL}{method}",
                    params=params,
                    timeout=30
                )
                response.raise_for_status()

                data = response.json()

                # Проверка на ошибку API
                if "error" in data:
                    error = data["error"]
                    error_code = error.get("error_code", -1)
                    error_msg = error.get("error_msg", "Неизвестная ошибка")

                    # Критические ошибки (авторизация и т.д.)
                    if error_code in (5, 6, 7):
                        raise VKAPIError(error_code, error_msg)

                    self.logger.warning(
                        f"Предупреждение VK API ({method}): {error_msg}. "
                        f"Попытка {attempt + 1}/{max_retries}"
                    )

                    if attempt < max_retries - 1:
                        time.sleep(retry_delay * (attempt + 1))
                        continue
                    return None

                return data.get("response")

            except requests.RequestException as e:
                self.logger.warning(
                    f"Ошибка запроса ({method}): {e}. "
                    f"Попытка {attempt + 1}/{max_retries}"
                )
                if attempt < max_retries - 1:
                    time.sleep(retry_delay * (attempt + 1))
                    continue

        return None

    def get_my_id(self) -> Optional[int]:
        """
        Получает ID текущего авторизованного пользователя.

        Returns:
            ID пользователя или None при ошибке
        """
        response = self._api_call("users.get")
        if response and isinstance(response, list) and len(response) > 0:
            return response[0].get("id")
        return None

    def get_user_name(self, user_id: int) -> str:
        """
        Получает имя пользователя по ID.

        Args:
            user_id: ID пользователя VK

        Returns:
            Строка "Имя Фамилия" или "Unknown" при ошибке
        """
        response = self._api_call("users.get", {"user_ids": user_id})
        if response and isinstance(response, list) and len(response) > 0:
            user = response[0]
            first_name = user.get("first_name", "")
            last_name = user.get("last_name", "")
            return f"{first_name} {last_name}".strip()
        return "Unknown"

    def fetch_messages(
        self,
        peer_id: int,
        count: int = 200,
        progress_callback: Optional[callable] = None
    ) -> List[Dict[str, Any]]:
        """
        Загружает все сообщения из диалога с указанным peer_id.

        VK API возвращает сообщения от новых к старым.
        Метод автоматически переворачивает результат для хронологического порядка.

        Args:
            peer_id: ID диалога/пользователя
            count: Количество сообщений за один запрос (макс. 200)
            progress_callback: Функция для отображения прогресса

        Returns:
            Список сообщений от старых к новым
        """
        messages = []
        offset = 0
        total_loaded = 0

        self.logger.info(f"Начало загрузки сообщений для peer_id={peer_id}")

        while True:
            params = {
                "peer_id": peer_id,
                "count": count,
                "offset": offset,
                "rev": 0,  # От новых к старым
                "fields": "attachments"
            }

            response = self._api_call("messages.getHistory", params)
            if response is None:
                self.logger.error("Не удалось загрузить пакет сообщений")
                break

            items = response.get("items", [])
            if not items:
                break

            messages.extend(items)
            offset += len(items)
            total_loaded += len(items)

            if progress_callback:
                progress_callback(total_loaded)

            self.logger.debug(f"Загружено сообщений: {total_loaded}")

            # Дошли до конца истории
            if len(items) < count:
                break

            # Небольшая пауза для соблюдения rate limits
            time.sleep(0.3)

        # Переворачиваем: от старых к новым
        messages.reverse()

        self.logger.info(f"Всего загружено сообщений: {len(messages)}")
        return messages

    def get_dialog_info(self, peer_id: int) -> Dict[str, Any]:
        """
        Получает информацию о диалоге.

        Args:
            peer_id: ID диалога

        Returns:
            Словарь с информацией о диалоге
        """
        response = self._api_call(
            "messages.getConversationsById",
            {"peer_ids": peer_id}
        )
        if response and isinstance(response, list) and len(response) > 0:
            return response[0]
        return {}
