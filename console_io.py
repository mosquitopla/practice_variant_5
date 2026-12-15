"""Консольне введення: читання й розбір значень, які вводить користувач.

Функції не знають про предметну область (замовлення, клієнтів) і про базу даних:
вони лише питають, перевіряють формат і виводять повідомлення про помилку.
Некоректний ввід дає None, а програма повертається до меню (docs/validation.md).
"""

import math
import re
from datetime import date
from typing import Optional

from models import NAME_MAX_LENGTH, check_plain_text

CANCEL_HINT = "(порожній ввід - скасувати)"
MAX_INT_DIGITS = 18          # більше не поміщається в INTEGER SQLite
_INT_RE = re.compile(r"-?[0-9]+")


def ask(prompt: str) -> str:
    return input(prompt).strip()


def short(raw: str, limit: int = 30) -> str:
    """Скорочує довгий ввід для повідомлення про помилку."""
    text = raw if raw.isprintable() else repr(raw)
    return text if len(text) <= limit else text[:limit] + "..."


def parse_int(raw: str) -> Optional[int]:
    """Перетворює рядок на ціле число; при помилці виводить повідомлення і дає None.

    Приймає лише ASCII-цифри з необов'язковим мінусом: «--1», «1e3», «١٢» відхиляються.
    Занадто довгі числа відхиляються до перетворення, бо не вміщаються в INTEGER SQLite.
    """
    if not _INT_RE.fullmatch(raw):
        print(f"Помилка: '{short(raw)}' не є цілим числом.")
        return None
    if len(raw.lstrip("-")) > MAX_INT_DIGITS:
        print("Помилка: число занадто велике.")
        return None
    return int(raw)


def parse_float(raw: str) -> Optional[float]:
    """Перетворює рядок на скінченне число (кома або крапка); при помилці виводить
    повідомлення. NaN, inf, арабські цифри та екзотичні формати відхиляються."""
    text = raw.replace(",", ".")
    if not (raw.isascii() and re.fullmatch(r"-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]{1,3})?", text)):
        print(f"Помилка: '{short(raw)}' не є числом.")
        return None
    value = float(text)
    if not math.isfinite(value):
        print("Помилка: число занадто велике.")
        return None
    return value + 0.0       # -0 стає 0


def ask_int(prompt: str) -> Optional[int]:
    """Читає ціле число. Повертає None і виводить помилку, якщо ввід некоректний."""
    raw = ask(prompt)
    if not raw:
        print("Операцію скасовано.")
        return None
    return parse_int(raw)


def ask_date(prompt: str) -> Optional[date]:
    raw = ask(prompt)
    if not raw:
        print("Операцію скасовано.")
        return None
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw):
            raise ValueError
        return date.fromisoformat(raw)
    except ValueError:
        print(f"Помилка: '{short(raw)}' не є датою у форматі РРРР-ММ-ДД (наприклад, 2026-12-31).")
        return None


def ask_search_text(prompt: str) -> Optional[str]:
    """Текст пошуку: порожній рядок означає «без пошуку» (повертається ''); для
    некоректного тексту (керівні символи, задовгий) виводиться помилка і дається None."""
    raw = ask(prompt)
    try:
        check_plain_text(raw, "Текст пошуку", NAME_MAX_LENGTH)
    except ValueError as error:
        print(f"Помилка: {error}")
        return None
    return raw


def ask_sort(options) -> Optional[tuple]:
    """Запитує поле й напрям сортування. options: список (ключ, назва).
    Повертає (ключ, за_спаданням) або None при некоректному виборі.
    Порожній ввід: перше поле зі списку, за зростанням."""
    menu = ", ".join(f"{i} - {label}" for i, (_, label) in enumerate(options, start=1))
    raw = ask(f"Сортувати за: {menu} (Enter - {options[0][1]}): ")
    key = options[0][0]
    if raw:
        number = parse_int(raw)
        if number is None:
            return None
        if not 1 <= number <= len(options):
            print(f"Помилка: оберіть число від 1 до {len(options)}.")
            return None
        key = options[number - 1][0]
    raw = ask("Напрям: 1 - за зростанням, 2 - за спаданням (Enter - за зростанням): ")
    descending = False
    if raw:
        number = parse_int(raw)
        if number is None:
            return None
        if number not in (1, 2):
            print("Помилка: оберіть 1 або 2.")
            return None
        descending = number == 2
    return key, descending


def confirm(question: str) -> bool:
    """Підтвердження небезпечної дії: потрібно ввести 'так'."""
    answer = ask(f"{question} Введіть 'так' для підтвердження: ").lower()
    if answer in ("так", "т", "y", "yes"):
        return True
    print("Операцію скасовано, дані не змінено.")
    return False
