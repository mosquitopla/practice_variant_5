import math
import re
from datetime import date, timedelta
from typing import Optional

import database
from models import (
    CATEGORY_COLOR, CATEGORY_FORMAT, CATEGORY_LABELS, CATEGORY_PAPER,
    COMMENT_MAX_LENGTH, NAME_MAX_LENGTH, PRICE_CATEGORIES, STATUS_CANCELLED, STATUS_DELIVERED, STATUS_FLOW,
    STATUS_IN_PROGRESS, STATUS_LABELS, STATUS_NEW, STATUS_READY,
    Client, Order, PriceItem, PrintJob, check_deadline_range, check_plain_text,
)

NOT_IMPLEMENTED_MESSAGE = "Функція буде реалізована пізніше."
CANCEL_HINT = "(порожній ввід - скасувати)"


# --------------------------------------------------------------------------
# Допоміжні функції введення
# --------------------------------------------------------------------------

def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _short(raw: str, limit: int = 30) -> str:
    """Скорочує довгий ввід для повідомлення про помилку."""
    text = raw if raw.isprintable() else repr(raw)
    return text if len(text) <= limit else text[:limit] + "..."


_INT_RE = re.compile(r"-?[0-9]+")
MAX_INT_DIGITS = 18          # більше не поміщається в INTEGER SQLite


def _parse_int(raw: str) -> Optional[int]:
    """Перетворює рядок на ціле число; при помилці виводить повідомлення і дає None.

    Приймає лише ASCII-цифри з необов'язковим мінусом: «--1», «1e3», «١٢» відхиляються.
    Занадто довгі числа відхиляються до перетворення, бо не вміщаються в INTEGER SQLite.
    """
    if not _INT_RE.fullmatch(raw):
        print(f"Помилка: '{_short(raw)}' не є цілим числом.")
        return None
    if len(raw.lstrip("-")) > MAX_INT_DIGITS:
        print("Помилка: число занадто велике.")
        return None
    return int(raw)


def _parse_float(raw: str) -> Optional[float]:
    """Перетворює рядок на скінченне число (кома або крапка); при помилці виводить
    повідомлення. NaN, inf, арабські цифри та екзотичні формати відхиляються."""
    text = raw.replace(",", ".")
    if not (raw.isascii() and re.fullmatch(r"-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]{1,3})?", text)):
        print(f"Помилка: '{_short(raw)}' не є числом.")
        return None
    value = float(text)
    if not math.isfinite(value):
        print("Помилка: число занадто велике.")
        return None
    return value + 0.0       # -0 стає 0


def _ask_int(prompt: str) -> Optional[int]:
    """Читає ціле число. Повертає None і виводить помилку, якщо ввід некоректний."""
    raw = _ask(prompt)
    if not raw:
        print("Операцію скасовано.")
        return None
    return _parse_int(raw)


def _ask_date(prompt: str) -> Optional[date]:
    raw = _ask(prompt)
    if not raw:
        print("Операцію скасовано.")
        return None
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw):
            raise ValueError
        return date.fromisoformat(raw)
    except ValueError:
        print(f"Помилка: '{_short(raw)}' не є датою у форматі РРРР-ММ-ДД (наприклад, 2026-12-31).")
        return None


def _ask_search_text(prompt: str) -> Optional[str]:
    """Текст пошуку: порожній рядок означає «без пошуку» (повертається ''); для
    некоректного тексту (керівні символи, задовгий) виводиться помилка і дається None."""
    raw = _ask(prompt)
    try:
        check_plain_text(raw, "Текст пошуку", NAME_MAX_LENGTH)
    except ValueError as error:
        print(f"Помилка: {error}")
        return None
    return raw


def _ask_sort(options) -> Optional[tuple]:
    """Запитує поле й напрям сортування. options: список (ключ, назва).
    Повертає (ключ, за_спаданням) або None при некоректному виборі.
    Порожній ввід: перше поле зі списку, за зростанням."""
    menu = ", ".join(f"{i} - {label}" for i, (_, label) in enumerate(options, start=1))
    raw = _ask(f"Сортувати за: {menu} (Enter - {options[0][1]}): ")
    key = options[0][0]
    if raw:
        number = _parse_int(raw)
        if number is None:
            return None
        if not 1 <= number <= len(options):
            print(f"Помилка: оберіть число від 1 до {len(options)}.")
            return None
        key = options[number - 1][0]
    raw = _ask("Напрям: 1 - за зростанням, 2 - за спаданням (Enter - за зростанням): ")
    descending = False
    if raw:
        number = _parse_int(raw)
        if number is None:
            return None
        if number not in (1, 2):
            print("Помилка: оберіть 1 або 2.")
            return None
        descending = number == 2
    return key, descending


