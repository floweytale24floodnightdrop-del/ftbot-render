# ============================================
# Файл: owner_commands.py
# ============================================

import logging
from datetime import datetime, timedelta
from aiogram import Router, Bot, F
from aiogram.types import Message
from aiogram.filters import Command
from config_reader import load_settings, is_admin, is_owner, get_admin_info
from database import (
    is_global_private, set_global_private,
    get_admin_week_msgs, get_admin_week_unique_pz,
    get_admin_last_activity, get_admin_weekly_goal_day,
    get_admin_days_until_monday, check_and_update_streak,
    get_streak_emoji,
)

router = Router()

PRIVATE_ON_TEXT = "🖤Теперь ПЗ в приватности и безопасности от других админов🖤"
PRIVATE_OFF_TEXT = "🤍Теперь ПЗ не в приватности и в большой опасности из-за других админов🤍"


def _is_main_group(chat_id: int) -> bool:
    return chat_id == load_settings().get("GROUP_ID")


def _humanize_last(admin_id: int) -> str:
    last = get_admin_last_activity(admin_id)
    if not last:
        return "очень давно"
    last_dt = datetime.strptime(last, "%Y-%m-%d %H:%M:%S")
    delta = datetime.now() - last_dt
    total_sec = int(delta.total_seconds())

    if total_sec < 60:
        return "уже почти минуту"
    minutes = total_sec // 60
    if minutes < 60:
        return f"{minutes} минут"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} часов"
    days = hours // 24
    if days == 1:
        return "1 день"
    return f"{days} дней"


def _is_cmd(text: str, *names: str) -> bool:
    """Регистронезависимая проверка команды с возможным @username бота."""
    if not text:
        return False
    t = text.strip().lower()
    if not t.startswith("/"):
        return False
    # отрезаем /cmd@botname
    head = t.split()[0]
    if "@" in head:
        head = head.split("@", 1)[0]
    for n in names:
        if head == "/" + n.lower():
            return True
    return False


@router.message(F.chat.type.in_({"group", "supergroup"}))
async def cmd_replyblock(message: Message, bot: Bot):
    # ловим только /РеплайБлок (регистронезависимо)
    if not _is_cmd(message.text or "", "РеплайБлок", "реплайблок", "replyblock"):
        return
    logging.info(f"[replyblock] chat={message.chat.id} user={message.from_user.id}")

    if not _is_main_group(message.chat.id):
        logging.warning(f"[replyblock] чат {message.chat.id} не GROUP_ID — игнор")
        return
    if not is_admin(message.from_user.id):
        logging.warning(f"[replyblock] {message.from_user.id} не админ")
        return
    if not is_owner(message.from_user.id):
        await message.reply("Эта команда доступна только владельцам (влд).")
        return

    current = is_global_private()
    set_global_private(not current)

    await message.reply(PRIVATE_ON_TEXT if not current else PRIVATE_OFF_TEXT)
    logging.info(f"[replyblock] global_private -> {not current}")


@router.message(F.chat.type.in_({"group", "supergroup"}))
async def cmd_norm(message: Message, bot: Bot):
    if not _is_cmd(message.text or "", "норма", "norm"):
        return
    logging.info(f"[norm] ВОШЁЛ: chat={message.chat.id} user={message.from_user.id}")

    try:
        if not _is_main_group(message.chat.id):
            logging.warning(f"[norm] чат {message.chat.id} не GROUP_ID — игнор")
            return
        if not is_admin(message.from_user.id):
            logging.warning(f"[norm] {message.from_user.id} не админ")
            return

        info = get_admin_info(message.from_user.id)
        if not info:
            await message.reply("Ты не найден в списке админов.")
            return

        admin_id = info["id"]
        settings = load_settings()
        norm = settings.get("NORM_MSGS", 50)
        try:
            norm = int(norm)
        except (TypeError, ValueError):
            norm = 50
        if norm <= 0:
            norm = 50

        last_text = _humanize_last(admin_id)
        week_msgs = get_admin_week_msgs(admin_id)
        unique_pz = get_admin_week_unique_pz(admin_id, min_msgs=5)
        goal_day, achieved = get_admin_weekly_goal_day(admin_id, norm)

        if achieved:
            goal_line = f"Ты набрал норму всего лишь за {goal_day} дней!🤍 Ты умничка :з"
        else:
            days_left = get_admin_days_until_monday()
            if days_left == 0:
                left_text = "меньше дня"
            elif days_left == 1:
                left_text = "1 день"
            else:
                left_text = f"{days_left} дней"
            goal_line = (
                f"Ты ещё не набрал норму, у тебя осталось {left_text} "
                f"и если ты не поторопишься, то ты можешь получить по башке от влд🖤"
            )

        norm_per_day = norm / 7
        streak = check_and_update_streak(admin_id, norm_per_day)
        emoji = get_streak_emoji(streak)

        nick = info.get("tag", "админ")
        try:
            chat = await bot.get_chat(admin_id)
            if chat.full_name:
                nick = chat.full_name
        except Exception:
            pass

        text = (
            f"Здравствуй {nick}! Ты не общался с пз уже {last_text}\n"
            f"За эту неделю ты набрал: {week_msgs} / {norm}\n"
            f"{goal_line}\n"
            f"С тобой общались целых {unique_pz} разных пз на этой неделе!!\n"
            f"<<<<<<<<<<<<<<\n"
            f"🖤Твой ежедневный счётчик\n"
            f">>>>>>>>>>>>>>>>\n"
            f"{emoji} {streak}"
        )
        await message.reply(text)
    except Exception as e:
        logging.error(f"[norm] ОШИБКА: {e}", exc_info=True)
        try:
            await message.reply(f"Ошибка в /норма: {e}")
        except Exception:
            pass