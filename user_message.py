# ============================================
# Файл: user_message.py
# ============================================

import re
import logging
from aiogram import Router, Bot, F
from aiogram.types import Message
from config_reader import (
    load_settings, is_admin, find_admin_by_tag, get_admin_info,
    get_admin_usernames, load_admins,
    admin_mention, ensure_usernames_fresh,
)
from database import (
    save_request_time, save_link, set_user_admin_tag,
    is_paused, is_first_msg, mark_first_msg_sent,
    is_resumed, mark_resumed, get_mode, clear_mode,
    register_user, get_ban, ban_remaining_text, get_user_admin_tag,
    inc_msg_count, save_reaction_link,
    inc_admin_total, inc_admin_new_pz, inc_admin_chosen,
    set_paused, save_bot_notice, is_global_private,
    set_user_private, log_admin_activity,
)
from keyboards import banned_menu, bio_keyboard
from report import send_report_message, send_report_info, send_report_details
import message_ids

router = Router()
TAG_PATTERN = re.compile(r"#(\w+)")

WRONG_TAG_TEXT = (
    "Ой! Похоже ты перепутал знамение своего служителя, "
    "и теперь твоё послание не дошло до этого служителя\n"
    "Не забывай! Твой служитель #{tag}\n"
    "Не повторяй больше этого!! Пожалуйста😡"
)

FORGOT_TAG_TEXT = (
    "Ой! Похоже ты забыл вознести знамение своего служителя в своём послании, "
    "и теперь твоё послание не дошло до этого служителя\n"
    "Не повторяй больше этого!! Пожалуйста😡"
)


def _ban_blocked_text(user_id: int) -> str:
    return (f"Прости, но ты отлучён от обители 🥀\n"
            f"Если желаешь оспорить своё наказание, воззови к нам в службу поддержки\n"
            f"Твоё отлучение будет снято через {ban_remaining_text(user_id)}")


def _admin_bio_text(admin: dict) -> str:
    """
    Мини-биография для ПЗ. БЕЗ юза и БЕЗ ссылки — только тег.
    """
    tag = admin["tag"]
    gender = admin["gender"]
    role = admin["role"]

    gender_word = "мужской" if gender == "мальчик" else "женский"

    lines = []
    lines.append(f"<i>Вы выбрали админа #{tag}, замечательный выбор!🤍</i>")
    lines.append(f"Его пол {gender_word}, это на всякий, чтобы не случилось недопониманий :з")

    if role == "общ":
        lines.append(
            "Так же запомни что этот администратор хоть и лапочка, "
            "но ты не сможешь от него получить более проверенную или же профессиональную поддержку. "
            "Поэтому если ты захочешь высказаться, то перед этим поменяй админа  из списка поддержки 🖤"
        )
    elif role == "поддержка":
        lines.append(
            "Так же запомни что этот администратор у нас важная шишка! "
            "Поэтому он не всегда будет свободен на обычные разговорчики. "
            "Пиши ему только если у тебя что-то случилось и ты хочешь выговориться, оке? "
            "В остальных случаях ты можешь поменять админа выбрав категорию общения🖤 "
        )

    lines.append("")
    lines.append("")
    lines.append(
        "А теперь ты можешь подождать пока это солнышко тебе ответит, "
        "если он тебе всё таки не ответил в течении 3 часов, то ты можешь поменять админа. "
        "Только раньше этого времени не советую постоянно их менять🕊"
    )
    lines.append("Удачного общения!!🤍")
    return "\n".join(lines)


async def _send_no_tag_notice(bot: Bot, group_id: int, admin_tag: str, user, message: Message):
    nick = user.full_name or "—"
    username = f"@{user.username}" if user.username else "без_ника"
    body = message.text or message.caption or "(медиа без текста)"
    admin = find_admin_by_tag(admin_tag)
    mention = admin_mention(admin["id"], admin_tag) if admin else f"#{admin_tag}"
    try:
        await bot.send_message(
            chat_id=group_id,
            text=(
                f"{mention} ваш пз {nick} ({username}) написал своё соо без вашего тега💔 "
                f"Предупреждение уже было выдано💋\n"
                f"А вот сообщение от вашего пз, вам на него отвечать не надо, "
                f"просто для справки:\n\n{body}"
            ),
        )
    except Exception as e:
        logging.error(f"[no_tag_notice] {e}")


async def _send_wrong_tag_notice(bot: Bot, group_id: int, admin_tag: str, user, message: Message):
    nick = user.full_name or "—"
    username = f"@{user.username}" if user.username else "без_ника"
    body = message.text or message.caption or "(медиа без текста)"
    admin = find_admin_by_tag(admin_tag)
    mention = admin_mention(admin["id"], admin_tag) if admin else f"#{admin_tag}"
    try:
        await bot.send_message(
            chat_id=group_id,
            text=(
                f"{mention} ваш пз {nick} ({username}) написал своё соо без вашего тега💔 "
                f"Предупреждение уже было выдано💋\n"
                f"А вот сообщение от вашего пз, вам на него отвечать не надо, "
                f"просто для справки:\n\n{body}"
            ),
        )
    except Exception as e:
        logging.error(f"[wrong_tag_notice] {e}")


