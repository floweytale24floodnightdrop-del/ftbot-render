# ============================================
# Файл: database.py
# ============================================

import sqlite3
import logging
from datetime import datetime, timedelta

conn = sqlite3.connect('ft24gram.db', check_same_thread=False)
cursor = conn.cursor()

cursor.execute('''CREATE TABLE IF NOT EXISTS user_requests
                  (user_id INTEGER PRIMARY KEY, last_time TEXT)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS message_links
                  (group_msg_id INTEGER PRIMARY KEY, user_id INTEGER, created_at TEXT)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS user_state
                  (user_id INTEGER PRIMARY KEY, admin_tag TEXT, paused INTEGER DEFAULT 0,
                   first_msg_sent INTEGER DEFAULT 0, resumed INTEGER DEFAULT 0,
                   mode TEXT DEFAULT NULL)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS bans
                  (user_id INTEGER PRIMARY KEY, until TEXT, permanent INTEGER DEFAULT 0)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS all_users
                  (user_id INTEGER PRIMARY KEY)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS msg_stats
                  (user_id INTEGER PRIMARY KEY,
                   admin_tag TEXT,
                   msg_count INTEGER DEFAULT 0,
                   last_time TEXT)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS reaction_links
                  (user_chat_id INTEGER, user_msg_id INTEGER,
                   group_chat_id INTEGER, group_msg_id INTEGER,
                   created_at TEXT,
                   PRIMARY KEY (user_chat_id, user_msg_id))''')
cursor.execute('''CREATE TABLE IF NOT EXISTS unban_notices
                  (user_id INTEGER PRIMARY KEY, reason TEXT)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS report_topics
                  (name TEXT PRIMARY KEY, thread_id INTEGER)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS admin_stats
                  (admin_tag TEXT PRIMARY KEY,
                   total_msgs INTEGER DEFAULT 0,
                   new_pz INTEGER DEFAULT 0,
                   chosen INTEGER DEFAULT 0)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS pinned_info
                  (chat_id INTEGER PRIMARY KEY, message_id INTEGER)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS report_admin_msgs
                  (admin_tag TEXT, message_id INTEGER,
                   PRIMARY KEY (admin_tag, message_id))''')
cursor.execute('''CREATE TABLE IF NOT EXISTS bot_notices
                  (message_id INTEGER PRIMARY KEY, chat_id INTEGER, created_at TEXT)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS global_settings
                  (key TEXT PRIMARY KEY, value TEXT)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS admin_activity
                  (id INTEGER PRIMARY KEY AUTOINCREMENT,
                   admin_id INTEGER, user_id INTEGER,
                   direction TEXT, created_at TEXT)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS admin_streak
                  (admin_id INTEGER PRIMARY KEY, streak INTEGER DEFAULT 0,
                   last_day TEXT)''')
conn.commit()

def _ensure_column(table: str, column: str, coltype: str):
    cursor.execute(f"PRAGMA table_info({table})")
    cols = [row[1] for row in cursor.fetchall()]
    if column not in cols:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {coltype}")
        conn.commit()

_ensure_column("user_state", "admin_tag", "TEXT")
_ensure_column("user_state", "paused", "INTEGER DEFAULT 0")
_ensure_column("user_state", "first_msg_sent", "INTEGER DEFAULT 0")
_ensure_column("user_state", "resumed", "INTEGER DEFAULT 0")
_ensure_column("user_state", "mode", "TEXT DEFAULT NULL")
_ensure_column("user_state", "private", "INTEGER DEFAULT 0")
_ensure_column("user_state", "private_admin_id", "INTEGER DEFAULT NULL")
_ensure_column("msg_stats", "admin_tag", "TEXT")
_ensure_column("msg_stats", "last_time", "TEXT")
_ensure_column("message_links", "created_at", "TEXT")
_ensure_column("reaction_links", "created_at", "TEXT")

# ============ БАЗОВЫЕ ============
def save_request_time(user_id: int):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("INSERT OR REPLACE INTO user_requests VALUES (?, ?)", (user_id, now))
    conn.commit()

