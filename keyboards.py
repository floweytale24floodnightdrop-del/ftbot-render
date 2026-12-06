# ============================================
# Файл: keyboards.py
# ============================================

from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton,
)


def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🪽 Служба поддержки", callback_data="menu_tech", style="primary")],
        [InlineKeyboardButton(text="🪽 Анкета", callback_data="menu_anketa", style="primary")],
        [InlineKeyboardButton(text="🪽 Основная обитель", callback_data="menu_main", style="primary")],
    ])


def main_bot_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✨ Беседа", callback_data="main_chat", style="primary")],
        [InlineKeyboardButton(text="🧸 Поддержка", callback_data="main_support", style="primary")],
    ])


def admin_message_buttons():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧷 Оставить свидетельство", url="https://t.me/BrokenTearsChanel/18", style="primary")],
        [InlineKeyboardButton(text="🧷 Настройки", callback_data="settings", style="primary")],
    ])


def admin_message_buttons_tech():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧷 Настройки", callback_data="settings", style="primary")],
    ])


def paused_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🪽 Служба поддержки", callback_data="menu_tech", style="primary")],
        [InlineKeyboardButton(text="🪽 Анкета", callback_data="menu_anketa", style="primary")],
        [InlineKeyboardButton(text="✨ Продолжить беседу", callback_data="resume_chat", style="primary")],
        [InlineKeyboardButton(text="🧸 Сменить служителя", callback_data="change_admin", style="primary")],
    ])


def banned_menu(permanent: bool = False):
    buttons = []
    if not permanent:
        buttons.append([InlineKeyboardButton(
            text="🪽 Служба поддержки", callback_data="ban_tech", style="primary"
        )])
    buttons.append([InlineKeyboardButton(
        text="⚡Обновить⚡", callback_data="ban_refresh", style="primary"
    )])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_choice_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="⭐ Отменить", callback_data="cancel_choice", style="primary"),
            InlineKeyboardButton(text="👥 Случайный служитель", callback_data="random_admin", style="primary"),
        ],
    ])


def bio_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 Сменить служителя", callback_data="change_admin", style="primary")],
    ])


def reset_reply_keyboard():
    """
    Reply-клавиатура «🖤Рестарт🖤» — одна кнопка, is_persistent=True.
    """
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🖤Рестарт🖤")]],
        resize_keyboard=True,
        is_persistent=True,
    )