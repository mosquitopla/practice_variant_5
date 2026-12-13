from datetime import date, timedelta

from models import (
    CATEGORY_COLOR, CATEGORY_FORMAT, CATEGORY_PAPER,
    STATUS_DELIVERED, STATUS_IN_PROGRESS, STATUS_READY,
    Client, Order, PriceItem, PrintJob,
)

NOT_IMPLEMENTED_MESSAGE = "Функція буде реалізована пізніше."


# --------------------------------------------------------------------------
# Приклади об'єктів
# --------------------------------------------------------------------------

def create_sample_objects():
    """Створює приклади об'єктів усіх чотирьох класів.

    Повертає кортеж (клієнт, прайс, замовлення). Ідентифікатори задані вручну,
    бо до БД об'єкти поки не зберігаються.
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

    print("\n--- Розрахунок вартості ---")
    print("Позиція 1: (2.00 + 1.50 + 3.00) x 100 =", order.jobs[0].price)
    print("Позиція 2: (3.50 + 0.70 + 1.00) x 500 =", order.jobs[1].price)
    print("Разом по замовленню:", order.recalc_total())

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
        ("від'ємна ціна в прайсі", lambda: PriceItem(CATEGORY_PAPER, "X", -1).validate()),
        ("позиція в видане замовлення", lambda: order.add_job(PrintJob(None, "Y", 1))),
        ("скасування виданого замовлення", order.cancel),
        ("термін раніше дати створення",
         lambda: Order(1, date.today() - timedelta(days=1))),
    ]
    for label, action in attempts:
        try:
            action()
        except ValueError as error:
            print(f"відхилено ({label}): {error}")


# --------------------------------------------------------------------------
# Функції меню (заглушки)
# --------------------------------------------------------------------------

def _not_implemented(title: str) -> None:
    print(f"[{title}] {NOT_IMPLEMENTED_MESSAGE}")


def add_client() -> None:
    """UC1. Додати нового клієнта."""
    _not_implemented("Додати клієнта")


def show_clients() -> None:
    """Показати список клієнтів."""
    _not_implemented("Список клієнтів")


def create_order() -> None:
    """UC2. Створити замовлення."""
    _not_implemented("Створити замовлення")


def add_print_job() -> None:
    """UC3. Додати позицію друку з параметрами."""
    _not_implemented("Додати позицію друку")


def calculate_cost() -> None:
    """UC4. Розрахувати вартість замовлення."""
    _not_implemented("Розрахувати вартість замовлення")


def change_order_status() -> None:
    """UC5. Змінити статус замовлення."""
    _not_implemented("Змінити статус замовлення")


def find_orders() -> None:
    """UC6. Знайти та переглянути замовлення."""
    _not_implemented("Знайти та переглянути замовлення")


def show_report() -> None:
    """UC7. Сформувати звіт."""
    _not_implemented("Звіт")


if __name__ == "__main__":
    demo_models()
