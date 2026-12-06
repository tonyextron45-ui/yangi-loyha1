import logging
from aiogram import Bot, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from database import Database
from keyboards import ad_inline_button, premium_buy_keyboard, subscription_keyboard, user_menu_keyboard
from utils import format_premium_expiry, get_missing_channels, is_user_premium_active

logger = logging.getLogger(__name__)
router = Router()


async def _send_ad_if_configured(message: Message, db: Database) -> None:
    ad_text = (await db.get_setting("ad_text", "")).strip()
    ad_photo = (await db.get_setting("ad_photo", "")).strip()
    ad_audio = (await db.get_setting("ad_audio", "")).strip()
    btn_text = (await db.get_setting("ad_btn_text", "")).strip()
    btn_url = (await db.get_setting("ad_btn_url", "")).strip()
    kb = ad_inline_button(btn_text, btn_url)

    try:
        if ad_photo:
            await message.answer_photo(photo=ad_photo, caption=ad_text or None, reply_markup=kb)
        elif ad_audio:
            await message.answer_audio(audio=ad_audio, caption=ad_text or None, reply_markup=kb)
        elif ad_text:
            await message.answer(ad_text, reply_markup=kb)
    except Exception as exc:
        logger.warning("Reklama yuborishda xato: %s", exc)


async def _send_movie_by_code(message: Message, db: Database, user_id: int, code: str) -> None:
    movie = await db.get_movie_by_code(code)
    if not movie:
        await message.answer("❌ Bunday kodli kino topilmadi. Kino kodini tekshirib qayta yuboring.")
        return

    await db.log_movie_event(int(movie["id"]), user_id, "search")

    user = await db.get_user(user_id)
    is_prem_user = is_user_premium_active(user)
    if int(movie.get("is_premium") or 0) == 1 and not is_prem_user:
        price = int(await db.get_setting("premium_price", "15000") or "15000")
        days = int(await db.get_setting("premium_days", "30") or "30")
        currency = await db.get_setting("currency", "so'm")
        await message.answer(
            "💎 Bu kino faqat <b>PREMIUM</b> tarif foydalanuvchilari uchun.\n"
            f"Narxi: <b>{price} {currency}</b> ({days} kun).",
            parse_mode="HTML",
            reply_markup=premium_buy_keyboard(price, days, currency),
        )
        return

    await db.log_movie_event(int(movie["id"]), user_id, "view")
    desc = (movie.get("description") or "").strip()
    tariff_tag = "💎 PREMIUM" if int(movie.get("is_premium") or 0) == 1 else "🎬 STANDARD"
    caption_lines = [
        f"<b>{movie['title']}</b> ({tariff_tag})",
        f"🔢 Kod: <code>{movie['code']}</code>",
    ]
    if desc:
        caption_lines.append(f"📝 {desc}")

    await message.answer_video(
        video=movie["file_id"],
        caption="\n".join(caption_lines),
        parse_mode="HTML",
    )
    if not is_prem_user:
        await _send_ad_if_configured(message, db)


@router.message(CommandStart())
async def cmd_start(message: Message, db: Database, state: FSMContext) -> None:
    await state.clear()
    u = message.from_user
    if not u:
        return
    full_name = f"{u.first_name or ''} {u.last_name or ''}".strip() or "Foydalanuvchi"
    await db.upsert_user(u.id, u.username, full_name)
    is_admin = await db.is_admin(u.id)

    welcome = await db.get_setting(
        "welcome_text",
        "🎬 <b>Kino Bot</b>ga xush kelibsiz!\n\nKino kodini yozib yuboring (masalan: <code>101</code>).",
    )
    await message.answer(welcome, parse_mode="HTML", reply_markup=user_menu_keyboard(is_admin=is_admin))

    if message.text and len(message.text.split(maxsplit=1)) == 2:
        arg = message.text.split(maxsplit=1)[1].strip()
        if arg.startswith("movie_"):
            code = arg.replace("movie_", "", 1).strip()
            if code:
                await _send_movie_by_code(message, db, u.id, code)


