import asyncio
import logging
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ChatJoinRequest, ChatMemberUpdated, Message

from database import Database
from keyboards import (
    admin_menu_keyboard,
    cancel_keyboard,
    channel_type_keyboard,
    confirm_keyboard,
    edit_movie_keyboard,
    skip_or_cancel_keyboard,
    user_menu_keyboard,
)
from states import (
    AddMovieStates,
    AdminManageStates,
    BalancePremiumStates,
    BroadcastAndAdStates,
    ChannelStates,
    DeleteMovieStates,
    EditMovieStates,
    PricingAndTextStates,
)
from utils import format_banner_caption, format_premium_expiry

logger = logging.getLogger(__name__)
router = Router()


async def _publish_banner(bot: Bot, db: Database, movie: dict) -> None:
    if (await db.get_setting("banner_enabled", "1")) != "1":
        return
    banner_id = (movie.get("banner_file_id") or "").strip()
    if not banner_id:
        return
    movie_channels = await db.get_channels(channel_type="movie_channel", active_only=True)
    if not movie_channels:
        return
    me = await bot.get_me()
    caption = format_banner_caption(movie, me.username or "")
    for ch in movie_channels:
        try:
            await bot.send_photo(
                chat_id=int(ch["channel_id"]),
                photo=banner_id,
                caption=caption,
                parse_mode="HTML",
            )
        except Exception as exc:
            logger.error("Banner yuborish xatosi (%s): %s", ch["channel_id"], exc)


@router.chat_join_request()
async def on_join_request(join_request: ChatJoinRequest, db: Database) -> None:
    await db.record_join_request(join_request.chat.id, join_request.from_user.id)


@router.chat_member()
async def on_chat_member(event: ChatMemberUpdated, db: Database) -> None:
    if event.chat.type not in ("channel", "supergroup"):
        return
    active = {"member", "administrator", "creator", "restricted"}
    inactive = {"left", "kicked"}
    old_s = event.old_chat_member.status
    new_s = event.new_chat_member.status
    if old_s not in active and new_s in active:
        await db.increment_channel_joined(event.chat.id)
    elif old_s in active and new_s in inactive:
        await db.increment_channel_left(event.chat.id)


@router.message(F.text == "❌ Bekor qilish")
async def cancel_action(message: Message, db: Database, state: FSMContext) -> None:
    await state.clear()
    uid = message.from_user.id if message.from_user else 0
    if await db.is_admin(uid):
        await message.answer("Amal bekor qilindi.", reply_markup=admin_menu_keyboard())
    else:
        await message.answer("Amal bekor qilindi.", reply_markup=user_menu_keyboard(False))


