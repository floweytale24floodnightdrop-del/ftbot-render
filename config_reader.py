# ============================================
# Файл: config_reader.py
# ============================================

import os
import time
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_cache = {}

_username_cache = {}
_username_name_cache = {}
_username_cache_ts = 0
USERNAME_CACHE_TTL = 3600


def _path(filename: str) -> str:
    return os.path.join(BASE_DIR, filename)

def _read_lines(filename: str):
    path = _path(filename)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Не найден файл: {path}")
    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    return [l.strip() for l in lines if l.strip() and not l.strip().startswith("#")]

def load_settings(refresh=False) -> dict:
    if not refresh and "settings" in _cache:
        return _cache["settings"]
    path = _path("Настройки.log")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Не найден файл: {path}")
    settings = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            settings[k.strip()] = v.strip()

    # Переопределение из переменных окружения (Render)
    for key in ("BOT_TOKEN", "GROUP_ID", "GROUP_ANKETA", "GROUP_TECH",
                "GROUP_REPORT", "BOT_NAME", "ANSWER_USER", "NORM_MSGS"):
        env_val = os.environ.get(key)
        if env_val is not None:
            settings[key] = env_val

    for key in ("GROUP_ID", "GROUP_ANKETA", "GROUP_TECH", "GROUP_REPORT"):
        if key in settings:
            try:
                settings[key] = int(settings[key])
            except (ValueError, TypeError):
                raise ValueError(f"{key} должен быть числом")
    if "NORM_MSGS" in settings:
        try:
            settings["NORM_MSGS"] = int(settings["NORM_MSGS"])
        except (ValueError, TypeError):
            settings["NORM_MSGS"] = 50
    else:
        settings["NORM_MSGS"] = 50
    _cache["settings"] = settings
    return settings

def load_greeting(refresh=False) -> str:
    if not refresh and "greeting" in _cache:
        return _cache["greeting"]
    g = "\n".join(_read_lines("Приветствие.log"))
    _cache["greeting"] = g
    return g

def load_greeting_pause(refresh=False) -> str:
    if not refresh and "greeting_pause" in _cache:
        return _cache["greeting_pause"]
    g = "\n".join(_read_lines("ПриветствиеПауза.log"))
    _cache["greeting_pause"] = g
    return g

def load_anketa(refresh=False) -> str:
    if not refresh and "anketa" in _cache:
        return _cache["anketa"]
    t = "\n".join(_read_lines("Анкетница.log"))
    _cache["anketa"] = t
    return t

def load_techsupport(refresh=False) -> str:
    if not refresh and "techsupport" in _cache:
        return _cache["techsupport"]
    t = "\n".join(_read_lines("ТехПоддержка.log"))
    _cache["techsupport"] = t
    return t

def load_admins(refresh=False) -> list:
    if not refresh and "admins" in _cache:
        return _cache["admins"]
    admins = []
    for line in _read_lines("Админы.log"):
        parts = line.split()
        if len(parts) < 4:
            continue
        try:
            role = parts[3]
            is_owner = False
            if len(parts) >= 5 and parts[4].lower() in ("влд", "owner"):
                is_owner = True
            admins.append({
                "id": int(parts[0]),
                "tag": parts[1].lstrip("#").lower(),
                "gender": parts[2],
                "role": role,
                "owner": is_owner,
            })
        except ValueError:
            continue
    _cache["admins"] = admins
    return admins

def is_admin(user_id: int) -> bool:
    return any(a["id"] == user_id for a in load_admins())

def is_owner(user_id: int) -> bool:
    return any(a["id"] == user_id and a["owner"] for a in load_admins())

def get_admin_info(user_id: int):
    for a in load_admins():
        if a["id"] == user_id:
            return a
    return None

def find_admin_by_tag(tag: str):
    tag = tag.lstrip("#").lower()
    for a in load_admins():
        if a["tag"] == tag:
            return a
    return None

def get_admin_id_by_tag(tag: str):
    a = find_admin_by_tag(tag)
    return a["id"] if a else None

# ============ КЭШ USERNAME / ИМЁН ============
async def refresh_admin_usernames(bot):
    global _username_cache, _username_name_cache, _username_cache_ts
    cache = {}
    names = {}
    for a in load_admins():
        try:
            chat = await bot.get_chat(a["id"])
            if chat.username:
                cache[a["id"]] = chat.username.lower()
            if chat.full_name:
                names[a["id"]] = chat.full_name
        except Exception as e:
            print(f"[refresh_admin_usernames] {a['id']}: {e}")
    _username_cache = cache
    _username_name_cache = names
    _username_cache_ts = time.time()
    print(f"[refresh_admin_usernames] Обновлено username: {len(cache)}, имён: {len(names)}")

async def ensure_usernames_fresh(bot):
    if time.time() - _username_cache_ts > USERNAME_CACHE_TTL:
        await refresh_admin_usernames(bot)

def get_admin_usernames() -> set:
    return set(_username_cache.values())

def get_admin_ids() -> set:
    return {a["id"] for a in load_admins()}

def get_username_by_id(admin_id: int):
    return _username_cache.get(admin_id)

def get_name_by_id(admin_id: int):
    return _username_name_cache.get(admin_id)

def admin_mention(admin_id: int, tag: str = None) -> str:
    if not admin_id:
        return f"#{tag}" if tag else "админ"
    username = get_username_by_id(admin_id)
    if username:
        return f"@{username}"
    name = get_name_by_id(admin_id) or str(admin_id)
    return f'<a href="tg://user?id={admin_id}">{name}</a>'

def check_no_admin_username(text: str) -> bool:
    if not text:
        return True
    low = text.lower()
    for name in get_admin_usernames():
        if f"@{name}" in low:
            return False
    ids = get_admin_ids()
    for num_str in re.findall(r"\b\d{6,}\b", text):
        try:
            if int(num_str) in ids:
                return False
        except ValueError:
            pass
    return True