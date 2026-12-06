# ============================================
# Файл: reactions.py
# ============================================

import logging
from aiogram import Router, Bot
from aiogram.types import (
    MessageReactionUpdated,
    ReactionTypeEmoji,
    ReactionTypeCustomEmoji,
)
from config_reader import load_settings, is_admin
from database import get_group_by_user_msg, get_user_by_group_msg_exact

router = Router()


@router.message_reaction()
async def on_reaction(update: MessageReactionUpdated, bot: Bot):
    user = update.user
    logging.info(
        f"[reaction] ВОШЁЛ: chat={update.chat.id} msg={update.message_id} "
        f"user={user.id if user else None}"
    )

    if not user or user.id == bot.id:
        logging.warning("[reaction] нет user или это бот")
        return

    emoji = None
    custom_emoji_id = None
    for r in (update.new_reaction or []):
        if isinstance(r, ReactionTypeEmoji):
            emoji = r.emoji
            break
        if isinstance(r, ReactionTypeCustomEmoji):
            custom_emoji_id = r.custom_emoji_id
            break

    settings = load_settings()
    group_ids = {
        settings.get("GROUP_ID"),
        settings.get("GROUP_ANKETA"),
        settings.get("GROUP_TECH"),
        settings.get("GROUP_REPORT"),
    }
    chat_id, msg_id = update.chat.id, update.message_id

    if chat_id in group_ids:
        if not is_admin(user.id):
            logging.warning(f"[reaction] {user.id} не админ")
            return
        pair = get_user_by_group_msg_exact(chat_id, msg_id)
        logging.info(f"[reaction] ищу pair для chat={chat_id} msg={msg_id} -> {pair}")
        if not pair:
            logging.warning("[reaction] pair НЕ найден")
            return
        target_chat, target_msg = pair
    else:
        pair = get_group_by_user_msg(chat_id, msg_id)
        logging.info(f"[reaction] (личка) pair для chat={chat_id} msg={msg_id} -> {pair}")
        if not pair:
            logging.warning("[reaction] pair НЕ найден (личка)")
            return
        target_chat, target_msg = pair

    if emoji:
        reaction = [ReactionTypeEmoji(emoji=emoji)]
    elif custom_emoji_id:
        reaction = [ReactionTypeCustomEmoji(custom_emoji_id=custom_emoji_id)]
    else:
        reaction = []

    try:
        await bot.set_message_reaction(
            chat_id=target_chat,
            message_id=target_msg,
            reaction=reaction
        )
        logging.info(f"[reaction] OK {emoji or custom_emoji_id or 'empty'} -> {target_chat}/{target_msg}")
    except Exception as e:
        logging.warning(f"[reaction] fail {emoji or custom_emoji_id}: {e}")