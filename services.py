"""Функції програми (сервісний рівень).

Відповідають варіантам використання UC1-UC7 (docs/use-case.png). Кожна функція
меню отримує з'єднання з БД (connection), питає в користувача дані, перевіряє
їх через класи з models.py і зберігає/читає через database.py.

Реалізовано (етап 7): додавання й перегляд клієнтів, створення замовлення,
додавання позиції друку з розрахунком вартості, перегляд замовлень.
Решта пунктів меню лишається тимчасовими заглушками.

Приклади об'єктів без БД: `python services.py`.
"""

from datetime import date, timedelta
from typing import Optional

import database
from models import (
    CATEGORY_COLOR, CATEGORY_FORMAT, CATEGORY_LABELS, CATEGORY_PAPER,
    STATUS_DELIVERED, STATUS_FLOW, STATUS_IN_PROGRESS, STATUS_LABELS,
    STATUS_READY, Client, Order, PriceItem, PrintJob,
)

NOT_IMPLEMENTED_MESSAGE = "Функція буде реалізована пізніше."
CANCEL_HINT = "(порожній ввід - скасувати)"


# --------------------------------------------------------------------------
# Допоміжні функції введення
# --------------------------------------------------------------------------

def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _ask_int(prompt: str) -> Optional[int]:
    """Читає ціле число. Повертає None і виводить помилку, якщо ввід некоректний."""
    raw = _ask(prompt)
    if not raw:
        print("Операцію скасовано.")
        return None
    if not (raw.isascii() and raw.lstrip("-").isdecimal()):
        print(f"Помилка: '{raw}' не є цілим числом.")
        return None
    return int(raw)


def _ask_date(prompt: str) -> Optional[date]:
    raw = _ask(prompt)
    if not raw:
        print("Операцію скасовано.")
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        print(f"Помилка: '{raw}' не є датою у форматі РРРР-ММ-ДД (наприклад, 2026-12-31).")
        return None


def _print_clients(clients) -> None:
    for client in clients:
        print(f"  {client}")


def _print_order(order: Order, client_names: dict) -> None:
    name = client_names.get(order.client_id, "невідомий клієнт")
    print(f"{order}")
    print(f"    клієнт: {name}")
    for job in order.jobs:
        print(f"    - {job}")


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
    """Показати список клієнтів (SELECT з clients)."""
    clients = database.get_clients(connection)
    if not clients:
        print("Список клієнтів порожній. Додайте клієнта через пункт 1.")
        return
    print(f"=== Клієнти ({len(clients)}) ===")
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


def find_orders(connection) -> None:
    """UC6. Переглянути замовлення (SELECT з orders, print_jobs, clients)."""
    print("Статуси: " + ", ".join(
        f"{i}={STATUS_LABELS[s]}" for i, s in enumerate(STATUS_FLOW, start=1)))
    raw = _ask("Номер статусу для фільтра (Enter - показати всі): ")
    status = None
    if raw:
        if not (raw.isascii() and raw.isdecimal() and 1 <= int(raw) <= len(STATUS_FLOW)):
            print(f"Помилка: введіть число від 1 до {len(STATUS_FLOW)} або залиште порожнім.")
            return
        status = STATUS_FLOW[int(raw) - 1]

    orders = database.get_orders(connection, status)
    if not orders:
        if status:
            print(f"Замовлень зі статусом '{STATUS_LABELS[status]}' немає.")
        else:
            print("Список замовлень порожній. Створіть замовлення через пункт 3.")
        return
    names = database.get_client_names(connection)
    print(f"=== Замовлення ({len(orders)}) ===")
    for order in orders:
        _print_order(order, names)


# --------------------------------------------------------------------------
# Заглушки (будуть реалізовані на наступних етапах)
# --------------------------------------------------------------------------

def _not_implemented(title: str) -> None:
    print(f"[{title}] {NOT_IMPLEMENTED_MESSAGE}")


def calculate_cost(connection) -> None:
    """UC4. Розрахувати вартість замовлення (окремий пункт меню)."""
    _not_implemented("Розрахувати вартість замовлення")


def change_order_status(connection) -> None:
    """UC5. Змінити статус замовлення."""
    _not_implemented("Змінити статус замовлення")


def show_report(connection) -> None:
    """UC7. Сформувати звіт."""
    _not_implemented("Звіт")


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
