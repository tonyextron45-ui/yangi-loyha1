import asyncio
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


class Database:
    """Python ichidagi standart sqlite3 bazasi — qo'shimcha kutubxona talab qilmaydi."""

    def __init__(self, db_path: str, initial_admins: list[int]):
        self.db_path = db_path
        self.initial_admins = initial_admins

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    async def _run(self, fn, *args, **kwargs):
        return await asyncio.to_thread(fn, *args, **kwargs)

    def _init_db_sync(self) -> None:
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT DEFAULT '',
                    full_name TEXT DEFAULT '',
                    balance INTEGER NOT NULL DEFAULT 0,
                    tariff TEXT NOT NULL DEFAULT 'STANDARD',
                    premium_until TEXT DEFAULT '',
                    warned_24h INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    last_active TEXT NOT NULL
                )
            """)

            u_cols = [r[1] for r in db.execute("PRAGMA table_info(users)").fetchall()]
            if "balance" not in u_cols:
                db.execute("ALTER TABLE users ADD COLUMN balance INTEGER NOT NULL DEFAULT 0")
            if "tariff" not in u_cols:
                db.execute("ALTER TABLE users ADD COLUMN tariff TEXT NOT NULL DEFAULT 'STANDARD'")
            if "premium_until" not in u_cols:
                db.execute("ALTER TABLE users ADD COLUMN premium_until TEXT DEFAULT ''")
            if "warned_24h" not in u_cols:
                db.execute("ALTER TABLE users ADD COLUMN warned_24h INTEGER NOT NULL DEFAULT 0")

            db.execute("""
                CREATE TABLE IF NOT EXISTS movies (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    file_id TEXT NOT NULL,
                    banner_file_id TEXT DEFAULT '',
                    is_premium INTEGER NOT NULL DEFAULT 0,
                    views_count INTEGER NOT NULL DEFAULT 0,
                    search_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
            """)

            m_cols = [r[1] for r in db.execute("PRAGMA table_info(movies)").fetchall()]
            if "is_premium" not in m_cols:
                db.execute("ALTER TABLE movies ADD COLUMN is_premium INTEGER NOT NULL DEFAULT 0")
            if "banner_file_id" not in m_cols:
                db.execute("ALTER TABLE movies ADD COLUMN banner_file_id TEXT DEFAULT ''")

            db.execute("""
                CREATE TABLE IF NOT EXISTS channels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    channel_id INTEGER NOT NULL DEFAULT 0,
                    title TEXT NOT NULL,
                    username TEXT DEFAULT '',
                    invite_link TEXT DEFAULT '',
                    channel_type TEXT NOT NULL DEFAULT 'mandatory',
                    joined_count INTEGER NOT NULL DEFAULT 0,
                    left_count INTEGER NOT NULL DEFAULT 0,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                )
            """)

            ch_cols = [r[1] for r in db.execute("PRAGMA table_info(channels)").fetchall()]
            if "joined_count" not in ch_cols:
                db.execute("ALTER TABLE channels ADD COLUMN joined_count INTEGER NOT NULL DEFAULT 0")
            if "left_count" not in ch_cols:
                db.execute("ALTER TABLE channels ADD COLUMN left_count INTEGER NOT NULL DEFAULT 0")

            db.execute("""
                CREATE TABLE IF NOT EXISTS join_requests (
                    channel_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    requested_at TEXT NOT NULL,
                    PRIMARY KEY (channel_id, user_id)
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS social_confirmations (
                    channel_row_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    confirmed_at TEXT NOT NULL,
                    PRIMARY KEY (channel_row_id, user_id)
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS admins (
                    user_id INTEGER PRIMARY KEY,
                    role TEXT NOT NULL DEFAULT 'ASOSIY',
                    added_by INTEGER,
                    created_at TEXT NOT NULL
                )
            """)

            ad_cols = [r[1] for r in db.execute("PRAGMA table_info(admins)").fetchall()]
            if "role" not in ad_cols:
                db.execute("ALTER TABLE admins ADD COLUMN role TEXT NOT NULL DEFAULT 'ASOSIY'")

            db.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS movie_views (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    movie_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    action_type TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE
                )
            """)

            now = _now_iso()
            for admin_id in self.initial_admins:
                db.execute(
                    "INSERT OR IGNORE INTO admins (user_id, role, added_by, created_at) VALUES (?, 'ASOSIY', ?, ?)",
                    (admin_id, admin_id, now),
                )

            defaults = {
                "mandatory_sub_enabled": "1",
                "banner_enabled": "1",
                "premium_price": "15000",
                "premium_days": "30",
                "currency": "so'm",
                "ad_text": "",
                "ad_photo": "",
                "ad_audio": "",
                "ad_btn_text": "",
                "ad_btn_url": "",
                "welcome_text": (
                    "🎬 <b>Kino Bot</b>ga xush kelibsiz!\n\n"
                    "Kino kodini yozib yuboring (masalan: <code>101</code>) — bot filmni darhol yuboradi!"
                ),
            }
            for k, v in defaults.items():
                db.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

            db.commit()

    async def init_db(self) -> None:
        await self._run(self._init_db_sync)

    def _upsert_user_sync(self, user_id: int, username: str | None, full_name: str) -> None:
        now = _now_iso()
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO users (user_id, username, full_name, created_at, last_active)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = excluded.username,
                    full_name = excluded.full_name,
                    last_active = excluded.last_active
                """,
                (user_id, username or "", full_name or "", now, now),
            )
            db.commit()

    async def upsert_user(self, user_id: int, username: str | None, full_name: str) -> None:
        await self._run(self._upsert_user_sync, user_id, username, full_name)

    def _get_user_sync(self, user_id: int) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    async def get_user(self, user_id: int) -> dict[str, Any] | None:
        return await self._run(self._get_user_sync, user_id)

    def _get_all_user_ids_sync(self) -> list[int]:
        with self._connect() as db:
            rows = db.execute("SELECT user_id FROM users").fetchall()
            return [int(r[0]) for r in rows]

    async def get_all_user_ids(self) -> list[int]:
        return await self._run(self._get_all_user_ids_sync)

    def _add_balance_sync(self, user_id: int, amount: int) -> bool:
        with self._connect() as db:
            cur = db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
            db.commit()
            return cur.rowcount > 0

    async def add_balance(self, user_id: int, amount: int) -> bool:
        return await self._run(self._add_balance_sync, user_id, amount)

    def _set_premium_sync(self, user_id: int, days: int) -> str:
        now_dt = datetime.now(timezone.utc)
        existing = self._get_user_sync(user_id)
        current_until = _parse_iso(existing.get("premium_until") if existing else None)
        base_dt = current_until if (current_until and current_until > now_dt) else now_dt
        new_until = (base_dt + timedelta(days=days)).isoformat()
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO users (user_id, tariff, premium_until, warned_24h, created_at, last_active)
                VALUES (?, 'PREMIUM', ?, 0, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    tariff = 'PREMIUM',
                    premium_until = excluded.premium_until,
                    warned_24h = 0,
                    last_active = excluded.last_active
                """,
                (user_id, new_until, now_dt.isoformat(), now_dt.isoformat()),
            )
            db.commit()
        return new_until

    async def set_premium(self, user_id: int, days: int) -> str:
        return await self._run(self._set_premium_sync, user_id, days)

    def _buy_premium_sync(self, user_id: int, price: int, days: int) -> tuple[bool, str]:
        user = self._get_user_sync(user_id)
        if not user:
            return False, "Foydalanuvchi topilmadi."
        bal = int(user.get("balance") or 0)
        if bal < price:
            return False, f"Balansingizda mablag' yetarli emas ({bal} < {price})."
        with self._connect() as db:
            db.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (price, user_id))
            db.commit()
        until_iso = self._set_premium_sync(user_id, days)
        return True, until_iso

    async def buy_premium_with_balance(self, user_id: int, price: int, days: int) -> tuple[bool, str]:
        return await self._run(self._buy_premium_sync, user_id, price, days)

    def _downgrade_sync(self, user_id: int) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE users SET tariff = 'STANDARD', premium_until = '', warned_24h = 0 WHERE user_id = ?",
                (user_id,),
            )
            db.commit()

    async def downgrade_to_standard(self, user_id: int) -> None:
        await self._run(self._downgrade_sync, user_id)

    def _mark_warned_sync(self, user_id: int) -> None:
        with self._connect() as db:
            db.execute("UPDATE users SET warned_24h = 1 WHERE user_id = ?", (user_id,))
            db.commit()

    async def mark_warned_24h(self, user_id: int) -> None:
        await self._run(self._mark_warned_sync, user_id)

    def _get_premium_users_sync(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM users WHERE tariff = 'PREMIUM'").fetchall()]

    async def get_premium_users(self) -> list[dict[str, Any]]:
        return await self._run(self._get_premium_users_sync)

    def _is_admin_sync(self, user_id: int) -> bool:
        if user_id in self.initial_admins:
            return True
        with self._connect() as db:
            return db.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,)).fetchone() is not None

    async def is_admin(self, user_id: int) -> bool:
        return await self._run(self._is_admin_sync, user_id)

    def _get_admin_role_sync(self, user_id: int) -> str | None:
        if user_id in self.initial_admins:
            return "ASOSIY"
        with self._connect() as db:
            row = db.execute("SELECT role FROM admins WHERE user_id = ?", (user_id,)).fetchone()
            return str(row[0]) if row else None

    async def get_admin_role(self, user_id: int) -> str | None:
        return await self._run(self._get_admin_role_sync, user_id)

    def _set_admin_sync(self, user_id: int, role: str, added_by: int) -> None:
        now = _now_iso()
        clean_role = role if role in ("ASOSIY", "SUB-ADMIN", "ODDIY") else "ODDIY"
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO admins (user_id, role, added_by, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET role = excluded.role
                """,
                (user_id, clean_role, added_by, now),
            )
            db.commit()

    async def set_admin(self, user_id: int, role: str, added_by: int) -> None:
        await self._run(self._set_admin_sync, user_id, role, added_by)

    def _remove_admin_sync(self, user_id: int) -> bool:
        if user_id in self.initial_admins:
            return False
        with self._connect() as db:
            cur = db.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
            db.commit()
            return cur.rowcount > 0

    async def remove_admin(self, user_id: int) -> bool:
        return await self._run(self._remove_admin_sync, user_id)

    def _get_admins_sync(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            return [
                dict(r)
                for r in db.execute("SELECT user_id, role, added_by, created_at FROM admins ORDER BY user_id ASC").fetchall()
            ]

    async def get_admins(self) -> list[dict[str, Any]]:
        return await self._run(self._get_admins_sync)

    def _get_setting_sync(self, key: str, default: str = "") -> str:
        with self._connect() as db:
            row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return str(row[0]) if row else default

    async def get_setting(self, key: str, default: str = "") -> str:
        return await self._run(self._get_setting_sync, key, default)

    def _set_setting_sync(self, key: str, value: str) -> None:
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )
            db.commit()

    async def set_setting(self, key: str, value: str) -> None:
        await self._run(self._set_setting_sync, key, value)

    def _add_channel_sync(
        self,
        channel_id: int,
        title: str,
        username: str = "",
        invite_link: str = "",
        channel_type: str = "mandatory",
    ) -> int:
        now = _now_iso()
        with self._connect() as db:
            cur = db.execute(
                """
                INSERT INTO channels (channel_id, title, username, invite_link, channel_type, joined_count, left_count, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, 0, 0, 1, ?)
                """,
                (channel_id, title.strip(), username or "", invite_link or "", channel_type, now),
            )
            db.commit()
            return int(cur.lastrowid)

    async def add_channel(
        self,
        channel_id: int,
        title: str,
        username: str = "",
        invite_link: str = "",
        channel_type: str = "mandatory",
    ) -> int:
        return await self._run(self._add_channel_sync, channel_id, title, username, invite_link, channel_type)

    def _get_channels_sync(self, channel_type: str | None = None, active_only: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM channels WHERE 1=1"
        params: list[Any] = []
        if channel_type:
            query += " AND channel_type = ?"
            params.append(channel_type)
        if active_only:
            query += " AND is_active = 1"
        query += " ORDER BY id ASC"
        with self._connect() as db:
            return [dict(r) for r in db.execute(query, params).fetchall()]

    async def get_channels(self, channel_type: str | None = None, active_only: bool = False) -> list[dict[str, Any]]:
        return await self._run(self._get_channels_sync, channel_type, active_only)

    def _update_channel_title_sync(self, row_id: int, title: str) -> bool:
        with self._connect() as db:
            cur = db.execute("UPDATE channels SET title = ? WHERE id = ?", (title.strip(), row_id))
            db.commit()
            return cur.rowcount > 0

    async def update_channel_title(self, row_id: int, title: str) -> bool:
        return await self._run(self._update_channel_title_sync, row_id, title)

    def _delete_channel_sync(self, row_id: int) -> bool:
        with self._connect() as db:
            cur = db.execute("DELETE FROM channels WHERE id = ?", (row_id,))
            db.commit()
            return cur.rowcount > 0

    async def delete_channel(self, row_id: int) -> bool:
        return await self._run(self._delete_channel_sync, row_id)

    def _inc_joined_sync(self, channel_id: int) -> None:
        with self._connect() as db:
            db.execute("UPDATE channels SET joined_count = joined_count + 1 WHERE channel_id = ?", (channel_id,))
            db.commit()

    async def increment_channel_joined(self, channel_id: int) -> None:
        await self._run(self._inc_joined_sync, channel_id)

    def _inc_left_sync(self, channel_id: int) -> None:
        with self._connect() as db:
            db.execute("UPDATE channels SET left_count = left_count + 1 WHERE channel_id = ?", (channel_id,))
            db.commit()

    async def increment_channel_left(self, channel_id: int) -> None:
        await self._run(self._inc_left_sync, channel_id)

    def _record_jr_sync(self, channel_id: int, user_id: int) -> None:
        now = _now_iso()
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO join_requests (channel_id, user_id, requested_at)
                VALUES (?, ?, ?)
                ON CONFLICT(channel_id, user_id) DO UPDATE SET requested_at = excluded.requested_at
                """,
                (channel_id, user_id, now),
            )
            db.commit()

    async def record_join_request(self, channel_id: int, user_id: int) -> None:
        await self._run(self._record_jr_sync, channel_id, user_id)

    def _has_jr_sync(self, channel_id: int, user_id: int) -> bool:
        with self._connect() as db:
            return (
                db.execute(
                    "SELECT 1 FROM join_requests WHERE channel_id = ? AND user_id = ?",
                    (channel_id, user_id),
                ).fetchone()
                is not None
            )

    async def has_join_request(self, channel_id: int, user_id: int) -> bool:
        return await self._run(self._has_jr_sync, channel_id, user_id)

    def _confirm_social_sync(self, channel_row_ids: list[int], user_id: int) -> None:
        now = _now_iso()
        with self._connect() as db:
            for row_id in channel_row_ids:
                db.execute(
                    """
                    INSERT INTO social_confirmations (channel_row_id, user_id, confirmed_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(channel_row_id, user_id) DO UPDATE SET confirmed_at = excluded.confirmed_at
                    """,
                    (row_id, user_id, now),
                )
            db.commit()

    async def confirm_social_list(self, channel_row_ids: list[int], user_id: int) -> None:
        await self._run(self._confirm_social_sync, channel_row_ids, user_id)

    def _has_social_sync(self, channel_row_id: int, user_id: int) -> bool:
        with self._connect() as db:
            return (
                db.execute(
                    "SELECT 1 FROM social_confirmations WHERE channel_row_id = ? AND user_id = ?",
                    (channel_row_id, user_id),
                ).fetchone()
                is not None
            )

    async def has_confirmed_social(self, channel_row_id: int, user_id: int) -> bool:
        return await self._run(self._has_social_sync, channel_row_id, user_id)

    def _add_movie_sync(
        self,
        code: str,
        title: str,
        description: str,
        file_id: str,
        banner_file_id: str = "",
        is_premium: int = 0,
    ) -> tuple[bool, int | None]:
        now = _now_iso()
        with self._connect() as db:
            try:
                cur = db.execute(
                    """
                    INSERT INTO movies (code, title, description, file_id, banner_file_id, is_premium, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (code.strip(), title.strip(), description.strip(), file_id, banner_file_id or "", 1 if is_premium else 0, now),
                )
                db.commit()
                return True, int(cur.lastrowid)
            except sqlite3.IntegrityError:
                return False, None

    async def add_movie(
        self,
        code: str,
        title: str,
        description: str,
        file_id: str,
        banner_file_id: str = "",
        is_premium: int = 0,
    ) -> tuple[bool, int | None]:
        return await self._run(self._add_movie_sync, code, title, description, file_id, banner_file_id, is_premium)

    def _get_movie_code_sync(self, code: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM movies WHERE code = ?", (code.strip(),)).fetchone()
            return dict(row) if row else None

    async def get_movie_by_code(self, code: str) -> dict[str, Any] | None:
        return await self._run(self._get_movie_code_sync, code)

    def _get_movie_id_sync(self, movie_id: int) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM movies WHERE id = ?", (movie_id,)).fetchone()
            return dict(row) if row else None

    async def get_movie_by_id(self, movie_id: int) -> dict[str, Any] | None:
        return await self._run(self._get_movie_id_sync, movie_id)

    def _list_movies_sync(self, limit: int = 25, offset: int = 0) -> list[dict[str, Any]]:
        with self._connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM movies ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()]

    async def list_movies(self, limit: int = 25, offset: int = 0) -> list[dict[str, Any]]:
        return await self._run(self._list_movies_sync, limit, offset)

    def _count_movies_sync(self) -> int:
        with self._connect() as db:
            row = db.execute("SELECT COUNT(*) FROM movies").fetchone()
            return int(row[0]) if row else 0

    async def count_movies(self) -> int:
        return await self._run(self._count_movies_sync)

    def _delete_movie_sync(self, code: str) -> bool:
        with self._connect() as db:
            cur = db.execute("DELETE FROM movies WHERE code = ?", (code.strip(),))
            db.commit()
            return cur.rowcount > 0

    async def delete_movie_by_code(self, code: str) -> bool:
        return await self._run(self._delete_movie_sync, code)

    def _update_movie_sync(self, movie_id: int, field: str, value: Any) -> tuple[bool, str]:
        allowed = {"title", "code", "description", "file_id", "banner_file_id", "is_premium"}
        if field not in allowed:
            return False, "Ruxsat etilmagan maydon."
        clean_val = value.strip() if isinstance(value, str) and field in {"title", "code", "description"} else value
        if field in {"title", "code"} and not clean_val:
            return False, "Qiymat bo'sh bo'lishi mumkin emas."
        with self._connect() as db:
            try:
                db.execute(f"UPDATE movies SET {field} = ? WHERE id = ?", (clean_val, movie_id))
                db.commit()
                return True, "Muvaffaqiyatli yangilandi."
            except sqlite3.IntegrityError:
                return False, "Bu kod allaqachon mavjud!"

    async def update_movie_field(self, movie_id: int, field: str, value: Any) -> tuple[bool, str]:
        return await self._run(self._update_movie_sync, movie_id, field, value)

    def _log_event_sync(self, movie_id: int, user_id: int, action_type: str) -> None:
        if action_type not in {"search", "view"}:
            return
        now = _now_iso()
        with self._connect() as db:
            db.execute(
                "INSERT INTO movie_views (movie_id, user_id, action_type, created_at) VALUES (?, ?, ?, ?)",
                (movie_id, user_id, action_type, now),
            )
            col = "search_count" if action_type == "search" else "views_count"
            db.execute(f"UPDATE movies SET {col} = {col} + 1 WHERE id = ?", (movie_id,))
            db.commit()

    async def log_movie_event(self, movie_id: int, user_id: int, action_type: str) -> None:
        await self._run(self._log_event_sync, movie_id, user_id, action_type)

    def _get_stats_sync(self) -> dict[str, Any]:
        with self._connect() as db:
            total_users = int(db.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"])
            premium_users = int(db.execute("SELECT COUNT(*) AS c FROM users WHERE tariff = 'PREMIUM'").fetchone()["c"])
            standard_users = int(db.execute("SELECT COUNT(*) AS c FROM users WHERE tariff != 'PREMIUM'").fetchone()["c"])
            total_movies = int(db.execute("SELECT COUNT(*) AS c FROM movies").fetchone()["c"])

            top_15_balance = [
                dict(r)
                for r in db.execute(
                    "SELECT user_id, username, full_name, balance FROM users ORDER BY balance DESC, user_id ASC LIMIT 15"
                ).fetchall()
            ]
            channels = [dict(r) for r in db.execute("SELECT * FROM channels ORDER BY id ASC").fetchall()]
            admins = [dict(r) for r in db.execute("SELECT * FROM admins ORDER BY user_id ASC").fetchall()]

            return {
                "total_users": total_users,
                "premium_users": premium_users,
                "standard_users": standard_users,
                "total_movies": total_movies,
                "top_15_balance": top_15_balance,
                "channels": channels,
                "admins": admins,
            }

    async def get_full_stats(self) -> dict[str, Any]:
        return await self._run(self._get_stats_sync)
