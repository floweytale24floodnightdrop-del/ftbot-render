# ============================================
# Файл: report.py
# ============================================

import logging
import html
from aiogram import Bot
from aiogram.types import Message
from config_reader import load_settings, load_admins, admin_mention
from database import (
    save_report_topic, get_report_topic, get_user_admin_tag,
    get_ban, get_admin_stats_row, get_admin_pz_msg_count,
    get_admin_unique_pz, save_report_admin_msg,
    get_report_admin_msgs, clear_report_admin_msgs,
    get_all_report_admin_msgs, clear_all_report_admin_msgs,
    get_admin_stats_aggregated,
)

TOPICS = ("Сообщения", "Инфо пз", "Подробности", "Админы")


def _check_report_config():
    s = load_settings()
    report_id = s.get("GROUP_REPORT")
    if not report_id:
        logging.warning("[report] GROUP_REPORT не задан")
        return (None, False)
    return (report_id, True)


async def ensure_report_topics(bot: Bot):
    report_id, ok = _check_report_config()
    if not ok:
        return
    for name in TOPICS:
        if get_report_topic(name):
            continue
        try:
            topic = await bot.create_forum_topic(chat_id=report_id, name=name)
            save_report_topic(name, topic.message_thread_id)
            logging.info(f"[report] Создана тема '{name}'")
        except Exception as e:
            logging.error(f"[report] Тема '{name}': {e}")


def _thread(name: str):
    return get_report_topic(name)


async def send_report_message(bot: Bot, user_id: int, kind: str,
                              message: Message, admin_tag: str = None):
    report_id, ok = _check_report_config()
    if not ok:
        return
    tid = _thread("Сообщения")
    if not tid:
        return
    try:
        head = f"<b>{kind}</b> | <code>{user_id}</code>"
        if admin_tag:
            head += f" | #{admin_tag}"
        await bot.send_message(chat_id=report_id, message_thread_id=tid, text=head)
        await message.copy_to(chat_id=report_id, message_thread_id=tid)
    except Exception as e:
        logging.error(f"[report_message] {e}")


async def send_report_info(bot: Bot, user_id: int):
    report_id, ok = _check_report_config()
    if not ok:
        return
    tid = _thread("Инфо пз")
    if not tid:
        return
    try:
        chat = await bot.get_chat(user_id)
        username = f"@{chat.username}" if chat.username else "без_ника"
        nick = chat.full_name or "—"
        await bot.send_message(
            chat_id=report_id, message_thread_id=tid,
            text=f"🆔 <code>{user_id}</code>\n👤 {nick}\n🔗 {username}"
        )
    except Exception as e:
        logging.error(f"[report_info] {e}")


async def send_report_details(bot: Bot, user_id: int):
    report_id, ok = _check_report_config()
    if not ok:
        return
    tid = _thread("Подробности")
    if not tid:
        return
    try:
        from database import cursor
        cursor.execute("""SELECT admin_tag, SUM(msg_count) c FROM msg_stats
                          WHERE user_id = ? AND admin_tag IS NOT NULL
                          GROUP BY admin_tag ORDER BY c DESC""", (user_id,))
        fav = cursor.fetchall()
        fav_text = "\n".join(f"  • #{t} — {c} сообщ." for t, c in fav) or "  —"
        current_tag = get_user_admin_tag(user_id)
        current = f"#{current_tag}" if current_tag else "—"
        cursor.execute("SELECT SUM(msg_count) FROM msg_stats WHERE user_id = ?", (user_id,))
        total_msg = cursor.fetchone()[0] or 0
        b = get_ban(user_id)
        ban_text = "нет"
        if b:
            until_str, permanent = b
            ban_text = "навсегда" if permanent else f"до {until_str}"

        nick = "—"
        username = "без_ника"
        try:
            chat = await bot.get_chat(user_id)
            nick = chat.full_name or "—"
            username = f"@{chat.username}" if chat.username else "без_ника"
        except Exception:
            pass

        await bot.send_message(
            chat_id=report_id, message_thread_id=tid,
            text=f"<b>ПЗ</b> <code>{user_id}</code>\n"
                 f"👤 {nick}\n"
                 f"🔗 {username}\n\n"
                 f"👑 Любимые админы:\n{fav_text}\n\n"
                 f"💬 Текущий админ: {current}\n"
                 f"📨 Всего сообщений: {total_msg}\n"
                 f"🚫 Бан: {ban_text}"
        )
    except Exception as e:
        logging.error(f"[report_details] {e}")


