# ============================================
# Файл: commands_info.py
# ============================================

import logging
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from config_reader import load_settings
from database import get_pinned, save_pinned, clear_pinned

COMMANDS_TEXT = (
    "📌 <b>Команды администраторов</b>\n\n"
    "<code>/нахуй</code> — забанить ПЗ на 7 дней (реплаем на сообщение ПЗ)\n"
    "<code>/съебался</code> — забанить ПЗ навсегда (включая техподдержку)\n"
    "<code>/вернуть</code> — снять любой бан\n"
    "<code>/отдать</code> — отказаться от ПЗ, ему придёт приветствие\n"
    "<code>/стата</code> — статистика\n"
    "<code>/рассылка</code> — рассылка всем ПЗ (в группе техподдержки)\n"
    "<code>/норма</code> — твоя недельная норма и streak (в основной группе)\n"
    "<code>/РеплайБлок</code> — вкл/выкл приватность ПЗ (только влд, основная группа)\n"
)


async def _ensure_in_chat(bot: Bot, chat_id: int):
    saved_id = get_pinned(chat_id)

    if saved_id:
        try:
            probe = await bot.forward_message(
                chat_id=chat_id, from_chat_id=chat_id, message_id=saved_id
            )
            try:
                await bot.delete_message(chat_id=chat_id, message_id=probe.message_id)
            except Exception:
                pass
        except TelegramBadRequest:
            logging.info(f"[commands] Сообщение {saved_id} в {chat_id} не найдено, пересоздаём")
            clear_pinned(chat_id)
            saved_id = None
        except Exception as e:
            logging.warning(f"[commands] Ошибка проверки {saved_id} в {chat_id}: {e}")
            saved_id = None

    if saved_id:
        try:
            chat = await bot.get_chat(chat_id=chat_id)
            pinned = chat.pinned_message
        except Exception as e:
            logging.warning(f"[commands] get_chat {chat_id}: {e}")
            pinned = None

        if pinned and pinned.message_id == saved_id:
            current_text = (pinned.text or pinned.html_text or "").strip()
            if current_text == COMMANDS_TEXT.strip():
                logging.info(f"[commands] В {chat_id} закреп актуален, пропускаем")
                return
            try:
                await bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=saved_id,
                    text=COMMANDS_TEXT,
                )
                logging.info(f"[commands] Закреп в {chat_id} обновлён (edit)")
                return
            except Exception as e:
                logging.warning(f"[commands] Не удалось отредактировать закреп в {chat_id}: {e}")
                try:
                    await bot.delete_message(chat_id=chat_id, message_id=saved_id)
                except Exception:
                    pass
                clear_pinned(chat_id)
                saved_id = None
        else:
            try:
                await bot.pin_chat_message(
                    chat_id=chat_id, message_id=saved_id, disable_notification=True
                )
                logging.info(f"[commands] Закреплено существующее сообщение в {chat_id}")
                return
            except Exception as e:
                logging.warning(f"[commands] Не удалось закрепить {saved_id} в {chat_id}: {e}")
                clear_pinned(chat_id)
                saved_id = None

    try:
        msg = await bot.send_message(chat_id=chat_id, text=COMMANDS_TEXT)
        save_pinned(chat_id, msg.message_id)
        try:
            await bot.pin_chat_message(
                chat_id=chat_id, message_id=msg.message_id, disable_notification=True
            )
            logging.info(f"[commands] Создано и закреплено в {chat_id}")
        except Exception as e:
            logging.warning(f"[commands] Создано, но НЕ закреплено в {chat_id}: {e}")
    except Exception as e:
        logging.error(f"[commands] Не удалось отправить в {chat_id}: {e}")


async def ensure_pinned_commands(bot: Bot):
    s = load_settings()
    for key in ("GROUP_ID", "GROUP_TECH", "GROUP_REPORT"):
        chat_id = s.get(key)
        if chat_id:
            await _ensure_in_chat(bot, chat_id)