CLIENT_SORT_OPTIONS = [("id", "номером"), ("name", "іменем"), ("phone", "телефоном")]
ORDER_SORT_OPTIONS = [("id", "номером"), ("created", "датою створення"),
                      ("deadline", "терміном виконання"), ("total", "вартістю"),
                      ("client", "іменем клієнта")]


def _print_clients(clients) -> None:
    for client in clients:
        print(f"  {client}")


def _format_history(history) -> str:
    """Одним рядком: «створено ...; нове -> у друці ...»."""
    parts = []
    for change in history:
        if change.old_status is None:
            text = (f"створено зі статусом '{STATUS_LABELS[change.new_status]}' "
                    f"({change.changed_at})")
        else:
            text = (f"'{STATUS_LABELS[change.old_status]}' -> "
                    f"'{STATUS_LABELS[change.new_status]}' ({change.changed_at})")
        if change.comment:
            text += f" [{change.comment}]"
        parts.append(text)
    return "; ".join(parts)


def _print_order(order: Order, client_names: dict, history=None) -> None:
    name = client_names.get(order.client_id, "невідомий клієнт")
    print(f"{order}")
    print(f"    клієнт: {name}")
    for job in order.jobs:
        print(f"    - {job}")
    if history:
        print(f"    історія статусів: {_format_history(history)}")


# --------------------------------------------------------------------------
# UC1. Клієнти
# --------------------------------------------------------------------------

def add_client(connection) -> None:
    """UC1. Додати нового клієнта (INSERT у clients)."""
    print("=== Новий клієнт ===")
    name = _ask("Ім'я або назва компанії: ")
    phone = _ask("Телефон: ")
    email = _ask("Email (необов'язково): ") or None

    client = Client(name, phone, email)
    try:
        client.validate()
        database.insert_client(connection, client)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    print(f"Клієнта збережено. {client}")


def show_clients(connection) -> None:
    """Список клієнтів із пошуком за іменем, телефоном або email (без урахування
    регістру) і сортуванням (SELECT з clients; пошук і сортування виконує SQL)."""
    if not database.get_clients(connection):
        print("Список клієнтів порожній. Додайте клієнта через пункт 1.")
        return
    text = _ask_search_text("Пошук за іменем, телефоном або email (Enter - усі): ")
    if text is None:
        return
    chosen = _ask_sort(CLIENT_SORT_OPTIONS)
    if chosen is None:
        return
    sort, descending = chosen
    clients = database.search_clients(connection, text, sort, descending)
    if not clients:
        print(f"За запитом '{text}' клієнтів не знайдено.")
        return
    header = f"=== Клієнти ({len(clients)})"
    print(header + (f", пошук '{text}' ===" if text else " ==="))
    _print_clients(clients)


# --------------------------------------------------------------------------
# UC2. Замовлення
# --------------------------------------------------------------------------

def create_order(connection) -> None:
    """UC2. Створити замовлення (INSERT у orders, зв'язок із clients)."""
    clients = database.get_clients(connection)
    if not clients:
        print("Немає жодного клієнта. Спочатку додайте клієнта через пункт 1.")
        return
    print("=== Нове замовлення ===")
    _print_clients(clients)
    client_id = _ask_int(f"Номер клієнта {CANCEL_HINT}: ")
    if client_id is None:
        return
    if database.get_client(connection, client_id) is None:
        print(f"Помилка: клієнта з номером {client_id} не знайдено.")
        return

    deadline = _ask_date("Термін виконання (РРРР-ММ-ДД): ")
    if deadline is None:
        return
    try:
        check_deadline_range(deadline)
        order = Order(client_id=client_id, deadline=deadline)
        database.insert_order(connection, order)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    print(f"Замовлення створено. {order}")
    print("Додайте до нього позиції друку через пункт 4.")


