import aiosqlite
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "bot.db")

async def init_db():
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        await db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=NORMAL;
            CREATE TABLE IF NOT EXISTS levels (
                guild_id INTEGER,
                user_id INTEGER,
                xp INTEGER DEFAULT 0,
                level INTEGER DEFAULT 0,
                messages INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS warns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                user_id INTEGER,
                mod_id INTEGER,
                reason TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS giveaways (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                channel_id INTEGER,
                message_id INTEGER,
                host_id INTEGER,
                prize TEXT,
                winners INTEGER DEFAULT 1,
                end_time DATETIME,
                start_time DATETIME,
                required_role INTEGER DEFAULT NULL,
                required_messages INTEGER DEFAULT 0,
                required_invites INTEGER DEFAULT 0,
                ended INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS giveaway_entries (
                giveaway_id INTEGER,
                user_id INTEGER,
                PRIMARY KEY (giveaway_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS guild_config (
                guild_id INTEGER PRIMARY KEY,
                welcome_channel INTEGER DEFAULT NULL,
                log_channel INTEGER DEFAULT NULL,
                mod_log_channel INTEGER DEFAULT NULL,
                antibot_channel INTEGER DEFAULT NULL,
                ticket_channel INTEGER DEFAULT NULL,
                ticket_category INTEGER DEFAULT NULL,
                shop_role INTEGER DEFAULT NULL,
                tryout_role INTEGER DEFAULT NULL,
                level_roles TEXT DEFAULT '{}',
                pickrole_channel INTEGER DEFAULT NULL,
                warn_ban_count INTEGER DEFAULT 10,
                vip_xp_multiplier REAL DEFAULT 2.0,
                vip_role INTEGER DEFAULT NULL
            );

            CREATE TABLE IF NOT EXISTS invites (
                guild_id INTEGER,
                invite_code TEXT,
                inviter_id INTEGER,
                uses INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, invite_code)
            );

            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                channel_id INTEGER,
                user_id INTEGER,
                ticket_type TEXT,
                opened_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                closed INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS invite_joins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                member_id INTEGER,
                inviter_id INTEGER,
                invite_code TEXT,
                joined_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                left_at DATETIME DEFAULT NULL
            );

            CREATE TABLE IF NOT EXISTS verify_tracking (
                guild_id INTEGER,
                user_id INTEGER,
                member_role_given_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                warned_at DATETIME DEFAULT NULL,
                PRIMARY KEY (guild_id, user_id)
            );
        """)
        await db.commit()

        # Migration: thêm cột mới nếu DB cũ chưa có
        for col, definition in [
            ("start_time", "DATETIME"),
            ("required_invites", "INTEGER DEFAULT 0"),
            ("verify_member_role", "INTEGER DEFAULT NULL"),
            ("verify_verified_role", "INTEGER DEFAULT NULL"),
            ("verify_urgent_role", "INTEGER DEFAULT NULL"),
            ("verify_channel", "INTEGER DEFAULT NULL"),
            ("verify_urgent_channel", "INTEGER DEFAULT NULL"),
            ("verify_message_id", "INTEGER DEFAULT NULL"),
            ("verify_urgent_message_id", "INTEGER DEFAULT NULL"),
        ]:
            try:
                if col in ("start_time", "required_invites"):
                    await db.execute(f"ALTER TABLE giveaways ADD COLUMN {col} {definition}")
                else:
                    await db.execute(f"ALTER TABLE guild_config ADD COLUMN {col} {definition}")
            except Exception:
                pass  # Cột đã tồn tại
        await db.commit()

async def get_config(guild_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM guild_config WHERE guild_id = ?", (guild_id,)) as cur:
            row = await cur.fetchone()
            if row:
                return dict(row)
            await db.execute("INSERT OR IGNORE INTO guild_config (guild_id) VALUES (?)", (guild_id,))
            await db.commit()
            async with db.execute("SELECT * FROM guild_config WHERE guild_id = ?", (guild_id,)) as cur2:
                return dict(await cur2.fetchone())

async def set_config(guild_id: int, key: str, value):
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        await db.execute(f"INSERT OR IGNORE INTO guild_config (guild_id) VALUES (?)", (guild_id,))
        await db.execute(f"UPDATE guild_config SET {key} = ? WHERE guild_id = ?", (value, guild_id))
        await db.commit()

async def get_xp(guild_id: int, user_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM levels WHERE guild_id=? AND user_id=?", (guild_id, user_id)) as cur:
            row = await cur.fetchone()
            if row:
                return dict(row)
            return {"guild_id": guild_id, "user_id": user_id, "xp": 0, "level": 0, "messages": 0}

async def add_xp(guild_id: int, user_id: int, amount: int) -> dict:
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        await db.execute(
            "INSERT OR IGNORE INTO levels (guild_id, user_id) VALUES (?,?)", (guild_id, user_id))
        await db.execute(
            "UPDATE levels SET xp=xp+?, messages=messages+1 WHERE guild_id=? AND user_id=?",
            (amount, guild_id, user_id))
        await db.commit()
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM levels WHERE guild_id=? AND user_id=?", (guild_id, user_id)) as cur:
            return dict(await cur.fetchone())

async def set_level(guild_id: int, user_id: int, level: int, xp: int):
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        await db.execute(
            "UPDATE levels SET level=?, xp=? WHERE guild_id=? AND user_id=?",
            (level, xp, guild_id, user_id))
        await db.commit()

async def get_leaderboard(guild_id: int, limit: int = 10):
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM levels WHERE guild_id=? ORDER BY level DESC, xp DESC LIMIT ?",
            (guild_id, limit)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]

async def add_warn(guild_id: int, user_id: int, mod_id: int, reason: str) -> int:
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        await db.execute(
            "INSERT INTO warns (guild_id, user_id, mod_id, reason) VALUES (?,?,?,?)",
            (guild_id, user_id, mod_id, reason))
        await db.commit()
        async with db.execute(
            "SELECT COUNT(*) FROM warns WHERE guild_id=? AND user_id=?", (guild_id, user_id)
        ) as cur:
            row = await cur.fetchone()
            return row[0]

async def get_warns(guild_id: int, user_id: int):
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM warns WHERE guild_id=? AND user_id=? ORDER BY timestamp DESC",
            (guild_id, user_id)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]

async def clear_warns(guild_id: int, user_id: int):
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        await db.execute("DELETE FROM warns WHERE guild_id=? AND user_id=?", (guild_id, user_id))
        await db.commit()

async def set_xp_absolute(guild_id: int, user_id: int, xp: int) -> dict:
    """Đặt XP tuyệt đối và tính lại level tương ứng."""
    level = 0
    remaining = xp
    while remaining >= (level + 1) * 200:
        remaining -= (level + 1) * 200
        level += 1
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        await db.execute(
            "INSERT OR IGNORE INTO levels (guild_id, user_id) VALUES (?,?)", (guild_id, user_id))
        await db.execute(
            "UPDATE levels SET xp=?, level=? WHERE guild_id=? AND user_id=?",
            (remaining, level, guild_id, user_id))
        await db.commit()
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM levels WHERE guild_id=? AND user_id=?", (guild_id, user_id)) as cur:
            return dict(await cur.fetchone())
