# ============================================
# Файл: start.py
# ============================================

import asyncio
import logging
from aiogram import Router, F, Bot
from aiogram.types import Message
from aiogram.filters import Command
from config_reader import (
    load_greeting, is_admin, load_settings,
    admin_mention, find_admin_by_tag,
)
from keyboards import main_menu, banned_menu, reset_reply_keyboard
from tag_list import admin_greeting_text
from database import (
    reset_user, register_user, get_ban, ban_remaining_text,
    clear_mode, get_unban_notice, get_user_admin_tag,
    is_paused, get_mode, save_bot_notice, set_user_private,
)
import message_ids

router = Router()

RULES_LINK = '<a href="https://t.me/BrokenTearsChanel/17"><i>заповеди</i></a>'

RESET_BUTTON_TEXT = "🖤Рестарт🖤"
WAIT_TEXT = "Подождите. . ."


def _ban_text(user_id: int, permanent: bool) -> str:
    if permanent:
        return ("Прости, но ты отлучён от обители 🥀\n"
                "Если желаешь оспорить своё наказание, воззови к нам в службу поддержки\n"
                "Твоё отлучение будет снято... да блин, оно почему-то никогда не будет снято. "
                "Видимо ты и впрямь настолько плохо вёл себя 😡")
    return (f"Прости, но ты отлучён от обители 🥀\n"
            f"Если желаешь оспорить своё наказание, воззови к нам в службу поддержки\n"
            f"Твоё отлучение будет снято через {ban_remaining_text(user_id)}")


async def _delete_old_messages(bot: Bot, user_id: int, old_ids: list[int], wait_id: int):
    targets = list(old_ids)
    if wait_id:
        targets.append(wait_id)

    logging.info(f"[reset] удаляю old_ids={old_ids}, wait_id={wait_id}")

    if not targets:
        return

    failed = []
    for msg_id in list(targets):
        try:
            await bot.delete_message(chat_id=user_id, message_id=msg_id)
        except Exception as e:
            logging.warning(f"[reset] не удалось {user_id}/{msg_id} (1): {e}")
            failed.append(msg_id)

    if failed:
        await asyncio.sleep(30)
        for msg_id in list(failed):
            try:
                await bot.delete_message(chat_id=user_id, message_id=msg_id)
                failed.remove(msg_id)
            except Exception as e:
                logging.warning(f"[reset] не удалось {user_id}/{msg_id} (2): {e}")

    to_remove = set(old_ids)
    if wait_id:
        to_remove.add(wait_id)
    message_ids.remove_ids(user_id, to_remove)


async def _do_start(message: Message, bot: Bot):
    user_id = message.from_user.id
    register_user(user_id)

    old_entries = message_ids.get_for_user(user_id)
    old_ids = [mid for mid, kind in old_entries]

    wait_msg = await message.answer(WAIT_TEXT, reply_markup=reset_reply_keyboard())
    wait_id = wait_msg.message_id

    sent = None

    b = get_ban(user_id)
    if b:
        until_str, permanent = b
        sent = await message.answer(
            _ban_text(user_id, bool(permanent)),
            reply_markup=banned_menu(permanent=bool(permanent)),
        )
        await _delete_old_messages(bot, user_id, old_ids, wait_id)
        message_ids.add(user_id, sent.message_id, "bot")
        return

    notice = get_unban_notice(user_id)
    if notice == "expired":
        sent = await message.answer(
            f"Твоя неделя отлучения прошла! ⚡\n"
            f"Ты вновь можешь войти в обитель, но не нарушай "
            f"заповеди в следующий раз {RULES_LINK}"
        )
        message_ids.add(user_id, sent.message_id, "bot")
    elif notice == "manual":
        sent = await message.answer(
            f"Поздравляем! С тебя снято отлучение ⭐\n"
            f"Это значит, что твоё отлучение было признано ошибочным, либо что тебя простили раньше срока. "
            f"В любом случае воздай благодарность и не нарушай {RULES_LINK} ⚡"
        )
        message_ids.add(user_id, sent.message_id, "bot")

    if is_admin(user_id):
        clear_mode(user_id)
        sent = await message.answer(admin_greeting_text(user_id))
        await _delete_old_messages(bot, user_id, old_ids, wait_id)
        message_ids.add(user_id, sent.message_id, "bot")
        # Reply-клавиатура отдельным сообщением (A)
        kb_msg = await message.answer("🖤", reply_markup=reset_reply_keyboard())
        message_ids.add(user_id, kb_msg.message_id, "bot")
        return

    # ===== ПЗ завершает общение (пишем всегда, если был админ) =====
    current_tag = get_user_admin_tag(user_id)
    if current_tag:
        settings = load_settings()
        group_id = settings.get("GROUP_ID")
        nick = message.from_user.full_name or "клиент"
        admin = find_admin_by_tag(current_tag)
        mention = admin_mention(admin["id"], current_tag) if admin else f"#{current_tag}"
        if group_id:
            try:
                notice_msg = await bot.send_message(
                    chat_id=group_id,
                    text=f"{nick} завершил общение с {mention}",
                )
                save_bot_notice(notice_msg.message_id, group_id)
            except Exception as e:
                logging.error(f"[start] не удалось отправить в группу: {e}")

    reset_user(user_id)
    set_user_private(user_id, False, None)

    # приветствие + Reply-клавиатура (A)
    sent = await message.answer(load_greeting(), reply_markup=reset_reply_keyboard())
    message_ids.add(user_id, sent.message_id, "bot")

    # inline-меню отдельным сообщением
    menu_msg = await message.answer("Выбери, куда хочешь попасть:", reply_markup=main_menu())
    message_ids.add(user_id, menu_msg.message_id, "bot")

    await _delete_old_messages(bot, user_id, old_ids, wait_id)


@router.message(Command("start"), F.chat.type == "private")
async def cmd_start(message: Message, bot: Bot):
    message_ids.add(message.from_user.id, message.message_id, "user")
    await _do_start(message, bot)


@router.message(F.chat.type == "private", F.text == RESET_BUTTON_TEXT)
async def cmd_reset_button(message: Message, bot: Bot):
    message_ids.add(message.from_user.id, message.message_id, "user")
    await _do_start(message, bot)