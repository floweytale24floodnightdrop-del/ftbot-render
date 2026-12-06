# ============================================
# Файл: bot.py
# ============================================

import asyncio
import logging
import os
import time
from logging.handlers import RotatingFileHandler
from datetime import datetime
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.types import ErrorEvent

from config_reader import (
    load_settings, load_admins, load_greeting,
    refresh_admin_usernames,
)
import start, menu, user_message, admin_reply, broadcast, stats, reactions, owner_commands
from report import ensure_report_topics, send_report_admins, send_report_custom, send_report_error
from commands_info import ensure_pinned_commands
from database import (
    cleanup_old_links, cleanup_old_requests, cleanup_old_activity, vacuum_db,
)
from middlewares import FreezeMiddleware

handler = RotatingFileHandler("bot.log", maxBytes=10 * 1024 * 1024, backupCount=3, encoding="utf-8")
handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler, logging.StreamHandler()])

FREEZE_STATE = {"frozen": False}
FREEZE_SECONDS = 15

WATCHED_EXTS = (".py",)
WATCHED_LOGS = {
    "Админы.log", "Настройки.log", "Приветствие.log",
    "ПриветствиеПауза.log", "Анкетница.log", "ТехПоддержка.log",
}

_MAIN_LOOP: asyncio.AbstractEventLoop | None = None
_BOT_REF: Bot | None = None


class ConfigWatcher(FileSystemEventHandler):
    def on_modified(self, event):
        if event.is_directory:
            return
        filename = os.path.basename(event.src_path)
        if filename == "bot.py":
            return
        is_py = event.src_path.endswith(WATCHED_EXTS)
        is_log = filename in WATCHED_LOGS
        if not (is_py or is_log):
            return
        self._trigger(filename)

    def on_created(self, event):
        if event.is_directory:
            return
        filename = os.path.basename(event.src_path)
        if event.src_path.endswith(WATCHED_EXTS) or filename in WATCHED_LOGS:
            self._trigger(filename)

    def _trigger(self, filename: str):
        if _MAIN_LOOP is None or _BOT_REF is None:
            return
        asyncio.run_coroutine_threadsafe(_on_file_changed(filename), _MAIN_LOOP)


async def _on_file_changed(filename: str):
    if FREEZE_STATE["frozen"]:
        return
    FREEZE_STATE["frozen"] = True
    logging.info(f"[watcher] Изменён {filename}, заморозка на {FREEZE_SECONDS} сек")
    try:
        try:
            await send_report_custom(
                _BOT_REF,
                f"⚠️ <b>Файл изменён:</b> <code>{filename}</code>\n"
                f"🕒 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"🧊 Бот заморожен на {FREEZE_SECONDS} секунд, потом продолжит работу."
            )
        except Exception as e:
            logging.error(f"[watcher report] {e}")
        try:
            from config_reader import _cache
            _cache.clear()
        except Exception:
            pass
        await asyncio.sleep(FREEZE_SECONDS)
    finally:
        FREEZE_STATE["frozen"] = False
        logging.info(f"[watcher] Разморозка после {filename}")


async def main():
    global _MAIN_LOOP, _BOT_REF

    print("📂 Загружаю настройки...")
    settings = load_settings()
    token = settings["BOT_TOKEN"]
    group_id = settings["GROUP_ID"]

    if not token or token.startswith("ВСТАВЬ"):
        print("❌ BOT_TOKEN не указан")
        return
    if not isinstance(group_id, int) or group_id == 0:
        print("❌ GROUP_ID не указан")
        return

    load_greeting()
    admins = load_admins()
    print(f"✅ Админов: {len(admins)}")

    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()

    _MAIN_LOOP = asyncio.get_running_loop()
    _BOT_REF = bot

    dp.update.outer_middleware(FreezeMiddleware(FREEZE_STATE))

    @dp.error()
    async def on_error(event: ErrorEvent, bot: Bot):
        exc = event.exception
        logging.error(f"[global error] {type(exc).__name__}: {exc}", exc_info=exc)
        try:
            await send_report_error(bot, f"{type(exc).__name__}: {exc}")
        except Exception as e:
            logging.error(f"[on_error report] {e}")
        try:
            upd = event.update
            target = getattr(upd, "message", None) or getattr(upd, "callback_query", None)
            if target and hasattr(target, "answer"):
                await target.answer("🥀 Произошла ошибка. Администрация уже уведомлена.")
        except Exception:
            pass

    try:
        await refresh_admin_usernames(bot)
    except Exception as e:
        print(f"⚠️ Не удалось получить username админов: {e}")

    try:
        await ensure_report_topics(bot)
    except Exception as e:
        print(f"⚠️ Не удалось создать темы отчёта: {e}")

    try:
        await send_report_admins(bot)
    except Exception as e:
        print(f"⚠️ Не удалось заполнить тему «Админы»: {e}")

    try:
        await ensure_pinned_commands(bot)
    except Exception as e:
        print(f"⚠️ Не удалось закрепить список команд: {e}")

    try:
        await bot.delete_my_commands()
    except Exception as e:
        print(f"⚠️ Не удалось очистить команды: {e}")

    dp.include_router(start.router)
    dp.include_router(menu.router)
    dp.include_router(admin_reply.router)
    dp.include_router(owner_commands.router)
    dp.include_router(broadcast.router)
    dp.include_router(stats.router)
    dp.include_router(reactions.router)
    dp.include_router(user_message.router)

    observer = Observer()
    observer.schedule(ConfigWatcher(), path=os.path.dirname(os.path.abspath(__file__)), recursive=False)
    observer.start()
    print(f"👀 Слежу за изменениями .py и конфигов, заморозка {FREEZE_SECONDS} сек")

    report_task = asyncio.create_task(periodic_admins_report(bot))
    cleanup_task = asyncio.create_task(periodic_cleanup())

    print("=" * 40)
    print("🤖 FT24gram запущен!")
    print(f"📨 Группа: {group_id}")
    print("=" * 40)

    try:
        await dp.start_polling(
            bot,
            allowed_updates=["message", "callback_query", "message_reaction"],
        )
    finally:
        observer.stop()
        observer.join()
        report_task.cancel()
        cleanup_task.cancel()
        await bot.session.close()


async def periodic_admins_report(bot: Bot):
    await asyncio.sleep(60)
    while True:
        try:
            await send_report_admins(bot)
        except Exception as e:
            logging.error(f"[periodic_admins] {e}")
            try:
                await send_report_error(bot, f"periodic_admins: {e}")
            except Exception:
                pass
        await asyncio.sleep(30 * 60)


async def periodic_cleanup():
    await asyncio.sleep(300)
    while True:
        try:
            cleanup_old_links(days=30)
            cleanup_old_requests(days=90)
            cleanup_old_activity(days=90)
            vacuum_db()
        except Exception as e:
            logging.error(f"[periodic_cleanup] {e}")
            try:
                if _BOT_REF:
                    await send_report_error(_BOT_REF, f"periodic_cleanup: {e}")
            except Exception:
                pass
        await asyncio.sleep(24 * 3600)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Остановлен.")
    except Exception as e:
        print(f"\n❌ Ошибка: {e}")