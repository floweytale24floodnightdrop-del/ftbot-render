# ============================================
# Файл: menu.py
# ============================================

from aiogram import Router, F
from aiogram.types import CallbackQuery
from config_reader import (
    load_anketa, load_techsupport, load_settings,
    load_greeting_pause, load_greeting, load_admins,
    find_admin_by_tag,
)
from keyboards import (
    main_bot_menu, paused_menu, banned_menu, main_menu,
    bio_keyboard, admin_choice_keyboard,
)
from database import (
    get_user_admin_tag, set_paused, mark_resumed, set_mode, clear_mode,
    get_ban, ban_remaining_text, get_mode, set_user_admin_tag,
    inc_admin_chosen, save_bot_notice, set_user_private,
)
from tag_list import build_tag_list

router = Router()


async def replace_message(call: CallbackQuery, text: str, reply_markup=None):
    await call.message.answer(text, reply_markup=reply_markup)
    try:
        await call.message.delete()
    except Exception as e:
        print(f"[replace_message] Не удалось удалить: {e}")


@router.callback_query(F.data == "ban_tech")
async def ban_tech(call: CallbackQuery):
    await call.answer()
    b = get_ban(call.from_user.id)
    if b and b[1]:
        await call.answer("Вам недоступна техподдержка.", show_alert=True)
        return
    set_mode(call.from_user.id, "tech")
    await replace_message(call, load_techsupport())


@router.callback_query(F.data == "ban_refresh")
async def ban_refresh(call: CallbackQuery):
    await call.answer()
    user_id = call.from_user.id
    b = get_ban(user_id)
    if not b:
        await call.answer("Бан снят", show_alert=False)
        return
    until_str, permanent = b
    if permanent:
        text = ("Прости, но ты отлучён от обители 🥀\n"
                "Если желаешь оспорить своё наказание, воззови к нам в службу поддержки\n"
                "Твоё отлучение будет снято... да блин, оно почему-то никогда не будет снято.")
        await replace_message(call, text, reply_markup=banned_menu(permanent=True))
    else:
        text = (f"Прости, но ты отлучён от обители 🥀\n"
                f"Если желаешь оспорить своё наказание, воззови к нам в службу поддержки\n"
                f"Твоё отлучение будет снято через {ban_remaining_text(user_id)}")
        await replace_message(call, text, reply_markup=banned_menu(permanent=False))


@router.callback_query(F.data == "menu_tech")
async def menu_tech(call: CallbackQuery):
    await call.answer()
    set_mode(call.from_user.id, "tech")
    await replace_message(call, load_techsupport())


@router.callback_query(F.data == "menu_anketa")
async def menu_anketa(call: CallbackQuery):
    await call.answer()
    set_mode(call.from_user.id, "anketa")
    await replace_message(call, load_anketa())


@router.callback_query(F.data == "menu_main")
async def menu_main(call: CallbackQuery):
    await call.answer()
    clear_mode(call.from_user.id)
    await replace_message(call, "Выбери что ты именно имеешь", reply_markup=main_bot_menu())


@router.callback_query(F.data == "main_chat")
async def main_chat(call: CallbackQuery):
    await call.answer()
    clear_mode(call.from_user.id)
    await replace_message(
        call,
        "✨ Избери своего личного служителя\n"
        "Вознеси знамение служителя вручную, например <code>#тег</code>\n"
        "Либо нажми «🎲 Случайный служитель»\n\n"
        f"{build_tag_list('общ', call.from_user.id)}",
        reply_markup=admin_choice_keyboard(),
    )


@router.callback_query(F.data == "main_support")
async def main_support(call: CallbackQuery):
    await call.answer()
    clear_mode(call.from_user.id)
    await replace_message(
        call,
        "🧸 Избери служителя поддержки\n"
        "Вознеси знамение служителя вручную, например <code>#тег</code>\n"
        "Либо нажми «🎲 Случайный служитель»\n\n"
        f"{build_tag_list('поддержка', call.from_user.id)}",
        reply_markup=admin_choice_keyboard(),
    )


@router.callback_query(F.data == "cancel_choice")
async def cancel_choice(call: CallbackQuery):
    await call.answer()
    clear_mode(call.from_user.id)
    await replace_message(call, load_greeting(), reply_markup=main_menu())


@router.callback_query(F.data == "random_admin")
async def random_admin(call: CallbackQuery):
    await call.answer()
    user_id = call.from_user.id

    set_paused(user_id, 0)
    clear_mode(user_id)
    set_mode(user_id, "random_wait")

    await replace_message(
        call,
        "🎲 Ты избрал случайного служителя.\n\n"
        "Напиши любое послание, чтобы служители тебя узрели 🧸",
    )


@router.callback_query(F.data == "change_admin")
async def change_admin(call: CallbackQuery):
    await call.answer()
    set_paused(call.from_user.id, 0)
    clear_mode(call.from_user.id)
    set_user_private(call.from_user.id, False, None)
    await replace_message(
        call,
        "Выбери путь служителя:\n"
        "🗣️ Беседа — для праздных разговоров\n"
        "🫂 Поддержка — для душевной помощи",
        reply_markup=main_bot_menu(),
    )


@router.callback_query(F.data == "settings")
async def settings(call: CallbackQuery):
    await call.answer()
    user_id = call.from_user.id
    current_mode = get_mode(user_id)
    set_paused(user_id, 1)
    if current_mode in ("anketa", "tech"):
        await call.message.answer(load_greeting(), reply_markup=main_menu())
        try:
            await call.message.delete()
        except Exception:
            pass
    else:
        await call.message.answer(load_greeting_pause(), reply_markup=paused_menu())
    settings_data = load_settings()
    group_id = settings_data["GROUP_ID"]
    nick = call.from_user.full_name or "клиент"
    try:
        notice = await call.bot.send_message(chat_id=group_id, text=f"{nick} приостановил общение💩🤬🤮")
        save_bot_notice(notice.message_id, group_id)
    except Exception as e:
        print(f"[settings] Ошибка: {e}")


@router.callback_query(F.data == "resume_chat")
async def resume_chat(call: CallbackQuery):
    await call.answer()
    user_id = call.from_user.id
    set_paused(user_id, 0)
    mark_resumed(user_id, 1)
    admin_tag = get_user_admin_tag(user_id)
    admin_username = f"#{admin_tag}" if admin_tag else "админ"
    nick = call.from_user.full_name or "клиент"
    group_id = load_settings()["GROUP_ID"]
    try:
        notice = await call.bot.send_message(
            chat_id=group_id,
            text=f"{nick} возобновил общение и ждёт тебя {admin_username}",
        )
        save_bot_notice(notice.message_id, group_id)
    except Exception as e:
        print(f"[resume_chat] Ошибка: {e}")
    await call.message.answer(
        "Беседа возобновлена ✨ \nНапиши послание со знамением служителя, чтобы продолжить."
    )