@router.callback_query(F.data == "check_sub")
async def on_check_sub(callback: CallbackQuery, bot: Bot, db: Database) -> None:
    u = callback.from_user
    if not u:
        return
    missing = await get_missing_channels(bot, db, u.id, mark_social_confirmed=True)
    if missing:
        await callback.answer("❗ Hali barcha majburiy obunalarni bajarmadingiz!", show_alert=True)
        try:
            await callback.message.edit_reply_markup(reply_markup=subscription_keyboard(missing))
        except Exception:
            pass
        return

    await callback.answer("✅ Obuna tasdiqlandi!")
    is_admin = await db.is_admin(u.id)
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer(
        "✅ Obunangiz tasdiqlandi! Endi kino kodini yuboring.",
        reply_markup=user_menu_keyboard(is_admin=is_admin),
    )


@router.message(F.text == "💳 Hisobim")
async def my_account(message: Message, db: Database) -> None:
    u = message.from_user
    if not u:
        return
    full_name = f"{u.first_name or ''} {u.last_name or ''}".strip() or "Foydalanuvchi"
    await db.upsert_user(u.id, u.username, full_name)
    user = await db.get_user(u.id) or {}
    currency = await db.get_setting("currency", "so'm")
    active_prem = is_user_premium_active(user)
    tariff = "PREMIUM 💎" if active_prem else "STANDARD"
    until_text = format_premium_expiry(user.get("premium_until")) if active_prem else "—"
    balance = int(user.get("balance") or 0)

    await message.answer(
        f"💳 <b>Hisobim</b>\n\n"
        f"🆔 ID: <code>{u.id}</code>\n"
        f"💰 Balans: <b>{balance} {currency}</b>\n"
        f"📦 Tarif: <b>{tariff}</b>\n"
        f"⏳ Muddat: <b>{until_text}</b>",
        parse_mode="HTML",
    )


@router.message(F.text == "💎 Tariflar / Premium")
async def tariffs_info(message: Message, db: Database) -> None:
    price = int(await db.get_setting("premium_price", "15000") or "15000")
    days = int(await db.get_setting("premium_days", "30") or "30")
    currency = await db.get_setting("currency", "so'm")

    await message.answer(
        f"💎 <b>Tariflar</b>\n\n"
        f"• <b>STANDARD</b> — bepul, asosiy kinolar ochiq.\n"
        f"• <b>PREMIUM</b> — <b>{price} {currency}</b> / <b>{days} kun</b> (barcha kinolar ochiq, reklamasiz).\n\n"
        f"Balansni to‘ldirish uchun admin bilan bog‘laning yoki pastdagi tugma orqali sotib oling:",
        parse_mode="HTML",
        reply_markup=premium_buy_keyboard(price, days, currency),
    )


@router.callback_query(F.data == "buy_premium")
async def buy_premium_cb(callback: CallbackQuery, db: Database) -> None:
    u = callback.from_user
    if not u:
        return
    price = int(await db.get_setting("premium_price", "15000") or "15000")
    days = int(await db.get_setting("premium_days", "30") or "30")

    ok, info = await db.buy_premium_with_balance(u.id, price, days)
    if not ok:
        await callback.answer(info, show_alert=True)
        return

    await callback.answer("💎 PREMIUM faollashtirildi!", show_alert=True)
    await callback.message.answer(
        f"✅ <b>PREMIUM tarif faollashtirildi!</b>\n"
        f"⏳ Amal qilish muddati: <b>{format_premium_expiry(info)}</b>",
        parse_mode="HTML",
    )


@router.message(F.text)
async def handle_movie_code_direct(message: Message, db: Database) -> None:
    u = message.from_user
    if not u or not message.text:
        return
    text = message.text.strip()
    if text.startswith("/") or len(text) > 30:
        return
    full_name = f"{u.first_name or ''} {u.last_name or ''}".strip() or "Foydalanuvchi"
    await db.upsert_user(u.id, u.username, full_name)
    await _send_movie_by_code(message, db, u.id, text)