def _choose_price_item(connection, category: str) -> Optional[PriceItem]:
    """Показує варіанти прайсу однієї категорії і просить обрати номер."""
    items = database.get_price_items(connection, category)
    print(f"\nОберіть {CATEGORY_LABELS[category]}:")
    for item in items:
        print(f"  {item.id}. {item}")
    item_id = _ask_int("Номер: ")
    if item_id is None:
        return None
    for item in items:
        if item.id == item_id:
            return item
    print(f"Помилка: номера {item_id} немає у списку ({CATEGORY_LABELS[category]}).")
    return None


def add_print_job(connection) -> None:
    """UC3 + UC4. Додати позицію друку з параметрами і порахувати вартість
    (INSERT у print_jobs, UPDATE orders.total_price)."""
    editable = [o for o in database.get_orders(connection) if o.can_edit()]
    if not editable:
        print("Немає замовлень, до яких можна додати позицію (потрібен статус 'нове'). "
              "Створіть замовлення через пункт 3.")
        return
    print("=== Нова позиція друку ===")
    names = database.get_client_names(connection)
    for order in editable:
        print(f"  #{order.id}: {names.get(order.client_id, '?')}, "
              f"термін {order.deadline.isoformat()}, вартість {order.total_price:.2f}")
    order_id = _ask_int(f"Номер замовлення {CANCEL_HINT}: ")
    if order_id is None:
        return
    order = database.get_order(connection, order_id)
    if order is None:
        print(f"Помилка: замовлення {order_id} не знайдено.")
        return
    if not order.can_edit():
        print("Помилка: замовлення вже в роботі, додати позицію не можна.")
        return

    product_type = _ask("Вид продукції (наприклад, флаєри): ")
    paper = _choose_price_item(connection, CATEGORY_PAPER)
    if paper is None:
        return
    fmt = _choose_price_item(connection, CATEGORY_FORMAT)
    if fmt is None:
        return
    color = _choose_price_item(connection, CATEGORY_COLOR)
    if color is None:
        return
    quantity = _ask_int("Тираж (ціле число від 1): ")
    if quantity is None:
        return

    try:
        job = PrintJob(order_id=order.id, product_type=product_type, quantity=quantity)
        job.calculate_price(paper, fmt, color)   # перевіряє вид продукції й тираж
        order.add_job(job)                       # перераховує суму замовлення
        database.insert_print_job(connection, order, job)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    print(f"Позицію збережено. {job}")
    print(f"Вартість замовлення #{order.id} тепер: {order.total_price:.2f}")


FILTER_STATUSES = STATUS_FLOW + [STATUS_CANCELLED]


def find_orders(connection) -> None:
    """UC6. Переглянути замовлення (SELECT з orders, print_jobs, clients)."""
    text = _ask_search_text("Пошук за іменем клієнта або видом продукції (Enter - без пошуку): ")
    if text is None:
        return
    print("Статуси: " + ", ".join(
        f"{i}={STATUS_LABELS[s]}" for i, s in enumerate(FILTER_STATUSES, start=1)))
    raw = _ask("Номер статусу для фільтра (Enter - показати всі): ")
    status = None
    if raw:
        if not (raw.isascii() and raw.isdecimal() and len(raw) <= 3
                and 1 <= int(raw) <= len(FILTER_STATUSES)):
            print(f"Помилка: введіть число від 1 до {len(FILTER_STATUSES)} або залиште порожнім.")
            return
        status = FILTER_STATUSES[int(raw) - 1]
    chosen = _ask_sort(ORDER_SORT_OPTIONS)
    if chosen is None:
        return
    sort, descending = chosen

    orders = database.search_orders(connection, text, status, sort, descending)
    if not orders:
        conditions = []
        if text:
            conditions.append(f"текст '{text}'")
        if status:
            conditions.append(f"статус '{STATUS_LABELS[status]}'")
        if conditions:
            print("За умовами (" + ", ".join(conditions) + ") замовлень не знайдено.")
        else:
            print("Список замовлень порожній. Створіть замовлення через пункт 3.")
        return
    names = database.get_client_names(connection)
    conditions = []
    if text:
        conditions.append(f"текст '{text}'")
    if status:
        conditions.append(f"статус '{STATUS_LABELS[status]}'")
    shown = ", ".join(conditions) if conditions else "без фільтрів"
    print(f"=== Замовлення ({len(orders)}): {shown} ===")
    for order in orders:
        _print_order(order, names, database.get_status_history(connection, order.id))


