import logging
from datetime import datetime, timezone
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from database import Database

logger = logging.getLogger(__name__)


async def get_missing_channels(
    bot: Bot,
    db: Database,
    user_id: int,
    mark_social_confirmed: bool = False,
) -> list[dict]:
    enabled = await db.get_setting("mandatory_sub_enabled", "1")
    if enabled != "1":
        return []

    channels = await db.get_channels(active_only=True)
    mandatory_types = ("mandatory", "join_request", "instagram", "youtube")
    mandatory_list = [c for c in channels if c.get("channel_type") in mandatory_types]
    if not mandatory_list:
        return []

    social_items = [c for c in mandatory_list if c.get("channel_type") in ("instagram", "youtube")]
    if mark_social_confirmed and social_items:
        await db.confirm_social_list([int(s["id"]) for s in social_items], user_id)

    missing: list[dict] = []
    for ch in mandatory_list:
        ch_type = ch.get("channel_type") or "mandatory"

        if ch_type in ("instagram", "youtube"):
            if not await db.has_confirmed_social(int(ch["id"]), user_id):
                missing.append(ch)
            continue

        ch_id = int(ch.get("channel_id") or 0)
        if not ch_id:
            continue

        if ch_type == "join_request":
            if await db.has_join_request(ch_id, user_id):
                continue
            try:
                member = await bot.get_chat_member(chat_id=ch_id, user_id=user_id)
                if member.status in ("creator", "administrator", "member", "restricted"):
                    continue
            except Exception:
                pass
            missing.append(ch)
        else:
            try:
                member = await bot.get_chat_member(chat_id=ch_id, user_id=user_id)
                if member.status not in ("creator", "administrator", "member", "restricted"):
                    missing.append(ch)
            except (TelegramForbiddenError, TelegramBadRequest) as exc:
                logger.warning("Obuna tekshirishda xato (chat_id=%s): %s", ch_id, exc)
                missing.append(ch)
            except Exception as exc:
                logger.error("Kutilmagan obuna xatosi (chat_id=%s): %s", ch_id, exc)
                missing.append(ch)

    return missing


def is_user_premium_active(user: dict | None) -> bool:
    if not user:
        return False
    if (user.get("tariff") or "STANDARD") != "PREMIUM":
        return False
    until_str = (user.get("premium_until") or "").strip()
    if not until_str:
        return False
    try:
        dt = datetime.fromisoformat(until_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt > datetime.now(timezone.utc)
    except ValueError:
        return False


def format_premium_expiry(until_str: str | None) -> str:
    if not until_str:
        return "Mavjud emas"
    try:
        dt = datetime.fromisoformat(until_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return until_str


def format_banner_caption(movie: dict, bot_username: str) -> str:
    code = movie.get("code", "")
    title = movie.get("title", "")
    desc = (movie.get("description") or "").strip()
    clean_bot = bot_username.lstrip("@")
    link = f"https://t.me/{clean_bot}?start=movie_{code}"

    lines = [
        f"🎬 <b>{title}</b>",
        f"🔢 Kod: <code>{code}</code>",
    ]
    if desc:
        lines.append(f"📄 Tavsif: {desc}")
    lines.append(f"▶️ Tomosha qilish: <a href='{link}'>Bot orqali ochish</a>")
    return "\n".join(lines)
