# ============================================
# Файл: message_ids.py
# Хранилище ID сообщений в ЛС ПЗ (для удаления при /start).
# Формат строки: user_id message_id kind
# kind: bot | user
# Рассылки сюда НЕ пишутся (вариант Б).
# ============================================

import os
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE_DIR, "message_ids.log")

_lock = threading.Lock()


def _read_all() -> list[tuple[int, int, str]]:
    if not os.path.exists(PATH):
        return []
    rows = []
    with _lock:
        with open(PATH, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) < 3:
                    continue
                try:
                    rows.append((int(parts[0]), int(parts[1]), parts[2]))
                except ValueError:
                    continue
    return rows


def _write_all(rows: list[tuple[int, int, str]]):
    with _lock:
        with open(PATH, "w", encoding="utf-8") as f:
            for user_id, msg_id, kind in rows:
                f.write(f"{user_id} {msg_id} {kind}\n")


def add(user_id: int, message_id: int, kind: str = "bot"):
    """Добавить ID сообщения в файл."""
    with _lock:
        with open(PATH, "a", encoding="utf-8") as f:
            f.write(f"{user_id} {message_id} {kind}\n")


def get_for_user(user_id: int) -> list[tuple[int, int, str]]:
    """Все ID сообщений пользователя: [(message_id, kind), ...]."""
    result = []
    for uid, mid, kind in _read_all():
        if uid == user_id:
            result.append((mid, kind))
    return result


def remove_for_user(user_id: int):
    """Удалить все записи пользователя из файла."""
    rows = _read_all()
    rows = [r for r in rows if r[0] != user_id]
    _write_all(rows)


def remove_ids(user_id: int, message_ids: set[int]):
    """Удалить конкретные message_id пользователя из файла."""
    rows = _read_all()
    rows = [r for r in rows if not (r[0] == user_id and r[1] in message_ids)]
    _write_all(rows)