# --------------------------------------------------------------------------
# Етап 8. Редагування та видалення (UPDATE, DELETE)
#
# У кожній операції спочатку знаходимо об'єкт за ID (SELECT). Якщо ID не
# існує, виводиться повідомлення і нічого не змінюється. Після зміни дані
# читаються з БД заново, щоб показати те, що справді збережено.
# --------------------------------------------------------------------------

def _confirm(question: str) -> bool:
    """Підтвердження небезпечної дії: потрібно ввести 'так'."""
    answer = _ask(f"{question} Введіть 'так' для підтвердження: ").lower()
    if answer in ("так", "т", "y", "yes"):
        return True
    print("Операцію скасовано, дані не змінено.")
    return False


def _order_line(order: Order, names: dict) -> str:
    return (f"  #{order.id}: {names.get(order.client_id, '?')}, "
            f"статус '{STATUS_LABELS[order.status]}', "
            f"термін {order.deadline.isoformat()}, "
            f"позицій {len(order.jobs)}, вартість {order.total_price:.2f}")


def _pick_client(connection) -> Optional[Client]:
    """Показує клієнтів, просить ID і знаходить клієнта. None, якщо не вийшло."""
    clients = database.get_clients(connection)
    if not clients:
        print("Список клієнтів порожній. Додайте клієнта через пункт 1.")
        return None
    _print_clients(clients)
    client_id = _ask_int(f"Номер клієнта {CANCEL_HINT}: ")
    if client_id is None:
        return None
    client = database.get_client(connection, client_id)
    if client is None:
        print(f"Помилка: клієнта з номером {client_id} не знайдено.")
    return client


def _pick_order(connection) -> Optional[Order]:
    """Показує замовлення, просить ID і знаходить замовлення разом з позиціями."""
    orders = database.get_orders(connection)
    if not orders:
        print("Список замовлень порожній. Створіть замовлення через пункт 3.")
        return None
    names = database.get_client_names(connection)
    for order in orders:
        print(_order_line(order, names))
    order_id = _ask_int(f"Номер замовлення {CANCEL_HINT}: ")
    if order_id is None:
        return None
    order = database.get_order(connection, order_id)
    if order is None:
        print(f"Помилка: замовлення з номером {order_id} не знайдено.")
    return order


def _pick_job(order: Order) -> Optional[PrintJob]:
    """Показує позиції замовлення, просить ID позиції і знаходить її."""
    if not order.jobs:
        print(f"У замовленні #{order.id} немає позицій.")
        return None
    for job in order.jobs:
        print(f"  {job}")
    job_id = _ask_int(f"Номер позиції {CANCEL_HINT}: ")
    if job_id is None:
        return None
    for job in order.jobs:
        if job.id == job_id:
            return job
    print(f"Помилка: позиції з номером {job_id} у замовленні #{order.id} не знайдено.")
    return None


def _print_price_list(items) -> None:
    for category in (CATEGORY_PAPER, CATEGORY_FORMAT, CATEGORY_COLOR):
        print(f"  {CATEGORY_LABELS[category].capitalize()}:")
        for item in items:
            if item.category == category:
                print(f"    {item.id}. {item}")


# ---- клієнти ----

def edit_client(connection) -> None:
    """UPDATE клієнта: ім'я, телефон, email."""
    print("=== Редагування клієнта ===")
    client = _pick_client(connection)
    if client is None:
        return
    print(f"Поточні дані: {client}")
    print("Enter - залишити без змін; для email '-' очищає поле.")
    name = _ask(f"Ім'я [{client.name}]: ") or client.name
    phone = _ask(f"Телефон [{client.phone}]: ") or client.phone
    raw_email = _ask(f"Email [{client.email or 'немає'}]: ")
    email = None if raw_email == "-" else (raw_email or client.email)

    changed = Client(name, phone, email, id=client.id)
    try:
        changed.validate()
        database.update_client(connection, changed)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    print(f"Збережено. Дані в БД: {database.get_client(connection, client.id)}")


def delete_client(connection) -> None:
    """DELETE клієнта. Заборонено, якщо в нього є замовлення."""
    print("=== Видалення клієнта ===")
    client = _pick_client(connection)
    if client is None:
        return
    orders_count = database.count_orders_for_client(connection, client.id)
    if orders_count > 0:
        print(f"Помилка: клієнта видалити не можна: у нього є замовлення ({orders_count}). "
              "Спочатку видаліть їх.")
        return
    if not _confirm(f"Видалити {client}?"):
        return
    try:
        database.delete_client(connection, client.id)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    if database.get_client(connection, client.id) is None:
        print("Клієнта видалено.")


