"""Система обліку замовлень друкарні.

Етап 7: меню працює з базою даних SQLite (додавання та перегляд записів).
"""

import database
import services

PROGRAM_NAME = "Система обліку замовлень друкарні"
VARIANT_NUMBER = 5

EXIT_CHOICE = 0

# Функціональні пункти меню: (назва, функція(connection)). Нумерація починається з 1.
MENU_ITEMS = [
    ("Додати клієнта", services.add_client),
    ("Показати список клієнтів", services.show_clients),
    ("Створити замовлення", services.create_order),
    ("Додати позицію друку", services.add_print_job),
    ("Розрахувати вартість замовлення", services.calculate_cost),
    ("Змінити статус замовлення", services.change_order_status),
    ("Знайти та переглянути замовлення", services.find_orders),
    ("Сформувати звіт", services.show_report),
]


def print_header() -> None:
    print("=" * 50)
    print(f"Назва програми: {PROGRAM_NAME}")
    print(f"Номер варіанта: {VARIANT_NUMBER}")
    print("=" * 50)
    print("Програму успішно запущено.")


def print_menu() -> None:
    print()
    print("---------------- ГОЛОВНЕ МЕНЮ ----------------")
    for number, (title, _) in enumerate(MENU_ITEMS, start=1):
        print(f"  {number}. {title}")
    print(f"  {EXIT_CHOICE}. Вийти з програми")
    print("-" * 48)


def read_choice(input_func=input):
    """Повертає номер пункту меню або None, якщо ввід некоректний."""
    raw = input_func("Ваш вибір: ").strip()
    if not raw:
        print("Помилка: порожній ввід. Введіть номер пункту меню.")
        return None
    if not (raw.isascii() and raw.isdecimal()):
        print(f"Помилка: '{raw}' не є номером пункту. Введіть ціле число від 0 до {len(MENU_ITEMS)}.")
        return None
    choice = int(raw)
    if choice != EXIT_CHOICE and not 1 <= choice <= len(MENU_ITEMS):
        print(f"Помилка: пункту {choice} немає в меню. Введіть число від 0 до {len(MENU_ITEMS)}.")
        return None
    return choice


def run_menu(connection, input_func=input) -> None:
    """Головний цикл: показує меню, виконує вибраний пункт, повторюється до виходу."""
    while True:
        print_menu()
        try:
            choice = read_choice(input_func)
        except EOFError:
            print("\nВвід завершено. Вихід з програми.")
            return
        if choice is None:
            continue
        if choice == EXIT_CHOICE:
            print("Дякуємо за роботу. До побачення!")
            return

        _, action = MENU_ITEMS[choice - 1]
        print()
        try:
            action(connection)
        except EOFError:
            print("\nВвід завершено. Вихід з програми.")
            return
        except Exception as error:  # програма не повинна аварійно завершуватися
            print(f"Сталася помилка під час виконання операції: {error}")


def main() -> None:
    print_header()
    connection = database.setup_database()
    print(f"База даних: {database.DB_PATH}")
    try:
        run_menu(connection)
    except KeyboardInterrupt:
        print("\nПерервано користувачем. Вихід з програми.")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
