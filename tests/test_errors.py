"""Тести обробки помилкових ситуацій: некоректні дані й введення."""
import contextlib
import io
import unittest

import helpers  # noqa: F401
from helpers import TODAY, days
import console_io
from models import CATEGORY_PAPER, Client, PriceItem, PrintJob, check_deadline_range


class ValidationErrorTests(unittest.TestCase):
    def assert_invalid(self, obj, text):
        with self.assertRaisesRegex(ValueError, text):
            obj.validate()

    def test_empty_client_name_rejected(self):
        self.assert_invalid(Client("   ", "0501234567"), "Ім'я")

    def test_phone_length_limits(self):
        self.assert_invalid(Client("Х", "123456"), "від 7 до 15 цифр")
        Client("Х", "1234567").validate()
        Client("Х", "123456789012345").validate()
        self.assert_invalid(Client("Х", "1234567890123456"), "від 7 до 15 цифр")

    def test_phone_with_letters_rejected(self):
        self.assert_invalid(Client("Х", "050abc4567"), "Телефон")

    def test_invalid_email_rejected(self):
        self.assert_invalid(Client("Х", "0501234567", "not-an-email"), "mail")

    def test_quantity_limits(self):
        for bad, text in ((0, "не менше 1"), (-5, "не менше 1"), (1_000_001, "занадто великий")):
            with self.subTest(quantity=bad):
                self.assert_invalid(PrintJob(1, "флаєри", bad), text)
        PrintJob(1, "флаєри", 1).validate()
        PrintJob(1, "флаєри", 1_000_000).validate()

    def test_negative_price_in_price_list_rejected(self):
        with self.assertRaises(ValueError):
            PriceItem(CATEGORY_PAPER, "Тест", -1.0).validate()

    def test_deadline_upper_limit(self):
        check_deadline_range(days(730), TODAY)
        with self.assertRaisesRegex(ValueError, "пізніше 2028-12-14"):
            check_deadline_range(days(731), TODAY)

    def test_price_parameters_must_come_from_right_categories(self):
        job = PrintJob(1, "флаєри", 10)
        paper = PriceItem(CATEGORY_PAPER, "P", 1.0, id=1)
        with self.assertRaisesRegex(ValueError, "категорій"):
            job.calculate_price(paper, paper, paper)


class ConsoleInputErrorTests(unittest.TestCase):
    def parse(self, func, raw):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            return func(raw), buffer.getvalue()

    def test_garbage_integers_rejected_with_message(self):
        for raw in ("abc", "--1", "1.5", "1e3", "", "99999999999999999999999"):
            with self.subTest(raw=raw):
                value, output = self.parse(console_io.parse_int, raw)
                self.assertIsNone(value)
                self.assertIn("Помилка", output)

    def test_valid_integers_accepted(self):
        self.assertEqual(self.parse(console_io.parse_int, "42")[0], 42)
        self.assertEqual(self.parse(console_io.parse_int, "-7")[0], -7)

    def test_garbage_floats_rejected(self):
        for raw in ("nan", "inf", "1,2,3", "abc"):
            with self.subTest(raw=raw):
                self.assertIsNone(self.parse(console_io.parse_float, raw)[0])
        self.assertEqual(self.parse(console_io.parse_float, "2,5")[0], 2.5)


if __name__ == "__main__":
    unittest.main()