# ---- замовлення ----

def edit_order(connection) -> None:
    """UPDATE замовлення: термін виконання (статус змінюється окремою операцією)."""
    print("=== Редагування замовлення ===")
    order = _pick_order(connection)
    if order is None:
        return
    print(f"Поточний термін виконання: {order.deadline.isoformat()}")
    deadline = _ask_date("Новий термін (РРРР-ММ-ДД): ")
    if deadline is None:
        return
    try:
        order.change_deadline(deadline)
        database.update_order_deadline(connection, order)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    saved = database.get_order(connection, order.id)
    print(f"Збережено. Дані в БД: {saved}")


def delete_order(connection) -> None:
    """DELETE замовлення разом із позиціями. Лише для статусів 'нове' та 'скасоване'."""
    print("=== Видалення замовлення ===")
    order = _pick_order(connection)
    if order is None:
        return
    if not order.can_delete():
        print(f"Помилка: замовлення зі статусом '{STATUS_LABELS[order.status]}' видалити "
              "не можна: видаляти можна лише нові або скасовані.")
        return
    print(order)
    if not _confirm(f"Видалити замовлення #{order.id} разом з позиціями ({len(order.jobs)})?"):
        return
    try:
        database.delete_order(connection, order.id)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    if database.get_order(connection, order.id) is None:
        print(f"Замовлення #{order.id} і його позиції видалено.")


# ---- позиції друку ----

def edit_print_job(connection) -> None:
    """UPDATE позиції: вид продукції та тираж (вартість перераховується)."""
    print("=== Редагування позиції друку ===")
    order = _pick_order(connection)
    if order is None:
        return
    if not order.can_edit():
        print("Помилка: замовлення вже в роботі, змінювати позиції не можна.")
        return
    job = _pick_job(order)
    if job is None:
        return
    print("Enter - залишити без змін. Параметри друку (папір, формат, кольоровість) "
          "не змінюються: для цього видаліть позицію й додайте нову.")
    product_type = _ask(f"Вид продукції [{job.product_type}]: ") or None
    raw_quantity = _ask(f"Тираж [{job.quantity}]: ")
    quantity = None
    if raw_quantity:
        quantity = _parse_int(raw_quantity)
        if quantity is None:
            return
    try:
        job.update(product_type, quantity)
        order.recalc_total()
        database.update_print_job(connection, order, job)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    print(f"Збережено. Позиція в БД: {database.get_job(connection, job.id)}")
    print(f"Вартість замовлення #{order.id} тепер: "
          f"{database.get_order(connection, order.id).total_price:.2f}")


def delete_print_job(connection) -> None:
    """DELETE позиції друку. Лише для замовлення зі статусом 'нове'."""
    print("=== Видалення позиції друку ===")
    order = _pick_order(connection)
    if order is None:
        return
    if not order.can_edit():
        print("Помилка: замовлення вже в роботі, змінювати позиції не можна.")
        return
    job = _pick_job(order)
    if job is None:
        return
    if not _confirm(f"Видалити {job}?"):
        return
    try:
        order.remove_job(job.id)
        database.delete_print_job(connection, order, job.id)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    print("Позицію видалено.")
    print(f"Вартість замовлення #{order.id} тепер: "
          f"{database.get_order(connection, order.id).total_price:.2f}")


# ---- прайс ----

def add_price_item(connection) -> None:
    """INSERT рядка прайсу."""
    print("=== Новий рядок прайсу ===")
    categories = list(PRICE_CATEGORIES)
    for number, category in enumerate(categories, start=1):
        print(f"  {number}. {CATEGORY_LABELS[category]}")
    number = _ask_int(f"Категорія {CANCEL_HINT}: ")
    if number is None:
        return
    if not 1 <= number <= len(categories):
        print(f"Помилка: оберіть число від 1 до {len(categories)}.")
        return
    name = _ask("Назва: ")
    price = _parse_float(_ask("Ціна за одиницю: "))
    if price is None:
        return
    item = PriceItem(categories[number - 1], name, price)
    try:
        item.validate()
        database.insert_price_item(connection, item)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    print(f"Рядок прайсу збережено: #{item.id} {CATEGORY_LABELS[item.category]}, {item}")