def save_link(group_msg_id: int, user_id: int):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute(
            "INSERT OR REPLACE INTO message_links (group_msg_id, user_id, created_at) "
            "VALUES (?, ?, ?)",
            (group_msg_id, user_id, now)
        )
        conn.commit()
        logging.info(f"[save_link] OK group_msg_id={group_msg_id} -> user_id={user_id}")
    except Exception as e:
        logging.error(f"[save_link] FAIL group_msg_id={group_msg_id} user_id={user_id}: {e}")

def get_user_by_group_msg(group_msg_id: int):
    cursor.execute("SELECT user_id FROM message_links WHERE group_msg_id = ?", (group_msg_id,))
    row = cursor.fetchone()
    result = row[0] if row else None
    logging.info(f"[get_user_by_group_msg] group_msg_id={group_msg_id} -> {result}")
    return result

def register_user(user_id: int):
    from config_reader import is_admin
    if is_admin(user_id):
        return
    cursor.execute("INSERT OR IGNORE INTO all_users (user_id) VALUES (?)", (user_id,))
    conn.commit()

def get_all_users() -> list:
    cursor.execute("SELECT user_id FROM all_users")
    return [r[0] for r in cursor.fetchall()]

# ============ BOT NOTICES ============
def save_bot_notice(message_id: int, chat_id: int):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("INSERT OR REPLACE INTO bot_notices VALUES (?, ?, ?)",
                   (message_id, chat_id, now))
    conn.commit()

def is_bot_notice(message_id: int) -> bool:
    cursor.execute("SELECT 1 FROM bot_notices WHERE message_id = ?", (message_id,))
    return cursor.fetchone() is not None

