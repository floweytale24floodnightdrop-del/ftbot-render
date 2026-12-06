# ============================================
# Файл: broadcast.py
# /рассылка — только влд, только GROUP_TECH / GROUP_REPORT
# ============================================

import asyncio
import logging
from aiogram import Router, Bot, F
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import Command
from aiogram.exceptions import TelegramRetryAfter, TelegramForbiddenError
from config_reader import load_settings, is_admin, is_owner
from database import get_all_users

router = Router()


class BroadcastStates(StatesGroup):
    waiting_message = State()


def _is_allowed_group(chat_id: int) -> bool:
    s = load_settings()
    return chat_id in {s.get("GROUP_TECH"), s.get("GROUP_REPORT")}


@router.message(F.chat.type.in_({"group", "supergroup"}), Command("рассылка"))
async def cmd_broadcast(message: Message, state: FSMContext, bot: Bot):
    logging.info(f"[broadcast] cmd_broadcast: chat={message.chat.id} user={message.from_user.id}")

    if not _is_allowed_group(message.chat.id):
        logging.warning(f"[broadcast] /рассылка в чате {message.chat.id} — НЕ разрешённая группа")
        return
    if not is_admin(message.from_user.id):
        logging.warning(f"[broadcast] /рассылка от {message.from_user.id} — НЕ админ")
        return
    if not is_owner(message.from_user.id):
        await message.reply("Эта команда доступна только владельцам (влд).")
        return

    await state.set_state(BroadcastStates.waiting_message)
    await message.reply("Отправь сообщение которое ты хочешь раскидать всем пз")


@router.message(BroadcastStates.waiting_message, F.text.startswith("/"))
async def broadcast_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.reply("Рассылка отменена (получена команда).")


@router.message(BroadcastStates.waiting_message)
async def do_broadcast(message: Message, state: FSMContext, bot: Bot):
    logging.info(f"[broadcast] do_broadcast: chat={message.chat.id} user={message.from_user.id}")

    if not _is_allowed_group(message.chat.id):
        logging.warning(f"[broadcast] do_broadcast: чат {message.chat.id} не разрешён")
        await state.clear()
        return
    if not is_admin(message.from_user.id) or not is_owner(message.from_user.id):
        logging.warning(f"[broadcast] do_broadcast: {message.from_user.id} не влд")
        await state.clear()
        return

    await state.clear()
    users = get_all_users()
    if not users:
        await message.reply("❌ Рассылка не отправлена: в базе нет пользователей.")
        return

    sent, failed = 0, 0
    for uid in users:
        try:
            # ID рассылочных сообщений НЕ пишем в message_ids.log (вариант Б),
            # чтобы /start их не удалял.
            await bot.send_message(chat_id=uid, text="‼️❗️РАССЫЛКА❗️❗️", reply_markup=None)
            await message.copy_to(chat_id=uid, reply_markup=None)
            sent += 1
        except TelegramRetryAfter as e:
            logging.warning(f"[broadcast] flood wait {e.retry_after}s")
            await asyncio.sleep(e.retry_after)
            try:
                await bot.send_message(chat_id=uid, text="‼️❗️РАССЫЛКА❗️❗️", reply_markup=None)
                await message.copy_to(chat_id=uid, reply_markup=None)
                sent += 1
            except Exception as e2:
                failed += 1
                logging.error(f"[broadcast] {uid} retry: {e2}")
        except TelegramForbiddenError:
            failed += 1
        except Exception as e:
            failed += 1
            logging.error(f"[broadcast] {uid}: {e}")
        await asyncio.sleep(0.05)

    total = len(users)
    if sent == 0:
        head = "❌ <b>Рассылка НЕ отправлена</b>"
    elif failed == 0:
        head = "✅ <b>Рассылка отправлена полностью</b>"
    else:
        head = "⚠️ <b>Рассылка отправлена частично</b>"

    report = (
        f"{head}\n\n"
        f"📨 Доставлено: <b>{sent}</b> из <b>{total}</b>\n"
        f"🚫 Не дошло: <b>{failed}</b>\n"
        f"🕒 {__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )
    await message.reply(report)

    if message.chat.id != load_settings().get("GROUP_REPORT"):
        try:
            from report import send_report_custom
            await send_report_custom(bot, report)
        except Exception as e:
            logging.error(f"[broadcast report] {e}")