@router.message(Command("admin"))
@router.message(F.text == "🛠 Admin panel")
async def open_admin(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.clear()
    role = await db.get_admin_role(message.from_user.id) or "ADMIN"
    await message.answer(
        f"🛠 <b>Admin Panel</b> (Daraja: <b>{role}</b>)\nKerakli bo‘limni tanlang:",
        parse_mode="HTML",
        reply_markup=admin_menu_keyboard(),
    )


@router.message(F.text == "⬅️ Foydalanuvchi menyusi")
async def to_user_menu(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user:
        return
    await state.clear()
    is_adm = await db.is_admin(message.from_user.id)
    await message.answer("Foydalanuvchi menyusi:", reply_markup=user_menu_keyboard(is_admin=is_adm))


# --- KINOLAR ---
@router.message(F.text == "🎬 Kino qo‘shish")
async def add_movie_start(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.clear()
    await state.set_state(AddMovieStates.waiting_for_video)
    await message.answer("1/6: Kino <b>videosini</b> yuboring:", parse_mode="HTML", reply_markup=cancel_keyboard())


@router.message(AddMovieStates.waiting_for_video, F.video)
async def add_movie_vid(message: Message, state: FSMContext) -> None:
    await state.update_data(file_id=message.video.file_id)
    await state.set_state(AddMovieStates.waiting_for_title)
    await message.answer("2/6: Kino <b>nomini</b> kiriting:", parse_mode="HTML")


@router.message(AddMovieStates.waiting_for_title, F.text)
async def add_movie_title(message: Message, state: FSMContext) -> None:
    await state.update_data(title=message.text.strip())
    await state.set_state(AddMovieStates.waiting_for_code)
    await message.answer("3/6: Kino <b>kodini</b> kiriting:", parse_mode="HTML")


@router.message(AddMovieStates.waiting_for_code, F.text)
async def add_movie_code(message: Message, db: Database, state: FSMContext) -> None:
    code = message.text.strip()
    if await db.get_movie_by_code(code):
        await message.answer("❌ Bu kod band. Boshqa kod kiriting:")
        return
    await state.update_data(code=code)
    await state.set_state(AddMovieStates.waiting_for_description)
    await message.answer("4/6: Kino <b>tavsifini</b> kiriting (ixtiyoriy):", parse_mode="HTML", reply_markup=skip_or_cancel_keyboard())


@router.message(AddMovieStates.waiting_for_description, F.text)
async def add_movie_desc(message: Message, state: FSMContext) -> None:
    desc = "" if message.text == "⏭ O‘tkazib yuborish" else message.text.strip()
    await state.update_data(description=desc)
    await state.set_state(AddMovieStates.waiting_for_banner)
    await message.answer("5/6: Kino <b>banner rasmini</b> yuboring (ixtiyoriy):", parse_mode="HTML", reply_markup=skip_or_cancel_keyboard())


@router.message(AddMovieStates.waiting_for_banner, F.photo)
async def add_movie_banner_photo(message: Message, state: FSMContext) -> None:
    await state.update_data(banner_file_id=message.photo[-1].file_id)
    await state.set_state(AddMovieStates.waiting_for_tariff)
    await message.answer("6/6: Tarifni yozing: <code>STANDARD</code> yoki <code>PREMIUM</code>", parse_mode="HTML", reply_markup=cancel_keyboard())


@router.message(AddMovieStates.waiting_for_banner, F.text == "⏭ O‘tkazib yuborish")
async def add_movie_banner_skip(message: Message, state: FSMContext) -> None:
    await state.update_data(banner_file_id="")
    await state.set_state(AddMovieStates.waiting_for_tariff)
    await message.answer("6/6: Tarifni yozing: <code>STANDARD</code> yoki <code>PREMIUM</code>", parse_mode="HTML", reply_markup=cancel_keyboard())


@router.message(AddMovieStates.waiting_for_tariff, F.text)
async def add_movie_tariff(message: Message, bot: Bot, db: Database, state: FSMContext) -> None:
    t = message.text.strip().upper()
    is_prem = 1 if t == "PREMIUM" else 0
    data = await state.get_data()
    ok, movie_id = await db.add_movie(
        code=data["code"],
        title=data["title"],
        description=data.get("description", ""),
        file_id=data["file_id"],
        banner_file_id=data.get("banner_file_id", ""),
        is_premium=is_prem,
    )
    await state.clear()
    if ok and movie_id:
        movie = await db.get_movie_by_id(movie_id)
        if movie:
            await _publish_banner(bot, db, movie)
        await message.answer(f"✅ Kino qo‘shildi! Kod: <code>{data['code']}</code>", parse_mode="HTML", reply_markup=admin_menu_keyboard())
    else:
        await message.answer("❌ Kino qo‘shishda xatolik.", reply_markup=admin_menu_keyboard())


@router.message(F.text == "📚 Kinolar ro‘yxati")
async def list_movies(message: Message, db: Database) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    total = await db.count_movies()
    movies = await db.list_movies(limit=25, offset=0)
    if not movies:
        await message.answer("📭 Kinolar yo‘q.")
        return
    lines = [f"📚 <b>Kinolar</b> (Jami: {total} ta):\n"]
    for i, m in enumerate(movies, 1):
        tag = "💎" if int(m.get("is_premium") or 0) == 1 else "🎬"
        lines.append(f"{i}. {tag} <b>{m['title']}</b> | Kod: <code>{m['code']}</code> | 👁 {m['views_count']}")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(F.text == "🗑 Kino o‘chirish")
async def del_movie_start(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.set_state(DeleteMovieStates.waiting_for_code)
    await message.answer("🗑 O‘chiriladigan kino <b>kodini</b> kiriting:", parse_mode="HTML", reply_markup=cancel_keyboard())


@router.message(DeleteMovieStates.waiting_for_code, F.text)
async def del_movie_done(message: Message, db: Database, state: FSMContext) -> None:
    deleted = await db.delete_movie_by_code(message.text.strip())
    await state.clear()
    await message.answer("✅ Kino o‘chirildi." if deleted else "❌ Kino topilmadi.", reply_markup=admin_menu_keyboard())


@router.message(F.text == "✏️ Kino tahrirlash")
async def edit_movie_start(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.set_state(EditMovieStates.waiting_for_code)
    await message.answer("✏️ Tahrirlanadigan kino <b>kodini</b> kiriting:", parse_mode="HTML", reply_markup=cancel_keyboard())


@router.message(EditMovieStates.waiting_for_code, F.text)
async def edit_movie_found(message: Message, db: Database, state: FSMContext) -> None:
    movie = await db.get_movie_by_code(message.text.strip())
    if not movie:
        await message.answer("❌ Kino topilmadi. Qayta kod kiriting:")
        return
    await state.update_data(movie_id=movie["id"], is_premium=int(movie.get("is_premium") or 0))
    await message.answer("Tahrirlash menyusi:", reply_markup=admin_menu_keyboard())
    await message.answer(
        f"🎬 <b>{movie['title']}</b> | Kod: <code>{movie['code']}</code>",
        parse_mode="HTML",
        reply_markup=edit_movie_keyboard(int(movie["id"])),
    )


@router.callback_query(F.data == "em_close")
async def em_close(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer("Yopildi")
    try:
        await callback.message.delete()
    except Exception:
        pass


@router.callback_query(F.data.startswith("em_title:"))
async def em_title_ask(callback: CallbackQuery, state: FSMContext) -> None:
    mid = int(callback.data.split(":", 1)[1])
    await state.update_data(movie_id=mid)
    await state.set_state(EditMovieStates.waiting_for_new_title)
    await callback.answer()
    await callback.message.answer("📝 Yangi nomni kiriting:", reply_markup=cancel_keyboard())


@router.message(EditMovieStates.waiting_for_new_title, F.text)
async def em_title_save(message: Message, db: Database, state: FSMContext) -> None:
    mid = int((await state.get_data())["movie_id"])
    ok, msg = await db.update_movie_field(mid, "title", message.text)
    await state.clear()
    await message.answer(msg, reply_markup=admin_menu_keyboard())


@router.callback_query(F.data.startswith("em_code:"))
async def em_code_ask(callback: CallbackQuery, state: FSMContext) -> None:
    mid = int(callback.data.split(":", 1)[1])
    await state.update_data(movie_id=mid)
    await state.set_state(EditMovieStates.waiting_for_new_code)
    await callback.answer()
    await callback.message.answer("🔢 Yangi kodni kiriting:", reply_markup=cancel_keyboard())


@router.message(EditMovieStates.waiting_for_new_code, F.text)
async def em_code_save(message: Message, db: Database, state: FSMContext) -> None:
    mid = int((await state.get_data())["movie_id"])
    ok, msg = await db.update_movie_field(mid, "code", message.text)
    await state.clear()
    await message.answer(msg, reply_markup=admin_menu_keyboard())


@router.callback_query(F.data.startswith("em_desc:"))
async def em_desc_ask(callback: CallbackQuery, state: FSMContext) -> None:
    mid = int(callback.data.split(":", 1)[1])
    await state.update_data(movie_id=mid)
    await state.set_state(EditMovieStates.waiting_for_new_desc)
    await callback.answer()
    await callback.message.answer("📄 Yangi tavsifni kiriting:", reply_markup=cancel_keyboard())


@router.message(EditMovieStates.waiting_for_new_desc, F.text)
async def em_desc_save(message: Message, db: Database, state: FSMContext) -> None:
    mid = int((await state.get_data())["movie_id"])
    ok, msg = await db.update_movie_field(mid, "description", message.text)
    await state.clear()
    await message.answer(msg, reply_markup=admin_menu_keyboard())


@router.callback_query(F.data.startswith("em_video:"))
async def em_video_ask(callback: CallbackQuery, state: FSMContext) -> None:
    mid = int(callback.data.split(":", 1)[1])
    await state.update_data(movie_id=mid)
    await state.set_state(EditMovieStates.waiting_for_new_video)
    await callback.answer()
    await callback.message.answer("🎞 Yangi videoni yuboring:", reply_markup=cancel_keyboard())


@router.message(EditMovieStates.waiting_for_new_video, F.video)
async def em_video_save(message: Message, db: Database, state: FSMContext) -> None:
    mid = int((await state.get_data())["movie_id"])
    ok, msg = await db.update_movie_field(mid, "file_id", message.video.file_id)
    await state.clear()
    await message.answer(msg, reply_markup=admin_menu_keyboard())


@router.callback_query(F.data.startswith("em_banner:"))
async def em_banner_ask(callback: CallbackQuery, state: FSMContext) -> None:
    mid = int(callback.data.split(":", 1)[1])
    await state.update_data(movie_id=mid)
    await state.set_state(EditMovieStates.waiting_for_new_banner)
    await callback.answer()
    await callback.message.answer("🖼 Yangi banner rasmini yuboring:", reply_markup=cancel_keyboard())


@router.message(EditMovieStates.waiting_for_new_banner, F.photo)
async def em_banner_save(message: Message, db: Database, state: FSMContext) -> None:
    mid = int((await state.get_data())["movie_id"])
    ok, msg = await db.update_movie_field(mid, "banner_file_id", message.photo[-1].file_id)
    await state.clear()
    await message.answer(msg, reply_markup=admin_menu_keyboard())


@router.callback_query(F.data.startswith("em_prem:"))
async def em_prem_toggle(callback: CallbackQuery, db: Database, state: FSMContext) -> None:
    mid = int(callback.data.split(":", 1)[1])
    data = await state.get_data()
    cur = int(data.get("is_premium") or 0)
    nxt = 0 if cur == 1 else 1
    await db.update_movie_field(mid, "is_premium", nxt)
    await state.update_data(is_premium=nxt)
    await callback.answer(f"Tarif: {'PREMIUM' if nxt == 1 else 'STANDARD'}", show_alert=True)


# --- BALANS VA PREMIUM ---
@router.message(F.text == "💰 Balans to‘ldirish")
async def topup_start(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.set_state(BalancePremiumStates.waiting_for_balance_user)
    await message.answer("👤 Foydalanuvchi <b>ID</b> raqamini kiriting:", parse_mode="HTML", reply_markup=cancel_keyboard())


@router.message(BalancePremiumStates.waiting_for_balance_user, F.text)
async def topup_user(message: Message, state: FSMContext) -> None:
    raw = message.text.strip()
    if not raw.isdigit():
        await message.answer("⚠️ Raqamli ID kiriting:")
        return
    await state.update_data(target_uid=int(raw))
    await state.set_state(BalancePremiumStates.waiting_for_balance_amount)
    await message.answer("💵 Qo‘shiladigan summani kiriting (masalan: <code>10000</code>):", parse_mode="HTML")


@router.message(BalancePremiumStates.waiting_for_balance_amount, F.text)
async def topup_amount(message: Message, db: Database, state: FSMContext) -> None:
    raw = message.text.strip().lstrip("+")
    if not raw.lstrip("-").isdigit():
        await message.answer("⚠️ Butun son kiriting:")
        return
    amt = int(raw)
    uid = int((await state.get_data())["target_uid"])
    ok = await db.add_balance(uid, amt)
    await state.clear()
    await message.answer("✅ Balans yangilandi." if ok else "❌ Foydalanuvchi topilmadi.", reply_markup=admin_menu_keyboard())


@router.message(F.text == "💎 Premium berish")
async def prem_give_start(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.set_state(BalancePremiumStates.waiting_for_prem_user)
    await message.answer("👤 PREMIUM beriladigan foydalanuvchi <b>ID</b> raqamini kiriting:", parse_mode="HTML", reply_markup=cancel_keyboard())


@router.message(BalancePremiumStates.waiting_for_prem_user, F.text)
async def prem_give_user(message: Message, state: FSMContext) -> None:
    raw = message.text.strip()
    if not raw.isdigit():
        await message.answer("⚠️ Raqamli ID kiriting:")
        return
    await state.update_data(prem_uid=int(raw))
    await state.set_state(BalancePremiumStates.waiting_for_prem_days)
    await message.answer("📅 Necha kunga PREMIUM berilsin? (masalan: <code>30</code>):", parse_mode="HTML")


@router.message(BalancePremiumStates.waiting_for_prem_days, F.text)
async def prem_give_days(message: Message, db: Database, state: FSMContext) -> None:
    raw = message.text.strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("⚠️ Musbat son kiriting:")
        return
    days = int(raw)
    uid = int((await state.get_data())["prem_uid"])
    until_iso = await db.set_premium(uid, days)
    await state.clear()
    await message.answer(
        f"✅ <code>{uid}</code> ga {days} kunga PREMIUM berildi.\nMuddat: <b>{format_premium_expiry(until_iso)}</b>",
        parse_mode="HTML",
        reply_markup=admin_menu_keyboard(),
    )


# --- NARXLAR VA START XABARI ---
@router.message(F.text == "💵 Narxlarni belgilash")
async def set_price_start(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.set_state(PricingAndTextStates.waiting_for_price)
    await message.answer("💵 Yangi PREMIUM narxini kiriting:", reply_markup=cancel_keyboard())


@router.message(PricingAndTextStates.waiting_for_price, F.text)
async def set_price_val(message: Message, db: Database, state: FSMContext) -> None:
    raw = message.text.strip()
    if not raw.isdigit():
        await message.answer("⚠️ Faqat raqam kiriting:")
        return
    await db.set_setting("premium_price", raw)
    await state.set_state(PricingAndTextStates.waiting_for_days)
    await message.answer("📅 PREMIUM amal qilish muddatini (kunlarda) kiriting:")


@router.message(PricingAndTextStates.waiting_for_days, F.text)
async def set_days_val(message: Message, db: Database, state: FSMContext) -> None:
    raw = message.text.strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("⚠️ Musbat son kiriting:")
        return
    await db.set_setting("premium_days", raw)
    await state.clear()
    await message.answer("✅ Narx va muddat saqlandi.", reply_markup=admin_menu_keyboard())


@router.message(F.text == "💬 Start xabarini tahrirlash")
async def edit_welcome_start(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.set_state(PricingAndTextStates.waiting_for_welcome_text)
    await message.answer("💬 Yangi /start xabarini yuboring:", reply_markup=cancel_keyboard())


@router.message(PricingAndTextStates.waiting_for_welcome_text, F.text)
async def edit_welcome_save(message: Message, db: Database, state: FSMContext) -> None:
    await db.set_setting("welcome_text", message.text.strip())
    await state.clear()
    await message.answer("✅ Start xabari yangilandi.", reply_markup=admin_menu_keyboard())


# --- KANALLARNI BOSHQARISH (5 TUR + ADMIN O'ZI NOM BERADI) ---
@router.message(F.text == "📢 Kanallarni boshqarish")
async def channels_menu(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer(
        "📢 <b>Kanallarni boshqarish</b>\n\nKerakli amalni tanlang:",
        parse_mode="HTML",
        reply_markup=channel_type_keyboard(),
    )


@router.callback_query(F.data == "ch_list")
async def list_channels_cb(callback: CallbackQuery, db: Database) -> None:
    if not callback.from_user or not await db.is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo‘q", show_alert=True)
        return
    channels = await db.get_channels(active_only=False)
    await callback.answer()
    if not channels:
        await callback.message.answer("📭 Hozircha birorta ham kanal qo‘shilmagan.")
        return
    type_labels = {
        "mandatory": "📢 Majburiy (Oddiy)",
        "join_request": "🤝 Join Request",
        "instagram": "📸 Instagram",
        "youtube": "▶️ YouTube",
        "movie_channel": "🎬 Kino kanali",
    }
    lines = ["📋 <b>Barcha kanallar ro‘yxati:</b>\n"]
    for ch in channels:
        t_label = type_labels.get(ch["channel_type"], ch["channel_type"])
        joined = int(ch.get("joined_count", 0))
        left = int(ch.get("left_count", 0))
        lines.append(
            f"ID: <code>{ch['id']}</code> | {t_label}\n"
            f"🏷 Nomi: <b>{ch['title']}</b>\n"
            f"{joined} qo‘shildi va {left} chiqib ketdi"
        )
    lines.append("\nNomni o‘zgartirish: <code>/edit_ch ID Yangi nom</code>")
    await callback.message.answer("\n\n".join(lines), parse_mode="HTML")


@router.message(Command("edit_ch"))
async def cmd_edit_ch(message: Message, db: Database) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id) or not message.text:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        await message.answer("Foydalanish: <code>/edit_ch 1 Yangi nom</code>", parse_mode="HTML")
        return
    ok = await db.update_channel_title(int(parts[1]), parts[2])
    await message.answer("✅ Kanal nomi yangilandi." if ok else "❌ Topilmadi.")


@router.callback_query(F.data == "ch_delete")
async def delete_channel_prompt(callback: CallbackQuery, db: Database, state: FSMContext) -> None:
    if not callback.from_user or not await db.is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo‘q", show_alert=True)
        return
    await callback.answer()
    await state.set_state(ChannelStates.waiting_for_delete_id)
    await callback.message.answer(
        "🗑 O‘chirmoqchi bo‘lgan kanal/sahifaning ro‘yxatdagi <b>ID</b> raqamini kiriting (masalan: <code>1</code>):",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )


@router.message(ChannelStates.waiting_for_delete_id, F.text)
async def delete_channel_finish(message: Message, db: Database, state: FSMContext) -> None:
    raw = message.text.strip()
    if not raw.isdigit():
        await message.answer("⚠️ Iltimos, faqat raqamli ID kiriting:")
        return
    deleted = await db.delete_channel(int(raw))
    await state.clear()
    await message.answer(
        "✅ Ro‘yxatdan o‘chirildi." if deleted else "❌ Bunday ID li yozuv topilmadi.",
        reply_markup=admin_menu_keyboard(),
    )


@router.callback_query(F.data.startswith("ch_type:"))
async def choose_channel_type(callback: CallbackQuery, db: Database, state: FSMContext) -> None:
    if not callback.from_user or not await db.is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo‘q", show_alert=True)
        return
    ch_type = callback.data.split(":", 1)[1]
    await state.update_data(channel_type=ch_type)
    await callback.answer()

    if ch_type in ("instagram", "youtube"):
        platform = "Instagram" if ch_type == "instagram" else "YouTube"
        await state.set_state(ChannelStates.waiting_for_social_title)
        await callback.message.answer(
            f"<b>{platform}</b> sahifasi/kanali uchun o‘zingiz istagan <b>nomni</b> kiriting:",
            parse_mode="HTML",
            reply_markup=cancel_keyboard(),
        )
        return

    await state.set_state(ChannelStates.waiting_for_channel_info)
    await callback.message.answer(
        "Kanalni ulash uchun quyidagilardan birini yuboring:\n"
        "• Kanaldan <b>biror xabarni forward qiling</b>, YOKI\n"
        "• Kanal <code>@username</code> yoki <code>-100xxxxxxxxxx</code> yuboring.\n\n"
        "<i>Eslatma: Bot ushbu kanalda administrator bo‘lishi shart!</i>",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )


@router.message(ChannelStates.waiting_for_social_title, F.text)
async def save_social_title(message: Message, state: FSMContext) -> None:
    title = message.text.strip()
    if not title:
        await message.answer("⚠️ Nom bo‘sh bo‘lmasligi kerak. Qayta kiriting:")
        return
    await state.update_data(social_title=title)
    await state.set_state(ChannelStates.waiting_for_social_url)
    await message.answer("🔗 Havolani (<code>https://...</code>) yuboring:", parse_mode="HTML")


@router.message(ChannelStates.waiting_for_social_url, F.text)
async def save_social_url(message: Message, db: Database, state: FSMContext) -> None:
    url = message.text.strip()
    if not (url.startswith("https://") or url.startswith("http://")):
        await message.answer("⚠️ Havola <code>https://</code> yoki <code>http://</code> bilan boshlanishi kerak:", parse_mode="HTML")
        return
    data = await state.get_data()
    ch_type = data.get("channel_type", "instagram")
    title = data.get("social_title", "Sahifa")
    await db.add_channel(channel_id=0, title=title, username="", invite_link=url, channel_type=ch_type)
    await state.clear()
    await message.answer(
        f"✅ <b>{title}</b> qo‘shildi!\n🔗 Havola: {url}",
        parse_mode="HTML",
        reply_markup=admin_menu_keyboard(),
    )


@router.message(ChannelStates.waiting_for_channel_info)
async def save_channel_info(message: Message, bot: Bot, state: FSMContext) -> None:
    chat_id: int | None = None
    username = ""
    invite_link = ""

    if message.forward_from_chat and message.forward_from_chat.type in ("channel", "supergroup"):
        chat_id = message.forward_from_chat.id
        username = message.forward_from_chat.username or ""
    elif message.text:
        raw = message.text.strip()
        try:
            chat = await bot.get_chat(raw if raw.startswith("@") else int(raw))
            chat_id = chat.id
            username = chat.username or ""
            invite_link = chat.invite_link or ""
        except Exception as exc:
            logger.warning("get_chat xato (%s): %s", raw, exc)
            await message.answer("❌ Kanal topilmadi yoki bot admin emas. Qayta yuboring:")
            return
    else:
        await message.answer("⚠️ Forward xabar yoki @username / -100ID yuboring:")
        return

    data = await state.get_data()
    ch_type = data.get("channel_type", "mandatory")

    if not invite_link and chat_id:
        try:
            link_obj = await bot.create_chat_invite_link(
                chat_id=chat_id,
                creates_join_request=(ch_type == "join_request"),
            )
            invite_link = link_obj.invite_link
        except Exception:
            if username:
                invite_link = f"https://t.me/{username.lstrip('@')}"

    await state.update_data(pending_cid=chat_id, pending_user=username, pending_link=invite_link)
    await state.set_state(ChannelStates.waiting_for_custom_title)
    await message.answer(
        "✍️ Ushbu kanal uchun o‘zingiz istagan <b>nomni</b> kiriting (foydalanuvchi tugmasida shu nom ko‘rinadi):",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )


@router.message(ChannelStates.waiting_for_custom_title, F.text)
async def save_custom_channel_title(message: Message, db: Database, state: FSMContext) -> None:
    custom_title = message.text.strip()
    if not custom_title:
        await message.answer("⚠️ Nom bo‘sh bo‘lmasin:")
        return
    data = await state.get_data()
    ch_type = data.get("channel_type", "mandatory")
    await db.add_channel(
        channel_id=int(data["pending_cid"]),
        title=custom_title,
        username=data.get("pending_user", ""),
        invite_link=data.get("pending_link", ""),
        channel_type=ch_type,
    )
    await state.clear()
    await message.answer(
        f"✅ Kanal <b>{custom_title}</b> nomi bilan qo‘shildi! (<code>{ch_type}</code>)",
        parse_mode="HTML",
        reply_markup=admin_menu_keyboard(),
    )


# --- STATISTIKA ---
@router.message(F.text == "📊 Statistika")
async def stats_view(message: Message, db: Database) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    st = await db.get_full_stats()
    top_lines = [
        f"{idx}. {u.get('full_name') or u['user_id']} (<code>{u['user_id']}</code>) — {u['balance']}"
        for idx, u in enumerate(st["top_15_balance"], 1)
    ]
    ch_lines = [f"• {c['title']}: +{c.get('joined_count', 0)} / -{c.get('left_count', 0)}" for c in st["channels"]]
    adm_lines = [f"• <code>{a['user_id']}</code> ({a['role']})" for a in st["admins"]]

    await message.answer(
        f"📊 <b>Statistika</b>\n\n"
        f"👥 Barcha foydalanuvchilar: <b>{st['total_users']}</b>\n"
        f"💎 PREMIUM: <b>{st['premium_users']}</b>\n"
        f"👤 STANDARD: <b>{st['standard_users']}</b>\n"
        f"🎬 Kinolar: <b>{st['total_movies']}</b>\n\n"
        f"🏆 <b>TOP-15 Balans:</b>\n" + ("\n".join(top_lines) if top_lines else "Ma'lumot yo‘q") + "\n\n"
        f"📢 <b>Kanallar:</b>\n" + ("\n".join(ch_lines) if ch_lines else "Yo‘q") + "\n\n"
        f"🛡 <b>Adminlar:</b>\n" + ("\n".join(adm_lines) if adm_lines else "Yo‘q"),
        parse_mode="HTML",
    )


# --- ADMINLAR ---
@router.message(F.text == "👥 Adminlar boshqaruvi")
async def admins_mgmt(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.set_state(AdminManageStates.waiting_for_admin_id)
    await message.answer(
        "👥 Admin qo‘shish/darajasini o‘zgartirish uchun foydalanuvchi <b>ID</b> raqamini kiriting:\n"
        "<i>(O‘chirish uchun ID oldiga <code>-</code> qo‘ying, masalan: <code>-123456</code>)</i>",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )


@router.message(AdminManageStates.waiting_for_admin_id, F.text)
async def admins_id_step(message: Message, db: Database, state: FSMContext) -> None:
    raw = message.text.strip()
    if raw.startswith("-") and raw[1:].isdigit():
        uid = int(raw[1:])
        ok = await db.remove_admin(uid)
        await state.clear()
        await message.answer("✅ Admin o‘chirildi." if ok else "❌ O‘chirib bo‘lmadi.", reply_markup=admin_menu_keyboard())
        return
    if not raw.isdigit():
        await message.answer("⚠️ Raqamli ID kiriting:")
        return
    await state.update_data(target_admin_id=int(raw))
    await state.set_state(AdminManageStates.waiting_for_admin_role)
    await message.answer("Darajani tanlang: <code>ASOSIY</code>, <code>SUB-ADMIN</code> yoki <code>ODDIY</code>", parse_mode="HTML")


@router.message(AdminManageStates.waiting_for_admin_role, F.text)
async def admins_role_step(message: Message, db: Database, state: FSMContext) -> None:
    role = message.text.strip().upper()
    uid = int((await state.get_data())["target_admin_id"])
    by_id = message.from_user.id if message.from_user else uid
    await db.set_admin(uid, role, by_id)
    await state.clear()
    await message.answer(f"✅ <code>{uid}</code> admin sifatida saqlandi ({role}).", parse_mode="HTML", reply_markup=admin_menu_keyboard())


# --- OMMAVIY XABAR ---
@router.message(F.text == "📨 Ommaviy xabar")
async def broadcast_start(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.set_state(BroadcastAndAdStates.waiting_for_broadcast)
    await message.answer("📨 Barcha foydalanuvchilarga yuboriladigan xabarni yuboring:", reply_markup=cancel_keyboard())


@router.message(BroadcastAndAdStates.waiting_for_broadcast)
async def broadcast_preview(message: Message, state: FSMContext) -> None:
    await state.update_data(b_chat=message.chat.id, b_mid=message.message_id)
    await state.set_state(BroadcastAndAdStates.waiting_for_broadcast_confirm)
    await message.answer("Xabar yuborilsinmi?", reply_markup=confirm_keyboard("bcast_yes", "bcast_no"))


@router.callback_query(BroadcastAndAdStates.waiting_for_broadcast_confirm, F.data == "bcast_no")
async def broadcast_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer("Bekor qilindi")
    await callback.message.answer("Bekor qilindi.", reply_markup=admin_menu_keyboard())


@router.callback_query(BroadcastAndAdStates.waiting_for_broadcast_confirm, F.data == "bcast_yes")
async def broadcast_run(callback: CallbackQuery, bot: Bot, db: Database, state: FSMContext) -> None:
    data = await state.get_data()
    b_chat = data["b_chat"]
    b_mid = data["b_mid"]
    await state.clear()
    await callback.answer("Yuborilmoqda...")
    uids = await db.get_all_user_ids()
    sent = 0
    for idx, uid in enumerate(uids, 1):
        try:
            await bot.copy_message(chat_id=uid, from_chat_id=b_chat, message_id=b_mid)
            sent += 1
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after + 1)
        except TelegramForbiddenError:
            pass
        except Exception:
            pass
        if idx % 25 == 0:
            await asyncio.sleep(0.05)
    await callback.message.answer(f"✅ Yuborildi: <b>{sent}</b> / {len(uids)}", parse_mode="HTML", reply_markup=admin_menu_keyboard())


# --- REKLAMA ---
@router.message(F.text == "📣 Reklama sozlash")
async def ad_start(message: Message, db: Database, state: FSMContext) -> None:
    if not message.from_user or not await db.is_admin(message.from_user.id):
        return
    await state.set_state(BroadcastAndAdStates.waiting_for_ad_content)
    await message.answer(
        "📣 Reklama xabarini yuboring (matn, rasm yoki audio).\nO‘chirish uchun <code>-</code> yuboring.",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )


@router.message(BroadcastAndAdStates.waiting_for_ad_content)
async def ad_content_save(message: Message, db: Database, state: FSMContext) -> None:
    if message.text and message.text.strip() == "-":
        await db.set_setting("ad_text", "")
        await db.set_setting("ad_photo", "")
        await db.set_setting("ad_audio", "")
        await db.set_setting("ad_btn_text", "")
        await db.set_setting("ad_btn_url", "")
        await state.clear()
        await message.answer("✅ Reklama tozalandi.", reply_markup=admin_menu_keyboard())
        return

    ad_text = (message.caption or message.text or "").strip()
    ad_photo = message.photo[-1].file_id if message.photo else ""
    ad_audio = message.audio.file_id if message.audio else ""

    await db.set_setting("ad_text", ad_text)
    await db.set_setting("ad_photo", ad_photo)
    await db.set_setting("ad_audio", ad_audio)
    await state.set_state(BroadcastAndAdStates.waiting_for_ad_btn_text)
    await message.answer("Tugma matnini kiriting (yoki «⏭ O‘tkazib yuborish»):", reply_markup=skip_or_cancel_keyboard())


@router.message(BroadcastAndAdStates.waiting_for_ad_btn_text, F.text)
async def ad_btn_text_save(message: Message, db: Database, state: FSMContext) -> None:
    if message.text == "⏭ O‘tkazib yuborish":
        await db.set_setting("ad_btn_text", "")
        await db.set_setting("ad_btn_url", "")
        await state.clear()
        await message.answer("✅ Reklama saqlandi.", reply_markup=admin_menu_keyboard())
        return
    await db.set_setting("ad_btn_text", message.text.strip())
    await state.set_state(BroadcastAndAdStates.waiting_for_ad_btn_url)
    await message.answer("Tugma havolasini (https://...) kiriting:", reply_markup=cancel_keyboard())


@router.message(BroadcastAndAdStates.waiting_for_ad_btn_url, F.text)
async def ad_btn_url_save(message: Message, db: Database, state: FSMContext) -> None:
    await db.set_setting("ad_btn_url", message.text.strip())
    await state.clear()
    await message.answer("✅ Reklama va tugma saqlandi.", reply_markup=admin_menu_keyboard())
