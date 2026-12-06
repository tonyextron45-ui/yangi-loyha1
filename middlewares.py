from typing import Any, Awaitable, Callable
from aiogram import BaseMiddleware, Bot
from aiogram.types import CallbackQuery, Message, TelegramObject

from database import Database
from keyboards import subscription_keyboard
from utils import get_missing_channels


class MandatorySubscriptionMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        bot: Bot | None = data.get("bot")
        db: Database | None = data.get("db")
        if not bot or not db:
            return await handler(event, data)

        user = None
        if isinstance(event, Message):
            user = event.from_user
        elif isinstance(event, CallbackQuery):
            user = event.from_user

        if not user:
            return await handler(event, data)

        if await db.is_admin(user.id):
            return await handler(event, data)

        if isinstance(event, CallbackQuery) and event.data == "check_sub":
            return await handler(event, data)

        missing = await get_missing_channels(bot, db, user.id, mark_social_confirmed=False)
        if missing:
            text = "🔐 Botdan foydalanish uchun quyidagi majburiy obunalarni bajaring:"
            kb = subscription_keyboard(missing)
            if isinstance(event, Message):
                await event.answer(text, reply_markup=kb)
                return
            if isinstance(event, CallbackQuery):
                await event.answer("Avval majburiy obunalarni bajaring!", show_alert=True)
                if event.message:
                    await event.message.answer(text, reply_markup=kb)
                return

        return await handler(event, data)