def edit_price_item(connection) -> None:
    """UPDATE рядка прайсу: назва і ціна (категорія незмінна)."""
    print("=== Редагування прайсу ===")
    _print_price_list(database.get_price_items(connection))
    item_id = _ask_int(f"Номер рядка прайсу {CANCEL_HINT}: ")
    if item_id is None:
        return
    item = database.get_price_item(connection, item_id)
    if item is None:
        print(f"Помилка: рядка прайсу з номером {item_id} не знайдено.")
        return
    print("Enter - залишити без змін.")
    name = _ask(f"Назва [{item.name}]: ") or item.name
    raw_price = _ask(f"Ціна [{item.unit_price:.2f}]: ")
    price = item.unit_price
    if raw_price:
        price = _parse_float(raw_price)
        if price is None:
            return
    changed = PriceItem(item.category, name, price, id=item.id)
    try:
        changed.validate()
        database.update_price_item(connection, changed)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    print(f"Збережено. Дані в БД: {database.get_price_item(connection, item.id)}")
    print("Ціни в уже оформлених позиціях друку не змінилися.")


def delete_price_item(connection) -> None:
    """DELETE рядка прайсу. Заборонено, якщо він використовується в позиціях друку."""
    print("=== Видалення рядка прайсу ===")
    _print_price_list(database.get_price_items(connection))
    item_id = _ask_int(f"Номер рядка прайсу {CANCEL_HINT}: ")
    if item_id is None:
        return
    item = database.get_price_item(connection, item_id)
    if item is None:
        print(f"Помилка: рядка прайсу з номером {item_id} не знайдено.")
        return
    used = database.count_jobs_using_price_item(connection, item.id)
    if used > 0:
        print(f"Помилка: рядок прайсу видалити не можна: він використовується "
              f"в позиціях друку ({used}).")
        return
    if not _confirm(f"Видалити '{item}'?"):
        return
    try:
        database.delete_price_item(connection, item.id)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    if database.get_price_item(connection, item.id) is None:
        print("Рядок прайсу видалено.")


# --------------------------------------------------------------------------
# Заглушки (будуть реалізовані на наступних етапах)
# --------------------------------------------------------------------------

def _not_implemented(title: str) -> None:
    print(f"[{title}] {NOT_IMPLEMENTED_MESSAGE}")


def calculate_cost(connection) -> None:
    """UC4. Розрахувати вартість замовлення (окремий пункт меню)."""
    _not_implemented("Розрахувати вартість замовлення")


def show_report(connection) -> None:
    """UC7. Сформувати звіт."""
    _not_implemented("Звіт")


# --------------------------------------------------------------------------
# Етап 9. Основний бізнес-процес: виконання замовлення (UC5)
#
#   нове --(передати в друк)--> у друці --(позначити готовим)--> готове
#        --(видати клієнту)--> видане;   нове --(скасувати)--> скасоване
#
# Порядок кожного кроку: вибір замовлення -> перевірка правил (на копії в
# пам'яті) -> підтвердження -> зміна статусу в БД -> показ результату,
# прочитаного з БД. Опис: docs/business-process.md.
# --------------------------------------------------------------------------

STATUS_ACTION_LABELS = {
    STATUS_IN_PROGRESS: "Передати в друк",
    STATUS_READY: "Позначити готовим (друк завершено)",
}

CONFIRM_TEXT = {
    STATUS_IN_PROGRESS: "Передати замовлення #{id} в друк? Після цього позиції змінювати не можна.",
    STATUS_READY: "Позначити замовлення #{id} готовим?",
}

NEXT_STEP_HINT = {
    STATUS_IN_PROGRESS: "Коли друк завершиться, позначте замовлення готовим (пункт 6).",
    STATUS_READY: "Видайте замовлення клієнту (пункт 10).",
    STATUS_DELIVERED: "Замовлення виконано й закрито.",
    STATUS_CANCELLED: "Замовлення скасовано й закрито; його можна видалити в розділі «Керування даними».",
}

