# ============================================
# Файл: middlewares.py
# ============================================

from typing import Callable, Dict, Any, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject


class FreezeMiddleware(BaseMiddleware):
    """
    Дропает ВСЕ апдейты, пока бот заморожен.
    Никаких ошибок — просто игнор. Когда frozen=False, всё идёт дальше.
    """

    def __init__(self, freeze_state: dict):
        self.freeze_state = freeze_state

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        if self.freeze_state.get("frozen"):
            return None  # молча дропаем, апдейт считается обработанным
        return await handler(event, data)