# ============================================
# Файл: admin_reply.py
# ============================================

import logging
from aiogram import Router, Bot, F
from aiogram.types import Message
from aiogram.dispatcher.event.bases import SkipHandler
from config_reader import (
    load_settings, is_admin, load_greeting, get_admin_info,
    check_no_admin_username, ensure_usernames_fresh, is_owner,
    admin_mention, find_admin_by_tag, get_admin_id_by_tag,
)
from database import (
    get_user_by_group_msg, is_paused, ban_user, unban_user,
    reset_user, get_user_admin_tag, save_reaction_link,
    inc_admin_total, is_bot_notice, is_user_private,
    is_global_private, set_user_private, get_private_admin_id,
    log_admin_activity,
)
from keyboards import (
    admin_message_buttons, admin_message_buttons_tech,
    main_menu, reset_reply_keyboard,
)
from report import send_report_message
import message_ids

router = Router()

CMD_BAN7 = "/нахуй"
CMD_BANFOREVER = "/съебался"
CMD_UNBAN = "/вернуть"
CMD_REFUSE = "/отдать"

RULES_LINK = '<a href="https://t.me/BrokenTearsChanel/17"><i>правила</i></a>'


def _starts_with_command(text: str, cmd: str) -> bool:
    if not text:
        return False
    t = text.strip().lower()
    c = cmd.lower()
    if not t.startswith(c):
        return False
    rest = t[len(c):]
    return rest == "" or rest[0].isspace()


@router.message(F.chat.type.in_({"group", "supergroup"}), F.reply_to_message)
async def admin_reply(message: Message, bot: Bot):
    settings = load_settings()
    allowed_groups = {
        settings.get("GROUP_ID"),
        settings.get("GROUP_ANKETA"),
        settings.get("GROUP_TECH"),
        settings.get("GROUP_REPORT"),
    }

    logging.info(
        f"[admin_reply] ВОШЁЛ: chat={message.chat.id} user={message.from_user.id} "
        f"reply_to={message.reply_to_message.message_id}"
    )

    if message.chat.id not in allowed_groups:
        return
    if not is_admin(message.from_user.id):
        return

    reply_to_id = message.reply_to_message.message_id
    target = get_user_by_group_msg(reply_to_id)

    if not target:
        if is_bot_notice(reply_to_id):
            try:
                await message.reply(
                    "Не понял, на что отвечаешь. Нужно реплаем на <b>пересланное</b> "
                    "сообщение ПЗ (не на уведомление бота)."
                )
            except Exception:
                pass
        return

    text = message.text or ""

    # ============ БАН-КОМАНДЫ (раньше всех) ============
    if _starts_with_command(text, CMD_BAN7) or _starts_with_command(text, CMD_BANFOREVER):
        if is_admin(target):
            await message.reply("Нельзя забанить администратора.")
            return

    if _starts_with_command(text, CMD_BAN7):
        ban_user(target, days=7)
        await message.reply("Пользователь забанен на 7 дней.")
        return
    if _starts_with_command(text, CMD_BANFOREVER):
        ban_user(target, permanent=True)
        await message.reply("Пользователь забанен навсегда (включая техподдержку).")
        return
    if _starts_with_command(text, CMD_UNBAN):
        unban_user(target, reason="manual")
        await message.reply("Пользователь разбанен.")
        try:
            sent1 = await bot.send_message(
                chat_id=target,
                text=(f"Поздравляем! С вас снято отлучение \n"
                      f"Это значит, что ваше отлучение было признано ошибочным, либо что вас простили раньше срока. "
                      f"В любом случае воздайте благодарность и не нарушайте заповеди {RULES_LINK} ")
            )
            message_ids.add(target, sent1.message_id, "bot")
            sent2 = await bot.send_message(
                chat_id=target, text=load_greeting(), reply_markup=main_menu()
            )
            message_ids.add(target, sent2.message_id, "bot")
        except Exception as e:
            logging.error(f"[unban greeting] {e}")
        return
    if _starts_with_command(text, CMD_REFUSE):
        unban_user(target, reason=None)
        reset_user(target)
        try:
            sent1 = await bot.send_message(chat_id=target, text="💔Ваш служитель от вас отказался 💔")
            message_ids.add(target, sent1.message_id, "bot")
            sent2 = await bot.send_message(chat_id=target, text=load_greeting(), reply_markup=main_menu())
            message_ids.add(target, sent2.message_id, "bot")
        except Exception as e:
            logging.error(f"[refuse] {e}")
        await message.reply("Пользователь откреплён, ему отправлено приветствие.")
        return

    if is_paused(target):
        return

    # ============ КОМАНДЫ (/) — НЕ отправлять ПЗ, пропустить дальше ============
    if text.lstrip().startswith("/"):
        logging.info(f"[admin_reply] команда {text!r} — пропуск к owner_commands/stats")
        raise SkipHandler

    if message.text:
        await ensure_usernames_fresh(bot)
        if not check_no_admin_username(message.text):
            await message.reply("Сообщение не отправлено: содержит юз/ID админа.")
            return

    # ============ ПРИВАТНОСТЬ (сравнение по id) ============
    current_tag = get_user_admin_tag(target)
    current_admin_id = get_admin_id_by_tag(current_tag) if current_tag else None
    sender_id = message.from_user.id
    sender_info = get_admin_info(sender_id)
    sender_tag = sender_info["tag"] if sender_info else None

    if is_global_private() and current_admin_id:
        if sender_id != current_admin_id and not is_owner(sender_id):
            mention = admin_mention(sender_id, sender_tag)
            await message.reply(
                f"{mention} Ай-ай-ай, нельзя общаться с чужими пз-шками. "
                f"Найди себе СВОЕГО клиента!"
            )
            return

    if not is_global_private() and is_user_private(target):
        owner_id = get_private_admin_id(target)
        if owner_id and sender_id != owner_id:
            mention = admin_mention(sender_id, sender_tag)
            await message.reply(
                f"{mention} Ай-ай-ай, нельзя общаться с чужими пз-шками. "
                f"Найди себе СВОЕГО клиента!"
            )
            return

    target_is_admin = is_admin(target)
    if target_is_admin:
        keyboard = None
    else:
        is_anketa_or_tech = message.chat.id in {
            settings.get("GROUP_ANKETA"), settings.get("GROUP_TECH")
        }
        keyboard = admin_message_buttons_tech() if is_anketa_or_tech else admin_message_buttons()

    try:
        if message.text:
            sent = await bot.send_message(chat_id=target, text=message.text, reply_markup=keyboard)
        else:
            sent = await message.copy_to(chat_id=target, reply_markup=keyboard)
        save_reaction_link(target, sent.message_id, message.chat.id, message.message_id)
        message_ids.add(target, sent.message_id, "bot")

        # A1: отдельное сообщение с Reply-клавиатурой
        kb_msg = await bot.send_message(chat_id=target, text="🖤", reply_markup=reset_reply_keyboard())
        message_ids.add(target, kb_msg.message_id, "bot")

        await send_report_message(bot, target, "admin_reply", message,
                                  admin_tag=get_user_admin_tag(target))
        if sender_info:
            inc_admin_total(sender_info["tag"])
            log_admin_activity(sender_id, target, "to_pz")

        if not is_global_private() and current_tag and sender_tag == current_tag:
            set_user_private(target, True, sender_id)

        logging.info(f"[admin_reply] OK target={target} msg_id={sent.message_id}")
    except Exception as e:
        logging.error(f"[admin_reply] ОШИБКА target={target}: {e}")
        try:
            await message.reply(f"Не удалось отправить ПЗ: {e}")
        except Exception:
            pass