def _print_process_result(connection, order: Order, headline: str) -> None:
    """Показує результат операції за даними, прочитаними з БД."""
    client = database.get_client(connection, order.client_id)
    print(f"Готово: {headline}")
    if client:
        print(f"  Клієнт: {client.name}, тел. {client.phone}")
    print(f"  Термін виконання: {order.deadline.isoformat()}")
    for job in order.jobs:
        print(f"  - {job}")
    print(f"  Позицій: {len(order.jobs)}, вартість замовлення: {order.total_price:.2f}")
    if order.closed_at:
        print(f"  Закрито: {order.closed_at.isoformat()}")
    history = database.get_status_history(connection, order.id)
    print(f"  Історія статусів ({len(history)}): {_format_history(history)}")
    print(f"  {NEXT_STEP_HINT[order.status]}")


def change_order_status(connection) -> None:
    """UC5. Виконання замовлення: передати в друк і позначити готовим.
    Видача клієнту та скасування виконуються окремо (пункт 10)."""
    print("=== Виконання замовлення ===")
    orders = database.get_orders(connection)
    if not orders:
        print("Список замовлень порожній. Створіть замовлення через пункт 3.")
        return
    in_work = [o for o in orders if o.status in (STATUS_NEW, STATUS_IN_PROGRESS)]
    if not in_work:
        print("Немає замовлень для запуску в друк чи позначки «готове». "
              "Готові замовлення видаються через пункт 10.")
        return
    names = database.get_client_names(connection)
    for item in in_work:
        print(_order_line(item, names))
    order_id = _ask_int(f"Номер замовлення {CANCEL_HINT}: ")
    if order_id is None:
        return
    order = database.get_order(connection, order_id)
    if order is None:
        print(f"Помилка: замовлення з номером {order_id} не знайдено.")
        return
    if order.status == STATUS_READY:
        print(f"Помилка: замовлення #{order.id} уже готове. Видайте його через пункт 10.")
        return
    if order.is_closed():
        print(f"Помилка: замовлення #{order.id} має статус '{STATUS_LABELS[order.status]}', "
              "змінювати його статус не можна.")
        return

    _print_order(order, names, database.get_status_history(connection, order.id))

    old_status = order.status
    next_status = STATUS_FLOW[STATUS_FLOW.index(old_status) + 1]
    targets = ", ".join(f"'{STATUS_LABELS[t]}'" for t in order.allowed_next())
    print(f"Дозволені переходи зі статусу '{STATUS_LABELS[old_status]}': {targets}.")
    print("Доступні дії:")
    print(f"  1. {STATUS_ACTION_LABELS[next_status]}")
    number = _ask_int(f"Дія {CANCEL_HINT}: ")
    if number is None:
        return
    if number != 1:
        print("Помилка: оберіть число 1.")
        return

    # Перевірка бізнес-правил. Зміна робиться лише в пам'яті: якщо правило
    # порушене, у БД нічого не потрапляє, а користувач не отримує зайвого запиту підтвердження.
    try:
        order.change_status(next_status)
    except ValueError as error:
        print(f"Помилка: {error}")
        return

    if not _confirm(CONFIRM_TEXT[next_status].format(id=order.id)):
        return
    try:
        database.update_order_status(connection, order.id, old_status, order.status)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    saved = database.get_order(connection, order.id)
    _print_process_result(
        connection, saved,
        f"замовлення #{order.id}: статус змінено "
        f"'{STATUS_LABELS[old_status]}' -> '{STATUS_LABELS[saved.status]}'.")