async def send_report_error(bot: Bot, text: str):
    """Пишет ошибку в топик «Подробности»."""
    report_id, ok = _check_report_config()
    if not ok:
        return
    tid = _thread("Подробности")
    if not tid:
        return
    try:
        safe = html.escape(str(text))[:3500]
        await bot.send_message(
            chat_id=report_id, message_thread_id=tid,
            text=f"⚠️ <b>ОШИБКА</b>\n<pre>{safe}</pre>"
        )
    except Exception as e:
        logging.error(f"[report_error] {e}")


async def _delete_all_in_admin_topic(bot: Bot, report_id: int):
    """
    Удаляет ВСЕ сообщения из топика «Админы», которые бот может удалить.
    Проходит по всем message_id из report_admin_msgs и пытается удалить.
    Ошибки игнорирует (логирует).
    """
    msg_ids = get_all_report_admin_msgs()
    deleted = 0
    failed = 0
    for msg_id in msg_ids:
        try:
            await bot.delete_message(chat_id=report_id, message_id=msg_id)
            deleted += 1
        except Exception:
            failed += 1
    clear_all_report_admin_msgs()
    logging.info(f"[report_admins] удалено {deleted}, не удалось {failed}")


async def send_report_admins(bot: Bot):
    report_id, ok = _check_report_config()
    if not ok:
        return
    tid = _thread("Админы")
    if not tid:
        logging.warning("[report_admins] тема 'Админы' не создана")
        return

    # 1) удаляем всё из топика «Админы»
    await _delete_all_in_admin_topic(bot, report_id)

    # 2) группируем админов по id (у одного id может быть 2 тега)
    admins = load_admins()
    by_id = {}
    for a in admins:
        by_id.setdefault(a["id"], []).append(a)

    for admin_id, entries in by_id.items():
        tags = [e["tag"] for e in entries]

        stats = get_admin_stats_aggregated(tags)

        # строка тегов с полом: #грешная (девочка) / #реалист (мальчик)
        tags_line = " / ".join(f"#{e['tag']} ({e['gender']})" for e in entries)

        # ник/юз/чат — по id
        has_chat = "—"
        username = "—"
        nick = "—"
        mention = "—"
        try:
            chat = await bot.get_chat(admin_id)
            nick = chat.full_name or "—"
            username = f"@{chat.username}" if chat.username else "—"
            has_chat = "✅ есть"
        except Exception:
            has_chat = "❌ нет"

        mention = admin_mention(admin_id, tags[0] if tags else None)

        text = (
            f"<b>{tags_line}</b>\n"
            f"🆔 <code>{admin_id}</code>\n"
            f"👤 {nick}\n"
            f"🔗 {username}\n"
            f"💬 Чат с ботом: {has_chat}\n"
            f"🪪 Упоминание: {mention}\n\n"
            f"📨 Сообщений от админа: {stats['total_msgs']}\n"
            f"👥 Новых ПЗ взял: {stats['new_pz']}\n"
            f"⭐ Выбрали админом: {stats['chosen']}\n"
            f"📥 Сообщений от ПЗ: {stats['pz_msgs']}\n"
            f"👤 Уникальных ПЗ: {stats['unique_pz']}"
        )
        try:
            sent = await bot.send_message(chat_id=report_id, message_thread_id=tid, text=text)
            # сохраняем под первым тегом (для последующего удаления)
            save_report_admin_msg(tags[0] if tags else "unknown", sent.message_id)
        except Exception as e:
            logging.error(f"[report_admins] {e}")


async def send_report_custom(bot: Bot, text: str):
    report_id, ok = _check_report_config()
    if not ok:
        return
    tid = _thread("Подробности")
    if not tid:
        return
    try:
        await bot.send_message(chat_id=report_id, message_thread_id=tid, text=text)
    except Exception as e:
        logging.error(f"[report_custom] {e}")