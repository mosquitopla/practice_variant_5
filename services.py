"""Функції програми (бізнес-логіка).

Відповідають варіантам використання UC1-UC7 (див. docs/use-case.png).
Поки що це тимчасові заглушки: реальну логіку та роботу з БД буде додано
на наступних етапах.
"""

NOT_IMPLEMENTED_MESSAGE = "Функція буде реалізована пізніше."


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
