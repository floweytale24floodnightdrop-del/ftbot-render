# ============================================
# Файл: stats.py
# /стата — только влд, в GROUP_ID / GROUP_ANKETA / GROUP_TECH / GROUP_REPORT
# ============================================

import time
import logging
from aiogram import Router, F, Bot
from aiogram.types import Message
from aiogram.filters import Command
from config_reader import load_settings, is_admin, is_owner
from database import (
    get_stats, total_messages, top_week_active_user, users_without_answer
)

router = Router()


def _is_any_group(chat_id: int) -> bool:
    s = load_settings()
    return chat_id in {
        s.get("GROUP_ID"),
        s.get("GROUP_ANKETA"),
        s.get("GROUP_TECH"),
        s.get("GROUP_REPORT"),
    }


@router.message(F.chat.type.in_({"group", "supergroup"}), Command("стата"))
async def cmd_stats(message: Message, bot: Bot):
    logging.info(f"[stats] cmd_stats: chat={message.chat.id} user={message.from_user.id}")

    if not _is_any_group(message.chat.id):
        logging.warning(f"[stats] /стата в чате {message.chat.id} — НЕ разрешённая группа")
        return
    if not is_admin(message.from_user.id):
        logging.warning(f"[stats] /стата от {message.from_user.id} — НЕ админ")
        return
    if not is_owner(message.from_user.id):
        await message.reply("Эта команда доступна только владельцам (влд).")
        return

    t0 = time.perf_counter()
    try:
        await bot.get_me()
        ping_ms = int((time.perf_counter() - t0) * 1000)
    except Exception:
        ping_ms = -1

    st = get_stats()

    if st["top_admin"]:
        top_tag, admin_cnt = st["top_admin"]
        top_admin_line = f"#{top_tag} — выбран {admin_cnt} раз"
    else:
        top_admin_line = "нет данных"

    lines = []
    for i, (uid, tag, cnt) in enumerate(st["top_users"], 1):
        admin_tag = f"#{tag}" if tag else "—"
        try:
            chat = await bot.get_chat(uid)
            username = f"@{chat.username}" if chat.username else "без_ника"
            nick = chat.full_name or "—"
        except Exception:
            username, nick = "—", "—"
        lines.append(f"{i}. {nick} ({username}) — {cnt} сообщ. | админ: {admin_tag}")
    top_users_text = "\n".join(lines) if lines else "нет данных"

    total_msgs = total_messages()
    week = top_week_active_user()
    if week:
        w_uid, w_tag, w_cnt, w_last = week
        try:
            w_chat = await bot.get_chat(w_uid)
            w_username = f"@{w_chat.username}" if w_chat.username else "без_ника"
            w_nick = w_chat.full_name or "—"
        except Exception:
            w_username, w_nick = "—", "—"
        w_admin = f"#{w_tag}" if w_tag else "—"
        week_line = f"{w_nick} ({w_username}) — {w_cnt} сообщ. | админ: {w_admin}"
    else:
        week_line = "нет данных"

    unanswered = users_without_answer(hours=3)

    text = (
        f"📊 <b>Статистика</b>\n\n"
        f"🫂💕 Всего ПЗ: {st['total']}\n"
        f"⛔️😡 Забанены: {st['banned']}\n"
        f"✨🌙 Приостановили бота: {st['paused']}\n"
        f"💌📨 Активные (не бан + не пауза): {st['active']}\n\n"
        f"🫪💬 Сообщений всего в базе: {total_msgs}\n"
        f"👑🤝 Самый активный ПЗ за неделю: {week_line}\n"
        f"📵😭 ПЗ без ответа > 3 часов: {unanswered}\n\n"
        f"🛌💤 Пинг: {ping_ms} мс\n\n"
        f"🏆⭐️ Самый частый админ: {top_admin_line}\n\n"
        f"😘💋 Топ-10 активных ПЗ:\n{top_users_text}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"Этот замечательный бот был создан нами-> #FTF24 💋\n"
        f"И поэтому рекламы здесь вы не увидите 🤝"
    )
    await message.reply(text)