async def _send_random_request(message: Message, bot: Bot):
    settings = load_settings()
    group_id = settings["GROUP_ID"]
    user = message.from_user
    nick = user.full_name or "клиент"

    usernames = get_admin_usernames()
    mentions = " ".join(f"@{u}" for u in sorted(usernames)) if usernames else ""

    try:
        sent = await message.forward(chat_id=group_id)
        save_link(sent.message_id, user.id)
        save_reaction_link(user.id, message.message_id, group_id, sent.message_id)
    except Exception as e:
        logging.error(f"[random send] {e}")
        await message.answer("Не удалось отправить. Попробуйте позже 🥀")
        return

    try:
        notice = await bot.send_message(
            chat_id=group_id,
            text=(
                f"🔔 Новый ПЗ (случайный выбор)\n👤 {nick}\n{mentions}\n\n"
                f"Кто-нибудь свободный — ответьте на сообщение ПЗ."
            ),
        )
        save_bot_notice(notice.message_id, group_id)
    except Exception as e:
        logging.error(f"[random notify] {e}")

    await message.answer("Послание вознесено служителям, ожидай ответа ⚡")


@router.message(F.chat.type == "private")
async def user_message(message: Message, bot: Bot):
    settings = load_settings()
    group_id = settings["GROUP_ID"]
    user = message.from_user
    full_name = user.full_name or "—"
    register_user(user.id)

    if message.text and message.text not in ("🖤Рестарт🖤", "— Сброс бота"):
        message_ids.add(user.id, message.message_id, "user")

    # ============ АДМИН ПИШЕТ БОТУ ============
    if is_admin(user.id):
        try:
            sent = await message.forward(chat_id=group_id)
            save_link(sent.message_id, user.id)
            await send_report_message(bot, user.id, "admin", message)
            info = get_admin_info(user.id)
            if info:
                inc_admin_total(info["tag"])
        except Exception as e:
            await message.answer("Не удалось отправить в группу 🥀")
            logging.error(f"[admin_message] {e}")
        return

    # ============ БАН ============
    mode = get_mode(user.id)
    b = get_ban(user.id)
    if b:
        until_str, permanent = b
        if permanent:
            sent = await message.answer(
                "Прости, но ты отлучён от обители 🥀\n"
                "Если желаешь оспорить своё наказание, воззови к нам в службу поддержки\n"
                "Твоё отлучение будет снято... да нет, оно почему-то никогда не будет снято.",
                reply_markup=banned_menu(permanent=True),
            )
            message_ids.add(user.id, sent.message_id, "bot")
            return
        if mode != "tech":
            sent = await message.answer(_ban_blocked_text(user.id), reply_markup=banned_menu(permanent=False))
            message_ids.add(user.id, sent.message_id, "bot")
            return

    save_request_time(user.id)

    text = message.text or message.caption or ""
    tag_match = TAG_PATTERN.search(text)

    # ============ ПАУЗА ============
    if is_paused(user.id):
        if tag_match:
            admin = find_admin_by_tag(tag_match.group(1))
            if admin:
                old_tag = get_user_admin_tag(user.id)
                set_paused(user.id, 0)
                if old_tag != admin["tag"]:
                    inc_admin_chosen(admin["tag"])
                set_user_admin_tag(user.id, admin["tag"])
                mark_resumed(user.id, 1)
                try:
                    notice = await bot.send_message(
                        chat_id=group_id,
                        text=f"{full_name} возобновил общение с #{admin['tag']}",
                    )
                    save_bot_notice(notice.message_id, group_id)
                except Exception:
                    pass
            else:
                current_tag = get_user_admin_tag(user.id)
                sent = await message.answer(WRONG_TAG_TEXT.format(tag=current_tag or "неизвестен"))
                message_ids.add(user.id, sent.message_id, "bot")
                return
        else:
            sent = await message.answer(
                "Беседа твоя с служителем приостановлена🪽\n"
                "Воззови к «Продолжить беседу», либо вознеси знамение служителя, дабы сменить его или возобновить беседу."
            )
            message_ids.add(user.id, sent.message_id, "bot")
            return

    # ============ РАНДОМ ============
    if mode == "random_wait":
        clear_mode(user.id)
        await _send_random_request(message, bot)
        return

    # ============ АНКЕТА ============
    if mode == "anketa":
        target_group = settings.get("GROUP_ANKETA")
        if target_group:
            try:
                sent = await message.forward(chat_id=target_group)
                save_link(sent.message_id, user.id)
                save_reaction_link(user.id, message.message_id, target_group, sent.message_id)
                sent_msg = await message.answer("Анкета отправлена 💋")
                message_ids.add(user.id, sent_msg.message_id, "bot")
                await send_report_message(bot, user.id, "anketa", message)
            except Exception as e:
                logging.error(f"[anketa] {e}")
                sent_msg = await message.answer("Не удалось отправить анкету 🥀")
                message_ids.add(user.id, sent_msg.message_id, "bot")
        else:
            sent_msg = await message.answer("Группа для анкет не настроена 🥀")
            message_ids.add(user.id, sent_msg.message_id, "bot")
        return

    # ============ ТЕХПОДДЕРЖКА ============
    if mode == "tech":
        target_group = settings.get("GROUP_TECH")
        if target_group:
            try:
                sent = await message.forward(chat_id=target_group)
                save_link(sent.message_id, user.id)
                save_reaction_link(user.id, message.message_id, target_group, sent.message_id)
                sent_msg = await message.answer("Обращение в техподдержку отправлено 💋")
                message_ids.add(user.id, sent_msg.message_id, "bot")
                await send_report_message(bot, user.id, "tech", message)
            except Exception as e:
                logging.error(f"[tech] {e}")
                sent_msg = await message.answer("Не удалось отправить в техподдержку 🥀")
                message_ids.add(user.id, sent_msg.message_id, "bot")
        else:
            sent_msg = await message.answer("Группа для техподдержки не настроена 🥀")
            message_ids.add(user.id, sent_msg.message_id, "bot")
        return

    current_tag = get_user_admin_tag(user.id)

    # --- 1. Тег перепутан ---
    if tag_match and not find_admin_by_tag(tag_match.group(1)):
        sent = await message.answer(WRONG_TAG_TEXT.format(tag=current_tag or "неизвестен"))
        message_ids.add(user.id, sent.message_id, "bot")
        if current_tag:
            await _send_wrong_tag_notice(bot, group_id, current_tag, user, message)
            await send_report_message(bot, user.id, "chat", message, admin_tag=current_tag)
        return

    # --- 2. Тега нет, но админ выбран ---
    if not tag_match and current_tag:
        sent = await message.answer(FORGOT_TAG_TEXT)
        message_ids.add(user.id, sent.message_id, "bot")
        await _send_no_tag_notice(bot, group_id, current_tag, user, message)
        await send_report_message(bot, user.id, "chat", message, admin_tag=current_tag)
        return

    # --- 3. Тега нет и админ не выбран ---
    if not tag_match and not current_tag:
        sent = await message.answer(
            "Сперва избери служителя, вознеся его знамение (например <code>#тег</code>).\n"
            "Пока ты его не избрал, послания не отправляются 🥀",
        )
        message_ids.add(user.id, sent.message_id, "bot")
        return

    # --- 4. Тег правильный ---
    admin = find_admin_by_tag(tag_match.group(1))
    old_tag = get_user_admin_tag(user.id)
    if old_tag != admin["tag"]:
        inc_admin_chosen(admin["tag"])
    set_user_admin_tag(user.id, admin["tag"])
    clear_mode(user.id)
    set_user_private(user.id, False, None)

    try:
        await ensure_usernames_fresh(bot)
    except Exception:
        pass

    if old_tag != admin["tag"]:
        bio_msg = await message.answer(_admin_bio_text(admin), reply_markup=bio_keyboard())
        message_ids.add(user.id, bio_msg.message_id, "bot")

    try:
        sent = await message.forward(chat_id=group_id)
        save_link(sent.message_id, user.id)
        save_reaction_link(user.id, message.message_id, group_id, sent.message_id)
        inc_msg_count(user.id, admin["tag"])
        log_admin_activity(admin["id"], user.id, "from_pz")

        if is_first_msg(user.id):
            mention = admin_mention(admin["id"], admin["tag"])
            notice = await bot.send_message(
                chat_id=group_id,
                text=f"🔔 Новый пз\nТег: #{admin['tag']} ({mention})",
            )
            save_bot_notice(notice.message_id, group_id)
            mark_first_msg_sent(user.id)
            inc_admin_new_pz(admin["tag"])
            await send_report_info(bot, user.id)
            await send_report_details(bot, user.id)
        elif is_resumed(user.id):
            notice = await bot.send_message(
                chat_id=group_id,
                text=f"{full_name} возобновил общение с #{admin['tag']}",
            )
            save_bot_notice(notice.message_id, group_id)
            mark_resumed(user.id, 0)

        await send_report_message(bot, user.id, "chat", message, admin_tag=admin["tag"])
    except Exception as e:
        sent_msg = await message.answer("Не удалось отправить. Попробуйте позже 🥀")
        message_ids.add(user.id, sent_msg.message_id, "bot")
        logging.error(f"[user_message] {e}")