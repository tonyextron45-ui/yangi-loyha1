import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    bot_token: str
    admin_ids: list[int]
    db_path: str = "kino_bot.db"
    port: int = 10000


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "8778552432:AAF93rSbYU7LSt_RHHoFzwaQjpyUUdKO3MY").strip()
    if not token:
        raise ValueError("BOT_TOKEN topilmadi! Render -> Environment bo'limida BOT_TOKEN kiriting.")

    raw_admins = os.getenv("ADMIN_IDS", "8585066635")
    admin_ids: list[int] = []
    for part in raw_admins.split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            admin_ids.append(int(part))

    if not admin_ids:
        raise ValueError("ADMIN_IDS muhit o'zgaruvchisida kamida bitta raqamli ID bo'lishi shart!")

    base_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.getenv("DB_PATH", "").strip() or os.path.join(base_dir, "kino_bot.db")
    db_dir = os.path.dirname(db_path)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    raw_port = os.getenv("PORT", "10000").strip()
    port = int(raw_port) if raw_port.isdigit() else 10000

    return Config(bot_token=token, admin_ids=admin_ids, db_path=db_path, port=port)
