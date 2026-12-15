"""Демонстраційні дані для перевірки пошуку, фільтрації та сортування (етап 13).

Запуск:  python demo_data.py
Додає 8 клієнтів і 10 замовлень (з позиціями друку) у різних статусах. Повторний
запуск нічого не дублює: якщо демонстраційні клієнти вже є, скрипт лише повідомляє про це.
Шлях до БД береться з database.DB_PATH (його можна змінити змінною PRINTSHOP_DB).
"""

from datetime import date, timedelta

import database
from models import (
    CATEGORY_COLOR, CATEGORY_FORMAT, CATEGORY_PAPER, STATUS_CANCELLED, STATUS_DELIVERED,
    STATUS_IN_PROGRESS, STATUS_NEW, STATUS_READY, Client, Order, PrintJob,
)

DEMO_CLIENTS = [
    ("Іван Петренко", "+380501112233", "ivan.petrenko@example.com"),
    ("ТОВ «Весна»", "+380442223344", "office@vesna.ua"),
    ("Марія Коваленко", "+380673334455", "maria@example.com"),
    ("Олег Шевченко", "+380934445566", None),
    ("ФОП Ковальчук", "+380505556677", "kovalchuk@fop.ua"),
    ("Anna Smith", "+380966667788", "anna.smith@example.org"),
    ("Кав'ярня «Смак»", "+380447778899", "smak@cafe.ua"),
    ("Андрій Іваненко", "+380638889900", "andrii@example.com"),
]

# (номер клієнта, днів до терміну, кінцевий статус, [(вид продукції, тираж, папір, формат, колір)])
# папір/формат/колір - порядкові номери в межах своєї категорії (з нуля)
DEMO_ORDERS = [
    (1, 10, STATUS_NEW, [("Візитки", 500, 0, 2, 1)]),
    (2, 14, STATUS_NEW, [("Флаєри", 2000, 0, 1, 1), ("Плакати", 20, 1, 0, 1)]),
    (3, 7, STATUS_NEW, [("Листівки", 300, 1, 1, 0)]),
    (1, 5, STATUS_IN_PROGRESS, [("Буклети", 1000, 1, 1, 1)]),
    (6, 12, STATUS_IN_PROGRESS, [("Календарі", 150, 1, 0, 1)]),
    (4, 3, STATUS_READY, [("Наклейки", 800, 0, 2, 1)]),
    (7, 6, STATUS_READY, [("Меню", 60, 1, 1, 1), ("Візитки", 200, 0, 2, 0)]),
    (5, 4, STATUS_DELIVERED, [("Брошури", 400, 1, 1, 1)]),
    (8, 9, STATUS_DELIVERED, [("Флаєри", 1500, 0, 1, 0)]),
    (2, 20, STATUS_CANCELLED, [("Плакати", 50, 1, 0, 1)]),
]

_PATH = {
    STATUS_NEW: [],
    STATUS_IN_PROGRESS: [STATUS_IN_PROGRESS],
    STATUS_READY: [STATUS_IN_PROGRESS, STATUS_READY],
    STATUS_DELIVERED: [STATUS_IN_PROGRESS, STATUS_READY, STATUS_DELIVERED],
    STATUS_CANCELLED: [STATUS_CANCELLED],
}


def load_demo_data(connection) -> bool:
    """Додає демонстраційні дані. False, якщо вони вже були в базі."""
    existing = {client.phone for client in database.get_clients(connection)}
    if any(phone in existing for _, phone, _ in DEMO_CLIENTS):
        return False
    ids = []
    for name, phone, email in DEMO_CLIENTS:
        client = Client(name, phone, email)
        client.validate()
        ids.append(database.insert_client(connection, client))
    prices = {category: database.get_price_items(connection, category)
              for category in (CATEGORY_PAPER, CATEGORY_FORMAT, CATEGORY_COLOR)}
    for client_number, days, status, jobs in DEMO_ORDERS:
        order = Order(ids[client_number - 1], date.today() + timedelta(days=days))
        database.insert_order(connection, order)
        for product, quantity, paper, fmt, color in jobs:
            job = PrintJob(order.id, product, quantity)
            job.calculate_price(prices[CATEGORY_PAPER][paper], prices[CATEGORY_FORMAT][fmt],
                                prices[CATEGORY_COLOR][color])
            order.add_job(job)
            database.insert_print_job(connection, order, job)
        current = STATUS_NEW
        for step in _PATH[status]:
            order = database.get_order(connection, order.id)
            order.change_status(step) if step != STATUS_CANCELLED else order.cancel()
            comment = "Причина: демонстраційне скасування" if step == STATUS_CANCELLED else None
            database.update_order_status(connection, order.id, current, step, comment,
                                        order.closed_at)
            current = step
    return True


if __name__ == "__main__":
    connection = database.setup_database()
    try:
        if load_demo_data(connection):
            print(f"Додано {len(DEMO_CLIENTS)} клієнтів і {len(DEMO_ORDERS)} замовлень у "
                  f"{database.DB_PATH}")
        else:
            print("Демонстраційні дані вже є в базі, нічого не додано.")
    finally:
        connection.close()
