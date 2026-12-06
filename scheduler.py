import asyncio
import logging
from datetime import datetime, timezone
from aiogram import Bot

from database import Database

logger = logging.getLogger(__name__)


async def premium_watcher_task(bot: Bot, db: Database, interval_seconds: int = 300) -> None:
    while True:
        try:
            now = datetime.now(timezone.utc)
            prem_users = await db.get_premium_users()

            for u in prem_users:
                uid = int(u["user_id"])
                until_raw = (u.get("premium_until") or "").strip()
                if not until_raw:
                    await db.downgrade_to_standard(uid)
                    continue

                try:
                    until_dt = datetime.fromisoformat(until_raw)
                    if until_dt.tzinfo is None:
                        until_dt = until_dt.replace(tzinfo=timezone.utc)
                except ValueError:
                    await db.downgrade_to_standard(uid)
                    continue

                remaining_seconds = (until_dt - now).total_seconds()

                if remaining_seconds <= 0:
                    await db.downgrade_to_standard(uid)
                    try:
                        await bot.send_message(
                            chat_id=uid,
                            text=(
                                "⏳ <b>PREMIUM tarif muddati yakunlandi!</b>\n"
                                "Hisobingiz avtomatik ravishda <b>STANDARD</b> tarifga o‘tkazildi."
                            ),
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
                elif remaining_seconds <= 86400 and int(u.get("warned_24h") or 0) == 0:
                    await db.mark_warned_24h(uid)
                    try:
                        await bot.send_message(
                            chat_id=uid,
                            text=(
                                "⚠️ <b>Diqqat!</b> PREMIUM tarifingiz tugashiga <b>24 soatdan kam</b> vaqt qoldi.\n"
                                "Uzilish bo‘lmasligi uchun tarifni yangilab qo‘ying."
                            ),
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
        except Exception as exc:
            logger.error("Scheduler xatosi: %s", exc)

        await asyncio.sleep(interval_seconds)
