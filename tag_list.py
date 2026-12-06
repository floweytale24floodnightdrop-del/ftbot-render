# ============================================
# Файл: tag_list.py
# ============================================

from config_reader import load_admins
from database import get_user_admin_tag


def build_tag_list(role_filter: str, user_id: int = None) -> str:
    """
    Текстовый список тегов (без кнопок). Кнопки — в keyboards.admin_choice_keyboard.
    role_filter: 'общ' или 'поддержка'
    """
    admins = load_admins()
    current_admin = get_user_admin_tag(user_id) if user_id else None

    seen = set()
    unique = []
    for a in admins:
        if a["tag"] in seen:
            continue
        seen.add(a["tag"])
        unique.append(a)

    lines = []
    idx = 1
    for a in unique:
        role = a["role"]
        is_universal = role in ("ув", "универсал")
        if role_filter == "общ":
            if not (role == "общ" or is_universal):
                continue
        else:
            if not (role == "поддержка" or is_universal):
                continue

        if current_admin and a["tag"] == current_admin:
            lines.append(f"❌ #{a['tag']} — {a['gender']} — сейчас у тебя")
        else:
            lines.append(f"{idx}) #{a['tag']} — {a['gender']}")
            idx += 1

    if not lines:
        return "Пока нет доступных администраторов."
    return "\n".join(lines)


def get_admin_tags(admin_id: int) -> list:
    tags = []
    for a in load_admins():
        if a["id"] == admin_id:
            tags.append(a["tag"])
    return tags


def admin_greeting_text(admin_id: int) -> str:
    tags = get_admin_tags(admin_id)
    if len(tags) >= 2:
        tag_text = f"{tags[0]}, или же {tags[1]}"
    elif len(tags) == 1:
        tag_text = tags[0]
    else:
        tag_text = "админ"
    return (
        f"Здравствуй, {tag_text}\n"
        f"Твоё сообщение будет отослано в группу как и обычно. "
        f"Удачи сделать рекламу! Ну.. Либо просто протестировать бота 🌺"
    )