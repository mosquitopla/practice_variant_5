import database
import services

PROGRAM_NAME = "Система обліку замовлень друкарні"
VARIANT_NUMBER = 5

EXIT_CHOICE = 0

# Підменю пункту 9: (назва, функція(connection)).
DATA_MENU_ITEMS = [
    ("Редагувати клієнта", services.edit_client),
    ("Видалити клієнта", services.delete_client),
    ("Редагувати замовлення (термін виконання)", services.edit_order),
    ("Видалити замовлення", services.delete_order),
    ("Редагувати позицію друку", services.edit_print_job),
    ("Видалити позицію друку", services.delete_print_job),
    ("Додати рядок прайсу", services.add_price_item),
    ("Змінити ціну або назву в прайсі", services.edit_price_item),
    ("Видалити рядок прайсу", services.delete_price_item),
]


def open_data_menu(connection) -> None:
    """Пункт 9: відкриває підменю редагування та видалення."""
    run_menu(connection, items=DATA_MENU_ITEMS, title="КЕРУВАННЯ ДАНИМИ",
             exit_label="Назад у головне меню", nested=True)


# Головне меню: (назва, функція(connection)). Нумерація починається з 1.
MENU_ITEMS = [
    ("Додати клієнта", services.add_client),
    ("Показати список клієнтів", services.show_clients),
    ("Створити замовлення", services.create_order),
    ("Додати позицію друку", services.add_print_job),
    ("Розрахувати вартість замовлення", services.calculate_cost),
    ("Виконання замовлення (в друк, готове)", services.change_order_status),
    ("Знайти та переглянути замовлення", services.find_orders),
    ("Сформувати звіт", services.show_report),
    ("Керування даними (редагування, видалення)", open_data_menu),
    ("Завершення замовлення (видача, скасування)", services.close_order),
]


def print_header() -> None:
    print("=" * 50)
    print(f"Назва програми: {PROGRAM_NAME}")
    print(f"Номер варіанта: {VARIANT_NUMBER}")
    print("=" * 50)
    print("Програму успішно запущено.")


def print_menu(items, title: str = "ГОЛОВНЕ МЕНЮ", exit_label: str = "Вийти з програми") -> None:
    print()
    print(f"---------- {title} ----------")
    for number, (name, _) in enumerate(items, start=1):
        print(f"  {number}. {name}")
    print(f"  {EXIT_CHOICE}. {exit_label}")
    print("-" * 48)


def read_choice(items, input_func=input):
    """Повертає номер пункту меню або None, якщо ввід некоректний."""
    raw = input_func("Ваш вибір: ").strip()
    if not raw:
        print("Помилка: порожній ввід. Введіть номер пункту меню.")
        return None
    if not (raw.isascii() and raw.isdecimal() and len(raw) <= 3):
        shown = raw if raw.isprintable() and len(raw) <= 30 else repr(raw[:30])
        print(f"Помилка: '{shown}' не є номером пункту. Введіть ціле число від 0 до {len(items)}.")
        return None
    choice = int(raw)
    if choice != EXIT_CHOICE and not 1 <= choice <= len(items):
        print(f"Помилка: пункту {choice} немає в меню. Введіть число від 0 до {len(items)}.")
        return None
    return choice


def run_menu(connection, input_func=input, items=None, title: str = "ГОЛОВНЕ МЕНЮ",
             exit_label: str = "Вийти з програми", nested: bool = False) -> None:
    """Цикл меню: показує пункти, виконує вибраний, повторюється до виходу.

    nested=True для підменю: кінець вводу (EOF) передається нагору, щоб
    головне меню теж завершилося, а не просило ввід вдруге.
    """
    if items is None:
        items = MENU_ITEMS
    while True:
        print_menu(items, title, exit_label)
        try:
            choice = read_choice(items, input_func)
        except EOFError:
            if nested:
                raise
            print("\nВвід завершено. Вихід з програми.")
            return
        if choice is None:
            continue
        if choice == EXIT_CHOICE:
            if not nested:
                print("Дякуємо за роботу. До побачення!")
            return

        _, action = items[choice - 1]
        print()
        try:
            action(connection)
        except EOFError:
            if nested:
                raise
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
