import sqlite3
from datetime import datetime, timezone, timedelta
from contextlib import contextmanager

DB_PATH = "activity.db"

@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            guild_id INTEGER, user_id INTEGER,
            xp INTEGER DEFAULT 0, messages INTEGER DEFAULT 0,
            voice_seconds INTEGER DEFAULT 0,
            last_xp_at TEXT, last_daily TEXT,
            streak INTEGER DEFAULT 0, last_streak_day TEXT,
            PRIMARY KEY (guild_id, user_id)
        );
        CREATE TABLE IF NOT EXISTS warnings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER, user_id INTEGER, mod_id INTEGER,
            reason TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS config (
            guild_id INTEGER PRIMARY KEY,
            announcement_channel INTEGER,
            inactive_days INTEGER DEFAULT 14,
            auto_kick INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER, message TEXT, sent_at TEXT,
            recipients INTEGER
        );
        """)

def ensure_user(guild_id, user_id):
    with db() as c:
        c.execute("INSERT OR IGNORE INTO users (guild_id, user_id) VALUES (?, ?)",
                  (guild_id, user_id))

def get_user(guild_id, user_id):
    with db() as c:
        return c.execute("SELECT * FROM users WHERE guild_id=? AND user_id=?",
                         (guild_id, user_id)).fetchone()

def add_xp(guild_id, user_id, xp, add_message=False):
    ensure_user(guild_id, user_id)
    now = datetime.now(timezone.utc).isoformat()
    with db() as c:
        c.execute("""UPDATE users SET xp = xp + ?,
                     messages = messages + ?,
                     last_xp_at = ?
                     WHERE guild_id=? AND user_id=?""",
                  (xp, 1 if add_message else 0, now, guild_id, user_id))

def add_voice_time(user_id, seconds):
    with db() as c:
        c.execute("UPDATE users SET voice_seconds = voice_seconds + ? WHERE user_id=?",
                  (seconds, user_id))

def leaderboard_xp(guild_id, limit=10):
    with db() as c:
        return c.execute("""SELECT user_id, xp, messages FROM users
                            WHERE guild_id=? ORDER BY xp DESC LIMIT ?""",
                         (guild_id, limit)).fetchall()

def leaderboard_messages(guild_id, limit=10):
    with db() as c:
        return c.execute("""SELECT user_id, messages, xp FROM users
                            WHERE guild_id=? ORDER BY messages DESC LIMIT ?""",
                         (guild_id, limit)).fetchall()

def leaderboard_voice(guild_id, limit=10):
    with db() as c:
        return c.execute("""SELECT user_id, voice_seconds FROM users
                            WHERE guild_id=? ORDER BY voice_seconds DESC LIMIT ?""",
                         (guild_id, limit)).fetchall()

def user_rank(guild_id, user_id):
    with db() as c:
        row = c.execute("SELECT xp FROM users WHERE guild_id=? AND user_id=?",
                        (guild_id, user_id)).fetchone()
        if not row:
            return None, 0
        rank = c.execute("""SELECT COUNT(*)+1 FROM users
                            WHERE guild_id=? AND xp > ?""",
                         (guild_id, row["xp"])).fetchone()[0]
        return rank, row["xp"]

def claim_daily(guild_id, user_id):
    """Returns (ok, reward, streak)."""
    import random
    today = datetime.now(timezone.utc).date()
    row = get_user(guild_id, user_id)
    if row and row["last_daily"]:
        last = datetime.fromisoformat(row["last_daily"]).date()
        if last == today:
            return False, 0, row["streak"] or 0
        streak = (row["streak"] or 0) + 1 if (today - last).days == 1 else 1
    else:
        streak = 1

    reward = random.randint(
        int(__import__("os").getenv("DAILY_REWARD_MIN", 50)),
        int(__import__("os").getenv("DAILY_REWARD_MAX", 250)),
    )
    ensure_user(guild_id, user_id)
    with db() as c:
        c.execute("""UPDATE users SET xp = xp + ?, last_daily=?,
                     streak=?, last_streak_day=? WHERE guild_id=? AND user_id=?""",
                  (reward, datetime.now(timezone.utc).isoformat(), streak,
                   today.isoformat(), guild_id, user_id))
    return True, reward, streak

def add_warning(guild_id, user_id, mod_id, reason):
    with db() as c:
        c.execute("""INSERT INTO warnings (guild_id, user_id, mod_id, reason, created_at)
                     VALUES (?, ?, ?, ?, ?)""",
                  (guild_id, user_id, mod_id, reason,
                   datetime.now(timezone.utc).isoformat()))

def get_warnings(guild_id, user_id=None):
    with db() as c:
        if user_id:
            return c.execute("""SELECT * FROM warnings WHERE guild_id=? AND user_id=?
                                ORDER BY id DESC""", (guild_id, user_id)).fetchall()
        return c.execute("SELECT * FROM warnings WHERE guild_id=? ORDER BY id DESC",
                         (guild_id,)).fetchall()

def clear_warnings(guild_id, user_id):
    with db() as c:
        cur = c.execute("DELETE FROM warnings WHERE guild_id=? AND user_id=?",
                        (guild_id, user_id))
        return cur.rowcount

def get_config(guild_id):
    with db() as c:
        row = c.execute("SELECT * FROM config WHERE guild_id=?", (guild_id,)).fetchone()
        if not row:
            c.execute("INSERT INTO config (guild_id) VALUES (?)", (guild_id,))
            row = c.execute("SELECT * FROM config WHERE guild_id=?", (guild_id,)).fetchone()
        return row

def set_config(guild_id, **kwargs):
    get_config(guild_id)
    if not kwargs:
        return
    cols = ", ".join(f"{k}=?" for k in kwargs)
    vals = list(kwargs.values()) + [guild_id]
    with db() as c:
        c.execute(f"UPDATE config SET {cols} WHERE guild_id=?", vals)

def inactive_users(guild_id, days):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with db() as c:
        return c.execute("""SELECT user_id, messages, xp, last_xp_at FROM users
                            WHERE guild_id=? AND (last_xp_at IS NULL OR last_xp_at < ?)""",
                         (guild_id, cutoff)).fetchall()

def reset_user(guild_id, user_id):
    with db() as c:
        c.execute("""UPDATE users SET xp=0, messages=0, voice_seconds=0
                     WHERE guild_id=? AND user_id=?""", (guild_id, user_id))

def log_announcement(guild_id, message, recipients):
    with db() as c:
        c.execute("""INSERT INTO announcements (guild_id, message, sent_at, recipients)
                     VALUES (?, ?, ?, ?)""",
                  (guild_id, message, datetime.now(timezone.utc).isoformat(), recipients))