def close_order(connection) -> None:
    """UC5. Завершення замовлення: видача клієнту або скасування.

    Обидві дії закривають замовлення. Залежно від дії в одній транзакції
    змінюються orders (статус і дата закриття) та order_status_history
    (запис із коментарем). Закрите замовлення повторно не завершується.
    """
    print("=== Завершення замовлення ===")
    orders = database.get_orders(connection)
    if not orders:
        print("Список замовлень порожній. Створіть замовлення через пункт 3.")
        return
    names = database.get_client_names(connection)
    for item in orders:
        print(_order_line(item, names))
    order_id = _ask_int(f"Номер замовлення {CANCEL_HINT}: ")
    if order_id is None:
        return
    order = database.get_order(connection, order_id)
    if order is None:
        print(f"Помилка: замовлення з номером {order_id} не знайдено.")
        return

    _print_order(order, names, database.get_status_history(connection, order.id))
    print("Доступні дії:")
    print("  1. Видати клієнту (завершити виконання)")
    print("  2. Скасувати замовлення")
    number = _ask_int(f"Дія {CANCEL_HINT}: ")
    if number is None:
        return
    if number not in (1, 2):
        print("Помилка: оберіть число від 1 до 2.")
        return

    # Перевірка, чи операцію можна завершити (лише в пам'яті, БД не чіпаємо).
    old_status = order.status
    try:
        order.complete() if number == 1 else order.cancel()
    except ValueError as error:
        print(f"Помилка: {error}")
        return

    if number == 1:
        note = _ask("Коментар до видачі (необов'язково): ")
        comment = note or None
        question = f"Видати замовлення #{order.id} клієнту? Після цього воно закривається."
        headline = (f"замовлення #{order.id} видано клієнту "
                    f"(статус '{STATUS_LABELS[old_status]}' -> 'видане').")
    else:
        reason = _ask("Причина скасування (обов'язково): ")
        if not reason:
            print("Помилка: вкажіть причину скасування.")
            return
        note = reason
        comment = f"Причина: {reason}"
        question = f"Скасувати замовлення #{order.id}? Цю дію не можна відмінити."
        headline = (f"замовлення #{order.id} скасовано "
                    f"(статус '{STATUS_LABELS[old_status]}' -> 'скасоване').")
    try:
        check_plain_text(note, "Причина скасування" if number == 2 else "Коментар",
                         COMMENT_MAX_LENGTH)
    except ValueError as error:
        print(f"Помилка: {error}")
        return

    if not _confirm(question):
        return
    try:
        database.update_order_status(
            connection, order.id, old_status, order.status, comment, order.closed_at)
    except ValueError as error:
        print(f"Помилка: {error}")
        return
    saved = database.get_order(connection, order.id)
    _print_process_result(connection, saved, headline)


# --------------------------------------------------------------------------
# Приклади об'єктів (без БД)
# --------------------------------------------------------------------------

def create_sample_objects():
    """Створює приклади об'єктів усіх чотирьох класів (без збереження в БД).

    Повертає кортеж (клієнт, прайс, замовлення).
    """
    client = Client("Іван Петренко", "+380501112233", "ivan@example.com", id=1)

    price = {
        "paper": PriceItem(CATEGORY_PAPER, "Офсетний 80 г/м2", 2.00, id=1),
        "format": PriceItem(CATEGORY_FORMAT, "A5", 1.50, id=2),
        "color": PriceItem(CATEGORY_COLOR, "Кольоровий 4+0", 3.00, id=3),
        "paper_glossy": PriceItem(CATEGORY_PAPER, "Крейдований 130 г/м2", 3.50, id=4),
        "format_a6": PriceItem(CATEGORY_FORMAT, "A6", 0.70, id=5),
        "color_bw": PriceItem(CATEGORY_COLOR, "Чорно-білий", 1.00, id=6),
    }

    order = Order(client_id=client.id, deadline=date.today() + timedelta(days=5), id=1)

    flyers = PrintJob(order_id=None, product_type="Флаєри", quantity=100, id=1)
    flyers.calculate_price(price["paper"], price["format"], price["color"])
    order.add_job(flyers)

    cards = PrintJob(order_id=None, product_type="Візитки", quantity=500, id=2)
    cards.calculate_price(price["paper_glossy"], price["format_a6"], price["color_bw"])
    order.add_job(cards)

    return client, price, order


def demo_models() -> None:
    """Показує створення об'єктів і виклик методів усіх класів."""
    client, price, order = create_sample_objects()

    print("--- Створені об'єкти ---")
    print(client)
    for item in price.values():
        print(f"{item.category:>7}: {item}")
    for job in order.jobs:
        print(job)
    print(order)

    print("\n--- Життєвий цикл замовлення ---")
    print("can_edit() у статусі 'нове':", order.can_edit())
    for status in (STATUS_IN_PROGRESS, STATUS_READY, STATUS_DELIVERED):
        order.change_status(status)
        print("->", order)
    print("can_edit() після видачі:", order.can_edit())

    print("\n--- Приклади відхилених дій ---")
    attempts = [
        ("порожнє ім'я клієнта", lambda: Client("", "123").validate()),
        ("тираж 0", lambda: PrintJob(None, "Плакати", 0).validate()),
        ("позиція в видане замовлення", lambda: order.add_job(PrintJob(None, "Y", 1))),
        ("термін раніше дати створення",
         lambda: Order(1, date.today() - timedelta(days=1))),
    ]
    for label, action in attempts:
        try:
            action()
        except ValueError as error:
            print(f"відхилено ({label}): {error}")


if __name__ == "__main__":
    demo_models()
