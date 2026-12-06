from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup


def user_menu_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="💳 Hisobim"), KeyboardButton(text="💎 Tariflar / Premium")],
    ]
    if is_admin:
        rows.append([KeyboardButton(text="🛠 Admin panel")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def subscription_keyboard(channels: list[dict]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for ch in channels:
        url = (ch.get("invite_link") or "").strip()
        if not url and ch.get("username"):
            url = f"https://t.me/{str(ch['username']).lstrip('@')}"
        if url:
            ch_type = ch.get("channel_type") or "mandatory"
            title = ch.get("title") or "Kanal"
            if ch_type == "instagram":
                label = f"📸 {title}"
            elif ch_type == "youtube":
                label = f"▶️ {title}"
            else:
                label = f"📢 {title}"
            rows.append([InlineKeyboardButton(text=label, url=url)])
    rows.append([InlineKeyboardButton(text="✅ Obunani tekshirish", callback_data="check_sub")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def premium_buy_keyboard(price: int, days: int, currency: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"💎 PREMIUM sotib olish ({price} {currency} / {days} kun)",
                    callback_data="buy_premium",
                )
            ]
        ]
    )


def channel_type_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Majburiy kanal (Oddiy)", callback_data="ch_type:mandatory")],
            [InlineKeyboardButton(text="🤝 Join Request kanali", callback_data="ch_type:join_request")],
            [InlineKeyboardButton(text="📸 Instagram qo‘shish", callback_data="ch_type:instagram")],
            [InlineKeyboardButton(text="▶️ YouTube qo‘shish", callback_data="ch_type:youtube")],
            [InlineKeyboardButton(text="🎬 Kino kanali (Banner uchun)", callback_data="ch_type:movie_channel")],
            [InlineKeyboardButton(text="📋 Barcha kanallar ro‘yxati", callback_data="ch_list")],
            [InlineKeyboardButton(text="🗑 Kanal o‘chirish", callback_data="ch_delete")],
        ]
    )


def admin_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎬 Kino qo‘shish"), KeyboardButton(text="✏️ Kino tahrirlash")],
            [KeyboardButton(text="🗑 Kino o‘chirish"), KeyboardButton(text="📚 Kinolar ro‘yxati")],
            [KeyboardButton(text="💰 Balans to‘ldirish"), KeyboardButton(text="💎 Premium berish")],
            [KeyboardButton(text="💵 Narxlarni belgilash"), KeyboardButton(text="📢 Kanallarni boshqarish")],
            [KeyboardButton(text="📊 Statistika"), KeyboardButton(text="👥 Adminlar boshqaruvi")],
            [KeyboardButton(text="📨 Ommaviy xabar"), KeyboardButton(text="📣 Reklama sozlash")],
            [KeyboardButton(text="💬 Start xabarini tahrirlash"), KeyboardButton(text="⬅️ Foydalanuvchi menyusi")],
        ],
        resize_keyboard=True,
    )


def cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Bekor qilish")]],
        resize_keyboard=True,
    )


def skip_or_cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⏭ O‘tkazib yuborish")],
            [KeyboardButton(text="❌ Bekor qilish")],
        ],
        resize_keyboard=True,
    )


def edit_movie_keyboard(movie_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📝 Nom", callback_data=f"em_title:{movie_id}"),
                InlineKeyboardButton(text="🔢 Kod", callback_data=f"em_code:{movie_id}"),
                InlineKeyboardButton(text="📄 Tavsif", callback_data=f"em_desc:{movie_id}"),
            ],
            [
                InlineKeyboardButton(text="🎞 Video", callback_data=f"em_video:{movie_id}"),
                InlineKeyboardButton(text="🖼 Banner", callback_data=f"em_banner:{movie_id}"),
                InlineKeyboardButton(text="💎 Tarif alm.", callback_data=f"em_prem:{movie_id}"),
            ],
            [InlineKeyboardButton(text="❌ Yopish", callback_data="em_close")],
        ]
    )


def confirm_keyboard(yes_data: str = "yes_action", no_data: str = "no_action") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=yes_data),
                InlineKeyboardButton(text="❌ Bekor qilish", callback_data=no_data),
            ]
        ]
    )


def ad_inline_button(btn_text: str, btn_url: str) -> InlineKeyboardMarkup | None:
    if btn_text and btn_url and (btn_url.startswith("https://") or btn_url.startswith("http://")):
        return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=btn_text, url=btn_url)]])
    return None
