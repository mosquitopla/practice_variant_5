"""Тести консольного меню (main.py): цикл, неправильні пункти, вихід, повторний вибір."""
import contextlib
import io
import unittest
from unittest import mock

import helpers  # noqa: F401
from helpers import DatabaseTestCase
import main


def run_with_inputs(connection, lines):
    """Запускає головне меню з підміненим вводом (builtins.input, бо діалоги
    викликають input напряму); після останнього рядка виникає EOFError, як при
    закритому вводі. Повертає весь вивід."""
    feed = iter(lines)

    def fake_input(prompt=""):
        try:
            return next(feed)
        except StopIteration:
            raise EOFError from None

    buffer = io.StringIO()
    with mock.patch("builtins.input", fake_input), contextlib.redirect_stdout(buffer):
        main.run_menu(connection, input_func=fake_input)
    return buffer.getvalue()


class MenuTests(DatabaseTestCase):
    def test_exit_command_stops_the_loop(self):
        self.assertIn("Дякуємо за роботу", run_with_inputs(self.connection, ["0"]))

    def test_invalid_choices_show_messages_and_loop_continues(self):
        output = run_with_inputs(self.connection, ["99", "abc", "", "-1", "1.5", "0"])
        self.assertIn("пункту 99 немає в меню", output)
        self.assertIn("'abc' не є номером пункту", output)
        self.assertIn("порожній ввід", output)
        self.assertEqual(output.count("Помилка"), 5)
        self.assertIn("Дякуємо за роботу", output)

    def test_menu_has_at_least_eight_functional_items(self):
        self.assertGreaterEqual(len(main.MENU_ITEMS), 8)

    def test_repeated_selection_of_items_works(self):
        # На порожній базі пункти 2 і 10 одразу повідомляють про порожній список.
        output = run_with_inputs(self.connection, ["2", "10"] * 3 + ["0"])
        self.assertEqual(output.count("ГОЛОВНЕ МЕНЮ"), 7)       # меню показано після кожної дії
        self.assertEqual(output.count("Список клієнтів порожній"), 3)
        self.assertEqual(output.count("Список замовлень порожній"), 3)
        self.assertIn("Дякуємо за роботу", output)

    def test_adding_client_through_menu_saves_to_test_database(self):
        run_with_inputs(self.connection, ["1", "Олена Коваль", "+380501112233", "", "0"])
        rows = self.connection.execute("SELECT id, name, phone FROM clients").fetchall()
        self.assertEqual([tuple(r) for r in rows], [(1, "Олена Коваль", "+380501112233")])

    def test_end_of_input_exits_without_crash(self):
        output = run_with_inputs(self.connection, ["99"])    # далі вводу немає
        self.assertIn("Ввід завершено. Вихід з програми.", output)


if __name__ == "__main__":
    unittest.main()