# ============ ГЛОБАЛЬНЫЕ НАСТРОЙКИ (приватность) ============
def get_global(key: str, default: str = None):
    cursor.execute("SELECT value FROM global_settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    return row[0] if row else default

def set_global(key: str, value: str):
    cursor.execute("INSERT OR REPLACE INTO global_settings VALUES (?, ?)", (key, value))
    conn.commit()

def is_global_private() -> bool:
    return get_global("global_private", "0") == "1"

def set_global_private(value: bool):
    set_global("global_private", "1" if value else "0")

# ============ АДМИН ПЗ ============
def set_user_admin_tag(user_id: int, admin_tag: str):
    cursor.execute("SELECT admin_tag FROM user_state WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    current = row[0] if row else None
    if current == admin_tag:
        return
    cursor.execute(
        "INSERT OR REPLACE INTO user_state (user_id, admin_tag, paused, first_msg_sent, resumed, mode, private, private_admin_id) "
        "VALUES (?, ?, 0, 0, 0, NULL, 0, NULL)",
        (user_id, admin_tag)
    )
    conn.commit()

def get_user_admin_tag(user_id: int):
    cursor.execute("SELECT admin_tag FROM user_state WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    return row[0] if row else None

def is_user_private(user_id: int) -> bool:
    if is_global_private():
        return True
    cursor.execute("SELECT private FROM user_state WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    return bool(row[0]) if row else False

def set_user_private(user_id: int, private: bool, admin_id: int = None):
    cursor.execute(
        "UPDATE user_state SET private = ?, private_admin_id = ? WHERE user_id = ?",
        (1 if private else 0, admin_id, user_id)
    )
    conn.commit()

def get_private_admin_id(user_id: int):
    cursor.execute("SELECT private_admin_id FROM user_state WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    return row[0] if row else None

def set_paused(user_id: int, paused: int):
    cursor.execute("UPDATE user_state SET paused = ? WHERE user_id = ?", (paused, user_id))
    conn.commit()

def is_paused(user_id: int) -> bool:
    cursor.execute("SELECT paused FROM user_state WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    return bool(row[0]) if row else False

def reset_user(user_id: int):
    cursor.execute("DELETE FROM user_state WHERE user_id = ?", (user_id,))
    cursor.execute("DELETE FROM message_links WHERE user_id = ?", (user_id,))
    cursor.execute("DELETE FROM reaction_links WHERE user_chat_id = ?", (user_id,))
    conn.commit()

def is_first_msg(user_id: int) -> bool:
    cursor.execute("SELECT first_msg_sent FROM user_state WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    return not row or not row[0]

def mark_first_msg_sent(user_id: int):
    cursor.execute("UPDATE user_state SET first_msg_sent = 1 WHERE user_id = ?", (user_id,))
    conn.commit()

def is_resumed(user_id: int) -> bool:
    cursor.execute("SELECT resumed FROM user_state WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    return bool(row[0]) if row else False

def mark_resumed(user_id: int, value: int):
    cursor.execute("UPDATE user_state SET resumed = ? WHERE user_id = ?", (value, user_id))
    conn.commit()

def set_mode(user_id: int, mode: str):
    cursor.execute("INSERT OR IGNORE INTO user_state (user_id) VALUES (?)", (user_id,))
    cursor.execute("UPDATE user_state SET mode = ? WHERE user_id = ?", (mode, user_id))
    conn.commit()

def get_mode(user_id: int):
    cursor.execute("SELECT mode FROM user_state WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    return row[0] if row else None

def clear_mode(user_id: int):
    cursor.execute("UPDATE user_state SET mode = NULL WHERE user_id = ?", (user_id,))
    conn.commit()

# ============ БАНЫ ============
def ban_user(user_id: int, days: int = None, permanent: bool = False):
    if permanent:
        cursor.execute("INSERT OR REPLACE INTO bans VALUES (?, NULL, 1)", (user_id,))
    elif days is not None:
        until = (datetime.now().timestamp() + days * 86400)
        cursor.execute("INSERT OR REPLACE INTO bans VALUES (?, ?, 0)",
                       (user_id, datetime.fromtimestamp(until).strftime("%Y-%m-%d %H:%M:%S")))
    cursor.execute("DELETE FROM unban_notices WHERE user_id = ?", (user_id,))
    conn.commit()

def unban_user(user_id: int, reason: str = "manual"):
    cursor.execute("DELETE FROM bans WHERE user_id = ?", (user_id,))
    if reason:
        cursor.execute("INSERT OR REPLACE INTO unban_notices VALUES (?, ?)", (user_id, reason))
    conn.commit()

def get_ban(user_id: int):
    cursor.execute("SELECT until, permanent FROM bans WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        return None
    until_str, permanent = row
    if permanent:
        return (None, 1)
    until_dt = datetime.strptime(until_str, "%Y-%m-%d %H:%M:%S")
    if until_dt <= datetime.now():
        unban_user(user_id, reason="expired")
        return None
    return (until_str, 0)

def was_banned(user_id: int) -> bool:
    cursor.execute("SELECT 1 FROM bans WHERE user_id = ?", (user_id,))
    return cursor.fetchone() is not None

def get_unban_notice(user_id: int):
    cursor.execute("SELECT reason FROM unban_notices WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        return None
    cursor.execute("DELETE FROM unban_notices WHERE user_id = ?", (user_id,))
    conn.commit()
    return row[0]

def is_banned(user_id: int) -> bool:
    return get_ban(user_id) is not None

def ban_remaining_text(user_id: int) -> str:
    b = get_ban(user_id)
    if not b:
        return ""
    until_str, permanent = b
    if permanent:
        return "навсегда"
    until_dt = datetime.strptime(until_str, "%Y-%m-%d %H:%M:%S")
    delta = until_dt - datetime.now()
    total_sec = int(delta.total_seconds())
    if total_sec <= 0:
        return "0 минут"
    days = total_sec // 86400
    if days >= 1:
        return f"{days} дн."
    hours = total_sec // 3600
    if hours >= 1:
        return f"{hours} ч."
    minutes = max(1, total_sec // 60)
    return f"{minutes} мин."

# ============ СТАТИСТИКА ПЗ ============
def inc_msg_count(user_id: int, admin_tag: str):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("SELECT msg_count FROM msg_stats WHERE user_id=?", (user_id,))
    row = cursor.fetchone()
    if row:
        cursor.execute(
            "UPDATE msg_stats SET admin_tag=?, msg_count=msg_count+1, last_time=? WHERE user_id=?",
            (admin_tag, now, user_id)
        )
    else:
        cursor.execute(
            "INSERT INTO msg_stats (user_id, admin_tag, msg_count, last_time) VALUES (?, ?, 1, ?)",
            (user_id, admin_tag, now)
        )
    conn.commit()

def get_stats():
    cursor.execute("SELECT COUNT(*) FROM all_users")
    total = cursor.fetchone()[0]

    cursor.execute("SELECT user_id FROM bans")
    for (uid,) in cursor.fetchall():
        get_ban(uid)

    cursor.execute("SELECT COUNT(*) FROM bans")
    banned = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM user_state WHERE paused=1")
    paused = cursor.fetchone()[0]

    active = total - banned - paused
    if active < 0:
        active = 0

    cursor.execute("""SELECT admin_tag, COUNT(*) c FROM user_state
                      WHERE admin_tag IS NOT NULL
                      GROUP BY admin_tag ORDER BY c DESC LIMIT 1""")
    top_admin = cursor.fetchone()

    cursor.execute("""SELECT user_id, admin_tag, msg_count FROM msg_stats
                      ORDER BY msg_count DESC LIMIT 10""")
    top_users = cursor.fetchall()

    return {
        "total": total, "banned": banned, "paused": paused,
        "active": active, "top_admin": top_admin, "top_users": top_users,
    }

def total_messages() -> int:
    cursor.execute("SELECT SUM(msg_count) FROM msg_stats")
    return cursor.fetchone()[0] or 0

def top_week_active_user():
    cursor.execute("""
        SELECT user_id, admin_tag, msg_count, last_time
        FROM msg_stats
        WHERE last_time IS NOT NULL
          AND datetime(last_time) >= datetime('now', '-7 days')
        ORDER BY msg_count DESC
        LIMIT 1
    """)
    return cursor.fetchone()

def users_without_answer(hours: int = 3) -> int:
    cursor.execute("""
        SELECT COUNT(*) FROM user_requests ur
        LEFT JOIN user_state us ON us.user_id = ur.user_id
        WHERE datetime(ur.last_time) < datetime('now', ?)
          AND (us.paused IS NULL OR us.paused = 0)
          AND ur.user_id NOT IN (SELECT user_id FROM bans)
    """, (f"-{hours} hours",))
    return cursor.fetchone()[0] or 0

# ============ СТАТИСТИКА АДМИНОВ ============
def inc_admin_total(admin_tag: str):
    cursor.execute("INSERT OR IGNORE INTO admin_stats (admin_tag) VALUES (?)", (admin_tag,))
    cursor.execute("UPDATE admin_stats SET total_msgs = total_msgs + 1 WHERE admin_tag = ?", (admin_tag,))
    conn.commit()

def inc_admin_new_pz(admin_tag: str):
    cursor.execute("INSERT OR IGNORE INTO admin_stats (admin_tag) VALUES (?)", (admin_tag,))
    cursor.execute("UPDATE admin_stats SET new_pz = new_pz + 1 WHERE admin_tag = ?", (admin_tag,))
    conn.commit()

def inc_admin_chosen(admin_tag: str):
    cursor.execute("INSERT OR IGNORE INTO admin_stats (admin_tag) VALUES (?)", (admin_tag,))
    cursor.execute("UPDATE admin_stats SET chosen = chosen + 1 WHERE admin_tag = ?", (admin_tag,))
    conn.commit()

def get_admin_stats_row(admin_tag: str):
    cursor.execute("SELECT total_msgs, new_pz, chosen FROM admin_stats WHERE admin_tag = ?", (admin_tag,))
    row = cursor.fetchone()
    return row if row else (0, 0, 0)

def get_admin_pz_msg_count(admin_tag: str) -> int:
    cursor.execute("SELECT SUM(msg_count) FROM msg_stats WHERE admin_tag = ?", (admin_tag,))
    return cursor.fetchone()[0] or 0

def get_admin_unique_pz(admin_tag: str) -> int:
    cursor.execute("SELECT COUNT(*) FROM user_state WHERE admin_tag = ?", (admin_tag,))
    return cursor.fetchone()[0]

def get_admin_stats_aggregated(tags: list) -> dict:
    if not tags:
        return {"total_msgs": 0, "new_pz": 0, "chosen": 0,
                "pz_msgs": 0, "unique_pz": 0}
    placeholders = ",".join("?" for _ in tags)
    cursor.execute(
        f"SELECT COALESCE(SUM(total_msgs),0), COALESCE(SUM(new_pz),0), "
        f"COALESCE(SUM(chosen),0) FROM admin_stats WHERE admin_tag IN ({placeholders})",
        tags
    )
    total_msgs, new_pz, chosen = cursor.fetchone()
    cursor.execute(
        f"SELECT COALESCE(SUM(msg_count),0) FROM msg_stats WHERE admin_tag IN ({placeholders})",
        tags
    )
    pz_msgs = cursor.fetchone()[0] or 0
    cursor.execute(
        f"SELECT COUNT(*) FROM user_state WHERE admin_tag IN ({placeholders})",
        tags
    )
    unique_pz = cursor.fetchone()[0] or 0
    return {
        "total_msgs": total_msgs or 0,
        "new_pz": new_pz or 0,
        "chosen": chosen or 0,
        "pz_msgs": pz_msgs or 0,
        "unique_pz": unique_pz or 0,
    }

# ============ АКТИВНОСТЬ АДМИНОВ (для /норма) ============
def log_admin_activity(admin_id: int, user_id: int, direction: str):
    """direction: 'to_pz' (админ -> ПЗ) или 'from_pz' (ПЗ -> админ)."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        "INSERT INTO admin_activity (admin_id, user_id, direction, created_at) "
        "VALUES (?, ?, ?, ?)",
        (admin_id, user_id, direction, now)
    )
    conn.commit()

def get_admin_week_msgs(admin_id: int) -> int:
    """Сообщений от админа ПЗ за текущую неделю (с пн 00:00 МСК)."""
    now = datetime.now()
    days_since_monday = now.weekday()
    monday = now - timedelta(days=days_since_monday)
    monday = monday.replace(hour=0, minute=0, second=0, microsecond=0)
    monday_str = monday.strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        "SELECT COUNT(*) FROM admin_activity WHERE admin_id = ? AND direction = 'to_pz' "
        "AND created_at >= ?",
        (admin_id, monday_str)
    )
    return cursor.fetchone()[0] or 0

def get_admin_week_unique_pz(admin_id: int, min_msgs: int = 5) -> int:
    """Уникальных ПЗ, с которыми админ обменялся > min_msgs сообщений (в обе стороны)."""
    now = datetime.now()
    monday = now - timedelta(days=now.weekday())
    monday = monday.replace(hour=0, minute=0, second=0, microsecond=0)
    monday_str = monday.strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        "SELECT user_id, COUNT(*) c FROM admin_activity "
        "WHERE admin_id = ? AND created_at >= ? GROUP BY user_id HAVING c > ?",
        (admin_id, monday_str, min_msgs)
    )
    return len(cursor.fetchall())

def get_admin_last_activity(admin_id: int):
    cursor.execute(
        "SELECT created_at FROM admin_activity WHERE admin_id = ? "
        "AND direction = 'to_pz' ORDER BY created_at DESC LIMIT 1",
        (admin_id,)
    )
    row = cursor.fetchone()
    return row[0] if row else None

def get_admin_weekly_goal_day(admin_id: int, norm: int):
    """
    Возвращает (day_number, achieved) — в какой день недели (0=пн) админ достиг нормы.
    day_number — полных дней от пн до момента достижения.
    Если не достиг — (None, False).
    """
    now = datetime.now()
    monday = now - timedelta(days=now.weekday())
    monday = monday.replace(hour=0, minute=0, second=0, microsecond=0)
    monday_str = monday.strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        "SELECT created_at FROM admin_activity WHERE admin_id = ? AND direction = 'to_pz' "
        "AND created_at >= ? ORDER BY created_at ASC",
        (admin_id, monday_str)
    )
    rows = cursor.fetchall()
    if len(rows) < norm:
        return (None, False)
    # norm-е сообщение
    target_time = rows[norm - 1][0]
    target_dt = datetime.strptime(target_time, "%Y-%m-%d %H:%M:%S")
    day_number = (target_dt - monday).days
    return (day_number, True)

def get_admin_days_until_monday() -> int:
    """Сколько полных дней до следующего пн 00:00."""
    now = datetime.now()
    days_since_monday = now.weekday()
    days_until = 7 - days_since_monday
    next_monday = (now + timedelta(days=days_until)).replace(hour=0, minute=0, second=0, microsecond=0)
    delta = next_monday - now
    return max(0, delta.days)

# ============ STREAK ============
def get_admin_streak(admin_id: int) -> int:
    cursor.execute("SELECT streak FROM admin_streak WHERE admin_id = ?", (admin_id,))
    row = cursor.fetchone()
    return row[0] if row else 0

def set_admin_streak(admin_id: int, streak: int):
    cursor.execute(
        "INSERT OR REPLACE INTO admin_streak (admin_id, streak) VALUES (?, ?)",
        (admin_id, streak)
    )
    conn.commit()

def check_and_update_streak(admin_id: int, norm_per_day: float):
    """
    Проверяет, набрал ли админ дневную норму за сегодня (0:00-0:00 МСК).
    Если да — streak+1 (если вчера был streak), иначе streak=0.
    Возвращает текущий streak.
    """
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")

    cursor.execute("SELECT streak, last_day FROM admin_streak WHERE admin_id = ?", (admin_id,))
    row = cursor.fetchone()
    streak = row[0] if row else 0
    last_day = row[1] if row else None

    # посчитаем сообщения за сегодня (0:00-0:00)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:%S")
    tomorrow_start = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        "SELECT COUNT(*) FROM admin_activity WHERE admin_id = ? AND direction = 'to_pz' "
        "AND created_at >= ? AND created_at < ?",
        (admin_id, today_start, tomorrow_start)
    )
    today_count = cursor.fetchone()[0] or 0

    if today_count >= norm_per_day:
        if last_day == yesterday:
            new_streak = streak + 1
        elif last_day == today:
            new_streak = streak
        else:
            new_streak = 1
        cursor.execute(
            "INSERT OR REPLACE INTO admin_streak (admin_id, streak, last_day) VALUES (?, ?, ?)",
            (admin_id, new_streak, today)
        )
        conn.commit()
        return new_streak
    else:
        # день не набран — streak сбрасывается, но только если last_day не сегодня
        if last_day != today:
            cursor.execute(
                "INSERT OR REPLACE INTO admin_streak (admin_id, streak, last_day) VALUES (?, 0, ?)",
                (admin_id, today)
            )
            conn.commit()
        return 0

def get_streak_emoji(streak: int) -> str:
    if streak == 0:
        return "🧊"
    if streak < 3:
        return "🧊"
    if streak < 5:
        return "❄️"
    if streak < 7:
        return "💧"
    # 7 и больше
    base = 7
    if streak < 14:
        return "✨"
    if streak < 21:
        return "🕯️"
    if streak < 28:
        return "🔥"
    if streak < 35:
        return "⚡"
    if streak < 42:
        return "🐦‍🔥"
    if streak < 49:
        return "💫"
    if streak < 56:
        return "⭐️"
    if streak < 63:
        return "🌟"
    if streak < 70:
        return "👑"
    if streak < 77:
        return "💎"
    return "💀"

# ============ СВЯЗИ ДЛЯ РЕАКЦИЙ ============
def save_reaction_link(user_chat_id: int, user_msg_id: int,
                       group_chat_id: int, group_msg_id: int):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute(
            "INSERT OR REPLACE INTO reaction_links "
            "(user_chat_id, user_msg_id, group_chat_id, group_msg_id, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_chat_id, user_msg_id, group_chat_id, group_msg_id, now)
        )
        conn.commit()
        logging.info(
            f"[save_reaction_link] OK user={user_chat_id}/{user_msg_id} -> "
            f"group={group_chat_id}/{group_msg_id}"
        )
    except Exception as e:
        logging.error(f"[save_reaction_link] FAIL: {e}")

def get_group_by_user_msg(user_chat_id: int, user_msg_id: int):
    cursor.execute("SELECT group_chat_id, group_msg_id FROM reaction_links "
                   "WHERE user_chat_id=? AND user_msg_id=?",
                   (user_chat_id, user_msg_id))
    return cursor.fetchone()

def get_user_by_group_msg_exact(group_chat_id: int, group_msg_id: int):
    cursor.execute("SELECT user_chat_id, user_msg_id FROM reaction_links "
                   "WHERE group_chat_id=? AND group_msg_id=?",
                   (group_chat_id, group_msg_id))
    return cursor.fetchone()

# ============ ТЕМЫ В ГРУППЕ-ОТЧЁТЕ ============
def save_report_topic(name: str, thread_id: int):
    cursor.execute("INSERT OR REPLACE INTO report_topics VALUES (?, ?)", (name, thread_id))
    conn.commit()

def get_report_topic(name: str):
    cursor.execute("SELECT thread_id FROM report_topics WHERE name = ?", (name,))
    row = cursor.fetchone()
    return row[0] if row else None

# ============ ЗАКРЕП С КОМАНДАМИ ============
def get_pinned(chat_id: int):
    cursor.execute("SELECT message_id FROM pinned_info WHERE chat_id = ?", (chat_id,))
    row = cursor.fetchone()
    return row[0] if row else None

def save_pinned(chat_id: int, message_id: int):
    cursor.execute("INSERT OR REPLACE INTO pinned_info VALUES (?, ?)", (chat_id, message_id))
    conn.commit()

def clear_pinned(chat_id: int):
    cursor.execute("DELETE FROM pinned_info WHERE chat_id = ?", (chat_id,))
    conn.commit()

# ============ СООБЩЕНИЯ В ТЕМЕ «АДМИНЫ» ============
def save_report_admin_msg(admin_tag: str, message_id: int):
    cursor.execute("INSERT OR REPLACE INTO report_admin_msgs VALUES (?, ?)", (admin_tag, message_id))
    conn.commit()

def get_report_admin_msgs(admin_tag: str) -> list:
    cursor.execute("SELECT message_id FROM report_admin_msgs WHERE admin_tag = ?", (admin_tag,))
    return [r[0] for r in cursor.fetchall()]

def clear_report_admin_msgs(admin_tag: str):
    cursor.execute("DELETE FROM report_admin_msgs WHERE admin_tag = ?", (admin_tag,))
    conn.commit()

def get_all_report_admin_msgs() -> list:
    cursor.execute("SELECT message_id FROM report_admin_msgs")
    return [r[0] for r in cursor.fetchall()]

def clear_all_report_admin_msgs():
    cursor.execute("DELETE FROM report_admin_msgs")
    conn.commit()

# ============ АВТООЧИСТКА БД ============
def cleanup_old_links(days: int = 30):
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute("DELETE FROM message_links WHERE created_at < ? OR created_at IS NULL", (cutoff,))
        m1 = cursor.rowcount
        cursor.execute("DELETE FROM reaction_links WHERE created_at < ? OR created_at IS NULL", (cutoff,))
        m2 = cursor.rowcount
        cursor.execute("DELETE FROM bot_notices WHERE created_at < ?", (cutoff,))
        m3 = cursor.rowcount
        conn.commit()
        if m1 or m2 or m3:
            logging.info(f"[cleanup] message_links: -{m1}, reaction_links: -{m2}, bot_notices: -{m3}")
    except Exception as e:
        logging.error(f"[cleanup_old_links] {e}")

def cleanup_old_requests(days: int = 90):
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute("DELETE FROM user_requests WHERE last_time < ?", (cutoff,))
        n = cursor.rowcount
        conn.commit()
        if n:
            logging.info(f"[cleanup] user_requests: -{n}")
    except Exception as e:
        logging.error(f"[cleanup_old_requests] {e}")

def cleanup_old_activity(days: int = 90):
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute("DELETE FROM admin_activity WHERE created_at < ?", (cutoff,))
        n = cursor.rowcount
        conn.commit()
        if n:
            logging.info(f"[cleanup] admin_activity: -{n}")
    except Exception as e:
        logging.error(f"[cleanup_old_activity] {e}")

def vacuum_db():
    try:
        conn.execute("VACUUM")
        logging.info("[cleanup] VACUUM выполнен")
    except Exception as e:
        logging.error(f"[vacuum_db] {e}")